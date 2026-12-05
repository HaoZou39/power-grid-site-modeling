"""Metric modeling grids; source imagery may retain its Web Mercator frame."""

from __future__ import annotations

import hashlib
import json
import math
from functools import lru_cache
from itertools import product

from rasterio.transform import array_bounds, Affine
from rasterio.warp import transform_bounds

from .scene_coordinates import projection


def metric_grid(lat: float, lon: float, side_length_m: int) -> dict:
    if not all(math.isfinite(v) for v in (lat, lon, side_length_m)):
        raise ValueError("metric grid coordinates and side must be finite")
    if not -80 <= lat <= 84 or not -180 <= lon <= 180:
        raise ValueError("UTM grid requires lat in [-80, 84] and lon in [-180, 180]")
    side = int(side_length_m)
    if side != side_length_m or side < 2 or side > 20000 or side % 2:
        raise ValueError("metric side_length_m must be an even integer from 2 to 20000")
    zone = min(60, int((lon + 180) // 6) + 1)
    crs = f"EPSG:{(32600 if lat >= 0 else 32700) + zone}"
    x, y = projection(4326, crs).transform(lon, lat)
    return {"crs": crs, "transform": [1., 0., x - side / 2, 0., -1., y + side / 2],
            "width": side, "height": side, "units": "utm_grid_m"}


def grid_from_metadata(metadata: dict) -> dict:
    dem = metadata["dem"]
    height, width = dem["shape"]
    return {"crs": dem["reference_crs"], "transform": list(map(float, dem["target_transform"])),
            "width": int(width), "height": int(height)}


def _digest(crs, transform, width, height):
    identity = dict(crs=crs, transform=transform, width=width, height=height)
    return hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def frame_id(frame: dict) -> str:
    return _digest(frame["crs"], [float(v) or 0.0 for v in frame["transform"]], int(frame["width"]), int(frame["height"]))


@lru_cache(maxsize=32)
def _legacy_ids(crs, transform, width, height):
    # Historical JSON retained integer and signed-zero spellings of the same affine coefficients.
    def spellings(v):
        if v == 0:
            return (0, 0.0, -0.0)
        return (v, int(v)) if v.is_integer() else (v,)

    return {_digest(crs, coeffs, w, h) for coeffs in product(*(spellings(v) for v in transform))
            for w in (width, float(width)) for h in (height, float(height))}


def matches_frame_id(frame: dict, identity: str | None) -> bool:
    if not identity:
        return False
    return identity == frame_id(frame) or identity in _legacy_ids(
        frame["crs"], tuple(map(float, frame["transform"])), int(frame["width"]), int(frame["height"]))


def recorded_frame_aliases(metadata, current):
    dem = metadata["dem"]
    height, width = dem["shape"]
    raw = _digest(dem["reference_crs"], dem["target_transform"], width, height)
    candidates = {raw, metadata.get("frame_id")} - {current, None}
    return sorted(key for key in candidates if matches_frame_id(grid_from_metadata(metadata), key))


def download_radius_km(lat: float, lon: float, frame: dict) -> float:
    bounds = array_bounds(frame["height"], frame["width"], Affine(*frame["transform"]))
    left, bottom, right, top = transform_bounds(frame["crs"], "EPSG:3857", *bounds, densify_pts=21)
    cx, cy = projection(4326, 3857).transform(lon, lat)
    if not all(math.isfinite(value) for value in (left, bottom, right, top)) or right < left:
        raise ValueError("metric target cannot be represented by one Web Mercator download square")
    if right - left > 20_000_000:
        raise ValueError("metric target crosses the Web Mercator antimeridian seam")
    half_side = max(abs(left - cx), abs(right - cx), abs(bottom - cy), abs(top - cy))
    return math.ceil(half_side) / 1000
