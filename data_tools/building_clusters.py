"""Dense building groups in the published local metre grid (x east, y down)."""

from __future__ import annotations

import hashlib
from math import ceil

import numpy as np
from affine import Affine
from rasterio.features import rasterize, shapes
from scipy import ndimage
from shapely import contains_xy
from shapely.geometry import LineString, box, mapping, shape

from config.project_config import BuildingClusterConfig


def _coarse_cells(landuse, cell):
    height, width = landuse.shape
    rows, cols = ceil(height / cell), ceil(width / cell)
    buildings = np.zeros((rows, cols), np.uint32)
    water = np.zeros((rows, cols), bool)
    # Stream the metre grid; large-scene working arrays use the analysis resolution.
    for first in range(0, rows, 64):
        tile = landuse[first * cell:min((first + 64) * cell, height)]
        tile = np.pad(tile, ((0, -len(tile) % cell), (0, -width % cell))).reshape(-1, cell, cols, cell)
        buildings[first:first + len(tile)] = (tile == 2).sum((1, 3), dtype=np.uint32)
        water[first:first + len(tile)] = (tile == 5).any((1, 3))
    return buildings, water


def detect_building_clusters(landuse, road_segments, road_kinds, config: BuildingClusterConfig):
    if landuse.ndim != 2 or min(landuse.shape) < 1:
        raise ValueError("landuse must be a nonempty metre grid")
    if road_segments.shape != (len(road_kinds), 4) or road_kinds.ndim != 1:
        raise ValueError("road segments and road classes must align")
    cell = config.cell_m
    buildings, barriers = _coarse_cells(landuse, cell)
    transform = Affine.scale(cell)
    major = road_segments[np.isin(road_kinds, [1, 2])]
    if len(major):
        barriers |= rasterize((LineString(row.reshape(2, 2)) for row in major), out_shape=barriers.shape,
                              transform=transform, all_touched=True, dtype="uint8").astype(bool)
    occupied = (buildings >= cell * cell / 2) & ~barriers
    patches, _ = ndimage.label(occupied)
    sizes = np.bincount(patches.ravel(), weights=buildings.ravel())
    sizes[0] = 0
    occupied = sizes[patches] >= config.min_patch_m2
    if not occupied.any():
        return []
    radius = config.gap_m / (2 * cell)
    reach = ceil(radius)
    y, x = np.ogrid[-reach:reach + 1, -reach:reach + 1]
    disk = (x * x + y * y) <= radius ** 2
    closed = ndimage.binary_closing(np.pad(occupied, reach), structure=disk)[reach:-reach, reach:-reach]
    # A sequence of scattered homes can be pairwise close across an entire valley.
    # Connect gaps only where the surrounding square also contains enough roof area.
    window = 2 * ceil(config.gap_m / cell) + 1
    neighborhood = ndimage.uniform_filter(buildings, size=window, mode="constant", output=np.float32)
    closed &= neighborhood >= config.min_neighborhood_coverage * cell ** 2
    del neighborhood
    closed |= occupied
    closed &= ~barriers
    groups, count = ndimage.label(closed)
    # Drop groups containing only isolated roofs before polygonizing.
    patch_groups = np.zeros(len(sizes), dtype=np.int32)
    patch_groups[patches[occupied]] = groups[occupied]
    population = np.bincount(patch_groups, minlength=count + 1)
    eligible = population >= config.min_patches
    eligible[0] = False
    mask = eligible[groups]
    if not mask.any():
        return []
    height, width = landuse.shape
    extent = box(0, 0, width, height)
    result = []
    for geometry, _ in shapes(groups, mask=mask, transform=transform):
        polygon = shape(geometry)
        if not polygon.is_valid:
            polygon = polygon.buffer(0)
        polygon = polygon.intersection(extent)
        for part in getattr(polygon, "geoms", [polygon]):
            if part.geom_type != "Polygon" or part.area == 0:
                continue
            left, top, right, bottom = part.bounds
            col, row = int(left // cell), int(top // cell)
            window = np.s_[row:ceil(bottom / cell), col:ceil(right / cell)]
            # Test cell centres, including the partial cells at a non-divisible scene edge.
            iy, ix = np.indices(buildings[window].shape, sparse=True)
            px, py = (col + ix) * cell, (row + iy) * cell
            inside = contains_xy(part, (px + np.minimum(px + cell, width)) / 2,
                                 (py + np.minimum(py + cell, height)) / 2)
            used = occupied[window] & inside
            patch_count = len(np.unique(patches[window][used]))
            coverage = float(buildings[window][inside].sum()) / part.area
            if patch_count < config.min_patches or coverage < config.min_coverage:
                continue
            rings = mapping(part.simplify(0))["coordinates"]
            result.append({"id": hashlib.sha256(part.normalize().wkb).hexdigest()[:16],
                           "rings": rings, "area_m2": part.area, "coverage": coverage, "patches": patch_count})
    return sorted(result, key=lambda group: (-group["area_m2"], group["id"]))
