"""Latest manual route reports for one experiment. Original route files stay unchanged."""

from __future__ import annotations

import hashlib
import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from experiments.case_artifacts import number_routing_routes
from experiments.experiment_identity import ExperimentEditError as EditedRoutesError, experiment_directory
from experiments.scene_lock import file_lock

SCHEMA_VERSION = 1
EDITED_NAME = "routes_edited.json"


@contextmanager
def route_edit_lock(directory: Path, *, blocking=False):
    original = directory.stat()
    # Windows cannot remove an experiment while a lock handle inside it is open.
    identity = hashlib.sha256(os.fsencode(directory.name)).hexdigest()
    with file_lock(directory.parent / ".locks" / f"route-edits-{identity}.lock", blocking=blocking):
        if not os.path.samestat(original, directory.stat()):
            raise FileNotFoundError("原实验目录已删除。")
        yield


def read_edited_routes(directory: Path) -> dict | None:
    path = directory / EDITED_NAME
    if not path.is_file():
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EditedRoutesError("线路修改记录无法读取。") from exc
    if not isinstance(document, dict) or document.get("schema_version") != SCHEMA_VERSION:
        raise EditedRoutesError("线路修改记录版本不兼容。")
    if document.get("experiment_id") != directory.name or not isinstance(document.get("routes"), dict) or not isinstance(document.get("deleted_route_ids"), list):
        raise EditedRoutesError("线路修改记录内容无效。")
    return document


def geometry_hash(points: list[dict]) -> str:
    payload = [[round(float(point["x"]), 6), round(float(point["y"]), 6), point.get("role")] for point in points]
    return hashlib.sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()


def evaluation_digest(evaluation: dict) -> str:
    canonical = json.dumps(evaluation, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _candidate_numbers(directory: Path) -> dict[str, int]:
    path = directory / "filter_snapshot.json"
    if not path.is_file():
        manifest = directory / "routing_portfolio_manifest.json"
        complete = manifest.is_file() and json.loads(manifest.read_text(encoding="utf-8")).get("status") == "complete"
        path = directory / ("routes_all_pareto.json" if complete else "routes.json")
    if not path.is_file():
        raise EditedRoutesError("实验的线路目录缺失。")
    stat = path.stat()
    return _catalog_numbers(path, (stat.st_ino, stat.st_mtime_ns, stat.st_size))


@lru_cache(maxsize=16)
def _catalog_numbers(path: Path, stamp: tuple[int, int, int]) -> dict[str, int]:
    """Keep only the id/number pairs from each immutable version of the source file."""
    document = json.loads(path.read_text(encoding="utf-8"))
    numbers: dict[str, int] = {}
    try:
        if path.name == "filter_snapshot.json":
            catalogs = [[{"id": item["data"]["id"], "number": item["original_number"]} for item in document["candidates"]]]
        else:
            catalogs = [document["routes"], document.get("screened_routes", [])]
        for catalog in catalogs:
            for route in number_routing_routes(catalog):
                route_id, number = route["id"], route["number"]
                if not isinstance(route_id, str) or not route_id or numbers.get(route_id, number) != number:
                    raise ValueError("线路身份与显示编号不一致。")
                numbers[route_id] = number
        if len(set(numbers.values())) != len(numbers):
            raise ValueError("线路显示编号重复。")
    except (ValueError, KeyError, TypeError) as exc:
        raise EditedRoutesError(f"实验线路目录无效：{exc}") from exc
    if not numbers:
        raise EditedRoutesError("实验没有可编辑的线路。")
    return numbers


def _scene_name(directory: Path) -> str | None:
    summary = json.loads((directory / "run_summary.json").read_text(encoding="utf-8"))
    name = summary.get("scene_name")
    return name if isinstance(name, str) else None


def _write(directory: Path, document: dict) -> None:
    path = directory / EDITED_NAME
    temporary = directory / f".{EDITED_NAME}.tmp"
    temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def _blank(experiment_id: str, scene_name: str, frame_id: str) -> dict:
    return {"schema_version": SCHEMA_VERSION, "experiment_id": experiment_id, "scene_name": scene_name, "frame_id": frame_id,
            "workspace_revision": 0, "updated_at": None, "evaluation": None, "scene_revision": None, "routes": {}, "deleted_route_ids": []}


def _merge_edits(directory: Path, current: dict | None, frame_id: str, expected_revision: int,
                routes: dict, deleted_ids: list[str], document: dict) -> None:
    revision = 0 if current is None else int(current["workspace_revision"])
    if expected_revision != revision:
        raise EditedRoutesError(f"工作区修订已变化，当前修订为 {revision}。本次结果未保存。")
    if current is not None and current.get("frame_id") != frame_id:
        from experiments.scene_version import same_frame_ids
        path = directory / "data_metadata.json"
        metadata = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        if not same_frame_ids(current["frame_id"], frame_id, metadata):
            raise EditedRoutesError("坐标框架与已保存的修改不一致。")
    deleted = set(current["deleted_route_ids"]) if current else set()
    if any(route_id in deleted for route_id in routes):
        raise EditedRoutesError("已删除的线路不能再写入评价结果。")
    document["workspace_revision"] = revision + 1
    document["updated_at"] = datetime.now(timezone.utc).isoformat()
    kept = {} if current is None else {route_id: row for route_id, row in current["routes"].items() if route_id not in routes and route_id not in deleted_ids}
    document["routes"] = {**kept, **routes}
    prior_deleted = [] if current is None else current["deleted_route_ids"]
    document["deleted_route_ids"] = list(dict.fromkeys([*prior_deleted, *deleted_ids]))
    if current is not None:
        document["evaluation"] = document["evaluation"] if document.get("evaluation") is not None else current.get("evaluation")
        document["scene_revision"] = document["scene_revision"] or current.get("scene_revision")


def _original_task(directory: Path) -> dict:
    path = directory / "resolved_config.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        snapshot = directory / "filter_snapshot.json"
        if snapshot.is_file():
            return json.loads(snapshot.read_text(encoding="utf-8")).get("context", {}).get("task") or {}
        return {}


def inherit_engineering_snapshot(directory: Path, config: dict) -> dict:
    if all(config.get(key) is not None for key in ("icing_cost_multipliers", "terrain_options", "mountain_slope_deg", "terrain_classification_mode")):
        return config
    original = _original_task(directory)
    if not original:
        return config
    if config.get("scene_name") and original.get("scene_name") and config["scene_name"] != original["scene_name"]:
        raise EditedRoutesError("来源案例与任务的场景不一致。")
    if original.get("terrain_options") is not None:
        config = dict(config)
        config.setdefault("terrain_classification_mode", original["terrain_classification_mode"])
        config.setdefault("mountain_slope_deg", original["mountain_slope_deg"])
        if config.get("terrain_options") is None:
            config["terrain_options"] = original["terrain_options"]
    table = original.get("icing_cost_multipliers")
    if table is None or config.get("icing_cost_multipliers") is not None:
        return config
    if config.get("voltage_kv") is None:
        # Older clients can submit the geometry of a priced case without its engineering fields.
        from config.routing_engineering import EngineeringProfile
        keys = ("engineering_rules_version", "voltage_kv", "icing_return_period_years", "icing_map_version",
                "icing_thresholds_m", *EngineeringProfile.model_fields)
        config = {**config, **{key: original[key] for key in keys}}
    elif config["voltage_kv"] != original.get("voltage_kv"):
        raise EditedRoutesError("来源案例含覆冰计价表，请明确规划电压并保留对应的系数。")
    return {**config, "icing_cost_multipliers": table}


def inherit_source_engineering(root: Path, source: str | None, config: dict) -> dict:
    if not source or config.get("fork_engineering_version"):
        return config
    try:
        directory = experiment_directory(root, source)
    except EditedRoutesError:
        # Missing or invalid sources follow the existing commit-time validation.
        return config
    return inherit_engineering_snapshot(directory, config)


def check_engineering_version(directory: Path, evaluation: dict) -> None:
    original = _original_task(directory)
    if original.get("icing_cost_multipliers") != evaluation.get("icing_cost_multipliers"):
        raise EditedRoutesError("覆冰成本系数与原案例不一致，请沿用其计价表或按新参数另存。")
    for key in ("engineering_rules_version", "voltage_kv"):
        if original.get(key) != evaluation.get(key):
            raise EditedRoutesError("工程版本或规划电压已变化，请按新版规则重评并另存独立案例。")
    if ((original.get("terrain_classification_mode") or "disk_max_slope") != (evaluation.get("terrain_classification_mode") or "disk_max_slope")
            or (original.get("terrain_options") is None) != (evaluation.get("terrain_options") is None)
            or (original.get("terrain_options") or {}).get("method") != (evaluation.get("terrain_options") or {}).get("method")):
        raise EditedRoutesError("山地/平地判定口径已变化，请按新版规则重评并另存独立案例。")


def check_source_checkpoint(directory: Path, checkpoint, routes, frame=None):
    """Only the original case can grant an exemption for a fixed span."""
    snapshot = directory / "filter_snapshot.json"
    context = json.loads(snapshot.read_text(encoding="utf-8")).get("context", {}) if snapshot.is_file() else {}
    original = context.get("task") or _original_task(directory)
    if original.get("checkpoint") != checkpoint:
        raise EditedRoutesError("卡口设置与来源案例不一致，请保留原卡口或重新选线。")
    if checkpoint is None:
        return

    from modeling.routing.geometry import checkpoint_tower_indices
    from modeling.routing.types import RoutingFrame

    if frame is None:
        grid = context.get("frame") or json.loads((directory / "routes.json").read_text(encoding="utf-8"))["frame"]
        frame = RoutingFrame(grid["crs"], tuple(grid["transform"]), grid["width"], grid["height"])
    pair = tuple(frame.to_local(**checkpoint[key]) for key in ("entry", "exit"))
    for route in routes:
        towers = [(p["x"], p["y"]) for p in route["points"][1:-1]]
        if checkpoint_tower_indices(towers, pair) is None:
            raise EditedRoutesError("线路必须按顺序包含来源案例的卡口固定两基塔。")


def validate_fork_source(directory, scene_name, routes, expected_revision, frame, *, checkpoint=None):
    check_source_checkpoint(directory, checkpoint, routes, frame)
    if _scene_name(directory) != scene_name:
        raise EditedRoutesError("来源实验与当前场景不一致。")
    from dataclasses import asdict
    source = json.loads((directory / "routes.json").read_text(encoding="utf-8"))
    if source.get("frame") != {**asdict(frame), "transform": list(frame.transform)}:
        raise EditedRoutesError("来源案例的坐标网格无法与当前场景匹配。")
    current = read_edited_routes(directory) or {}
    if current.get("workspace_revision", 0) != expected_revision:
        raise EditedRoutesError("来源案例已被修改，请刷新后重评。")
    numbers = _candidate_numbers(directory)
    deleted = set(current.get("deleted_route_ids", []))
    if any(numbers.get(r["id"]) != r["number"] or r["id"] in deleted for r in routes):
        raise EditedRoutesError("来源案例的线路身份不匹配。")


def commit_route_reports(output_root: Path, experiment_id: str, *, scene_name: str, frame_id: str, scene_revision: str,
                         evaluation: dict, routes: list[dict], expected_revision: int, favorite_edits=None, favorite_bindings=None, data_version=None, frame=None) -> dict:
    """Merge this batch into the experiment edit file. The whole batch is rejected together."""
    directory = experiment_directory(output_root, experiment_id)
    check_engineering_version(directory, evaluation)
    check_source_checkpoint(directory, evaluation.get("checkpoint"), routes, frame)
    stored_scene = _scene_name(directory)
    if stored_scene and stored_scene != scene_name:
        raise EditedRoutesError("实验不属于当前场景。")
    numbers = _candidate_numbers(directory)
    evaluation_hash = evaluation_digest(evaluation)
    stored: dict[str, dict] = {}
    now = datetime.now(timezone.utc).isoformat()
    for route in routes:
        route_id = route.get("id")
        if route_id not in numbers or route.get("number") != numbers[route_id]:
            raise EditedRoutesError("线路编号与实验中的线路身份不一致。")
        report = {**route, "is_pareto": False, "pareto_origin": "historical"}
        stored[route_id] = {"geometry_hash": geometry_hash(route["points"]), "evaluation_hash": evaluation_hash,
                            "scene_revision": scene_revision, "committed_at": now, "report": report}
    document = _blank(experiment_id, scene_name, frame_id)
    document.update(evaluation=evaluation, scene_revision=scene_revision)
    with route_edit_lock(directory):
        current = read_edited_routes(directory)
        if favorite_edits is not None:
            favorite_edits.finish(directory, current)
        bindings = favorite_bindings or {}
        manual_types = {key: [p.get("tower_type_override") for p in row["report"]["points"]]
                        for key, row in stored.items() if any(p.get("tower_type_override") for p in row["report"]["points"])}
        if bindings:
            edit_key = evaluation_digest({
                "revision": expected_revision, "frame": frame_id, "scene_revision": scene_revision,
                "evaluation": evaluation_hash, "routes": {key: row["geometry_hash"] for key, row in stored.items()},
                **({"tower_types": manual_types} if manual_types else {}),
                "favorites": {key: binding["favorite_id"] for key, binding in bindings.items()},
            })
            # A retry can arrive after the worker committed both halves but before it acknowledged the job.
            if current and current.get("favorite_edit_key") == edit_key and current["workspace_revision"] == expected_revision + 1:
                return {**current, "synced_favorites": favorite_edits.synced_routes(experiment_id, scene_name, bindings, stored)}
        legacy = current.get("pending_favorite_sync") if current else None
        if (legacy and not manual_types
                and expected_revision + 1 == current["workspace_revision"] and set(legacy) == stored.keys()
                and all(all(current["routes"][key].get(field) == stored[key][field]
                            for field in ("geometry_hash", "evaluation_hash", "scene_revision")) for key in stored)):
            document = {**current, "pending_favorite_sync": []}
        else:
            _merge_edits(directory, current, frame_id, expected_revision, stored, [], document)
        if bindings:
            document["favorite_edit_key"] = edit_key
            favorite_edits.stage(experiment_id, scene_name, edit_key, bindings, data_version)
        _write(directory, document)
        if bindings:
            try:
                favorite_edits.finish(directory, document)
            except Exception as exc:
                raise EditedRoutesError("评价已保存，收藏线路将在下次读取时继续同步。") from exc
            return {**document, "synced_favorites": favorite_edits.synced_routes(experiment_id, scene_name, bindings, stored)}
        return document


def delete_route(output_root: Path, experiment_id: str, *, scene_name: str, frame_id: str, route_id: str, expected_revision: int, favorite_edits=None) -> dict:
    directory = experiment_directory(output_root, experiment_id)
    stored_scene = _scene_name(directory)
    if stored_scene and stored_scene != scene_name:
        raise EditedRoutesError("实验不属于当前场景。")
    if route_id not in _candidate_numbers(directory):
        raise EditedRoutesError("线路不属于该实验。")
    with route_edit_lock(directory):
        current = read_edited_routes(directory)
        if favorite_edits is not None:
            favorite_edits.finish(directory, current)
        document = _blank(experiment_id, scene_name, frame_id)
        _merge_edits(directory, current, frame_id, expected_revision, {}, [route_id], document)
        _write(directory, document)
        return document


def committed_reports(directory: Path, *, scene_revision: str | None = None, evaluation: dict | None = None) -> dict[str, dict]:
    """Reports from the last successful edit. A context filter drops reports evaluated under an older context."""
    document = read_edited_routes(directory)
    if document is None:
        return {}
    expected = None if evaluation is None else evaluation_digest(evaluation)
    reports = {}
    for route_id, row in document["routes"].items():
        report = row.get("report") if isinstance(row, dict) else None
        if not isinstance(report, dict):
            continue
        if scene_revision is not None and row.get("scene_revision") != scene_revision:
            continue
        if expected is not None and row.get("evaluation_hash") != expected:
            continue
        reports[route_id] = report
    return reports


def has_manual_edit(directory: Path) -> bool:
    document = read_edited_routes(directory)
    return document is not None and (bool(document["routes"]) or bool(document["deleted_route_ids"]))
