"""Restore routing reports using the geometry and scene version of the original result."""

import math
from functools import cache
from pathlib import Path
from typing import Callable

import numpy as np

from experiments.scene_files import ROAD_REBUILD_MARKER, read_scene_json, scene_directory, scenes_root
from experiments.scene_lock import scene_write_lock
from experiments.scene_version import scene_data_version
from experiments.routing_edited_store import EDITED_NAME, evaluation_digest
from experiments.routing_geometry_report import route_geometry_fields
from modeling.routing.building_clearance import BuildingIndex
from modeling.routing.geometry import footprint_terrain

METRIC = "min_building_clearance_m"


def restore_tower_displacements(source):
    """Pair the original and refined geometry from the same historical portfolio entry."""
    variant = source.get("terrain_variant")
    if not isinstance(variant, dict) or variant.get("id") != source.get("id"):
        return False
    report = variant.get("terrain_refinement")
    if not isinstance(report, dict) or "tower_displacements_m" in report:
        return False
    before, after = source["points"], variant["points"]
    if len(before) != len(after) or len(before) < 2:
        return False
    distances = []
    for i, (a, b) in enumerate(zip(before, after)):
        role = "start" if i == 0 else "end" if i == len(before) - 1 else "tower"
        if a.get("role", role) != role or b.get("role", role) != role:
            return False
        distance = math.hypot(b["x"] - a["x"], b["y"] - a["y"])
        if not math.isfinite(distance) or (role != "tower" and distance != 0):
            return False
        if role == "tower":
            distances.append(distance)
    if sum(distance > 0 for distance in distances) != report.get("moved_towers"):
        return False
    report["tower_displacements_m"] = distances
    return True


def _needs_tower_terrain(route, *, refresh=False):
    if route.get("manual_edit_pending_evaluation") or route.get("constraint_review_pending"):
        return False
    count = len(route["points"]) - 2
    return refresh or any(not isinstance(route.get(key), list) or len(route[key]) != count
                          for key in ("tower_ranges_m", "tower_slopes_deg"))


def fill_tower_terrain(routes, radius, load_dem, *, refresh=False):
    """Restore current per-tower readings from a matching DEM, sampling shared locations once."""
    missing = [r for r in routes if _needs_tower_terrain(r, refresh=refresh)]
    changed = False
    for route in missing:
        if len(route["points"]) == 2:
            route.update(tower_ranges_m=[], tower_slopes_deg=[])
            changed = True
    with_towers = [r for r in missing if len(r["points"]) > 2]
    if not with_towers or not isinstance(radius, (int, float)) or not math.isfinite(radius) or radius <= 0:
        return changed
    dem = load_dem()
    if dem is None:
        return changed

    @cache
    def terrain(x, y):
        values = footprint_terrain(dem, (x, y), radius)
        return tuple(v if math.isfinite(v) else None for v in values)

    for route in with_towers:
        values = [terrain(p["x"], p["y"]) for p in route["points"][1:-1]]
        route["tower_ranges_m"], route["tower_slopes_deg"] = map(list, zip(*values))
    return True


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


def original_routing_raster(directory, name, version, source_id, filename, frame=None):
    def read_grid(raster, metadata, *, immutable):
        dem = metadata.get("dem")
        if frame and dem and (dem.get("reference_crs") != frame.get("crs")
                or dem.get("target_transform") != frame.get("transform")
                or dem.get("shape") != [frame.get("height"), frame.get("width")]):
            raise ValueError("线路坐标网格与对应版本的地形数据不一致。")
        return np.load(raster, allow_pickle=False, mmap_mode="r" if immutable else None)

    snapshots = [directory / "scene_snapshot"]
    known_version = version.get("scene_revision") and version.get("frame_id")
    if (known_version and isinstance(source_id, str) and source_id and not source_id.startswith(".")
            and Path(source_id).name == source_id):
        source = (directory.parent / source_id).resolve()
        if source.parent == directory.parent.resolve():
            snapshots.append(source / "scene_snapshot")
    for snapshot in snapshots:
        raster, info = snapshot / filename, snapshot / "data_metadata.json"
        if raster.is_file() and info.is_file():
            metadata = read_scene_json(info)
            if metadata.get("scene_id") == name and metadata.get("data_version") == version:
                return read_grid(raster, metadata, immutable=True)
    if not known_version:
        return None
    scene = scene_directory(scenes_root(), name)
    if scene.is_dir():
        with scene_write_lock(name, scene.parent, blocking=True):
            raster = scene / filename
            if raster.is_file() and not (scene / ROAD_REBUILD_MARKER).exists():
                metadata = read_scene_json(scene / "data_metadata.json")
                if scene_data_version(scene, metadata) == version:
                    return read_grid(raster, metadata, immutable=False)
    return None


def _sync_candidate(item):
    route = item["data"]
    item.setdefault("geometry", {})["points"] = route["points"]
    item["metrics"]["tortuosity_k"] = route["tortuosity_k"]


def bind_filter_geometry(snapshot, directory):
    frame = snapshot["context"].get("frame")
    if not isinstance(frame, dict) or not frame.get("crs") or not frame.get("transform"):
        raise ValueError("筛选快照缺少有效的线路坐标网格。")
    dem = original_routing_raster(directory, snapshot["scene_name"], snapshot["scene_version"],
                                  snapshot["source_experiment_id"], "dem_1m.npy", frame)
    task = snapshot["context"].get("task") or {}
    fill_tower_terrain([item["data"] for item in snapshot["candidates"]], task.get("tower_radius_m"),
                       lambda: dem, refresh=True)
    for item in snapshot["candidates"]:
        route = item["data"]
        route.update(route_geometry_fields(frame, route.get("points"), dem=dem))
        _sync_candidate(item)


def routing_table_artifact(path: Path) -> dict | None:
    """Return an enriched response only when needed. The archived file stays immutable."""
    payload = read_scene_json(path)
    if path.name == EDITED_NAME:
        evaluation = payload.get("evaluation")
        return {**payload, "evaluation_hash": evaluation_digest(evaluation)} if isinstance(evaluation, dict) else None
    if payload.get("problem_type") != "routing":
        return None
    directory = path.parent
    candidates = payload.get("candidates", [])
    displacements = False
    if path.name == "filter_snapshot.json":
        routes = [item["data"] for item in candidates]
    else:
        routes = [*payload.get("routes", []), *payload.get("screened_routes", [])]
        for route in routes:
            displacements |= restore_tower_displacements(route)
        routes += [route["terrain_variant"] for route in routes if route.get("terrain_variant")]
    context = payload.get("context", {})
    frame = payload.get("frame") or context.get("frame")
    point_fields = {"longitude_deg", "latitude_deg", "role", "z"}
    incomplete = [route for route in routes if frame and (
        "tortuosity_k" not in route or "tortuosity_status" not in route
        or any(not point_fields <= point.keys() for point in route["points"]))]
    needs_clearance = any(METRIC not in route and not route.get("manual_edit_pending_evaluation") for route in routes)
    needs_terrain = any(_needs_tower_terrain(route) for route in routes)
    if not incomplete and not needs_clearance and not needs_terrain:
        return payload if displacements else None
    task = context.get("task")
    config = directory / "resolved_config.json"
    if task is None:
        task = read_scene_json(config) if config.is_file() else {}
    name = payload["scene_name"]
    radius = task.get("tower_radius_m") if task.get("scene_name") == name else None
    version = payload.get("data_version") or payload.get("scene_version") or {}

    source_id = payload.get("source_experiment_id")
    summary = directory / "run_summary.json"
    if source_id is None and summary.is_file():
        source_id = read_scene_json(summary).get("evaluation_source_experiment_id")

    @cache
    def raster(filename):
        return original_routing_raster(directory, name, version, source_id, filename, frame)

    need_dem = any(not r.get("manual_edit_pending_evaluation") and any(p.get("z") is None for p in r["points"]) for r in incomplete)
    dem = raster("dem_1m.npy") if need_dem else None
    for route in incomplete:
        missing = any(p.get("z") is None for p in route["points"]) and not route.get("manual_edit_pending_evaluation")
        route.update(route_geometry_fields(frame, route["points"], dem=dem if missing else None))
    restored = fill_missing_clearances(routes, radius, lambda: raster("landuse_1m.npy")) if needs_clearance else False
    terrain = fill_tower_terrain(routes, radius, lambda: raster("dem_1m.npy")) if needs_terrain else False
    if not incomplete and not restored and not terrain and not displacements:
        return None
    for item in candidates:
        if "tortuosity_k" in item["data"]:
            _sync_candidate(item)
        if METRIC in item["data"]:
            item["metrics"][METRIC] = item["data"][METRIC]
    return payload
