"""Align optional FM imagery inside the routing scene snapshot."""

from pathlib import Path
import json

import numpy as np

from experiments.scene_store import SCENE_SOURCES, _resolve_source_path
from modeling.routing.types import RoutingFrame
from algorithms.routing.flow_matching.policy import select_flow

FLOW_RGB = "rgb_1m.npy"


def snapshot_flow_imagery(scene, destination, metadata, task):
    from rasterio import band, open as open_raster
    from rasterio.transform import Affine
    from rasterio.warp import Resampling, reproject

    frame = RoutingFrame.from_metadata(metadata)
    start = frame.to_local(task.start.lng, task.start.lat)
    end = frame.to_local(task.end.lng, task.end.lat)
    selection = select_flow(task.algorithm, start, end)
    if not selection or not selection.enabled:
        return False

    source = _reference_imagery(scene, metadata)
    if source is None:
        return False
    with open_raster(source) as image:
        if image.count < 3 or image.crs is None:
            return False
        rgb = np.empty((3, frame.height, frame.width), dtype=np.uint8)
        for index in range(3):
            reproject(band(image, index + 1), rgb[index], dst_transform=Affine(*frame.transform),
                      dst_crs=frame.crs, resampling=Resampling.bilinear)
    np.save(destination / FLOW_RGB, np.ascontiguousarray(np.moveaxis(rgb, 0, -1)))
    return True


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
