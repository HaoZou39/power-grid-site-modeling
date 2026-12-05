"""Versioned shared power-line sources. Published version directories are immutable."""

from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import tempfile
from uuid import uuid4

from data_tools.io_utils import atomic_json, write_json
from data_tools.metric_grid import frame_id
from data_tools.power_lines import build_index, extract_records, map_features
from data_tools.shapefile_archive import MAX_ZIP_BYTES, ShapefileImportError, extract_shapefile_zip
from experiments.import_retention import preview_directory, preview_lock, prune_previews, release_preview_payload
from experiments.scene_files import ensure_scene_readable, read_scene_json
from experiments.scene_lock import file_lock

LIBRARY = ".power-lines"


class SourceChanged(ValueError):
    pass


def datasets(root: Path) -> dict:
    path = root / LIBRARY / "catalog.json"
    return read_scene_json(path) if path.is_file() else {}


def _version_dir(root, dataset_id, version):
    if not re.fullmatch("[0-9a-f]{32}", dataset_id) or not re.fullmatch("[0-9a-f]{64}", version):
        raise ValueError("电力线数据集编号或版本无效")
    return root / LIBRARY / "versions" / dataset_id / version


def preview_dataset(root: Path, name: str, dataset_id: str | None, filename: str, payload: bytes,
                    frame: dict, reach: float) -> dict:
    if Path(filename).suffix.lower() != ".zip":
        raise ValueError("请选择电力线 Shapefile ZIP")
    if len(payload) > MAX_ZIP_BYTES:
        raise ShapefileImportError("压缩包超过大小限制", 413)
    active = datasets(root)
    if dataset_id is None:
        name = name.strip()
        if not name or any(row["name"] == name for row in active.values()):
            raise ValueError("请填写未使用的数据集名称，已有名称请选更新")
        dataset_id = uuid4().hex
        base = None
    else:
        if dataset_id not in active:
            raise ValueError("找不到要更新的电力线数据集")
        name, base = active[dataset_id]["name"], active[dataset_id]["version"]
    library = root / LIBRARY
    prune_previews(library)
    token = uuid4().hex
    with preview_lock(library, token):
        directory = preview_directory(library, token)
        staged = directory / "version"
        staged.mkdir(parents=True)
        try:
            with tempfile.TemporaryDirectory(dir=directory) as tmp:
                members = extract_shapefile_zip(payload, Path(tmp))
                summary = build_index(members, staged / "index.sqlite")
            source = {"id": dataset_id, "name": name, "version": hashlib.sha256(payload).hexdigest()}
            info = {**summary, **source, "filename": Path(filename).name}
            write_json(staged / "metadata.json", info)
            (staged / "source.zip").write_bytes(payload)
            records = extract_records(staged / "index.sqlite", frame, reach)
            counts = _counts(records)
            features = map_features(records, source, frame, reach)
            receipt = {"token": token, "base": base, "dataset": info, "created_at": datetime.now(timezone.utc).isoformat()}
            write_json(directory / "summary.json", receipt)
            return {**receipt, "counts": counts, "features": {"type": "FeatureCollection", "features": features}}
        except Exception:
            shutil.rmtree(directory)
            raise


def publish_dataset(root: Path, token: str) -> dict:
    library = root / LIBRARY
    preview = preview_directory(library, token)
    with preview_lock(library, token, blocking=True), file_lock(library / "catalog.lock", blocking=True):
        if not (preview / "summary.json").is_file():
            raise ValueError("电力线预览已失效，请重新预览")
        receipt = read_scene_json(preview / "summary.json")
        item = receipt["dataset"]
        active = datasets(root)
        key, version = item["id"], item["version"]
        current = active.get(key, {}).get("version")
        if current == version:
            if not receipt.get("saved"):
                atomic_json(preview / "summary.json", {**receipt, "saved": True})
            release_preview_payload(preview)
            return active[key]
        if receipt.get("saved") or current != receipt["base"] or any(
                row["name"] == item["name"] and row["id"] != key for row in active.values()):
            raise SourceChanged("预览后数据集已更新，请重新预览")
        dest = _version_dir(root, key, version)
        if not dest.is_dir():
            dest.parent.mkdir(parents=True, exist_ok=True)
            (preview / "version").rename(dest)
        order = max((row.get("publication_order", 0) for row in active.values()), default=0) + 1
        active[key] = {**item, "publication_order": order}
        atomic_json(library / "catalog.json", active)
        atomic_json(preview / "summary.json", {**receipt, "saved": True})
        release_preview_payload(preview)
        return active[key]


def grid_from_metadata(metadata):
    dem = metadata["dem"]
    h, w = dem["shape"]
    return {"crs": dem["reference_crs"], "transform": list(map(float, dem["target_transform"])),
            "width": int(w), "height": int(h)}


def scene_grid(scene):
    ensure_scene_readable(scene)
    path = scene / "data_metadata.json"
    if not path.is_file():
        raise ValueError("场景尚未准备好计算网格")
    return grid_from_metadata(read_scene_json(path))


@lru_cache(maxsize=32)
def _records(directory: Path, grid_json: str, reach: float):
    return extract_records(directory / "index.sqlite", json.loads(grid_json), reach)


def _counts(records):
    lines = [r for r in records if r["power"] == "line"]
    return {"line_count": len(lines), "inside_count": sum(r["inside"] for r in lines),
            "cable_count": len(records) - len(lines)}


def _lookup(root, sources, frame, reach):
    grid = json.dumps(frame, sort_keys=True)
    return {s["id"]: _records(_version_dir(root, s["id"], s["version"]), grid, reach) for s in sources}


def scene_sources(scene: Path, frame: dict, reach: float, *, include_map=True):
    if not math.isfinite(reach) or reach < 0:
        raise ValueError("检索距离必须是非负有限值")
    # Stable sorting preserves the stored catalog order for pre-existing, unnumbered entries.
    sources = sorted(datasets(scene.parent).values(), key=lambda s: s.get("publication_order", 0))
    rows = _lookup(scene.parent, sources, frame, reach)
    summaries = [{**{k: s[k] for k in ("id", "name", "version")}, **_counts(rows[s["id"]])} for s in sources]
    selected = next((s["id"] for s in reversed(summaries) if s["line_count"]), None)
    visible = [s for s in summaries if s["id"] == selected or (not s["line_count"] and s["cable_count"])]
    status = ("ready" if selected else "cable_only" if visible
              else "no_hits" if summaries else "empty_catalog")
    pin = {"frame_id": frame_id(frame), "line_source": selected,
           "versions": {s["id"]: s["version"] for s in (visible or summaries)}} if summaries else None
    layer = {"status": status, "selected": selected, "sources": summaries, "pin": pin}
    if include_map:
        features = []
        for s in visible:
            source = {k: s[k] for k in ("id", "name", "version")}
            features.extend(map_features(rows[s["id"]], source, frame, reach))
        layer["features"] = {"type": "FeatureCollection", "features": features}
    return layer


def current_pin(scene, reach, *, frame=None):
    if not datasets(scene.parent):
        return None
    layer = scene_sources(scene, frame or scene_grid(scene), reach, include_map=False)
    return layer["pin"]


def extract_snapshot(root, frame, pin, reach):
    """Read exactly the frozen versions, independently of the live catalog and scene selection."""
    if frame_id(frame) != pin.frame_id:
        raise ValueError("选线任务的电力线网格已变化，请重新提交")
    sources = []
    for key, version in pin.versions.items():
        meta = read_scene_json(_version_dir(root, key, version) / "metadata.json")
        sources.append({k: meta[k] for k in ("id", "name", "version")})
    rows = _lookup(root, sources, frame, reach)
    features, model, summaries = [], [], []
    for source in sources:
        records = rows[source["id"]]
        summaries.append({**source, **_counts(records)})
        features.extend(map_features(records, source, frame, reach))
        if source["id"] == pin.line_source:
            model = [{**r, "dataset_id": source["id"], "version": source["version"], "name": source["name"]}
                     for r in records if r["power"] == "line"]
    layer = {"sources": summaries, "selected": pin.line_source,
             "status": "ready" if model else "cable_only" if features else "no_hits",
             "features": {"type": "FeatureCollection", "features": features}}
    return {"records": model, "layer": layer, "pin": pin.model_dump()}


def bind_task(scene, task):
    from config.routing_task import PowerLinePin
    value = current_pin(scene, max(task.tower_radius_m, task.existing_line_crossing_buffer_m))
    pin = PowerLinePin.model_validate(value) if value is not None else None
    if task.shared_power_lines and pin and task.shared_power_lines.frame_id != pin.frame_id:
        raise SourceChanged("场景坐标网格已变化，请刷新后重试")
    return task.model_copy(update={"shared_power_lines": pin})


def _digest(payload):
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, separators=(",", ":"),
                                     sort_keys=True, allow_nan=False).encode()).hexdigest()


def snapshot_for_task(scene, task, metadata):
    if task.shared_power_lines is None:
        return {}
    reach = max(task.tower_radius_m, task.existing_line_crossing_buffer_m)
    payload = extract_snapshot(scene.parent, grid_from_metadata(metadata), task.shared_power_lines, reach)
    payload["reach_m"] = reach
    return {"shared_power_snapshot": payload, "shared_power_sha256": _digest(payload)}


def snapshot_records(metadata, task):
    snapshot = metadata.get("shared_power_snapshot")
    if snapshot is None and task.shared_power_lines is None:
        return ()
    if (snapshot is None or task.shared_power_lines is None or snapshot["pin"] != task.shared_power_lines.model_dump()
            or snapshot["reach_m"] != max(task.tower_radius_m, task.existing_line_crossing_buffer_m)
            or snapshot["pin"]["frame_id"] != frame_id(grid_from_metadata(metadata))
            or _digest(snapshot) != metadata.get("shared_power_sha256")):
        raise ValueError("共享电力线快照与任务或网格不一致")
    return snapshot["records"]
