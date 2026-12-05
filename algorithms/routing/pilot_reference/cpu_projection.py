"""Exact first-ring repair of CPU seed towers near vector exclusions."""

import math

import numpy as np


def _clearances(state, xy):
    problem = state.problem
    x, y = xy.T
    edge = np.minimum(np.minimum(x, y), np.minimum(problem.frame.width - x, problem.frame.height - y))
    field = state.clearance_field()
    if field is not None:
        rows = np.clip(np.floor(y).astype(np.int64), 0, problem.frame.height - 1)
        cols = np.clip(np.floor(x).astype(np.int64), 0, problem.frame.width - 1)
        edge = np.minimum(edge, field[rows, cols])
    radius = problem.constraints.tower_radius_m
    return problem.zone_index.limit_clearances(xy, edge - radius, radius, state.projection_workspace)


def _winners(state, candidates, legal, distance2, prefer):
    # At zero bias only the nearest legal offsets can win the clearance tie.
    if prefer == 0.:
        nearest = np.where(legal, distance2, np.inf).min(axis=1, keepdims=True)
        legal = legal & (distance2 == nearest)
    clear = np.zeros(legal.shape)
    clear[legal] = _clearances(state, candidates[legal]) / state.scale
    score = np.where(legal, (1 - prefer) * distance2 - prefer * 2 * clear, np.inf)
    best = legal & (score == score.min(axis=1, keepdims=True))
    best &= distance2 == np.where(best, distance2, np.inf).min(axis=1, keepdims=True)
    best &= clear == np.where(best, clear, -np.inf).max(axis=1, keepdims=True)
    return candidates[np.arange(len(legal)), best.argmax(axis=1)]


def project_blocked_towers(state, points, radius, prefer):
    limit = max(1, math.ceil(radius / state.scale))
    capacity = max(8, state.projection_workspace // 128)
    if 8 * limit > capacity:
        return np.array([state._project(point, radius, prefer) for point in points])
    result = points.copy()
    pending = np.arange(len(points))
    state.adapter.node_checks += len(points)
    for ring in range(1, limit + 1):
        offsets = np.array([(dx, dy) for dy in range(-ring, ring + 1)
                            for dx in (range(-ring, ring + 1) if abs(dy) == ring else (-ring, ring))], dtype=float)
        distance2 = np.square(offsets).sum(axis=1)
        step = max(1, capacity // len(offsets))
        found = np.zeros(len(pending), dtype=bool)
        for begin in range(0, len(pending), step):
            state.checkpoint()
            ids = pending[begin:begin + step]
            candidates = points[ids, None] + state.scale * offsets
            legal = state.evaluator.towers_allowed(candidates.reshape(-1, 2)).reshape(len(ids), -1)
            state.adapter.node_checks += legal.size
            hit = legal.any(axis=1)
            found[begin:begin + step] = hit
            if hit.any():
                result[ids[hit]] = _winners(state, candidates[hit], legal[hit], distance2, prefer)
        pending = pending[~found]
        if not len(pending):
            break
    return result
