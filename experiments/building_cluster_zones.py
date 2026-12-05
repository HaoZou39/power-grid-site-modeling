"""Scene-local building-cluster previews and reviewed routing restrictions."""

from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
from uuid import uuid4

import numpy as np

from config.project_config import load_default_config
from data_tools.io_utils import atomic_json
from experiments.scene_files import ensure_scene_readable, ensure_scene_writable, read_scene_json
from experiments.scene_version import same_scene_version, scene_data_version


SELECTION_FILE = Path(".building-clusters/selection.json")


class SelectionChanged(ValueError):
    pass


def _digest(value):
    return hashlib.sha256(json.dumps(value, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def _source(scene, stored=None):
    ensure_scene_readable(scene)
    if not (scene / "landuse_1m.npy").is_file():
        raise FileNotFoundError(scene / "landuse_1m.npy")
    metadata = read_scene_json(scene / "data_metadata.json")
    current = scene_data_version(scene, metadata)
    return stored if same_scene_version(stored, current, metadata) else current


def _selection(scene):
    path = scene / SELECTION_FILE
    return read_scene_json(path) if path.is_file() else {}


def _state(record, source):
    current = record.get("source") == source
    return {"revision": record.get("revision"), "pin": record.get("pin") if current else None,
            "needs_review": bool(record.get("pin")) and not current}


def state(scene: Path, *, allow_unprepared=False):
    record = _selection(scene)
    source = _source(scene, record.get("source")) if record or not allow_unprepared else None
    return {**_state(record, source),
            "defaults": asdict(load_default_config().data.building_clusters)}


def preview(scene, *, gap_m=None, min_coverage=None):
    from data_tools.building_clusters import detect_building_clusters
    from modeling.routing.types import RoutingFrame

    record = _selection(scene)
    source = _source(scene, record.get("source"))
    config = load_default_config().data.building_clusters
    config = replace(config, **{k: v for k, v in {"gap_m": gap_m, "min_coverage": min_coverage}.items() if v is not None})
    parameters = asdict(config)
    generation = _digest([1, scene.name, source, parameters])
    cache = scene / ".building-clusters" / (generation + ".json")
    if cache.is_file():
        result = read_scene_json(cache)
    else:
        frame = RoutingFrame.from_metadata(read_scene_json(scene / "data_metadata.json"))
        landuse, roads, kinds = (np.load(scene / name, mmap_mode="r", allow_pickle=False) for name in
                                 ("landuse_1m.npy", "road_segments_local.npy", "road_segment_kind.npy"))
        if landuse.shape != (frame.height, frame.width):
            raise ValueError("建筑栅格与当前场景网格不一致")
        zones = detect_building_clusters(landuse, roads, kinds, config)
        result = {"generation": generation, "source": source, "parameters": parameters, "zones": zones}
        atomic_json(cache, result)
    return {**result, **_state(record, source)}


def _pin(generation, source, parameters, zones):
    if not zones:
        return None
    return {"digest": _digest([generation, sorted(zone["id"] for zone in zones)]),
            "source": source, "parameters": parameters, "zones": zones}


def publish(scene, generation, expected_revision, selected_ids):
    ensure_scene_writable(scene)
    record = _selection(scene)
    current = _state(record, _source(scene, record.get("source")))
    cache = scene / ".building-clusters" / (generation + ".json")
    if current["revision"] != expected_revision or not cache.is_file():
        raise SelectionChanged("楼群选择或候选已变化，请重新预览后确认。")
    data = read_scene_json(cache)
    source = _source(scene, data["source"])
    if source != data["source"]:
        raise SelectionChanged("场景数据已更新，请重新生成候选并核对。")
    ids = set(selected_ids)
    zones = [zone for zone in data["zones"] if zone["id"] in ids]
    if len(zones) != len(selected_ids) or len(ids) != len(selected_ids):
        raise ValueError("勾选清单中含重复或未知楼群。")
    pin = _pin(generation, source, data["parameters"], zones)
    if pin != current["pin"] or current["needs_review"] or record.get("removed"):
        record.update(source=source, pin=pin, revision=uuid4().hex, removed={})
        atomic_json(scene / SELECTION_FILE, record)
    return state(scene)


def edit_confirmed(scene, operation_id, zone_id, *, expected_revision=None, undo_operation=None):
    """Erase or restore both rules for one reviewed polygon under the caller's scene lock."""
    ensure_scene_writable(scene)
    record = _selection(scene)
    source = _source(scene, record.get("source"))
    fingerprint = _digest([zone_id, expected_revision, undo_operation])
    receipts = record.setdefault("operations", {})
    if operation_id in receipts:
        if receipts[operation_id] != fingerprint:
            raise SelectionChanged("此操作编号已用于其他楼群修改。")
        return
    if record.get("source") != source:
        raise SelectionChanged("场景建筑数据已变化，请重新核对楼群。")
    pin = record.get("pin")
    zones = list(pin["zones"]) if pin else []
    removed = record.setdefault("removed", {})
    if undo_operation is None:
        if record.get("revision") != expected_revision or not pin:
            raise SelectionChanged("楼群禁区已变化，请重载后再删除。")
        zone = next((z for z in zones if z["id"] == zone_id), None)
        if zone is None:
            raise SelectionChanged("该楼群禁区已删除。")
        parameters = pin["parameters"]
        removed[zone_id] = {"operation": operation_id, "zone": zone, "parameters": parameters}
        zones.remove(zone)
    else:
        deletion = removed.get(zone_id)
        if not deletion or deletion["operation"] != undo_operation:
            raise SelectionChanged("此删除记录已失效，请重新核对当前楼群。")
        parameters = deletion["parameters"]
        zones.append(deletion["zone"])
        zones.sort(key=lambda zone: (-zone["area_m2"], zone["id"]))
        del removed[zone_id]
    generation = _digest([1, scene.name, source, parameters])
    receipts[operation_id] = fingerprint
    record.update(pin=_pin(generation, source, parameters, zones), revision=uuid4().hex)
    atomic_json(scene / SELECTION_FILE, record)


def bind_building_clusters(scene, task, *, check_request=False):
    from config.routing_task import BuildingClusterPin

    record = _selection(scene)
    review = _state(record, _source(scene, record.get("source"))) if record else {}
    if review.get("needs_review"):
        raise SelectionChanged("场景建筑数据已更新，请重新预览并确认楼群，或确认撤销原禁区。")
    value = review.get("pin")
    pin = BuildingClusterPin.model_validate(value) if value else None
    if check_request and "building_cluster_zones" in task.model_fields_set and pin != task.building_cluster_zones:
        raise SelectionChanged("场景生效的楼群禁跨区已变化，请刷新后重新核对。")
    return task.model_copy(update={"building_cluster_zones": pin})
