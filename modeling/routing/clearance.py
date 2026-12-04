"""One distance field per scene mask. Pixel (row, col) is the center (col+0.5, row+0.5)."""

import math

import numpy as np

from .distance_field import exact_center_distance


def center_distance(mask: np.ndarray) -> np.ndarray:
    """Distance from each pixel center to the nearest True pixel center, in cell units."""
    mask = np.asarray(mask, dtype=bool)
    if mask.ndim != 2 or mask.shape[0] < 1 or mask.shape[1] < 1:
        raise ValueError("clearance mask must be a non-empty 2D array")
    if not mask.any():
        return np.full(mask.shape, np.inf, dtype=np.float32)
    return exact_center_distance(mask)


def zone_mask(zones, shape: tuple[int, int]) -> np.ndarray:
    """Rasterize vector geometry on the local 1 m grid using GDAL's all-touched rule."""
    height, width = shape
    if height < 1 or width < 1:
        raise ValueError("zone mask shape must be positive")
    mask = np.zeros((height, width), dtype=bool)
    if not zones:
        return mask
    from rasterio.features import rasterize
    from rasterio.transform import Affine
    burned = rasterize(
        [(zone, 1) for zone in zones],
        out_shape=(height, width),
        transform=Affine(1, 0, 0, 0, 1, 0),
        all_touched=True,
        fill=0,
        dtype="uint8",
    )
    return burned.astype(bool)


def covered_zone_mask(zones, shape):
    """Conservative tower screen, including subpixel pieces omitted by rasterization."""
    import shapely
    from rasterio.features import shapes
    from shapely.geometry import shape as geometry_shape

    mask = zone_mask(zones, shape)
    pieces = [shapely.make_valid(geometry_shape(g)) for g, _ in shapes(mask.view("uint8"), mask=mask)]
    cover = shapely.union_all(pieces)
    shapely.prepare(cover)
    height, width = shape
    for zone in zones:
        if shapely.covers(cover, zone):
            continue
        for part in shapely.get_parts(zone.difference(cover)):
            minx, miny, maxx, maxy = part.bounds
            left = min(width - 1, max(0, math.floor(minx)))
            top = min(height - 1, max(0, math.floor(miny)))
            right = min(width, max(1, math.floor(maxx) + 1))
            bottom = min(height, max(1, math.floor(maxy) + 1))
            mask[top:bottom, left:right] = True
    return mask
