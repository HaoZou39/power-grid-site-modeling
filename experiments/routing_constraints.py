"""Bind scene-wide routing sources at submission, or complete an older run configuration."""

from experiments.building_cluster_zones import bind_building_clusters
from experiments.power_line_catalog import bind_task
from experiments.scene_lock import scene_write_lock


def validate_highrise_endpoints(scene, task):
    if task.engineering_rules_version != 1 or not task.building_cluster_zones:
        return
    from shapely.geometry import Point
    from experiments.scene_files import read_scene_json
    from modeling.routing.types import RoutingFrame
    from modeling.routing.zone_index import clearance_gap

    frame = RoutingFrame.from_metadata(read_scene_json(scene / "data_metadata.json"))
    zones = [(z.id, z.polygon()) for z in task.building_cluster_zones.zones]
    conflicts = []
    for name, endpoint in (("起点", task.start), ("终点", task.end)):
        point = Point(frame.to_local(endpoint.lng, endpoint.lat))
        gap, identity = min((clearance_gap(point, polygon, task.highrise_clearance_m), identity)
                            for identity, polygon in zones)
        if gap == 0 or gap < task.highrise_clearance_m:
            contact = "，接触楼群实体" if gap == 0 else ""
            conflicts.append(f"{name}与已确认楼群 {identity} 的中心线规划净距为 {gap:.3f} 米{contact}，要求至少 {task.highrise_clearance_m:g} 米且不能接触。")
    if conflicts:
        raise ValueError("".join(conflicts) + "请调整接入点。")


def bind_routing_sources(scene, task, *, replay: bool, validate_endpoints=False):
    fields = task.model_fields_set
    if not replay or not {"shared_power_lines", "building_cluster_zones"} <= fields:
        with scene_write_lock(scene.name, scene.parent, blocking=True):
            if not replay or "shared_power_lines" not in fields:
                task = bind_task(scene, task)
            if not replay or "building_cluster_zones" not in fields:
                task = bind_building_clusters(scene, task, check_request=not replay)
    if validate_endpoints:
        validate_highrise_endpoints(scene, task)
        if task.checkpoint is not None:
            from experiments.launch_routing_run import resolve_checkpoint
            from experiments.scene_files import read_scene_json
            from modeling.routing.types import RoutingFrame
            frame = RoutingFrame.from_metadata(read_scene_json(scene / "data_metadata.json"))
            start = frame.to_local(task.start.lng, task.start.lat)
            end = frame.to_local(task.end.lng, task.end.lat)
            from modeling.routing.geometry import validate_checkpoint_footprints
            import numpy as np
            checkpoint = resolve_checkpoint(frame, start, end, task.checkpoint)
            dem = np.load(scene / "dem_1m.npy", mmap_mode="r", allow_pickle=False)
            validate_checkpoint_footprints(dem, checkpoint, task.tower_radius_m)
    return task
