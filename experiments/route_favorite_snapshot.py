"""Engineering reports stored independently of a routing experiment's lifetime."""

import json
import math
from pathlib import Path

from config.project_config import TowerPricing
from experiments.experiment_identity import ExperimentEditError, experiment_directory

PARAMETERS = ("engineering_rules_version", "voltage_kv", "highrise_clearance_m", "icing_map_version",
              "icing_thresholds_m", "icing_cost_multipliers", "icing_return_period_years", "terrain_classification_mode", "terrain_options", "checkpoint", "relaxation",
              *TowerPricing.__dataclass_fields__, "tower_radius_m", "max_span_m", "max_turn_deg", "road_setback_m", "highway_setback_m", "water_setback_m", "parallel_line_clearance_m", "parallel_line_angle_deg",
              "existing_line_crossing_buffer_m", "building_clearance_filter_m", "building_clearance_target_m")
_PENDING_FIELDS = ("constraint_review_pending", "manual_edit_pending_evaluation", "evaluation_error")
_WORKSPACE_FIELDS = {"baseline_points", "terrain_variant", *_PENDING_FIELDS}


def favorite_snapshot(report, parameters, version):
    if type(report.get("is_feasible")) is not bool or any(report.get(k) for k in _PENDING_FIELDS):
        raise ValueError("线路尚未完成评价，无法保存工程属性。")
    return {"report": {k: v for k, v in report.items() if k not in _WORKSPACE_FIELDS},
            "parameters": {k: parameters[k] for k in PARAMETERS if k in parameters},
            "data_version": {k: version[k] for k in ("frame_id", "scene_revision") if version.get(k)}}


def same_favorite_points(points, geographic, frame):
    if len(points) != len(geographic):
        return False
    try:
        return all(math.dist((p["x"], p["y"]), frame.to_local(g["lng"], g["lat"])) <= 0.001
                   for p, g in zip(points, geographic, strict=True))
    except (KeyError, TypeError, ValueError):
        return False


def _read(directory: Path, name: str):
    path = directory / name
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def archived_favorite_snapshots(root, favorite):
    """Yield reports matching the source and every vertex, most recent matching edit first."""
    from modeling.routing.types import RoutingFrame

    if not favorite["experiment_id"] or not favorite["route_id"]:
        return
    try:
        directory = experiment_directory(root, favorite["experiment_id"])
    except ExperimentEditError:
        return
    scene = favorite["scene_id"]
    recorded_scene = _read(directory, "run_summary.json").get("scene_name")
    if recorded_scene and recorded_scene != scene:
        return
    task = _read(directory, "resolved_config.json")
    filtered = _read(directory, "filter_snapshot.json")
    if filtered:
        if filtered.get("scene_name") != scene or filtered.get("problem_type") != "routing":
            return
        task = filtered["context"]["task"]
        bundle = {"frame": filtered["context"]["frame"], "data_version": filtered.get("scene_version"),
                  "routes": [item["data"] for item in filtered.get("candidates", [])], "scene_name": scene}
    else:
        bundle = _read(directory, "routes.json")
    if bundle.get("scene_name") != scene or not bundle.get("frame"):
        return
    frame = bundle["frame"]
    grid = RoutingFrame(frame["crs"], tuple(frame["transform"]), frame["width"], frame["height"])

    from experiments.routing_edited_store import evaluation_digest, geometry_hash

    def matching(row, parameters, version):
        if (row and row.get("id") == favorite["route_id"] and isinstance(row.get("objectives"), dict)
                and type(row.get("is_feasible")) is bool and not any(row.get(k) for k in _PENDING_FIELDS)
                and same_favorite_points(row.get("points", []), favorite["points"], grid)
                and (not favorite["geometry_hash"] or favorite["geometry_hash"] == geometry_hash(row["points"]))):
            return favorite_snapshot(row, parameters, version or {})
        return None

    edited = _read(directory, "routes_edited.json")
    entry = edited.get("routes", {}).get(favorite["route_id"], {})
    if entry and edited.get("scene_name") == scene:
        # A batch's parameters belong only to entries carrying its evaluation digest.
        evaluation = edited.get("evaluation") or {}
        settings = evaluation if entry.get("evaluation_hash") == evaluation_digest(evaluation) else {}
        found = matching(entry.get("report"), settings, {"scene_revision": entry.get("scene_revision"), "frame_id": edited.get("frame_id")})
        if found:
            yield found
    for filename in ("routes_all_pareto.json", None):
        data = _read(directory, filename) if filename else bundle
        if data.get("scene_name") != scene or data.get("frame") != frame:
            continue
        for group in ("screened_routes", "routes"):
            for row in data.get(group, []):
                if row.get("id") == favorite["route_id"]:
                    for variant in (row.get("terrain_variant"), row):
                        found = matching(variant, task, data.get("data_version"))
                        if found:
                            yield found
