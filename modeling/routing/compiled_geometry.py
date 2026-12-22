"""Float64 exact grid kernels; fastmath is deliberately disabled."""

import math

import numpy as np
from numba import njit, prange

from .building_clearance import point_gap
from .geometry import DISTANCE_TOL_M
from .pricing import TURN_TOL_RAD
from .icing import UNCLASSIFIED_BAND


@njit(cache=True, nogil=True)
def dem_value(dem, x, y):
    height, width = dem.shape
    if not (0 <= x <= width and 0 <= y <= height):
        return np.nan
    x, y = min(max(x - .5, 0), width - 1), min(max(y - .5, 0), height - 1)
    col, row = int(x), int(y)
    right, bottom = min(col + 1, width - 1), min(row + 1, height - 1)
    fx, fy = x - col, y - row
    # Numba's float() can preserve float32. Widen both samples before subtraction.
    anchor = np.float64(dem[row, col])
    value = 0.
    for rr, cc, weight in ((row, col, (1 - fx) * (1 - fy)), (row, right, fx * (1 - fy)),
                           (bottom, col, (1 - fx) * fy), (bottom, right, fx * fy)):
        if weight > 0:
            value += (np.float64(dem[rr, cc]) - anchor) * weight
    return anchor + value


# A unit square stays within √1/2 of its center. The extra 0.05 covers float32 field rounding.
_CENTER_SLACK = 0.7071067811865476 + 0.05


@njit(cache=True, nogil=True)
def _clearance_class(field, x, y, limit, margin):
    """1 when the disk hits, 0 when it misses, -1 when the bound is too close to call."""
    if field.ndim != 2:
        return 0
    height, width = field.shape
    row0, col0 = math.floor(y - 0.5), math.floor(x - 0.5)
    lower, upper, found = -math.inf, math.inf, False
    for dr in range(2):
        for dc in range(2):
            row, col = row0 + dr, col0 + dc
            if 0 <= row < height and 0 <= col < width:
                gap = math.hypot((col + 0.5) - x, (row + 0.5) - y)
                center = float(field[row, col])
                lower = max(lower, center - gap - _CENTER_SLACK)
                upper = min(upper, center + gap + _CENTER_SLACK)
                found = True
    if not found:
        return -1
    hit, clear = upper <= limit - margin, lower > limit + margin
    if hit == clear:
        return -1
    return 1 if hit else 0


@njit(cache=True, nogil=True)
def span_misses_zones(field, ax, ay, bx, by, clearance_m=0.):
    """Four enclosing disks must all clear the conservative cover of the forbidden polygons."""
    if field.size == 0:
        return False
    dx, dy = bx - ax, by - ay
    radius = math.hypot(dx, dy) / 8 + clearance_m
    slack = DISTANCE_TOL_M + 16 * np.finfo(np.float64).eps * max(1., abs(ax), abs(ay), abs(bx), abs(by))
    for part in range(4):
        t = (part + .5) / 4
        if _clearance_class(field, ax + t * dx, ay + t * dy, radius, slack) != 0:
            return False
    return True


@njit(cache=True, nogil=True)
def clearance_tower_flags(blocked_distance, missing_distance, dem, blocked, x, y, radius):
    height, width = dem.shape
    scale = max(1., abs(x), abs(y), radius)
    limit = radius + 32 * np.finfo(np.float64).eps * scale
    margin = 128 * np.finfo(np.float64).eps * scale * max(1., radius) / (2 * max(limit, 1e-6)) + 1e-6
    boundary = (abs(x - radius) < 1e-8 or abs(y - radius) < 1e-8
                or abs(x - (width - radius)) < 1e-8 or abs(y - (height - radius)) < 1e-8)
    blocked_class = _clearance_class(blocked_distance, x, y, limit, margin)
    missing_class = _clearance_class(missing_distance, x, y, limit, margin)
    if boundary or blocked_class < 0 or missing_class < 0:
        return tower_flags(dem, blocked, x, y, radius)
    outside = not (radius <= x <= width - radius and radius <= y <= height - radius)
    missing = (not math.isfinite(dem_value(dem, x, y))) or missing_class == 1
    return outside, blocked_class == 1, missing


@njit(cache=True, nogil=True)
def water_setback_hit(water, x, y, radius):
    if water is None:
        return False
    words, occupied, tiles, setback = water
    return point_gap(x, y, words, occupied, tiles, radius, setback) < setback


@njit(cache=True, nogil=True)
def _placeable(blocked_distance, missing_distance, dem, blocked, x, y, radius, water=None):
    outside, hit, missing = clearance_tower_flags(blocked_distance, missing_distance, dem, blocked, x, y, radius)
    return not (outside or hit or missing or water_setback_hit(water, x, y, radius))


@njit(cache=True, nogil=True)
def placeable_points(points, blocked_distance, missing_distance, dem, blocked, radius, water=None):
    allowed = np.empty(len(points), dtype=np.bool_)
    for i, (x, y) in enumerate(points):
        allowed[i] = _placeable(blocked_distance, missing_distance, dem, blocked, x, y, radius, water)
    return allowed


@njit(cache=True, nogil=True)
def _score_clearance(field, x, y, radius, width, height):
    margin = min(x, y, width - x, height - y) - radius
    if field.ndim == 2:
        row = min(max(int(math.floor(y)), 0), int(height) - 1)
        col = min(max(int(math.floor(x)), 0), int(width) - 1)
        margin = min(margin, float(field[row, col]) - radius)
    return max(0., margin)


@njit(cache=True, nogil=True)
def project_clearance_points(xs, ys, rings, blocked_distance, missing_distance, dem, blocked, score_field,
                             scale, tower_radius, prefer, width, height, water=None):
    """Same first-ring and (score, squared offset, clearance) winner as the tensor ring walk.

    Also returns the ring that supplied the winner: 0 when the point is already placeable, ring + 1 when none did.
    """
    out_x, out_y = xs.copy(), ys.copy()
    found_rings = np.zeros(len(xs), np.int64)
    for i in range(len(xs)):
        x, y, ring = xs[i], ys[i], rings[i]
        if _placeable(blocked_distance, missing_distance, dem, blocked, x, y, tower_radius, water):
            continue
        nearest = ring + 1
        for dy in range(-ring, ring + 1):
            for dx in range(-ring, ring + 1):
                chebyshev = max(abs(dx), abs(dy))
                if chebyshev == 0 or chebyshev >= nearest:
                    continue
                if _placeable(blocked_distance, missing_distance, dem, blocked, x + scale * dx, y + scale * dy, tower_radius, water):
                    nearest = chebyshev
        found_rings[i] = nearest
        if nearest > ring:
            continue
        found = False
        best_x, best_y, best_score, best_d2, best_clear = x, y, 0., 0., 0.
        for dy in range(-nearest, nearest + 1):
            for dx in range(-nearest, nearest + 1):
                cx, cy = x + scale * dx, y + scale * dy
                if not _placeable(blocked_distance, missing_distance, dem, blocked, cx, cy, tower_radius, water):
                    continue
                d2 = float(dx * dx + dy * dy)
                clear = _score_clearance(score_field, cx, cy, tower_radius, width, height)
                score = (1. - prefer) * d2 - prefer * 2. * (clear / scale)
                better = (not found or score < best_score or (score == best_score and d2 < best_d2)
                          or (score == best_score and d2 == best_d2 and clear > best_clear))
                if better:
                    found = True
                    best_x, best_y, best_score, best_d2, best_clear = cx, cy, score, d2, clear
        out_x[i], out_y[i] = best_x, best_y
    return out_x, out_y, found_rings


@njit(inline="always")
def _disk_window(x, y, radius, height, width):
    limit = radius + 32 * np.finfo(np.float64).eps * max(1., abs(x), abs(y), radius)
    return (limit * limit, max(0, math.ceil(y - limit) - 1), min(height, math.floor(y + limit) + 1),
            max(0, math.ceil(x - limit) - 1), min(width, math.floor(x + limit) + 1))


@njit(inline="always")
def _disk_hits_cell(x, y, row, col, limit2):
    dx = x - min(max(x, col), col + 1)
    dy = y - min(max(y, row), row + 1)
    return dx * dx + dy * dy <= limit2


@njit(cache=True, nogil=True)
def tower_flags(dem, blocked, x, y, radius):
    height, width = dem.shape
    limit2, top, bottom, left, right = _disk_window(x, y, radius, height, width)
    outside = not (radius <= x <= width - radius and radius <= y <= height - radius)
    hit, missing = False, not math.isfinite(dem_value(dem, x, y))
    for row in range(top, bottom):
        for col in range(left, right):
            if _disk_hits_cell(x, y, row, col, limit2):
                hit |= blocked[row, col]
                missing |= not math.isfinite(dem[row, col])
    return outside, hit, missing


@njit(cache=True, nogil=True)
def batch_tower_flags(points, dem, blocked, radius, water=None):
    flags = np.empty((len(points), 3), dtype=np.bool_)
    for i, (x, y) in enumerate(points):
        flags[i, 0], flags[i, 1], flags[i, 2] = tower_flags(dem, blocked, x, y, radius)
        flags[i, 1] |= water_setback_hit(water, x, y, radius)
    return flags


@njit(cache=True, nogil=True)
def terrain_extrema(sites, radius, elevations, blocked, slopes, row0, col0):
    """In-bounds centers, one padded slope tile; exclude blocked or missing footprint cells."""
    scores = np.full((len(sites), 2), np.inf)
    for i, (x, y) in enumerate(sites):
        limit2, top, bottom, left, right = _disk_window(x, y, radius, blocked.shape[0], blocked.shape[1])
        low, high, peak = np.inf, -np.inf, 0.
        valid = True
        for row in range(top, bottom):
            for col in range(left, right):
                if _disk_hits_cell(x, y, row, col, limit2):
                    z = elevations[row - row0, col - col0]
                    if blocked[row, col] or not math.isfinite(z):
                        valid = False
                        break
                    low, high = min(low, z), max(high, z)
                    peak = np.maximum(peak, slopes[row - row0, col - col0])
            if not valid:
                break
        if valid:
            scores[i, 0], scores[i, 1] = peak, high - low
    return scores


@njit(cache=True, nogil=True)
def crossing_length(start, end, mask):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.sqrt(dx * dx + dy * dy)
    if length == 0:
        return 0.
    capacity = int(abs(dx)) + int(abs(dy)) + 6
    boundaries = np.empty(capacity)
    boundaries[0], boundaries[1] = 0., 1.
    size = 2
    for axis in range(2):
        delta = end[axis] - start[axis]
        if delta != 0:
            lo, hi = min(start[axis], end[axis]), max(start[axis], end[axis])
            for line in range(math.floor(lo) + 1, math.ceil(hi)):
                boundaries[size] = (line - start[axis]) / delta
                size += 1
    boundaries = np.sort(boundaries[:size])
    total = 0.
    edge_x = dx == 0 and start[0] == math.floor(start[0])
    edge_y = dy == 0 and start[1] == math.floor(start[1])
    for i in range(size - 1):
        left, right = boundaries[i], boundaries[i + 1]
        if left == right:
            continue
        t = (left + right) / 2
        col, row = math.floor(start[0] + t * dx), math.floor(start[1] + t * dy)
        hit = False
        for dc in range(2 if edge_x else 1):
            for dr in range(2 if edge_y else 1):
                rr, cc = row - dr, col - dc
                if 0 <= rr < mask.shape[0] and 0 <= cc < mask.shape[1]:
                    hit |= mask[rr, cc]
        if hit:
            total += right - left
    return total * length


@njit(cache=True, nogil=True)
def disk_terrain_class(terrain, x, y, radius):
    height, width = terrain.shape
    if not (radius <= x <= width - radius and radius <= y <= height - radius):
        return 2
    limit2, top, bottom, left, right = _disk_window(x, y, radius, height, width)
    peak = 0
    for row in range(top, bottom):
        for col in range(left, right):
            if terrain[row, col] > peak and _disk_hits_cell(x, y, row, col, limit2):
                peak = int(terrain[row, col])
    return peak


@njit(cache=True, nogil=True)
def center_terrain_class(terrain, x, y):
    height, width = terrain.shape
    if not (0. <= x <= width and 0. <= y <= height):
        return 2
    row = min(max(int(math.floor(y)), 0), height - 1)
    col = min(max(int(math.floor(x)), 0), width - 1)
    return int(terrain[row, col])


@njit(cache=True, nogil=True)
def _boundary_turn(ax, ay, bx, by, max_turn, turn_limit, prices):
    angle = math.atan2(abs(ax * by - ay * bx), ax * bx + ay * by)
    excess = angle - max_turn if angle - max_turn > 1e-12 else 0.
    return excess, prices[int(angle - turn_limit > TURN_TOL_RAD)]


@njit(cache=True, nogil=True)
def evaluate_route(points, dem, blocked, crossing, radius, max_span, max_turn, terrain, prices, turn_limit, ice_limit, water=None, icing=None, center_terrain=False, check_missing_slope=False,
                   has_start_heading=False, start_hx=0., start_hy=0., has_end_heading=False, end_hx=0., end_hy=0.,
                   start_prices=(0., 0.), end_prices=(0., 0.)):
    count = len(points) - 2
    values = np.zeros(8)
    elevations = np.empty(len(points))
    spans = np.zeros((len(points) - 1, 3))
    classes = np.empty(count, np.int64)
    investment = 0.
    tower_hits = np.zeros(count, dtype=np.bool_)
    for i in range(len(points)):
        elevations[i] = dem_value(dem, points[i, 0], points[i, 1])
        if i == 0 or i == len(points) - 1:
            values[3] += not math.isfinite(elevations[i])
        else:
            outside, hit, missing = tower_flags(dem, blocked, points[i, 0], points[i, 1], radius)
            hit |= water_setback_hit(water, points[i, 0], points[i, 1], radius)
            values[1] += outside
            values[2] += hit
            if outside or missing:
                classes[i - 1] = 2
            elif center_terrain and check_missing_slope and disk_terrain_class(terrain, points[i, 0], points[i, 1], radius) == 2:
                classes[i - 1] = 2
            elif center_terrain:
                classes[i - 1] = center_terrain_class(terrain, points[i, 0], points[i, 1])
            else:
                classes[i - 1] = disk_terrain_class(terrain, points[i, 0], points[i, 1], radius)
            values[3] += missing or classes[i - 1] == 2
            tower_hits[i - 1] = hit
    for i in range(1, len(points) - 1):
        for j in range(i + 1, len(points) - 1):
            delta = points[i] - points[j]
            overlap = 2 * radius - math.sqrt(delta[0]**2 + delta[1]**2)
            if overlap > DISTANCE_TOL_M:
                values[4] += overlap
    for i in range(len(points) - 1):
        delta = points[i + 1] - points[i]
        distance = math.sqrt(delta[0]**2 + delta[1]**2)
        spatial = math.hypot(distance, elevations[i + 1] - elevations[i])
        values[0] += distance == 0
        if distance - max_span > DISTANCE_TOL_M:
            values[5] += distance - max_span
        spans[i, 0], spans[i, 1] = distance, spatial
        if distance > 0 and (0 <= points[i, 0] <= dem.shape[1] and 0 <= points[i, 1] <= dem.shape[0]
                            and 0 <= points[i + 1, 0] <= dem.shape[1] and 0 <= points[i + 1, 1] <= dem.shape[0]):
            spans[i, 2] = spatial * crossing_length(points[i], points[i + 1], crossing) / distance
        if i:
            previous = points[i] - points[i - 1]
            previous_length = spans[i - 1, 0]
            a = previous / max(previous_length, np.finfo(np.float64).tiny)
            b = delta / max(distance, np.finfo(np.float64).tiny)
            # A zero span is invalid geometry; signed zero must not add a pi turn.
            angle = 0. if distance == 0 or previous_length == 0 else math.atan2(
                abs(a[0] * b[1] - a[1] * b[0]), a[0] * b[0] + a[1] * b[1])
            if classes[i - 1] == 2 or not math.isfinite(elevations[i]):
                investment = math.inf
            else:
                tower_type = 2 * classes[i - 1] + int(angle - turn_limit > TURN_TOL_RAD)
                if icing is None:
                    multiplier = 2. if elevations[i] > ice_limit else 1.
                else:
                    thresholds, rates, regions = icing
                    region = regions[i - 1]
                    band = (np.searchsorted(thresholds[region], elevations[i], side="right")
                            if region < len(thresholds) else UNCLASSIFIED_BAND)
                    multiplier = rates[tower_type, band]
                investment += prices[tower_type] * multiplier
            if angle - max_turn > 1e-12:
                values[6] += angle - max_turn
    if has_start_heading and spans[0, 0] > 0:
        d0 = points[1] - points[0]
        excess, amount = _boundary_turn(start_hx, start_hy, d0[0] / spans[0, 0], d0[1] / spans[0, 0],
                                        max_turn, turn_limit, start_prices)
        values[6] += excess
        investment += amount
    if has_end_heading and spans[len(spans) - 1, 0] > 0:
        dn = points[len(points) - 1] - points[len(points) - 2]
        ln = spans[len(spans) - 1, 0]
        excess, amount = _boundary_turn(dn[0] / ln, dn[1] / ln, end_hx, end_hy, max_turn, turn_limit, end_prices)
        values[6] += excess
        investment += amount
    objectives = np.array([investment, spans[:, 1].sum(), spans[:, 2].sum()])
    for i in range(len(objectives)):
        if not math.isfinite(objectives[i]):
            objectives[i] = math.inf
    return objectives, values, elevations, spans, tower_hits


@njit(cache=True)
def _route_icing(icing, index):
    if icing is not None:
        return icing[0], icing[1], icing[2][index]
    return None


@njit(cache=True, nogil=True, parallel=True)
def evaluate_routes_compact(towers, counts, start, end, dem, blocked, crossing,
                            radius, max_span, max_turn, terrain, prices, turn_limit, ice_limit, water=None, icing=None, center_terrain=False, check_missing_slope=False,
                            has_start_heading=False, start_hx=0., start_hy=0., has_end_heading=False, end_hx=0., end_hy=0.,
                            start_prices=(0., 0.), end_prices=(0., 0.)):
    """Evaluate packed variable-length routes in parallel without reports."""
    objectives = np.empty((len(towers), 3), dtype=np.float64)
    values = np.empty((len(towers), 8), dtype=np.float64)
    for index in prange(len(towers)):
        count = counts[index]
        points = np.empty((count + 2, 2), dtype=np.float64)
        points[0] = start
        for tower in range(count):
            points[tower + 1] = towers[index, tower]
        points[count + 1] = end
        tower_icing = _route_icing(icing, index)
        objective, violation, _, _, _ = evaluate_route(
            points, dem, blocked, crossing, radius, max_span, max_turn, terrain, prices, turn_limit, ice_limit, water, tower_icing, center_terrain, check_missing_slope,
            has_start_heading, start_hx, start_hy, has_end_heading, end_hx, end_hy, start_prices, end_prices)
        objectives[index] = objective
        values[index] = violation
    return objectives, values
