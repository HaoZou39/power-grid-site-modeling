"""Certify a full-domain cut using an outer cover of all possible tower locations."""

from dataclasses import replace
import math

import numpy as np
from scipy.spatial import cKDTree

from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from .landing_grid import candidates, representatives, screen
from .strict_seed import SearchBudgetExhausted


def _partition(grid, samples, reverse, check):
    """Sampled connectivity only chooses a partition. Neither labels nor samples exclude any cell."""
    p = grid.p
    ends = (p.end, p.start) if reverse else (p.start, p.end)
    nodes = np.vstack((*ends, samples))
    wall = grid.interior(check)
    seen = np.zeros(len(nodes), bool)
    seen[0] = True
    frontier = np.array([0])
    count = 0
    while len(frontier):
        other = np.flatnonzero(~seen)
        for u, v in candidates(nodes[frontier], nodes[other], p.constraints.max_span_m, grid.limits, check):
            count += len(u)
            if count > grid.limits.max_graph_pairs:
                raise SearchBudgetExhausted("graph_pairs")
            i, j = frontier[u], other[v]
            keep = ~seen[j] & ((i == 0) | (j == 1) |
                                (np.linalg.norm(nodes[i] - nodes[j], axis=1) >= 2 * p.constraints.tower_radius_m))
            i, j = i[keep], j[keep]
            seen[j[screen(nodes[i], nodes[j], wall)]] = True
            if seen[1]:
                return None
        frontier = other[seen[other]]
    return seen[2:]


def _radius(step):
    return step / math.sqrt(2) + 1e-5


def _reduced(p, step):
    # A disk shrunk by the half-diagonal fits inside any actual tower disk in the square.
    r = _radius(step)
    c = replace(p.constraints, tower_radius_m=p.constraints.tower_radius_m - r)
    return CompiledRouteEvaluator(replace(p, constraints=c, highrise_clearance_m=p.highrise_clearance_m - r))


def _outer_cells(grid, step, check):
    p = grid.p
    cols, rows = math.ceil(p.frame.width / step), math.ceil(p.frame.height / step)
    if cols * rows > grid.limits.max_grid_cells:
        raise SearchBudgetExhausted("grid_cells")
    relaxed = _reduced(p, step)
    blocks = []
    for start in range(0, cols * rows, 8192):
        check()
        ids = np.arange(start, min(start + 8192, cols * rows))
        xy = (np.column_stack((ids // rows, ids % rows)) + .5) * step
        blocks.append(xy[relaxed.towers_allowed(xy)])
    return np.vstack(blocks)


def _remaining(grid, blocks, step, check):
    # Each row holds both centers and two flags for the fixed endpoints.
    relaxed = _reduced(grid.p, step)
    reach = grid.p.constraints.max_span_m + 2 * _radius(step)
    keep = []
    count = 0
    for block in blocks:
        for i in range(0, len(block), 4096):
            check()
            m = block[i:i + 4096]
            m = m[np.linalg.norm(m[:, :2] - m[:, 2:4], axis=1) <= reach]
            if not len(m):
                continue
            pts, idx = np.unique(m[:, :4].reshape(-1, 2), axis=0, return_inverse=True)
            possible = relaxed.towers_allowed(pts)[idx.reshape(-1, 2)] | (m[:, 4:] > 0)
            m = m[possible.all(axis=1)]
            # Segment interpolation moves by at most the larger endpoint displacement.
            # Ignore manual crossings and parallel-line checks here, neither can certify this cut.
            m = m[~relaxed.problem.building_cluster_index.span_hits(m[:, :2], m[:, 2:4])]
            count += len(m)
            if count > grid.limits.max_grid_cells // 16:
                return None
            if len(m):
                keep.append(m)
    return np.vstack(keep) if keep else np.empty((0, 6))


def _initial_pairs(grid, a, b, step, check):
    mask = grid.interior(check, _radius(step))
    reach = grid.p.constraints.max_span_m + 2 * _radius(step)
    for i, j in candidates(a, b, reach, grid.limits, check):
        ok = screen(a[i], b[j], mask)
        if ok.any():
            yield np.column_stack((a[i[ok]], b[j[ok]], i[ok] == 0, j[ok] == 0))


def _children(pairs, step):
    # Split each movable endpoint in four. Never move or duplicate a fixed endpoint.
    shifts = np.array([[-1, -1], [-1, 1], [1, -1], [1, 1]]) * (step / 2)
    for i, left in enumerate(shifts):
        for j, right in enumerate(shifts):
            batch = pairs[((pairs[:, 4] == 0) | (i == 0)) & ((pairs[:, 5] == 0) | (j == 0))].copy()
            batch[:, :2] += left * (1 - batch[:, 4:5])
            batch[:, 2:4] += right * (1 - batch[:, 5:])
            yield batch


def certify_cut(grid, extra, info, check):
    p = grid.p
    step = extra.cover_step_m
    # A missing DEM interpolation neighbor at the center must not exclude a valid shifted disk.
    if (p.constraints.tower_radius_m <= _radius(step) + math.sqrt(2) or
            p.highrise_clearance_m <= _radius(step)):
        return None
    samples = representatives(grid.points(check), extra.partition_step_m)
    wall = grid.interior(check)

    def exits(endpoint):
        check()
        near = samples[np.linalg.norm(samples - endpoint, axis=1) <= p.constraints.max_span_m]
        if not len(near):
            return 0
        return int(screen(np.broadcast_to(endpoint, near.shape), near, wall).sum())

    counts = info["sampled_exits"] = dict(start=exits(p.start), end=exits(p.end))
    attempts = info["partitions"] = []
    checked = info["checked_from"] = []
    xy = None
    for which in sorted(counts, key=counts.get):
        reverse = which == "end"
        checked.append(which)
        side = _partition(grid, samples, reverse, check)
        if side is None:
            return None
        if xy is None:
            xy = _outer_cells(grid, step, check)
            check()
            dist, indices = cKDTree(samples).query(xy)
        labels = side[indices] if len(samples) else np.zeros(len(xy), bool)
        local = labels & (dist <= extra.partition_step_m * math.sqrt(2))
        for seen in ([local] if np.array_equal(local, labels) else [local, labels]):
            # Always certify and report in the user's original direction.
            reason = _verify_cut(grid, xy, ~seen if reverse else seen, step, attempts, check)
            if reason:
                return reason
    return None


def _verify_cut(grid, xy, left, step, attempts, check):
    p = grid.p
    a = np.vstack((p.start, xy[left]))
    b = np.vstack((p.end, xy[~left]))
    row = dict(start_cells=len(a) - 1, end_cells=len(b) - 1, levels=[])
    attempts.append(row)
    size = step
    blocks = _initial_pairs(grid, a, b, size, check)
    while size > 1e-5:
        pairs = _remaining(grid, blocks, size, check)
        check()
        if pairs is None:
            row["budget"] = "cell_pairs"
            break
        row["levels"].append(dict(step_m=size, remaining=len(pairs)))
        if not len(pairs):
            if len(a) == 1:
                return "start_span"
            if len(b) == 1:
                return "end_span"
            return "tower_cut"
        size /= 2
        blocks = _children(pairs, size)
    return None
