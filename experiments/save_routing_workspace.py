"""Publish an independent routing case from an existing result.

Unchanged evaluation context reuses the source metrics. Scene, engineering
constraints, or missing provenance fall back to re-evaluation.
"""

import hashlib
import json
import logging
import math
import shutil
import tempfile
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import numpy as np

from data_tools.metric_grid import frame_id
from experiments.case_artifacts import number_routing_routes, write_routing_case
from experiments.launch_routing_run import INPUT_FILES, problem_from_snapshot
from experiments.protected_farmland import MASK_NAME as FARMLAND_MASK, META_NAME as FARMLAND_METADATA
from experiments.routing_output import json_safe
from experiments.routing_reevaluation import EVALUATION_FIELDS as _EVALUATION_FIELDS, evaluate_submitted_routes
from experiments.scene_lock import scene_write_lock
from experiments.scene_store import ensure_scene_readable, scene_directory, scenes_root
from experiments.scene_version import scene_data_version
from modeling.routing.compiled_evaluator import VIOLATION_NAMES
from modeling.routing.types import OBJECTIVE_NAMES, RoutingFrame

logger = logging.getLogger("site-modeling.routing-save")

# Population, generations, threads and devices are not part of _EVALUATION_FIELDS.


def read_workspace_routes(source: Path) -> dict:
    """Reuse the result panel's recorded selection, rather than run a second deduplication."""
    original = _read_json(source)
    if source.name == "filter_snapshot.json":
        # File → Save experiment keeps its existing re-evaluation semantics, including gray candidates.
        return {**original, "frame": original["context"]["frame"], "routes": [
            {**item["data"], "number": item["original_number"]} for item in original["candidates"]]}
    original["routes"] = number_routing_routes(original["routes"])
    manifest_path = source.parent / "routing_portfolio_manifest.json"
    if not manifest_path.is_file():
        return original
    manifest = _read_json(manifest_path)
    if manifest.get("status") == "legacy_published_only":
        return original
    ids = manifest.get("filtered_route_ids")
    if manifest.get("status") != "complete" or not isinstance(ids, list):
        raise ValueError("来源实验没有完整的筛选方案清单，无法另存；请重新选线。")
    if not ids:
        raise ValueError("筛选方案为空，没有可保存的线路。")
    if any(not isinstance(key, str) or not key for key in ids) or len(set(ids)) != len(ids) or manifest.get("filtered_count") != len(ids):
        raise ValueError("筛选方案清单的编号或数量无效。")
    complete_path = source.parent / "routes_all_pareto.json"
    if not complete_path.is_file():
        raise ValueError("来源实验的完整线路结果缺失，无法另存。")
    complete = _read_json(complete_path)
    if complete.get("scene_name") != original.get("scene_name") or complete.get("frame") != original.get("frame"):
        raise ValueError("筛选方案与来源线路的场景或坐标网格不一致。")
    by_id = {route["id"]: route for route in number_routing_routes(complete["routes"])}
    if len(by_id) != len(complete["routes"]) or any(key not in by_id for key in ids):
        raise ValueError("筛选方案清单引用的线路缺失或重复。")
    return {**complete, "routes": [by_id[key] for key in ids]}


def _same_xy(left: dict, right: dict) -> bool:
    return [[point["x"], point["y"]] for point in left["points"]] == [[point["x"], point["y"]] for point in right["points"]]


def _assign_pareto(routes: list[dict]) -> None:
    from algorithms.common.pareto import feasible_front_indices
    objectives = np.asarray([[route["objectives"][name] for name in OBJECTIVE_NAMES] for route in routes], dtype=float)
    feasible = np.asarray([bool(route.get("is_feasible")) for route in routes])
    front = {int(index) for index in feasible_front_indices(objectives, feasible)}
    for index, route in enumerate(routes):
        route["is_pareto"] = index in front


def save_submitted_routes(output_root: Path, name: str, task, source: Path, submitted: list[dict], trusted: dict | None) -> tuple[str, int]:
    """Save the workspace geometry. Trust only a matching review or an unchanged source evaluation."""
    from experiments.routing_reevaluation import validate_submitted_routes
    if any(route.get("manual_edit_pending_evaluation") or route.get("constraint_review_pending") or route.get("evaluation_error") for route in submitted):
        raise ValueError("线路尚未完成当前约束下的重新评价，请先重新评价后再保存。")
    original = read_workspace_routes(source)
    if original.get("problem_type") != "routing" or original.get("scene_name") != task.scene_name:
        raise ValueError("线路结果与当前场景不一致。")
    scene = scene_directory(scenes_root(), task.scene_name)
    with scene_write_lock(task.scene_name, scene.parent, blocking=True):
        ensure_scene_readable(scene)
        metadata = _read_json(scene / "data_metadata.json")
        frame = RoutingFrame.from_metadata(metadata)
        if json_safe(asdict(frame)) != original.get("frame"):
            raise ValueError("线路结果与当前场景的坐标网格不一致。")
        validate_submitted_routes(frame, task, submitted)
        live = _trusted_scene_version(metadata)
        source_ok = _reuse_block_reason(metadata, task, original, source) is None
        source_by_id = {route["id"]: route for route in original["routes"]}
        trusted_routes = trusted.get("routes") if isinstance(trusted, dict) else None
        trusted_ok = isinstance(trusted, dict) and live is not None and trusted.get("data_version") == live and _same_evaluation(trusted.get("evaluation") or {}, task)
        trusted_by_id = {route["id"]: route for route in trusted_routes} if trusted_ok and isinstance(trusted_routes, list) else {}
        chosen, missing = {}, []
        for item in submitted:
            reviewed = trusted_by_id.get(item["id"])
            stored = source_by_id.get(item["id"])
            if reviewed and _same_xy(reviewed, item) and _complete_route(reviewed):
                chosen[item["id"]] = {**reviewed, "number": item["number"]}
            elif source_ok and stored and _same_xy(stored, item) and _complete_route(stored):
                chosen[item["id"]] = {**stored, "number": item["number"]}
            else:
                missing.append(item)
        if missing:
            problem = problem_from_snapshot(scene, task, {key: value for key, value in metadata.items() if key != "input_hashes"})
            evaluated, _pareto_s = evaluate_submitted_routes(problem, missing)
            for route in evaluated:
                chosen[route["id"]] = route
        ordered = [chosen[item["id"]] for item in submitted]
        _assign_pareto(ordered)
        version = original["data_version"] if source_ok and not missing and isinstance(original.get("data_version"), dict) else scene_data_version(scene, metadata)
        summary = _summary(name, task, source, version, ordered, "fast_save" if not missing else "reevaluation")
        start, end = frame.to_local(task.start.lng, task.start.lat), frame.to_local(task.end.lng, task.end.lat)
        published = {"data_version": version, "evaluation_source_experiment_id": source.parent.name, **_copied_provenance(source)}
        return _publish(output_root, name, task, frame, ordered, published, summary, start, end)


def save_routing_workspace(output_root: Path, name: str, task, source: Path) -> tuple[str, int]:
    started = time.perf_counter()
    read_s = validate_s = evaluate_s = write_s = 0.0
    path, fallback = "reevaluation", ""
    experiment_id, count = "", 0
    try:
        read_started = time.perf_counter()
        original = read_workspace_routes(source)
        read_s = time.perf_counter() - read_started
        if original.get("problem_type") != "routing" or original.get("scene_name") != task.scene_name:
            raise ValueError("线路结果与当前场景不一致。")
        routes = original.get("routes")
        _require_routes(routes)
        scene = scene_directory(scenes_root(), task.scene_name)
        with scene_write_lock(task.scene_name, scene.parent, blocking=True):
            validate_started = time.perf_counter()
            ensure_scene_readable(scene)
            metadata = _read_json(scene / "data_metadata.json")
            if (metadata.get("protected_farmland") or (scene / FARMLAND_METADATA).exists()) and not (scene / FARMLAND_MASK).is_file():
                raise FileNotFoundError(scene / FARMLAND_MASK)
            frame = RoutingFrame.from_metadata(metadata)
            if json_safe(asdict(frame)) != original.get("frame"):
                raise ValueError("线路结果与当前场景的坐标网格不一致。")
            _require_endpoints(frame, task, routes)
            fallback = _reuse_block_reason(metadata, task, original, source)
            validate_s = time.perf_counter() - validate_started
            if fallback is None:
                path = "fast_save"
                write_started = time.perf_counter()
                experiment_id, count = _publish_reused(output_root, name, task, source, original, frame)
                write_s = time.perf_counter() - write_started
            else:
                evaluate_started = time.perf_counter()
                saved, evaluated = _reevaluate(scene, task, routes, metadata, source)
                evaluate_s = time.perf_counter() - evaluate_started
                write_started = time.perf_counter()
                experiment_id, count = _publish(
                    output_root, name, task, frame, saved, evaluated["metadata"], evaluated["summary"],
                    evaluated["start"], evaluated["end"])
                write_s = time.perf_counter() - write_started
        return experiment_id, count
    finally:
        logger.info(
            "routing_save path=%s source=%s saved=%s routes=%d fallback=%s read_s=%.3f validate_s=%.3f evaluate_s=%.3f write_s=%.3f total_s=%.3f",
            path, source.parent.name, experiment_id or "-", count, fallback or "-",
            read_s, validate_s, evaluate_s, write_s, time.perf_counter() - started,
        )


def _read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("来源实验结果已损坏，无法安全另存。") from exc
    if not isinstance(value, dict):
        raise ValueError("来源实验结果已损坏，无法安全另存。")
    return value


def _require_routes(routes) -> None:
    if not isinstance(routes, list) or not routes:
        raise ValueError("没有可保存的线路。")
    seen = set()
    for item in routes:
        route_id, points = item.get("id"), item.get("points")
        if not isinstance(route_id, str) or not route_id or route_id in seen or not isinstance(points, list) or len(points) < 2:
            raise ValueError("线路编号或接点无效。")
        if any(not isinstance(point, dict) or not _finite(point.get("x")) or not _finite(point.get("y")) for point in points):
            raise ValueError("线路编号或接点无效。")
        seen.add(route_id)


def _require_endpoints(frame: RoutingFrame, task, routes: list[dict]) -> None:
    start = frame.to_local(task.start.lng, task.start.lat)
    end = frame.to_local(task.end.lng, task.end.lat)
    for item in routes:
        points = item["points"]
        coords = np.asarray([[points[0]["x"], points[0]["y"]], [points[-1]["x"], points[-1]["y"]]], dtype=float)
        if not np.isfinite(coords).all() or not np.allclose(coords, [start, end], rtol=0, atol=1e-5):
            raise ValueError("线路起终点与当前设置不一致，请先重新选线。")


def _reuse_block_reason(metadata: dict, task, original: dict, source: Path) -> str | None:
    live = _trusted_scene_version(metadata)
    stored = original.get("data_version")
    if live is None or not isinstance(stored, dict):
        return "untrusted_scene_version"
    if stored.get("frame_id") != live["frame_id"] or stored.get("scene_revision") != live["scene_revision"]:
        return "scene_changed"
    if any(route.get("manual_edit_pending_evaluation") for route in original["routes"]):
        return "route_geometry_pending"
    config_path = source.parent / "resolved_config.json"
    if not config_path.is_file():
        return "missing_resolved_config"
    saved = _read_json(config_path)
    if not _same_evaluation(saved, task):
        return "evaluation_parameters_changed"
    if not all(_complete_route(route) for route in original["routes"]):
        return "incomplete_evaluation"
    return None


def _trusted_scene_version(metadata: dict) -> dict | None:
    """Use the stored revision and grid identity. Do not hash raster bytes or fall back to mtimes."""
    revision = metadata.get("scene_revision")
    dem = metadata.get("dem") or {}
    shape = dem.get("shape")
    if not isinstance(revision, str) or not revision or not shape or not dem.get("target_transform") or not dem.get("reference_crs"):
        return None
    return {"frame_id": frame_id({"crs": dem["reference_crs"], "transform": dem["target_transform"],
                                  "height": shape[0], "width": shape[1]}),
            "scene_revision": revision}


def _same_evaluation(saved: dict, task) -> bool:
    current = task.model_dump()
    return all(_canonical(saved.get(key)) == _canonical(current.get(key)) for key in _EVALUATION_FIELDS)


def _canonical(value):
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return round(float(value), 9)
    if isinstance(value, dict):
        return {key: _canonical(value[key]) for key in sorted(value)}
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    return value


def _complete_route(route: dict) -> bool:
    objectives = route.get("objectives")
    violations = route.get("violations")
    points = route.get("points")
    if not isinstance(objectives, dict) or not isinstance(violations, dict) or not isinstance(points, list):
        return False
    if any(not _finite(objectives.get(name)) for name in OBJECTIVE_NAMES):
        return False
    if type(route.get("is_feasible")) is not bool or type(route.get("is_pareto")) is not bool:
        return False
    if any(not _finite(violations.get(name)) for name in VIOLATION_NAMES):
        return False
    count = len(points)
    if any(not _finite(point.get("z")) for point in points):
        return False
    if not isinstance(route.get("spans"), list) or len(route["spans"]) != count - 1:
        return False
    if not isinstance(route.get("turns_deg"), list) or len(route["turns_deg"]) != max(0, count - 2):
        return False
    if not isinstance(route.get("tower_slopes_deg"), list) or len(route["tower_slopes_deg"]) != max(0, count - 2):
        return False
    if not _finite(route.get("existing_line_crossing_length_m")) or type(route.get("existing_line_crossing_count")) is not int:
        return False
    if not isinstance(route.get("existing_line_crossings"), list):
        return False
    status = route.get("tortuosity_status")
    if status == "ok":
        return _finite(route.get("tortuosity_k"))
    return status == "invalid" and route.get("tortuosity_k") is None


def _finite(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _publish_reused(output_root, name, task, source, original, frame) -> tuple[str, int]:
    routes = original["routes"]
    version = original["data_version"]
    metadata = {"data_version": version, "evaluation_source_experiment_id": source.parent.name, **_copied_provenance(source)}
    summary = _summary(name, task, source, version, routes, "fast_save")
    start, end = frame.to_local(task.start.lng, task.start.lat), frame.to_local(task.end.lng, task.end.lat)
    return _publish(output_root, name, task, frame, routes, metadata, summary, start, end)


def _reevaluate(scene, task, routes, metadata, source) -> tuple[list[dict], dict]:
    metadata = dict(metadata)
    metadata["data_version"] = scene_data_version(scene, metadata)
    names = [*INPUT_FILES, *([FARMLAND_MASK] if (scene / FARMLAND_MASK).is_file() else []),
             *([FARMLAND_METADATA] if (scene / FARMLAND_METADATA).is_file() else [])]
    metadata["input_hashes"] = {}
    for filename in names:
        with (scene / filename).open("rb") as stream:
            metadata["input_hashes"][filename] = hashlib.file_digest(stream, "sha256").hexdigest()
    source_metadata = source.parent / "data_metadata.json"
    metadata.pop("source_input_hashes", None)
    if source_metadata.is_file():
        metadata["source_input_hashes"] = json.loads(source_metadata.read_text(encoding="utf-8")).get("input_hashes", {})
    # Do not cache mutable live-scene inputs; hashes still describe this evaluation.
    problem = problem_from_snapshot(scene, task, {key: value for key, value in metadata.items() if key != "input_hashes"})
    saved, _pareto_s = evaluate_submitted_routes(problem, routes)
    summary = _summary("", task, source, metadata["data_version"], saved, "reevaluation")
    return saved, {"metadata": metadata, "summary": summary, "start": problem.start, "end": problem.end}


def _summary(name, task, source, version, routes, evaluation_path: str) -> dict:
    return {"schema_version": 1, "is_case": True, "algorithm": "routing_workspace", "problem_type": "routing",
        "display_name": name, "scene_name": task.scene_name, "source_experiment_id": source.parent.name,
        "evaluation_source_experiment_id": source.parent.name, "evaluation_path": evaluation_path,
        "saved_at": datetime.now(timezone.utc).isoformat(), "data_version": version,
        "objective_names": OBJECTIVE_NAMES, "n_solutions": len(routes),
        "n_feasible": sum(bool(route["is_feasible"]) for route in routes),
        "n_pareto": sum(bool(route["is_pareto"]) for route in routes), "clearance_status": "净空未校核"}


def _copied_provenance(source: Path) -> dict:
    copied = {}
    for path in (source.parent / "data_metadata.json", source.parent / "scene_snapshot" / "data_metadata.json"):
        if not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        if isinstance(payload.get("input_hashes"), dict) and "input_hashes" not in copied:
            copied["input_hashes"] = payload["input_hashes"]
        if isinstance(payload.get("source_input_hashes"), dict) and "source_input_hashes" not in copied:
            copied["source_input_hashes"] = payload["source_input_hashes"]
    return copied


def _publish(output_root, name, task, frame, routes, metadata, summary, start, end) -> tuple[str, int]:
    output_root.mkdir(parents=True, exist_ok=True)
    experiment_id = f"saved-{uuid4().hex}"
    temporary = Path(tempfile.mkdtemp(prefix=".saving-", dir=output_root))
    try:
        summary = {**summary, "display_name": name}
        write_routing_case(temporary, json_safe(routes), json_safe({**task.model_dump(), "experiment_name": name,
            "start_local": start, "end_local": end}), json_safe(asdict(frame)), json_safe(metadata), json_safe(summary))
        temporary.rename(output_root / experiment_id)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
    return experiment_id, len(routes)
