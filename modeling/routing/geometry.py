"""Whole-footprint intersections and exact lengths on a 1 m cell grid."""

from __future__ import annotations

import math
import numpy as np

DISTANCE_TOL_M = 1e-9
# A WGS84 round trip can move two tangent fixed points by a few nanometres.
CHECKPOINT_DISTANCE_TOL_M = 1e-7
# Two cell centers that a point and one of its search candidates can occupy differ by at most √2,
# and the float32 distance field can sit 0.05 below the true center distance.
FIELD_BASE_SLACK_M = math.sqrt(2) + 0.05


def box_gap(x, y, bounds) -> float:
    minx, miny, maxx, maxy = bounds
    return math.hypot(max(minx - x, 0.0, x - maxx), max(miny - y, 0.0, y - maxy))


def projection_zone_limits(reach, radius, edge, base_clearance=None):
    """Outer radius of geometry that can affect legality or the clearance tie-break."""
    reach = np.asarray(reach, dtype=float)
    edge = np.asarray(edge, dtype=float)
    if base_clearance is None:
        base = edge
    else:
        clearance = np.asarray(base_clearance, dtype=float)
        base = np.where(np.isfinite(clearance), np.minimum(edge, clearance), edge)
    diagonal = math.sqrt(2)
    return np.maximum(radius + DISTANCE_TOL_M + reach * diagonal, base + reach * (1 + diagonal))


def search_squares_meet(origins, reach, radius, edge, geometries, base_clearance=None) -> np.ndarray:
    """Row-wise ``search_square_meets``. A box gap is still only a lower bound."""
    from shapely import distance as shapely_distance
    from shapely import points as shapely_points

    origins = np.asarray(origins, dtype=float)
    limit = projection_zone_limits(reach, radius, edge, base_clearance)
    finite = np.isfinite(origins).all(axis=1)
    affected = ~finite
    x, y = origins[:, 0], origins[:, 1]
    for geometry in geometries:
        minx, miny, maxx, maxy = geometry.bounds
        gap = np.hypot(np.maximum(np.maximum(minx - x, 0), x - maxx),
                       np.maximum(np.maximum(miny - y, 0), y - maxy))
        close = finite & ~affected & (gap <= limit)
        if not close.any():
            continue
        affected[close] = shapely_distance(shapely_points(x[close], y[close]), geometry) <= limit[close]
    return affected


def search_square_meets(origin, reach, radius, edge, geometries, *, base_clearance=None):
    """True when a polygon or centerline can change legality or clearance inside the chebyshev search square.

    ``reach`` is the square's half-width in metres. A gap to the geometry's box is only a lower bound,
    so a closer exact distance is required before the square is treated as clear.
    ``base_clearance`` is an upper bound on the raster clearance at the origin, in the same role as the
    border distance ``edge``. The border term stays; the bound only replaces it when it is smaller.
    """
    clearance = None if base_clearance is None else [base_clearance]
    return bool(search_squares_meet([origin], [reach], radius, [edge], geometries, clearance)[0])


def circle_cells(point: np.ndarray, radius: float, shape: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    x, y = point
    # Subtracting cell boundaries loses more than one ulp of radius near tangency.
    limit = radius + 32 * np.finfo(float).eps * max(1, abs(x), abs(y), radius)
    left, right = max(0, math.ceil(x - limit) - 1), min(shape[1] - 1, math.floor(x + limit))
    top, bottom = max(0, math.ceil(y - limit) - 1), min(shape[0] - 1, math.floor(y + limit))
    if left > right or top > bottom:
        return np.empty(0, dtype=int), np.empty(0, dtype=int)
    rows, cols = np.mgrid[top:bottom + 1, left:right + 1]
    dx = x - np.clip(x, cols, cols + 1)
    dy = y - np.clip(y, rows, rows + 1)
    inside = dx * dx + dy * dy <= limit * limit
    return rows[inside], cols[inside]


def validate_checkpoint_footprints(dem, checkpoint, radius):
    """Only the ordinary siting restrictions are waived for a fixed tower."""
    entry, exit_ = checkpoint
    if np.linalg.norm(exit_ - entry) < 2 * radius - CHECKPOINT_DISTANCE_TOL_M:
        raise ValueError(f"卡口两基塔中心至少相距 {2 * radius:g} m，请调整塔位。")
    height, width = dem.shape
    for name, point in zip(("卡口入口塔", "卡口出口塔"), checkpoint):
        x, y = point
        if not (radius <= x <= width - radius and radius <= y <= height - radius):
            raise ValueError(f"{name}半径 {radius:g} m 的塔基控制圆超出场景边界，请调整塔位。")
        relief, slope = footprint_terrain(dem, point, radius)
        if not np.isfinite(relief) or not np.isfinite(sample_dem(dem, point[None])[0]):
            raise ValueError(f"{name}的塔基控制圆内缺少有效高程，请调整塔位。")
        if not np.isfinite(slope):
            raise ValueError(f"{name}的塔基坡度计算所需高程缺失，请调整塔位。")


def mask_intersection_length(start: np.ndarray, end: np.ndarray, mask: np.ndarray) -> float:
    delta = end - start
    length = float(np.linalg.norm(delta))
    if length == 0:
        return 0.0
    intervals = [np.array([0.0, 1.0])]
    for axis in range(2):
        if delta[axis] != 0:
            lo, hi = sorted([start[axis], end[axis]])
            lines = np.arange(math.floor(lo) + 1, math.ceil(hi), dtype=float)
            intervals.append((lines - start[axis]) / delta[axis])
    boundaries = np.unique(np.concatenate(intervals))
    middle = (boundaries[:-1] + boundaries[1:]) / 2
    points = start + middle[:, None] * delta
    cols, rows = np.floor(points).astype(int).T
    hit = np.zeros(len(middle), dtype=bool)
    # A segment lying on a shared edge belongs to both adjacent closed cells.
    col_offsets = (0, -1) if delta[0] == 0 and start[0] == math.floor(start[0]) else (0,)
    row_offsets = (0, -1) if delta[1] == 0 and start[1] == math.floor(start[1]) else (0,)
    for dc in col_offsets:
        for dr in row_offsets:
            cc, rr = cols + dc, rows + dr
            valid = (cc >= 0) & (rr >= 0) & (cc < mask.shape[1]) & (rr < mask.shape[0])
            hit[valid] |= mask[rr[valid], cc[valid]]
    return float(np.diff(boundaries)[hit].sum() * length)


def sample_dem(dem: np.ndarray, points: np.ndarray) -> np.ndarray:
    height, width = dem.shape
    result = np.full(len(points), np.nan)
    valid = np.isfinite(points).all(axis=1) & (points[:, 0] >= 0) & (points[:, 0] <= width) & (points[:, 1] >= 0) & (points[:, 1] <= height)
    xy = np.clip(points[valid] - 0.5, [0, 0], [width - 1, height - 1])
    cols, rows = np.floor(xy).astype(int).T
    right, bottom = np.minimum(cols + 1, width - 1), np.minimum(rows + 1, height - 1)
    fx, fy = (xy - np.column_stack([cols, rows])).T
    samples = np.column_stack([dem[rows, cols], dem[rows, right], dem[bottom, cols], dem[bottom, right]])
    weights = np.column_stack([(1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy])
    # Zero-weight neighbours do not invalidate an exact sample next to nodata.
    # Sum height differences so a constant plateau at the ice threshold stays exactly equal.
    anchor = samples[:, :1].astype(float)
    differences = np.where(weights > 0, samples - anchor, 0.)
    result[valid] = anchor[:, 0] + np.sum(differences * weights, axis=1)
    return result


def horizontal_tortuosity(line: np.ndarray) -> float | None:
    """Horizontal path length divided by endpoint separation, in local metres."""
    points = np.asarray(line, dtype=float)
    if points.ndim != 2 or points.shape[0] < 2 or points.shape[1] < 2:
        return None
    xy = points[:, :2]
    if not np.isfinite(xy).all():
        return None
    length = float(np.linalg.norm(np.diff(xy, axis=0), axis=1).sum())
    straight = float(np.linalg.norm(xy[-1] - xy[0]))
    if not np.isfinite(length) or not np.isfinite(straight) or straight <= 0:
        return None
    return length / straight


def turn_angles(points: np.ndarray) -> np.ndarray:
    """Horizontal deflections for a line or a batch of lines [..., points, 2]."""
    edges = np.diff(points, axis=-2)
    lengths = np.linalg.norm(edges, axis=-1, keepdims=True)
    unit = edges / np.maximum(lengths, np.finfo(float).tiny)
    left, right = unit[..., :-1, :], unit[..., 1:, :]
    cross = left[..., 0] * right[..., 1] - left[..., 1] * right[..., 0]
    dot = np.einsum("...i,...i->...", left, right)
    return np.arctan2(np.abs(cross), dot)


def heading_deflections(vectors, heading):
    """Unsigned angles to a fixed direction for an array of horizontal spans."""
    cross = vectors[..., 0] * heading[1] - vectors[..., 1] * heading[0]
    return np.arctan2(np.abs(cross), vectors @ heading)


def heading_turn_angle(a: np.ndarray, b: np.ndarray) -> float:
    """Horizontal deflection angle in radians between two direction vectors (0 if either is zero)."""
    la, lb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if la == 0.0 or lb == 0.0:
        return 0.0
    ua, ub = a / la, b / lb
    return math.atan2(abs(float(ua[0] * ub[1] - ua[1] * ub[0])), float(ua[0] * ub[0] + ua[1] * ub[1]))


def checkpoint_tower_indices(towers: np.ndarray, checkpoint: tuple[np.ndarray, np.ndarray] | None,
                             *, atol: float = 1e-5) -> tuple[int, int] | None:
    """Return 0-based tower indices (i, i + 1) matching the ordered checkpoint pair (T_a, T_b)."""
    if checkpoint is None or len(towers) < 2:
        return None
    entry, exit_ = checkpoint
    for index in range(len(towers) - 1):
        if (np.allclose(towers[index], entry, rtol=0, atol=atol)
                and np.allclose(towers[index + 1], exit_, rtol=0, atol=atol)):
            return index, index + 1
    return None


def turn_report(points: np.ndarray) -> dict:
    angles = np.degrees(turn_angles(points))
    peak = int(np.argmax(angles)) if angles.size else None
    return {"turns_deg": angles, "max_turn_deg": float(angles[peak]) if peak is not None else 0.0,
            "max_turn_tower": peak + 1 if peak is not None else None}


def slope_degrees(dem: np.ndarray) -> np.ndarray:
    dy, dx = np.gradient(np.asarray(dem, dtype=float))
    return np.degrees(np.arctan(np.hypot(dx, dy)))


def footprint_slope(dem: np.ndarray, rows: np.ndarray, cols: np.ndarray) -> float:
    if not len(rows) or min(dem.shape) < 2:
        return float("nan")
    top, bottom = max(0, int(rows.min()) - 1), min(dem.shape[0], int(rows.max()) + 2)
    left, right = max(0, int(cols.min()) - 1), min(dem.shape[1], int(cols.max()) + 2)
    slope = slope_degrees(dem[top:bottom, left:right])
    return float(np.max(slope[rows - top, cols - left]))


def footprint_terrain(dem, point, radius, *, cells=None) -> tuple[float, float]:
    """Elevation range (m) and maximum slope (degrees) over the entire tower disk."""
    x, y = point
    height, width = dem.shape
    if not (radius <= x <= width - radius and radius <= y <= height - radius):
        return math.nan, math.nan
    rows, cols = circle_cells(point, radius, dem.shape) if cells is None else cells
    elevations = dem[rows, cols]
    if not np.isfinite(elevations).all():
        return math.nan, math.nan
    return float(elevations.max()) - float(elevations.min()), footprint_slope(dem, rows, cols)
