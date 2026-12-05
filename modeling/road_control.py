"""Shared 1 m road occupancy and setback geometry for siting and routing."""

from __future__ import annotations
import math
import numpy as np
from numba import njit
from scipy.ndimage import distance_transform_edt

ROAD_LANDUSE_CLASS = 3


def _sampled_road_cells(segments: np.ndarray, shape: tuple[int, int]):
    """Sample each OSM segment at the original 0.25 m spacing and precision."""
    height, width = shape
    for x1, y1, x2, y2 in segments:
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(float(dx), float(dy))
        steps = max(1, int(math.ceil(length / 0.25)))
        weight_dtype = np.asarray(dx * 1.0).dtype
        for start in range(0, steps + 1, 65536):
            indices = np.arange(start, min(start + 65536, steps + 1), dtype=np.float64)
            weight = (indices / steps).astype(weight_dtype, copy=False)
            xs, ys = x1 + dx * weight, y1 + dy * weight
            inside = (xs >= 0) & (xs < width) & (ys >= 0) & (ys < height)
            yield ys[inside].astype(np.intp), xs[inside].astype(np.intp)


def _road_cells(segments: np.ndarray, shape: tuple[int, int], *, require_crossing: bool = True) -> set[tuple[int, int]]:
    cells: set[tuple[int, int]] = set()
    for rows, cols in _sampled_road_cells(segments, shape):
        cells.update(zip(rows.tolist(), cols.tolist()))
    if not cells and require_crossing:
        raise ValueError("road does not cross the grid")
    return cells


def rasterize_road_mask(segments: np.ndarray, shape: tuple[int, int], *, allow_empty: bool = False) -> np.ndarray:
    """Rasterize OSM centerlines with the same cells used by haul-field gates."""

    mask = np.zeros(shape, dtype=bool)
    crossed = False
    for rows, cols in _sampled_road_cells(segments, shape):
        mask[rows, cols] = True
        crossed |= bool(rows.size)
    if not crossed and not allow_empty:
        raise ValueError("road does not cross the grid")
    return mask


def _cell(
    point: tuple[float, float],
    shape: tuple[int, int],
    *,
    require_inside: bool = True,
) -> tuple[int, int] | None:
    row = int(math.floor(point[1]))
    col = int(math.floor(point[0]))
    height, width = shape
    if 0 <= row < height and 0 <= col < width:
        return row, col
    if require_inside:
        raise ValueError("point is outside the grid")
    return None


def require_road_setback_m(value: object) -> float:
    """Finite, non-negative building setback in metres. Zero keeps the road cells only."""

    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValueError("road_setback_m must be a finite, non-negative number") from exc
    if not math.isfinite(number) or number < 0.0:
        raise ValueError("road_setback_m must be a finite, non-negative number")
    return number


def rasterize_osm_centerlines(segments: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """OSM centerline cells. An empty segment array is an empty mask, not a skipped constraint."""

    if np.asarray(segments).size == 0:
        return np.zeros(shape, dtype=bool)

    return rasterize_road_mask(segments, shape, allow_empty=True)


def road_setback_source(
    landuse: np.ndarray,
    osm_road_mask: np.ndarray,
) -> np.ndarray | None:
    """Class 3 or an OSM centerline. ``None`` when that union is empty."""

    landuse_grid = np.asarray(landuse)
    osm_grid = np.asarray(osm_road_mask, dtype=bool)
    if landuse_grid.ndim != 2 or osm_grid.shape != landuse_grid.shape:
        raise ValueError(
            "road setback arrays must share a 2D shape, "
            f"got landuse {landuse_grid.shape} and osm {osm_grid.shape}"
        )
    road = np.logical_or(landuse_grid == ROAD_LANDUSE_CLASS, osm_grid)
    if not road.any():
        return None
    return road


def road_setback_distance(
    landuse: np.ndarray,
    osm_road_mask: np.ndarray,
) -> np.ndarray | None:
    """Distance to class 3 or an OSM centerline. ``None`` when that union is empty."""

    road = road_setback_source(landuse, osm_road_mask)
    if road is None:
        return None
    return distance_transform_edt(~road, sampling=(1.0, 1.0))


def mask_within_distance(
    distance: np.ndarray | None,
    setback_m: float,
    shape: tuple[int, int],
) -> np.ndarray:
    """``<= setback`` on a 1 m EDT. An empty source keeps every cell out of the buffer."""

    if distance is None:
        return np.zeros(shape, dtype=bool)
    return distance <= setback_m


@njit(cache=True, nogil=True)
def _dilate_row_runs(source, radius):
    """Accumulate the exact disk around each source run in a rolling band of rows."""
    height, width = source.shape
    limit = int(math.floor(radius))
    spans = np.empty(2 * limit + 1, np.int32)
    for dy in range(-limit, limit + 1):
        dx = limit
        while math.sqrt(dx * dx + dy * dy) > radius:
            dx -= 1
        spans[dy + limit] = dx
    band = min(height, 2 * limit + 1)
    changes = np.zeros((band, width + 1), np.int32)
    result = np.empty(source.shape, np.bool_)
    for row in range(height + limit):
        if row < height:
            col = 0
            while col < width:
                if not source[row, col]:
                    col += 1
                    continue
                start = col
                col += 1
                while col < width and source[row, col]:
                    col += 1
                for target in range(max(0, row - limit), min(height, row + limit + 1)):
                    dx = spans[target - row + limit]
                    changes[target % band, max(0, start - dx)] += 1
                    changes[target % band, min(width, col + dx)] -= 1
        # Later source rows can no longer reach this target.
        target = row - limit
        if target >= 0:
            line = changes[target % band]
            count = 0
            for col in range(width):
                count += line[col]
                result[target, col] = count > 0
            line[:] = 0
    return result


def setback_mask(source: np.ndarray, setback: float) -> np.ndarray:
    """Exact 1 m centre-distance threshold for a non-negative finite radius."""
    height, width = source.shape
    if source.size > 512 * 512 and setback <= 32:
        return _dilate_row_runs(source, setback)
    halo = math.ceil(setback)
    # Only sources within the halo can change the threshold in this tile.
    tile = max(512, 2 * halo)
    result = np.zeros(source.shape, dtype=bool)
    for row in range(0, height, tile):
        for col in range(0, width, tile):
            bottom, right = min(row + tile, height), min(col + tile, width)
            top, left = max(0, row - halo), max(0, col - halo)
            region = source[top:bottom + halo, left:right + halo]
            if region.any():
                distance = distance_transform_edt(~region, sampling=(1.0, 1.0))
                result[row:bottom, col:right] = distance[row - top:bottom - top, col - left:right - left] <= setback
    return result


def road_building_buffer(
    landuse: np.ndarray,
    osm_road_mask: np.ndarray,
    road_setback_m: float,
) -> np.ndarray:
    """Cells within the 1 m distance transform of satellite class 3 or an OSM centerline.

    ``distance_transform_edt`` measures distance to the nearest road cell, so a road cell
    is 0 and an orthogonal neighbour is 1. ``<= road_setback_m`` is a grid approximation,
    not a continuous geometric clearance. Zero still forbids the road cells themselves.
    """

    setback = require_road_setback_m(road_setback_m)
    source = road_setback_source(landuse, osm_road_mask)
    return np.zeros(np.shape(landuse), dtype=bool) if source is None else setback_mask(source, setback)


def highway_building_buffer(segments: np.ndarray, kinds: np.ndarray, shape: tuple[int, int], setback_m: float) -> np.ndarray:
    setback = require_road_setback_m(setback_m)
    padding = int(math.ceil(setback))
    highway = np.asarray(segments)[np.isin(np.asarray(kinds), [1, 2])]
    if not len(highway):
        return np.zeros(shape, dtype=bool)
    # Outside centreline cells can still impose a setback inside the scene.
    shifted = highway + np.asarray([padding, padding, padding, padding])
    expanded = (shape[0] + 2 * padding, shape[1] + 2 * padding)
    source = rasterize_osm_centerlines(shifted, expanded)
    buffer = setback_mask(source, setback)
    return buffer[padding:padding + shape[0], padding:padding + shape[1]].copy()
