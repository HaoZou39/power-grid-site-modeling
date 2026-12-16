"""Publish an independent routing case from an existing result.

Unchanged evaluation context reuses the source metrics. Scene, engineering
constraints, or missing provenance fall back to re-evaluation.
"""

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

from config.project_config import TowerPricing
from config.routing_task import FAVORITE_LINE_PREFIX

from experiments.case_artifacts import number_routing_routes, write_routing_case
from experiments.launch_routing_run import evaluation_metadata, problem_from_snapshot
from experiments.protected_farmland import MASK_NAME as FARMLAND_MASK, META_NAME as FARMLAND_METADATA
from experiments.routing_constraints import bind_routing_sources
from experiments.power_line_catalog import snapshot_for_task
from experiments.routing_table_metrics import fill_missing_clearances, fill_tower_terrain, restore_tower_displacements
from experiments.routing_output import json_safe
from experiments.routing_edited_store import check_source_checkpoint
from experiments.routing_geometry_report import route_geometry_fields
from experiments.routing_icing import task_icing_profile
from experiments.routing_reevaluation import EVALUATION_FIELDS as _EVALUATION_FIELDS, evaluate_submitted_routes, evaluation_objective_names
from experiments.scene_lock import scene_write_lock
from experiments.scene_store import ensure_scene_readable, scene_directory, scenes_root
from experiments.scene_version import metadata_frame_id, same_scene_version, scene_data_version
from modeling.routing.compiled_evaluator import VIOLATION_NAMES
from modeling.routing.icing import ICING_EDGES_MM, UNCLASSIFIED_BAND, icing_price_key
from modeling.routing.types import BUILDING_DEFICIT, EXISTING_LINE_CROSSINGS, RoutingFrame

logger = logging.getLogger("site-modeling.routing-save")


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
    catalog = complete.get("screened_routes") if "clearance_screen" in manifest else complete.get("routes")
    if not isinstance(catalog, list):
        raise ValueError("筛选方案的来源线路缺失。")
    by_id = {route["id"]: route for route in number_routing_routes(catalog)}
    if len(by_id) != len(catalog) or any(key not in by_id for key in ids):
        raise ValueError("筛选方案清单引用的线路缺失或重复。")
    chosen = []
    for key in ids:
        source_route = by_id[key]
        if "terrain_refinement" in manifest:
            variant = source_route.get("terrain_variant")
            if not isinstance(variant, dict) or variant.get("id") != key or not variant.get("terrain_refinement"):
                raise ValueError("筛选线路的塔基微调产物不完整。")
            restore_tower_displacements(source_route)
            chosen.append({**variant, "number": source_route["number"]})
        else:
            chosen.append(source_route)
    return {**original, **{k: v for k, v in complete.items() if k not in ("routes", "screened_routes")}, "routes": chosen}


def _same_route_input(left: dict, right: dict) -> bool:
    def inputs(route):
        return [(p["x"], p["y"], p.get("tower_type_override")) for p in route["points"]]
    return inputs(left) == inputs(right)


def _reports_by_id(trusted, live, task, metadata) -> dict[str, list[dict]]:
    payloads = trusted if isinstance(trusted, list) else [trusted] if isinstance(trusted, dict) else []
    found: dict[str, list[dict]] = {}
    for payload in payloads:
        routes = payload.get("routes") if isinstance(payload, dict) else None
        if not isinstance(payload, dict) or live is None or not same_scene_version(payload.get("data_version"), live, metadata) or not _same_evaluation(payload.get("evaluation") or {}, task):
            continue
        if not isinstance(routes, list):
            continue
        for route in routes:
            if isinstance(route, dict) and isinstance(route.get("id"), str):
                found.setdefault(route["id"], []).append(route)
    return found


def save_submitted_routes(output_root: Path, name: str, task, source: Path, submitted: list[dict], trusted: dict | list | None) -> tuple[str, int]:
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
        metadata = _live_metadata(scene)
        frame = RoutingFrame.from_metadata(metadata)
        if json_safe(asdict(frame)) != original.get("frame"):
            raise ValueError("线路结果与当前场景的坐标网格不一致。")
        task = bind_routing_sources(scene, task, replay=False)
        names = evaluation_objective_names(task)
        distance = task.building_clearance_target_m or task.building_clearance_filter_m
        check_source_checkpoint(source.parent, task.checkpoint.model_dump() if task.checkpoint else None, submitted, frame)
        validate_submitted_routes(frame, task, submitted)
        live = _trusted_scene_version(metadata)
        source_ok = _reuse_block_reason(metadata, task, original, source) is None
        source_by_id = {route["id"]: route for route in original["routes"]}
        from experiments.routing_edited_store import EditedRoutesError, committed_reports
        from experiments.routing_reevaluation import EVALUATION_FIELDS
        try:
            edited_reports = committed_reports(source.parent, scene_revision=live.get("scene_revision") if isinstance(live, dict) else None,
                                               evaluation=task.model_dump(include=set(EVALUATION_FIELDS)))
        except EditedRoutesError as exc:
            raise ValueError(str(exc)) from exc
        trusted_by_id = _reports_by_id(trusted, live, task, metadata)
        has_favorites = any(line.id.startswith(FAVORITE_LINE_PREFIX) for line in task.existing_power_lines)

        def reusable_review(route, submitted):
            # Older reviews did not record whether they ignored a favorite.
            return (route is not None and (not has_favorites or "excluded_favorite_line_id" in route)
                    and _same_route_input(route, submitted) and _complete_route(route, names, distance, task))

        chosen, missing = {}, []
        for item in submitted:
            stored = source_by_id.get(item["id"])
            edited = edited_reports.get(item["id"])
            reviewed = edited if reusable_review(edited, item) else next(
                (route for route in reversed(trusted_by_id.get(item["id"], [])) if reusable_review(route, item)), None)
            if reviewed is not None:
                chosen[item["id"]] = {**reviewed, "number": item["number"], "is_pareto": False, "pareto_origin": "historical"}
            elif source_ok and stored and _same_route_input(stored, item):
                chosen[item["id"]] = {**stored, "number": item["number"], "is_pareto": False, "pareto_origin": "historical"}
            else:
                missing.append({key: item[key] for key in ("id", "number", "points")})
        prepared = evaluation_metadata(scene, metadata, task) if missing or not source_ok else None
        if missing:
            problem = problem_from_snapshot(scene, task, prepared)
            evaluated, _pareto_s = evaluate_submitted_routes(problem, missing)
            for route in evaluated:
                chosen[route["id"]] = {**route, "is_pareto": False, "pareto_origin": "historical"}
        ordered = [chosen[item["id"]] for item in submitted]
        for route in ordered:
            stored = source_by_id.get(route["id"])
            if stored and "terrain_refinement" in stored and (
                    [(p["x"], p["y"]) for p in route["points"]] == [(p["x"], p["y"]) for p in stored["points"]]):
                route["terrain_refinement"] = stored["terrain_refinement"]
        fill_missing_clearances(ordered, task.tower_radius_m, lambda: np.load(scene / "landuse_1m.npy", allow_pickle=False))
        version = original["data_version"] if source_ok and not missing and isinstance(original.get("data_version"), dict) else scene_data_version(scene, metadata)
        summary = _summary(name, task, source, version, ordered, "fast_save" if not missing else "reevaluation")
        start, end = frame.to_local(task.start.lng, task.start.lat), frame.to_local(task.end.lng, task.end.lat)
        published = {**(prepared if prepared is not None else _copied_provenance(source)), "data_version": version,
                     "evaluation_source_experiment_id": source.parent.name}
        return _publish(output_root, name, task, frame, ordered, published, summary, start, end)


def save_routing_workspace(output_root: Path, name: str, task, source: Path, edited_towers=None, retained_route_ids=None) -> tuple[str, int]:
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
        if retained_route_ids is not None:
            retained = set(retained_route_ids)
            if not retained or len(retained) != len(retained_route_ids) or retained - {row["id"] for row in routes}:
                raise ValueError("保留线路清单为空、重复或超出当前保存范围。")
            original["routes"] = routes = [row for row in routes if row["id"] in retained]
        if edited_towers:
            by_id = {row["id"]: row for row in routes}
            if edited_towers.keys() - by_id.keys():
                raise ValueError("待评价线路超出当前保存范围。")
            for key, towers in edited_towers.items():
                row = by_id[key]
                previous = row["points"][1:-1]
                by_xy = {(p["x"], p["y"]): p for p in previous}
                points = []
                for i, (x, y) in enumerate(towers):
                    prior = previous[i] if len(previous) == len(towers) else by_xy.get((x, y), {})
                    point = {"x": x, "y": y, "role": "tower"}
                    if prior.get("tower_type_override"):
                        point["tower_type_override"] = prior["tower_type_override"]
                    points.append(point)
                row["points"] = [row["points"][0], *points, row["points"][-1]]
                row["manual_edit_pending_evaluation"] = True
            _require_routes(routes)
        scene = scene_directory(scenes_root(), task.scene_name)
        with scene_write_lock(task.scene_name, scene.parent, blocking=True):
            validate_started = time.perf_counter()
            ensure_scene_readable(scene)
            metadata = _live_metadata(scene)
            frame = RoutingFrame.from_metadata(metadata)
            if json_safe(asdict(frame)) != original.get("frame"):
                raise ValueError("线路结果与当前场景的坐标网格不一致。")
            task = bind_routing_sources(scene, task, replay=False)
            check_source_checkpoint(source.parent, task.checkpoint.model_dump() if task.checkpoint else None, routes, frame)
            _require_endpoints(frame, task, routes)
            fallback = _reuse_block_reason(metadata, task, original, source)
            validate_s = time.perf_counter() - validate_started
            if fallback is None:
                path = "fast_save"
                fill_missing_clearances(routes, task.tower_radius_m, lambda: np.load(scene / "landuse_1m.npy", allow_pickle=False))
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


def _live_metadata(scene: Path) -> dict:
    metadata = _read_json(scene / "data_metadata.json")
    if (metadata.get("protected_farmland") or (scene / FARMLAND_METADATA).exists()) and not (scene / FARMLAND_MASK).is_file():
        raise FileNotFoundError(scene / FARMLAND_MASK)
    return metadata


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
    if not same_scene_version(stored, live, metadata):
        return "scene_changed"
    if any(route.get("manual_edit_pending_evaluation") for route in original["routes"]):
        return "route_geometry_pending"
    config_path = source.parent / "resolved_config.json"
    if not config_path.is_file():
        return "missing_resolved_config"
    saved = _read_json(config_path)
    if not _same_evaluation(saved, task):
        return "evaluation_parameters_changed"
    names = evaluation_objective_names(task)
    if "objective_names" in original and tuple(original["objective_names"]) != names:
        return "objective_names_changed"
    distance = task.building_clearance_target_m or task.building_clearance_filter_m
    if not all(_complete_route(route, names, distance, task) for route in original["routes"]):
        return "incomplete_evaluation"
    return None


def _trusted_scene_version(metadata: dict) -> dict | None:
    """Use the stored revision and grid identity. Do not hash raster bytes or fall back to mtimes."""
    revision = metadata.get("scene_revision")
    identity = metadata_frame_id(metadata)
    return {"frame_id": identity, "scene_revision": revision} if identity and isinstance(revision, str) and revision else None


def _same_evaluation(saved: dict, task) -> bool:
    current = task.model_dump()
    def normalized(mapping, key):
        value = mapping.get(key)
        return (value or "disk_max_slope") if key == "terrain_classification_mode" else value
    return all(normalized(saved, key) == normalized(current, key) if key in TowerPricing.__dataclass_fields__ or key in {"parallel_line_clearance_m", "parallel_line_angle_deg", "icing_cost_multipliers", "terrain_classification_mode"}
               else _canonical(saved.get(key)) == _canonical(current.get(key)) for key in _EVALUATION_FIELDS)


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


def _matches_icing_cost(cost, fields, task):
    if task.icing_cost_multipliers is None:
        return "icing_cost_multiplier" not in cost
    terrain, tower_type = cost.get("terrain"), cost.get("tower_type")
    if terrain not in ("flat", "mountain") or tower_type not in ("straight", "turn", "steel_pipe"):
        return False
    key = icing_price_key(terrain, tower_type)
    thickness = fields["icing_thickness_mm"]
    band = UNCLASSIFIED_BAND if thickness is None else ICING_EDGES_MM.index(thickness[0])
    multiplier = task.icing_cost_multipliers[key][band]
    base = getattr(task, f"{key}_wan")
    return (cost.get("base_wan") == base and cost.get("icing_cost_multiplier") == multiplier
            and cost.get("icing_cost_provisional") is (thickness is None)
            and math.isclose(cost["investment_wan"], base * multiplier, rel_tol=1e-12))


def _complete_route(route: dict, names, distance, task) -> bool:
    # The new case has no favorite binding. A source report that ignored its own
    # favorite is valid there, but cannot be reused against this case's full obstacle set.
    if route.get("excluded_favorite_line_id"):
        return False
    objectives = route.get("objectives")
    violations = route.get("violations")
    points = route.get("points")
    if not isinstance(objectives, dict) or not isinstance(violations, dict) or not isinstance(points, list):
        return False
    if set(objectives) != set(names) or any(not _finite(objectives.get(name)) for name in names):
        return False
    if "tower_investment_wan" in names:
        costs = route.get("tower_costs")
        if not isinstance(costs, list) or len(costs) != len(points) - 2:
            return False
        if any(not isinstance(c, dict) or c.get("tower_number") != i or not _finite(c.get("investment_wan"))
               for i, c in enumerate(costs, 1)):
            return False
        if not math.isclose(sum(c["investment_wan"] for c in costs), objectives["tower_investment_wan"], rel_tol=1e-12):
            return False
        if task.engineering_rules_version:
            profile = task_icing_profile(task)
            if route.get("engineering_rules_version") != task.engineering_rules_version:
                return False
            for cost, point in zip(costs, points[1:-1], strict=True):
                lonlat = point.get("longitude_deg"), point.get("latitude_deg")
                if not all(_finite(coord) for coord in lonlat) or not _finite(point.get("z")):
                    return False
                fields = profile.tower_record(lonlat, point["z"])
                if (any(key not in cost or cost[key] != value for key, value in fields.items())
                        or not _matches_icing_cost(cost, fields, task)):
                    return False
    clearance = route.get("min_building_clearance_m")
    if clearance is not None and (not _finite(clearance) or clearance < 0 or len(points) == 2):
        return False
    report = route.get("building_clearance")
    if distance is not None:
        if not isinstance(report, dict) or report.get("target_m") != distance:
            return False
        gaps = report.get("capped_tower_gaps_m")
        if not isinstance(gaps, list) or len(gaps) != len(points) - 2 or any(not _finite(g) or not 0 <= g <= distance for g in gaps):
            return False
        deficit = distance - min(gaps, default=distance)
        if BUILDING_DEFICIT in names and objectives[BUILDING_DEFICIT] != deficit:
            return False
        if deficit > 0:
            if (report.get("status") != "below_target" or report.get("nearest_tower_gap_m") != min(gaps)
                    or report.get("nearest_tower") != gaps.index(min(gaps)) + 1):
                return False
        elif (report.get("status") not in ({"met", "no_buildings"} if gaps else {"no_towers"})
              or report.get("nearest_tower") is not None or report.get("nearest_tower_gap_m") is not None):
            return False
    elif report is not None:
        return False
    if not _finite(route.get("max_turn_deg")) or (len(points) > 2 and not (
            type(route.get("max_turn_tower")) is int and 1 <= route["max_turn_tower"] <= len(points) - 2)):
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
    crossing_count = route["existing_line_crossing_count"]
    if (crossing_count < 0 or not isinstance(route.get("existing_line_crossings"), list)
            or len(route["existing_line_crossings"]) != crossing_count
            or (EXISTING_LINE_CROSSINGS in names and objectives[EXISTING_LINE_CROSSINGS] != crossing_count)):
        return False
    return True  # K and geographic coordinates are derived from saved x/y when publishing.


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
    metadata = evaluation_metadata(scene, metadata, task)
    source_metadata = source.parent / "data_metadata.json"
    metadata.pop("source_input_hashes", None)
    if source_metadata.is_file():
        metadata["source_input_hashes"] = json.loads(source_metadata.read_text(encoding="utf-8")).get("input_hashes", {})
    problem = problem_from_snapshot(scene, task, metadata)
    saved, _pareto_s = evaluate_submitted_routes(problem, routes)
    summary = _summary("", task, source, metadata["data_version"], saved, "reevaluation")
    return saved, {"metadata": metadata, "summary": summary, "start": problem.start, "end": problem.end}


def _summary(name, task, source, version, routes, evaluation_path: str) -> dict:
    return {"schema_version": 1, "is_case": True, "algorithm": "routing_workspace", "problem_type": "routing",
        "display_name": name, "scene_name": task.scene_name, "source_experiment_id": source.parent.name,
        "evaluation_source_experiment_id": source.parent.name, "evaluation_path": evaluation_path,
        "saved_at": datetime.now(timezone.utc).isoformat(), "data_version": version,
        "objective_names": list(evaluation_objective_names(task)), "building_clearance_target_m": task.building_clearance_target_m,
        "building_clearance_filter_m": task.building_clearance_filter_m, "n_solutions": len(routes),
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
        for key in ("shared_power_sha256", "shared_power_snapshot"):
            if key in payload:
                copied[key] = payload[key]
        if isinstance(payload.get("input_hashes"), dict) and "input_hashes" not in copied:
            copied["input_hashes"] = payload["input_hashes"]
        if isinstance(payload.get("source_input_hashes"), dict) and "source_input_hashes" not in copied:
            copied["source_input_hashes"] = payload["source_input_hashes"]
    return copied


def publish_engineering_review(root, source_directory, task, frame, reports, metadata):
    source = source_directory / "routes.json"
    original = _read_json(source_directory / "run_summary.json")
    title = original.get("display_name") or source_directory.name
    if original.get("evaluation_path") == "engineering_reevaluation":
        title = title.rsplit(" · ", 1)[0]
    name = f"{title} · {task.voltage_kv} kV 重评"
    routes = [{**r, "is_pareto": False, "pareto_origin": "historical"} for r in reports]
    summary = _summary(name, task, source, metadata["data_version"], routes, "engineering_reevaluation")
    start, end = frame.to_local(task.start.lng, task.start.lat), frame.to_local(task.end.lng, task.end.lat)
    experiment_id, _ = _publish(root, name, task, frame, routes, metadata, summary, start, end)
    return experiment_id


def _publish(output_root, name, task, frame, routes, metadata, summary, start, end) -> tuple[str, int]:
    output_root.mkdir(parents=True, exist_ok=True)
    experiment_id = f"saved-{uuid4().hex}"
    temporary = Path(tempfile.mkdtemp(prefix=".saving-", dir=output_root))
    try:
        summary = {**summary, "display_name": name}
        shared = metadata.get("shared_power_snapshot")
        if task.shared_power_lines and shared is None:
            # A filtered case retains the display snapshot in the task; rebuild the model
            # provenance from the immutable version when publishing an ordinary copy.
            metadata.update(snapshot_for_task(scene_directory(scenes_root(), task.scene_name), task,
                {"dem": {"shape": [frame.height, frame.width], "target_transform": frame.transform, "reference_crs": frame.crs}}))
            shared = metadata["shared_power_snapshot"]
        display = {"shared_power_layer": shared["layer"]} if shared else {}
        grid = asdict(frame)
        records = [{**route, **route_geometry_fields(grid, route["points"])} for route in routes]
        fill_tower_terrain(records, task.tower_radius_m, lambda: np.load(
            scene_directory(scenes_root(), task.scene_name) / "dem_1m.npy", mmap_mode="r", allow_pickle=False))
        write_routing_case(temporary, json_safe(records), json_safe({**task.model_dump(), **display, "experiment_name": name,
            "start_local": start, "end_local": end}), json_safe(grid), json_safe(metadata), json_safe(summary))
        temporary.rename(output_root / experiment_id)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
    return experiment_id, len(routes)
