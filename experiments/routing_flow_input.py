"""Align optional FM imagery inside the routing scene snapshot."""

from contextlib import suppress
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np

from experiments.scene_store import SCENE_SOURCES, _resolve_source_path
from modeling.routing.types import RoutingFrame
from algorithms.routing.flow_matching.policy import select_flow

FLOW_RGB = "rgb_1m.npy"
_ALIGNMENT_VERSION = 1


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _file_state(path):
    stat = path.stat()
    return stat.st_size, stat.st_mtime_ns, stat.st_ino


def _aligned_rgb(image, frame, target):
    from rasterio import band
    from rasterio.transform import Affine
    from rasterio.warp import Resampling, reproject

    rgb = np.lib.format.open_memmap(target, mode="w+", dtype=np.uint8, shape=(frame.height, frame.width, 3))
    plane = np.empty((frame.height, frame.width), dtype=np.uint8)
    for index in range(3):
        reproject(band(image, index + 1), plane, dst_transform=Affine(*frame.transform),
                  dst_crs=frame.crs, resampling=Resampling.bilinear)
        rgb[..., index] = plane
    rgb.flush()


def snapshot_flow_imagery(scene, destination, metadata, task, *, cache_report=None):
    """Publish an independent RGB snapshot and return its digest when FM is selected."""
    from rasterio import __gdal_version__, open as open_raster

    frame = RoutingFrame.from_metadata(metadata)
    start = frame.to_local(task.start.lng, task.start.lat)
    end = frame.to_local(task.end.lng, task.end.lat)
    selection = select_flow(task.algorithm, start, end)
    if not selection or not selection.enabled:
        return None
    source = _reference_imagery(scene, metadata)
    if source is None:
        return None

    target = destination / FLOW_RGB
    cache = scene / ".routing-fm-rgb"
    source_state = _file_state(source)
    with open_raster(source) as image:
        if image.count < 3 or image.crs is None:
            return None
        try:
            cache.mkdir(exist_ok=True)
            staging = TemporaryDirectory(dir=cache)
        except OSError:
            # A readable scene can still run when its cache directory is unwritable.
            _aligned_rgb(image, frame, target)
            if cache_report is not None:
                cache_report.update(hit=False)
            return _digest(target)
        with staging as temp:
            files = [Path(path) for path in image.files]
            before = [_file_state(path) for path in files]
            if source_state != _file_state(source):
                raise RuntimeError("FM reference imagery changed while opening the source")
            inputs = {
                "products": [(path.name, _digest(path)) for path in files],
                "frame": asdict(frame), "gdal": __gdal_version__, "recipe": _ALIGNMENT_VERSION,
            }
            key = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
            record_path = cache / "alignment.json"
            previous = {}
            with suppress(OSError, ValueError):
                previous = json.loads(record_path.read_text(encoding="utf-8"))
            cached = cache / f"{key}.npy"
            hit = (isinstance(previous, dict) and previous.get("key") == key and cached.is_file()
                   and previous.get("file_state") == list(_file_state(cached))
                   and bool(previous.get("sha256")))
            if hit:
                digest = previous["sha256"]
            else:
                pending = Path(temp) / FLOW_RGB
                _aligned_rgb(image, frame, pending)
                digest = _digest(pending)
                os.replace(pending, cached)
            if before != [_file_state(path) for path in files]:
                if not hit:
                    cached.unlink()
                raise RuntimeError("FM reference imagery changed while making the routing snapshot")
            if not hit:
                pending_record = Path(temp) / "alignment.json"
                pending_record.write_text(json.dumps({"key": key, "sha256": digest, "file_state": _file_state(cached)}),
                                          encoding="utf-8")
                os.replace(pending_record, record_path)
                for expired in cache.glob("*.npy"):
                    if expired != cached:
                        with suppress(OSError):
                            expired.unlink()
            shutil.copyfile(cached, target)
            if cache_report is not None:
                cache_report.update(hit=hit)
            return digest


def _reference_imagery(scene: Path, metadata):
    record_path = scene / "scene.json"
    if record_path.is_file():
        sources = json.loads(record_path.read_text(encoding="utf-8")).get("source_files", {})
        declared = sources.get("reference_geotiff_path")
        if declared:
            path = _resolve_source_path(declared)
            return path if path.is_file() else None
    declared = metadata.get("landuse", {}).get("reference_geotiff_path")
    if not declared:
        declared = metadata.get("dem", {}).get("reference_geotiff_path")
    if not declared:
        declared = SCENE_SOURCES.get(scene.name, {}).get("reference_geotiff_path")
    if not declared:
        return None
    path = _resolve_source_path(declared)
    return path if path.is_file() else None
