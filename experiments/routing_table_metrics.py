"""Restore the actual tower-to-building clearance for archived routing tables."""

import math
from pathlib import Path
from typing import Callable

import numpy as np

from experiments.scene_files import ROAD_REBUILD_MARKER, read_scene_json, scene_directory, scenes_root
from experiments.scene_lock import scene_write_lock
from experiments.scene_version import scene_data_version
from modeling.routing.building_clearance import BuildingIndex

METRIC = "min_building_clearance_m"


def fill_missing_clearances(routes, radius, load_landuse: Callable[[], np.ndarray | None]) -> bool:
    """Use exact saved values where possible and build at most one index for the rest."""
    missing = []
    changed = False
    for route in routes:
        if METRIC in route or route.get("manual_edit_pending_evaluation"):
            continue
        points = route["points"]
        report = route.get("building_clearance") or {}
        if len(points) == 2 or report.get("status") == "no_buildings":
            route[METRIC] = None
        elif report.get("status") == "below_target":
            # A capped minimum strictly below its cap is already the true minimum.
            route[METRIC] = min(report["capped_tower_gaps_m"])
        else:
            missing.append(route)
            continue
        changed = True
    if not missing or not isinstance(radius, (float, int)) or not math.isfinite(radius) or radius <= 0:
        return changed
    landuse = load_landuse()
    if landuse is None:
        return changed
    index = BuildingIndex(landuse)
    for route in missing:
        towers = np.asarray([(p["x"], p["y"]) for p in route["points"][1:-1]], dtype=float)
        if not np.isfinite(towers).all():
            raise ValueError("线路塔位坐标必须是有限数值。")
        route[METRIC] = index.minimum_gap(towers, radius)
    return True


def _original_landuse(directory, name, version, source_id):
    snapshots = [directory / "scene_snapshot"]
    known_version = version.get("scene_revision") and version.get("frame_id")
    if (known_version and isinstance(source_id, str) and source_id and not source_id.startswith(".")
            and Path(source_id).name == source_id):
        source = (directory.parent / source_id).resolve()
        if source.parent == directory.parent.resolve():
            snapshots.append(source / "scene_snapshot")
    for snapshot in snapshots:
        raster, info = snapshot / "landuse_1m.npy", snapshot / "data_metadata.json"
        if raster.is_file() and info.is_file():
            metadata = read_scene_json(info)
            if metadata.get("scene_id") == name and metadata.get("data_version") == version:
                return np.load(raster, allow_pickle=False)
    if not known_version:
        return None
    scene = scene_directory(scenes_root(), name)
    if scene.is_dir():
        with scene_write_lock(name, scene.parent, blocking=True):
            raster = scene / "landuse_1m.npy"
            if raster.is_file() and not (scene / ROAD_REBUILD_MARKER).exists() and scene_data_version(scene) == version:
                return np.load(raster, allow_pickle=False)
    return None


def routing_table_artifact(path: Path) -> dict | None:
    """Return an enriched response only when needed. The archived file stays immutable."""
    payload = read_scene_json(path)
    if payload.get("problem_type") != "routing":
        return None
    directory = path.parent
    candidates = payload.get("candidates", [])
    if path.name == "filter_snapshot.json":
        routes = [item["data"] for item in candidates]
    else:
        routes = [*payload.get("routes", []), *payload.get("screened_routes", [])]
        routes += [route["terrain_variant"] for route in routes if route.get("terrain_variant")]
    if not any(METRIC not in route and not route.get("manual_edit_pending_evaluation") for route in routes):
        return None
    task = payload.get("context", {}).get("task")
    config = directory / "resolved_config.json"
    if task is None:
        task = read_scene_json(config) if config.is_file() else {}
    name = payload["scene_name"]
    radius = task.get("tower_radius_m") if task.get("scene_name") == name else None
    version = payload.get("data_version") or payload.get("scene_version") or {}

    def load_landuse():
        source_id = payload.get("source_experiment_id")
        summary = directory / "run_summary.json"
        if source_id is None and summary.is_file():
            source_id = read_scene_json(summary).get("evaluation_source_experiment_id")
        return _original_landuse(directory, name, version, source_id)

    if not fill_missing_clearances(routes, radius, load_landuse):
        return None
    for item in candidates:
        if METRIC in item["data"]:
            item["metrics"][METRIC] = item["data"][METRIC]
    return payload
