"""Bind scene-wide routing sources at submission, or complete an older run configuration."""

from experiments.building_cluster_zones import bind_building_clusters
from experiments.power_line_catalog import bind_task
from experiments.scene_lock import scene_write_lock


def bind_routing_sources(scene, task, *, replay: bool):
    fields = task.model_fields_set
    if replay and {"shared_power_lines", "building_cluster_zones"} <= fields:
        return task
    with scene_write_lock(scene.name, scene.parent, blocking=True):
        if not replay or "shared_power_lines" not in fields:
            task = bind_task(scene, task)
        if not replay or "building_cluster_zones" not in fields:
            task = bind_building_clusters(scene, task, check_request=not replay)
        return task
