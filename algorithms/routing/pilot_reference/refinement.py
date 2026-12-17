"""PILOT shortening, angle smoothing, collinear straightening and variable-neighborhood refinement."""

import math

import numpy as np

from modeling.routing.geometry import DISTANCE_TOL_M, turn_angles
from modeling.routing.pricing import TURN_TOL_RAD
from .runtime import dedup_path

_SLIDE_OFFSETS = (1, -1, 2, -2, 3, -3)


def shorten(current, state, window):
    path = state.adapter.path(current.route)
    best = current
    if len(path) <= 3:
        return best
    for index in range(1, len(path) - 1):
        if not window.remaining:
            break
        state.checkpoint()
        if not state.evaluator.span_allowed(path[index - 1], path[index + 1]):
            continue
        points = np.delete(path, index, axis=0)
        candidate = state.score(state.adapter.route(points), window)
        if candidate is None:
            break
        state.mark(candidate, "shorten")
        state.count("shorten_evaluations")
        if state.better(best, candidate, target=1, margin=state.core.shorten_margin * state.scale):
            best = candidate
            state.count("shorten_accepts")
    return best


def smooth(current, state, window):
    path = state.adapter.path(current.route)
    if len(path) <= 2:
        return current
    if len(path) <= 3:
        indices = [1]
    else:
        normalized = path / state.scale
        first, second = normalized[1:-1] - normalized[:-2], normalized[2:] - normalized[1:-1]
        denominator = np.linalg.norm(first, axis=1) * np.linalg.norm(second, axis=1) + 1e-8
        angles = np.arccos(np.clip(np.sum(first * second, axis=1) / denominator, -1., 1.))
        indices = (1 + np.argsort(-angles)).tolist()[:min(state.core.smooth_max_points, len(angles))]
    best = current
    for index in indices:
        previous, center, following = path[index - 1], path[index], path[index + 1]
        for proposal in (previous + state.core.smooth_previous_fraction * (center - previous),
                         center + state.core.smooth_next_fraction * (following - center)):
            if not window.remaining:
                return best
            state.checkpoint()
            radius = state.neighborhood_radius(path, index)
            projection = max(state.core.projection_min_radius, round(radius / state.scale)) * state.scale
            moved = state.project(proposal, projection, prefer_clearance=state.core.smooth_clearance_bias)
            points = path.copy()
            points[index] = moved
            points = dedup_path(points)
            if len(points) < 2 or not state.valid_path(points):
                continue
            candidate = state.score(state.adapter.route(points), window)
            if candidate is None:
                return best
            state.mark(candidate, "smooth")
            state.count("smooth_evaluations")
            if state.better(best, candidate):
                best = candidate
                state.count("smooth_accepts")
    return best


def _place_on_chord(origin, unit, s0, s_min, s_max, projection, slide_step, state):
    target = origin + s0 * unit
    if state.evaluator.tower_allowed(target):
        return target
    for k in _SLIDE_OFFSETS:
        s = min(s_max, max(s_min, s0 + k * slide_step))
        trial = origin + s * unit
        if state.evaluator.tower_allowed(trial):
            return trial
    return state.project(target, projection, prefer_clearance=0.0)


def straighten(current, state, window):
    path = state.adapter.path(current.route)
    if len(path) <= 2 or not window.remaining:
        return current
    angles = turn_angles(path)
    limit_rad = math.radians(state.problem.tower_pricing.straight_turn_limit_deg) + TURN_TOL_RAD
    is_turn = angles > limit_rad
    if not bool(is_turn.any()):
        return current
    max_span = float(state.problem.constraints.max_span_m)
    slide_step = max(float(state.scale), float(state.problem.constraints.tower_radius_m))
    best = current
    seen_anchors = []
    # Anchor-chord runs align consecutive soft bends between true corners in one step.
    for corner_deg in state.core.straighten_corner_angles_deg:
        if not window.remaining:
            return best
        corner_rad = math.radians(corner_deg)
        anchors = [0, *(i + 1 for i, a in enumerate(angles) if a > corner_rad), len(path) - 1]
        key = tuple(anchors)
        if key in seen_anchors:
            continue
        seen_anchors.append(key)
        points = path.copy()
        moved_any = False
        chain_proj = state.core.sanitize_radius * state.scale
        for a, b in zip(anchors[:-1], anchors[1:]):
            m = b - a
            if m < 2 or not bool(is_turn[a:b - 1].any()):
                continue
            chord = path[b] - path[a]
            length = float(np.linalg.norm(chord))
            if length <= DISTANCE_TOL_M or length > m * max_span + DISTANCE_TOL_M:
                continue
            unit = chord / length
            span = length / m
            margin = min(0.35 * span, max(0.0, 0.5 * (max_span - span)))
            for v in range(a + 1, b):
                s0 = ((v - a) / m) * length
                s_min = max(DISTANCE_TOL_M, s0 - margin)
                s_max = min(length - DISTANCE_TOL_M, s0 + margin)
                points[v] = _place_on_chord(path[a], unit, s0, s_min, s_max, chain_proj, slide_step, state)
                moved_any = True
        if not moved_any:
            continue
        state.checkpoint()
        points = dedup_path(points)
        if len(points) < 2 or int((turn_angles(points) > limit_rad).sum()) >= int(is_turn.sum()) or not state.valid_path(points):
            continue
        candidate = state.score(state.adapter.route(points), window)
        if candidate is None:
            return best
        state.mark(candidate, "straighten")
        state.count("straighten_evaluations")
        if state.better(best, candidate):
            best = candidate
            state.count("straighten_accepts")

    # Single-tower orthogonal projections prioritize the smallest excess turn angles first.
    sort_key = np.where(is_turn, angles, np.inf)
    order = np.argsort(sort_key, kind="stable")[:min(int(is_turn.sum()), state.core.straighten_max_points)]
    for tower_idx in order:
        if not window.remaining:
            return best
        index = int(tower_idx) + 1
        previous, center, following = path[index - 1], path[index], path[index + 1]
        chord = following - previous
        length = float(np.linalg.norm(chord))
        s_lo = max(0.05 * length, length - max_span)
        s_hi = min(0.95 * length, max_span)
        if length <= DISTANCE_TOL_M or s_lo > s_hi:
            continue
        state.checkpoint()
        unit = chord / length
        s0 = float(np.clip(np.dot(center - previous, unit), s_lo, s_hi))
        radius = state.neighborhood_radius(path, index)
        projection = max(state.core.projection_min_radius, round(radius / state.scale)) * state.scale
        moved = _place_on_chord(previous, unit, s0, s_lo, s_hi, projection, slide_step, state)
        points = path.copy()
        points[index] = moved
        points = dedup_path(points)
        if len(points) < 2 or int((turn_angles(points) > limit_rad).sum()) >= int(is_turn.sum()) or not state.valid_path(points):
            continue
        candidate = state.score(state.adapter.route(points), window)
        if candidate is None:
            return best
        state.mark(candidate, "straighten")
        state.count("straighten_evaluations")
        if state.better(best, candidate):
            best = candidate
            state.count("straighten_accepts")
    return best


def vns(current, state, window, *, exhaustive=False):
    path = state.adapter.path(current.route)
    if len(path) <= 2 or not window.remaining:
        return current
    indices = list(range(1, len(path) - 1))
    if not exhaustive:
        state.adapter.python_rng.shuffle(indices)
        indices = indices[:min(state.core.vns_fast_points, len(indices))]
    best = current
    for index in indices:
        points = state.adapter.path(best.route)
        if index <= 0 or index >= len(points) - 1 or not window.remaining:
            continue
        radius = state.neighborhood_radius(points, index)
        reference_radius = radius / state.scale
        tries = (max(state.core.vns_exhaustive_min_tries, int(round(reference_radius))) if exhaustive else
                 max(state.core.vns_fast_min_tries, int(round(state.core.vns_fast_try_factor * reference_radius))))
        base = points[index].copy()
        local_best = best
        for _ in range(tries):
            points = state.adapter.path(local_best.route)
            if not window.remaining or index <= 0 or index >= len(points) - 1:
                break
            state.checkpoint()
            sigma = (state.core.vns_exhaustive_sigma if exhaustive else state.core.vns_fast_sigma) * radius
            delta = state.adapter.numpy_rng.normal(0., sigma, size=2)
            state.count("vns_draws")
            projection = max(state.core.projection_min_radius, round(reference_radius)) * state.scale
            moved = state.project(base + delta, projection, prefer_clearance=state.core.vns_clearance_bias)
            if not state.evaluator.span_allowed(points[index - 1], moved) or not state.evaluator.span_allowed(moved, points[index + 1]):
                continue
            original_size = len(points)
            candidate_points = points.copy()
            candidate_points[index] = moved
            candidate_points = dedup_path(candidate_points)
            if len(candidate_points) < 2:
                continue
            if len(candidate_points) != original_size and not state.valid_path(candidate_points):
                continue
            candidate = state.score(state.adapter.route(candidate_points), window)
            if candidate is None:
                break
            state.mark(candidate, "vns")
            state.count("vns_evaluations")
            if state.better(local_best, candidate):
                local_best = candidate
                state.count("vns_accepts")
        best = local_best
    return best
