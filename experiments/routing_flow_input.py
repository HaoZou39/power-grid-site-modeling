"""Align optional FM imagery inside the routing scene snapshot."""

from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import logging
import os
import shutil

import numpy as np

from experiments.scene_store import SCENE_SOURCES, _resolve_source_path
from modeling.routing.types import RoutingFrame
from algorithms.routing.flow_matching.policy import select_flow

FLOW_RGB = "rgb_1m.npy"


def _sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _cache_key(image, frame):
    import rasterio

    epsg = image.crs.to_epsg()
    if (image.driver != "GTiff" or epsg not in {4326, 3857, *range(32601, 32661), *range(32701, 32761)}
            or image.gcps[0] or image.rpcs or image.tags(ns="GEOLOCATION")):
        return None
    files = sorted(Path(name) for name in image.files)
    if not files or not all(path.is_file() for path in files):
        return None
    options = {k: v for k, v in os.environ.items()
               if k.startswith(("GDAL_", "PROJ_", "GTIFF_", "CPL_", "OGR_", "OSR_")) or k == "CHECK_WITH_INVERT_PROJ"}
    options.update(rasterio.env.getenv())
    inputs = []
    for path in files:
        stat = path.stat()
        inputs.append((str(path.resolve()), stat.st_ino, stat.st_mtime_ns, stat.st_ctime_ns, _sha256(path)))
    identity = ("rgb-u8-bands123-bilinear-v1", rasterio.__version__, rasterio.__gdal_version__, rasterio.__proj_version__,
                options, str(image.crs), tuple(image.transform), frame.crs, frame.transform, frame.width, frame.height, inputs)
    return hashlib.sha256(json.dumps(identity, sort_keys=True, default=str).encode()).hexdigest()


def _write_aligned_rgb(image, frame, target):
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


def _store_cached_rgb(cache, key, target, digest):
    cache.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=cache) as temporary:
        copy = Path(temporary) / FLOW_RGB
        shutil.copyfile(target, copy)
        saved = cache / f"{key}-{digest}.npy"
        copy.replace(saved)
    # Snapshot writers for this scene hold the same cross-process scene lock.
    for old in cache.glob("*-*.npy"):
        if old != saved:
            old.unlink(missing_ok=True)


def snapshot_flow_imagery(scene, destination, metadata, task, *, cache=None, cache_report=None) -> str | None:
    """Write an independent aligned snapshot and return its SHA-256."""
    import rasterio

    frame = RoutingFrame.from_metadata(metadata)
    start = frame.to_local(task.start.lng, task.start.lat)
    end = frame.to_local(task.end.lng, task.end.lat)
    selection = select_flow(task.algorithm, start, end, has_building_clusters=bool(task.building_cluster_zones))
    if not selection or not selection.enabled:
        return None

    source = _reference_imagery(scene, metadata)
    if source is None:
        return None
    target = destination / FLOW_RGB
    with rasterio.Env(), rasterio.open(source) as image:
        if image.count < 3 or image.crs is None:
            return None
        key = _cache_key(image, frame) if cache is not None else None
        if cache_report is not None:
            cache_report["hit"] = False
        if key is None:
            _write_aligned_rgb(image, frame, target)
            return _sha256(target)

    cached = next(cache.glob(f"{key}-*.npy"), None)
    if cached is not None:
        try:
            shutil.copyfile(cached, target)
        except OSError as exc:
            logging.getLogger(__name__).warning("Could not copy cached routing imagery: %s", exc)
        else:
            digest = _sha256(target)
            if digest == cached.stem.partition("-")[2]:
                if cache_report is not None:
                    cache_report["hit"] = True
                return digest

    # Check the source independently after warping, including GDAL sidecars.
    with rasterio.open(source) as image:
        if image.count < 3 or image.crs is None:
            raise RuntimeError("FM reference imagery changed during snapshot alignment")
        _write_aligned_rgb(image, frame, target)
    with rasterio.Env(), rasterio.open(source) as check:
        if check.crs is None or _cache_key(check, frame) != key:
            raise RuntimeError("FM reference imagery changed during snapshot alignment")
    digest = _sha256(target)
    try:
        _store_cached_rgb(cache, key, target, digest)
    except OSError as exc:
        logging.getLogger(__name__).warning("Could not retain aligned routing imagery: %s", exc)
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
