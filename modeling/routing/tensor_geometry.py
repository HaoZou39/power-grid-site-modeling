"""Exact float64 grid operations in bounded tensor work tiles."""

import math

import torch

from .device_memory import require_workspace
from .geometry import DISTANCE_TOL_M

GRID_ITEM_BYTES = 160
PAIR_BYTES = 64


def sample_dem(dem, points):
    height, width = dem.shape
    valid = torch.isfinite(points).all(-1) & (points >= 0).all(-1)
    valid &= (points[..., 0] <= width) & (points[..., 1] <= height)
    xy = (points - .5).clamp_min(0).minimum(points.new_tensor([width - 1, height - 1]))
    col, row = xy.long().unbind(-1)
    right, bottom = (col + 1).clamp_max(width - 1), (row + 1).clamp_max(height - 1)
    fx, fy = (xy - xy.long()).unbind(-1)
    samples = torch.stack((dem[row, col], dem[row, right], dem[bottom, col], dem[bottom, right]), -1).double()
    weights = torch.stack(((1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy), -1)
    anchor = samples[..., :1]
    values = anchor[..., 0] + (torch.where(weights > 0, samples - anchor, 0) * weights).sum(-1)
    return torch.where(valid, values, torch.nan)


# A unit square lies within √1/2 of its center. The extra 0.05 covers float32 distance-field rounding.
SQUARE_CENTER_SLACK = 0.7071067811865476 + 0.05


def boxes_meet_zones(lo, hi, bounds, workspace_bytes):
    """Closed AABB intersections for points or spans, tiled over both inputs."""
    shape = lo.shape[:-1]
    lo, hi = lo.reshape(-1, 2), hi.reshape(-1, 2)
    result = torch.zeros(len(lo), dtype=torch.bool, device=lo.device)
    if not len(bounds):
        return result.reshape(shape)
    pairs = max(1, workspace_bytes // 8)
    step = max(1, pairs // len(bounds))
    for begin in range(0, len(lo), step):
        lower, upper = lo[begin:begin + step], hi[begin:begin + step]
        accepted = result[begin:begin + step]
        for zones in bounds.split(max(1, pairs // len(lower))):
            accepted |= ((upper[:, None, 0] >= zones[:, 0]) & (lower[:, None, 0] <= zones[:, 2])
                         & (upper[:, None, 1] >= zones[:, 1]) & (lower[:, None, 1] <= zones[:, 3])).any(1)
    return result.reshape(shape)


def _distance_bounds(field, points):
    if field.ndim == 0:
        clear = torch.full((len(points),), float(field), device=points.device, dtype=torch.float64)
        return clear, clear.clone(), torch.ones(len(points), device=points.device, dtype=torch.bool)
    height, width = field.shape
    x, y = points[:, 0], points[:, 1]
    row0 = (y - 0.5).floor().long()
    col0 = (x - 0.5).floor().long()
    lower = torch.full((len(points),), -torch.inf, device=points.device, dtype=torch.float64)
    upper = torch.full((len(points),), torch.inf, device=points.device, dtype=torch.float64)
    found = torch.zeros(len(points), device=points.device, dtype=torch.bool)
    for dr in (0, 1):
        for dc in (0, 1):
            row, col = row0 + dr, col0 + dc
            inside = (row >= 0) & (row < height) & (col >= 0) & (col < width)
            rr, cc = row.clamp(0, height - 1), col.clamp(0, width - 1)
            gap = torch.hypot((cc.double() + 0.5) - x, (rr.double() + 0.5) - y)
            slack = gap + SQUARE_CENTER_SLACK
            center = field[rr, cc].double()
            lower = torch.where(inside, torch.maximum(lower, center - slack), lower)
            upper = torch.where(inside, torch.minimum(upper, center + slack), upper)
            found |= inside
    return lower, upper, found


def clearance_miss(field, points, limit):
    """True when the disk of radius limit cannot reach a True cell of the distance field."""
    lower, _, known = _distance_bounds(field, points)
    return known & (lower > limit)


def tower_flags(dem, blocked, points, radius, workspace_bytes, blocked_distance=None, missing_distance=None):
    if blocked_distance is None or missing_distance is None:
        return _tower_flags_window(dem, blocked, points, radius, workspace_bytes)
    height, width = dem.shape
    outside = ((points < radius) | (points > points.new_tensor([width, height]) - radius)).any(-1)
    scale = points.abs().amax(-1).clamp_min(max(1., radius))
    limit = radius + 32 * torch.finfo(points.dtype).eps * scale
    # Stay outside the same squared-distance band that marks a point for an exact recheck.
    band = 128 * torch.finfo(points.dtype).eps * scale * max(1., radius)
    clearance = band / (2 * limit.clamp_min(1e-6)) + 1e-6
    boundary = (points - radius).abs().amin(-1) < 1e-8
    boundary |= (points - points.new_tensor([width, height]) + radius).abs().amin(-1) < 1e-8
    blocked_lower, blocked_upper, blocked_known = _distance_bounds(blocked_distance, points)
    missing_lower, missing_upper, missing_known = _distance_bounds(missing_distance, points)
    sure_hit = blocked_known & (blocked_upper <= limit - clearance)
    sure_clear = blocked_known & (blocked_lower > limit + clearance)
    sure_missing = missing_known & (missing_upper <= limit - clearance)
    sure_present = missing_known & (missing_lower > limit + clearance)
    ambiguous = ~(sure_hit | sure_clear) | ~(sure_missing | sure_present) | boundary
    hit = sure_hit
    missing = ~torch.isfinite(sample_dem(dem, points)) | sure_missing
    # A farther cell can lie on the radius after a closer cell has already decided the disk.
    near = torch.zeros(len(points), dtype=torch.bool, device=points.device)
    if bool(ambiguous.any()):
        chosen = ambiguous.nonzero().flatten()
        outside_a, hit_a, missing_a, near_a = _tower_flags_window(
            dem, blocked, points[chosen], radius, workspace_bytes)
        outside[chosen], hit[chosen], missing[chosen], near[chosen] = outside_a, hit_a, missing_a, near_a
    return outside, hit, missing, near


def _disk_cells(points, radius, workspace_bytes, shape):
    height, width = shape
    side = 2 * math.ceil(radius) + 5
    offset = math.ceil(radius) + 2
    limit = radius + 32 * torch.finfo(points.dtype).eps * points.abs().amax(-1).clamp_min(max(1., radius))
    centers = points.floor().long()
    cells_per_tile = max(1, workspace_bytes // max(1, len(points)) // GRID_ITEM_BYTES)
    for start in range(0, side * side, cells_per_tile):
        ids = torch.arange(start, min(start + cells_per_tile, side * side), device=points.device)
        cols = centers[:, 0, None] + ids[None, :] % side - offset
        rows = centers[:, 1, None] + ids[None, :] // side - offset
        dx = points[:, 0, None] - points[:, 0, None].maximum(cols).minimum(cols + 1)
        dy = points[:, 1, None] - points[:, 1, None].maximum(rows).minimum(rows + 1)
        squared = dx.square() + dy.square()
        in_circle = squared <= limit[:, None].square()
        valid = (cols >= 0) & (cols < width) & (rows >= 0) & (rows < height)
        rr, cc = rows.clamp(0, height - 1), cols.clamp(0, width - 1)
        covered = in_circle & valid
        margin = 128 * torch.finfo(points.dtype).eps * points.abs().amax(-1).clamp_min(max(1., radius)) * max(1., radius)
        boundary = ((squared - limit[:, None].square()).abs() <= margin[:, None]) & valid
        yield rr, cc, covered, boundary


def disk_terrain_classes(terrain, points, radius, workspace_bytes):
    peak = torch.zeros(len(points), dtype=terrain.dtype, device=points.device)
    near = torch.zeros_like(peak, dtype=torch.bool)
    if len(points):
        for rr, cc, covered, boundary in _disk_cells(points, radius, workspace_bytes, terrain.shape):
            classes = terrain[rr, cc]
            peak = torch.maximum(peak, torch.where(covered, classes, 0).amax(-1))
            near |= (boundary & (classes != 0)).any(-1)
    return peak, near


def center_terrain_classes(terrain, points):
    if not len(points):
        return (torch.zeros(0, dtype=terrain.dtype, device=points.device),
                torch.zeros(0, dtype=torch.bool, device=points.device))
    height, width = terrain.shape
    x, y = points[:, 0], points[:, 1]
    inside = (x >= 0) & (x <= width) & (y >= 0) & (y <= height)
    col = x.floor().long().clamp(0, width - 1)
    row = y.floor().long().clamp(0, height - 1)
    classes = torch.where(inside, terrain[row, col], 2)
    eps = 128 * torch.finfo(points.dtype).eps * points.abs().amax(-1).clamp_min(1.)
    near_x = (x - x.round()).abs() <= eps
    near_y = (y - y.round()).abs() <= eps
    near = torch.zeros(len(points), dtype=torch.bool, device=points.device)
    if bool((inside & (near_x | near_y)).any()):
        alt_col = torch.where(x >= x.round(), (x.round().long() - 1).clamp(0, width - 1), x.round().long().clamp(0, width - 1))
        alt_row = torch.where(y >= y.round(), (y.round().long() - 1).clamp(0, height - 1), y.round().long().clamp(0, height - 1))
        diff_x = near_x & (terrain[row, alt_col] != classes)
        diff_y = near_y & (terrain[alt_row, col] != classes)
        diff_xy = near_x & near_y & (terrain[alt_row, alt_col] != classes)
        near = inside & (diff_x | diff_y | diff_xy)
    return classes, near


def _tower_flags_window(dem, blocked, points, radius, workspace_bytes):
    height, width = dem.shape
    outside = ((points < radius) | (points > points.new_tensor([width, height]) - radius)).any(-1)
    hit = torch.zeros(len(points), dtype=torch.bool, device=points.device)
    missing = ~torch.isfinite(sample_dem(dem, points))
    near = torch.zeros_like(hit)
    for rr, cc, covered, boundary in _disk_cells(points, radius, workspace_bytes, dem.shape):
        hit |= (covered & blocked[rr, cc]).any(-1)
        missing |= (covered & ~torch.isfinite(dem[rr, cc])).any(-1)
        sensitive = blocked[rr, cc] | ~torch.isfinite(dem[rr, cc])
        near |= (boundary & sensitive).any(-1)
    near |= (points - radius).abs().amin(-1) < 1e-8
    near |= (points - points.new_tensor([width, height]) + radius).abs().amin(-1) < 1e-8
    return outside, hit, missing, near


def tower_overlaps(xy, counts, tower_valid, tower_columns, radius, active_width, pair_step, workspace_bytes):
    """Tile independent routes without changing the summation order within any route."""
    k = xy.shape[1]
    total = xy.new_zeros(len(xy))
    near = torch.zeros(len(xy), device=xy.device, dtype=torch.bool)
    per_row = k * min(pair_step, k) * PAIR_BYTES
    row_step = max(1, workspace_bytes // max(1, per_row))
    for start in range(0, len(xy), row_step):
        rows = slice(start, start + row_step)
        for begin in range(0, active_width, pair_step):
            stop = min(begin + pair_step, k)
            active_stop = min(stop, active_width)
            dist = torch.linalg.vector_norm(xy[rows, :, None] - xy[rows, None, begin:active_stop], dim=-1)
            cols = torch.arange(begin, active_stop, device=xy.device)
            valid = tower_valid[rows, :, None] & (cols[None, None, :] < counts[rows, None, None])
            valid &= tower_columns[None, :, None] < cols[None, None, :]
            overlap = 2 * radius - dist
            contribution = torch.where(valid & (overlap > DISTANCE_TOL_M), overlap, 0)
            contribution = torch.nn.functional.pad(contribution, (0, stop - active_stop))
            total[rows] += contribution.sum((1, 2))
            near[rows] |= (valid & ((overlap - DISTANCE_TOL_M).abs() <= 128 * torch.finfo(xy.dtype).eps * dist.clamp_min(1))).any((1, 2))
    return total, near


def _crossing_fractions(a, d, lower, n, mask, width_x, width_y):
    height, width = mask.shape
    pieces = [a.new_zeros((len(a), 1)), a.new_ones((len(a), 1))]
    for axis, size in enumerate((width_x, width_y)):
        k = torch.arange(size, device=a.device)[None, :]
        lines = lower[:, axis, None].floor() + 1 + k
        t = (lines - a[:, axis, None]) / torch.where(d[:, axis, None] != 0, d[:, axis, None], 1)
        pieces.append(torch.where(k < n[:, axis, None], t, torch.inf))
    boundaries = torch.cat(pieces, 1).sort(dim=1).values
    left, right = boundaries[:, :-1], boundaries[:, 1:]
    valid = (left >= 0) & (right <= 1) & (right > left)
    t = torch.where(valid, (left + right) / 2, 0)
    points = a[:, None] + t[..., None] * d[:, None]
    cols, rows = points.floor().long().unbind(-1)
    hit = torch.zeros_like(valid)
    for dc, dr in ((0, 0), (1, 0), (0, 1), (1, 1)):
        on_edge = torch.ones(len(a), device=a.device, dtype=torch.bool)
        if dc:
            on_edge &= (d[:, 0] == 0) & (a[:, 0] == a[:, 0].floor())
        if dr:
            on_edge &= (d[:, 1] == 0) & (a[:, 1] == a[:, 1].floor())
        if (dc or dr) and a.device.type == "cpu" and not bool(on_edge.any()):
            continue
        rr, cc = rows - dr, cols - dc
        inside = (rr >= 0) & (rr < height) & (cc >= 0) & (cc < width)
        hit |= inside & on_edge[:, None] & mask[rr.clamp(0, height - 1), cc.clamp(0, width - 1)]
    return torch.where(valid & hit, right - left, 0)


def crossing_lengths(starts, ends, mask, workspace_bytes, tile_bytes=None, gpu_memory_budget_mib=None):
    result = starts.new_zeros(len(starts))
    if not len(starts):
        return result
    delta = ends - starts
    lo, hi = starts.minimum(ends), starts.maximum(ends)
    counts = (hi.ceil() - lo.floor() - 1).clamp_min(0).long()
    counts = torch.where(delta != 0, counts, 0)
    width_x, width_y = counts.amax(0).tolist()
    events = width_x + width_y + 2
    row_bytes = events * GRID_ITEM_BYTES
    batch_size = min(len(starts), max(1, workspace_bytes // row_bytes))
    tile = batch_size if tile_bytes is None else max(1, tile_bytes // row_bytes)
    if tile < batch_size:
        # CUDA can change the summation order with the row count and alignment.
        # Keep the original reduction shape, tiling only the larger geometry intermediates.
        stored = batch_size * (events - 1) * starts.element_size()
        available = require_workspace(starts.device, stored + row_bytes, gpu_memory_budget_mib)
        if available is not None:
            tile = min(tile, max(1, (available - stored) // 4 // row_bytes))

    def fractions(rows):
        return _crossing_fractions(starts[rows], delta[rows], lo[rows], counts[rows], mask, width_x, width_y)

    for begin in range(0, len(starts), batch_size):
        stop = min(begin + batch_size, len(starts))
        if tile >= stop - begin:
            amounts = fractions(slice(begin, stop)).sum(1)
        else:
            parts = starts.new_empty((stop - begin, events - 1))
            for start in range(begin, stop, tile):
                parts[start - begin:start - begin + tile] = fractions(slice(start, min(stop, start + tile)))
            amounts = parts.sum(1)
            del parts
        result[begin:stop] = amounts * torch.linalg.vector_norm(delta[begin:stop], dim=1)
    return result


def crossing_lengths_reusing_spans(starts, ends, mask, workspace_bytes):
    """Evaluate each bit-identical directed span once within the current batch."""
    if len(starts) < 2:
        return crossing_lengths(starts, ends, mask, workspace_bytes)
    keys = torch.cat((starts, ends), dim=1).view(torch.int64)
    unique_keys, inverse = torch.unique(keys, dim=0, return_inverse=True)
    if len(unique_keys) == len(keys):
        return crossing_lengths(starts, ends, mask, workspace_bytes)
    coordinates = unique_keys.view(starts.dtype)
    values = crossing_lengths(coordinates[:, :2].contiguous(), coordinates[:, 2:].contiguous(), mask, workspace_bytes)
    return values[inverse]
