"""Repair a short conflicting window while retaining the rest of a PILOT route."""

import math
from itertools import product
from time import perf_counter

import numpy as np

from config.project_config import load_default_config
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.geometry import DISTANCE_TOL_M
from modeling.routing.types import Route
from .strict_seed import SearchBudgetExhausted, eligible, grid_path_between


def _turns(delta):
    return np.arctan2(np.abs(delta[:-1, 0] * delta[1:, 1] - delta[:-1, 1] * delta[1:, 0]),
                      (delta[:-1] * delta[1:]).sum(axis=1))


def local_conflict_windows(evaluator, points, max_spans, *, max_tortuosity=None, max_towers=None):
    """Keep the exterior and, for two separated conflicts, a complete legal span between them."""
    p = evaluator.problem
    if (not p.no_cross_zones or len(points) - 2 > load_default_config().routing_recovery.max_route_towers
            or not np.isfinite(points).all()):
        return None
    if not isinstance(evaluator, CompiledRouteEvaluator):
        evaluator = CompiledRouteEvaluator(p)
    affected = p.zone_index.span_hits(points[:-1], points[1:])
    if not affected.any():
        return None
    towers = points[1:-1]
    allowed = evaluator.towers_allowed(towers)
    clearance = p.building_clearance_filter_m
    if clearance is not None:
        allowed &= p.building_index.gaps(towers, p.constraints.tower_radius_m, clearance) >= clearance
    affected[:-1] |= ~allowed
    affected[1:] |= ~allowed
    delta = np.diff(points, axis=0)
    lengths = np.linalg.norm(delta, axis=1)
    max_span = p.constraints.max_span_m
    affected |= (lengths <= 0) | (lengths > max_span + DISTANCE_TOL_M)
    turn_limit = math.radians(p.constraints.max_turn_deg) + 1e-12
    # Either adjoining repaired span can correct a turn. A remote violating turn
    # with both adjoining spans fixed needs a separate repair and is skipped.
    if (_turns(delta)[~affected[:-1] & ~affected[1:]] > turn_limit).any():
        return None
    changes = np.flatnonzero(np.diff(np.r_[False, affected, False])).reshape(-1, 2)
    if len(changes) > 2 or affected.all() or int(affected.sum()) > max_spans:
        return None
    fixed_towers = towers[~(affected[:-1] & affected[1:])]
    i, j = np.triu_indices(len(fixed_towers), 1)
    if (np.linalg.norm(fixed_towers[i] - fixed_towers[j], axis=1) <
            2 * p.constraints.tower_radius_m - DISTANCE_TOL_M).any():
        return None
    chords = np.linalg.norm(points[changes[:, 1]] - points[changes[:, 0]], axis=1)
    if (chords <= DISTANCE_TOL_M).any():
        return None
    if max_tortuosity is not None:
        if lengths[~affected].sum() + chords.sum() > max_tortuosity * np.linalg.norm(p.end - p.start) + DISTANCE_TOL_M:
            return None
    if max_towers is not None:
        least_new = (np.ceil(chords / (max_span + DISTANCE_TOL_M)) - 1).sum()
        if len(fixed_towers) + least_new > max_towers:
            return None
    return tuple((int(i), int(j)) for i, j in changes)


class _WindowTimeSlice(Exception):
    """Yield the remainder of the attempt to the other window or to grid search."""


def _guide_sections(evaluator, start, end, guides, capacity, max_length, incoming, outgoing, check):
    groups = [g.towers for g in guides if len(g.towers)]
    if not groups or not capacity:
        return
    # Evolved guides often share tower coordinates. Query their exact connector
    # geometry in two batches and use the same answer for every occurrence.
    nodes, ids = np.unique(np.vstack(groups), axis=0, return_inverse=True)
    left, right = nodes - start, end - nodes
    entry = evaluator.spans_allowed(np.broadcast_to(start, nodes.shape), nodes)
    exit_ = evaluator.spans_allowed(nodes, np.broadcast_to(end, nodes.shape))
    limit = math.radians(evaluator.problem.constraints.max_turn_deg) + 1e-12
    for allowed, exterior, delta in ((entry, incoming, left), (exit_, outgoing, right)):
        if exterior is not None:
            cross = exterior[0] * delta[:, 1] - exterior[1] * delta[:, 0]
            allowed &= np.arctan2(np.abs(cross), delta @ exterior) <= limit
    left_distance, right_distance = np.linalg.norm(left, axis=1), np.linalg.norm(right, axis=1)
    ends = np.cumsum([len(group) for group in groups])
    choices = []
    for g, group in enumerate(np.split(ids, ends[:-1])):
        check()
        starts, stops = np.flatnonzero(entry[group]), np.flatnonzero(exit_[group])
        if not len(starts) or not len(stops):
            continue
        arc = np.r_[0., np.cumsum(np.linalg.norm(np.diff(groups[g], axis=0), axis=1))]
        for i in starts:
            js = stops[(stops >= i) & (stops < i + capacity)]
            length = left_distance[group[i]] + arc[js] - arc[i] + right_distance[group[js]]
            choices.extend((v, g, i, j) for v, j in zip(length, js) if v <= max_length)
    for _, g, i, j in sorted(choices):
        check()
        yield groups[g][i:j + 1]


def repair_local_detour(evaluator, route, *, limits, max_tortuosity, max_towers, checkpoint=None,
                        guides=(), window=None):
    """Return an eligible spliced route and diagnostics; budgets apply to this attempt."""
    started = perf_counter()
    deadline = started + limits.max_seconds_per_attempt
    next_notification = started
    stats = {"expansions": 0, "span_checks": 0, "splices_checked": 0}

    def finish(status, candidate=None):
        stats.update(status=status, elapsed_s=perf_counter() - started)
        return candidate, stats

    def check():
        nonlocal next_notification
        now = perf_counter()
        if checkpoint is not None and now >= next_notification:
            checkpoint()
            now = perf_counter()
            next_notification = now + .25
        if now >= deadline:
            raise SearchBudgetExhausted("time")

    if max_tortuosity is not None and (not math.isfinite(max_tortuosity) or max_tortuosity <= 0):
        raise ValueError("max_tortuosity must be positive and finite")
    p = evaluator.problem
    grid_limits = load_default_config().routing_recovery
    if not p.no_cross_zones or len(route.towers) > grid_limits.max_route_towers:
        return finish("no_window")
    points = route.points(p.start, p.end)
    if not np.isfinite(points).all():
        return finish("no_window")
    if not isinstance(evaluator, CompiledRouteEvaluator):
        evaluator = CompiledRouteEvaluator(p)

    try:
        check()
        if window is None:
            window = local_conflict_windows(evaluator, points, limits.max_window_spans,
                                            max_tortuosity=max_tortuosity, max_towers=max_towers)
        if window is None:
            return finish("no_window")
        stats["windows"] = window
        lengths = np.linalg.norm(np.diff(points, axis=0), axis=1)
        outside_length = lengths.sum() - sum(lengths[l:r].sum() for l, r in window)
        allowance = math.inf if max_tortuosity is None else max_tortuosity * np.linalg.norm(p.end - p.start) - outside_length
        chords = [np.linalg.norm(points[r] - points[l]) for l, r in window]
        preserved = len(route.towers) - sum(r - l - 1 for l, r in window)
        capacity = min(max_towers, grid_limits.max_route_towers) - preserved
        if capacity < 0 or sum(chords) > allowance + DISTANCE_TOL_M:
            return finish("no_candidate")
        guides = tuple(g for g in guides if len(g.towers) <= grid_limits.max_route_towers)
        seen = {g.towers.tobytes() for g in guides}
        options = [[] for _ in window]
        tried_sections = [set() for _ in window]
        exact = RouteEvaluator(p)
        turn_limit = math.radians(p.constraints.max_turn_deg) + 1e-12

        def add_section(index, section, method):
            check()
            key = section.tobytes()
            if key in tried_sections[index] or len(section) > capacity:
                return None
            tried_sections[index].add(key)
            left, right = window[index]
            arc = np.vstack((points[max(0, left-1):left+1], section, points[right:right+2]))
            if (_turns(np.diff(arc, axis=0)) > turn_limit).any():
                return None
            options[index].append((section, method))
            # Previously tried combinations need not be revisited.
            groups = options.copy()
            groups[index] = [(section, method)]
            for choices in product(*groups):
                check()
                if sum(len(row) for row, _ in choices) > capacity:
                    continue
                parts = []
                cursor = 1
                for (left, right), (row, _) in zip(window, choices):
                    parts.extend((points[cursor:left+1], row))
                    cursor = right
                parts.append(points[cursor:-1])
                candidate = Route(np.vstack(parts))
                key = candidate.towers.tobytes()
                if key in seen:
                    continue
                seen.add(key)
                stats["splices_checked"] += 1
                if not evaluator.evaluate(candidate, details=False).is_feasible:
                    continue
                if eligible(p, candidate, exact.evaluate(candidate), max_tortuosity):
                    check()
                    stats["method"] = "+".join(m for _, m in choices)
                    return candidate
            return None

        allowances = [min(allowance - sum(chords) + chord, (capacity + 1) * p.constraints.max_span_m)
                      for chord in chords]
        directions = [(points[l] - points[l-1] if l else None,
                       points[r+1] - points[r] if r+1 < len(points) else None) for l, r in window]
        for i, (left, right) in enumerate(window):
            start, end = points[left], points[right]
            if evaluator.span_allowed(start, end):
                candidate = add_section(i, points[:0], "shortcut")
                if candidate is not None:
                    return finish("found", candidate)
            guide_deadline = started + (deadline - started) * (i + 1) / (2 * len(window))

            def guide_check():
                check()
                if perf_counter() >= guide_deadline:
                    raise _WindowTimeSlice

            try:
                guide_check()
                for section in _guide_sections(evaluator, start, end, guides, capacity, allowances[i],
                                               *directions[i], guide_check):
                    candidate = add_section(i, section, "guide")
                    if candidate is not None:
                        return finish("found", candidate)
                    if len(options[i]) >= limits.candidate_scan_limit:
                        break
            except _WindowTimeSlice:
                continue
        if capacity:
            for step in grid_limits.steps_m:
                missing = [i for i, paths in enumerate(options) if not paths]
                targets = missing or list(range(len(window)))
                for index, i in enumerate(targets):
                    check()
                    left, right = window[i]
                    start, end = points[left], points[right]
                    now = perf_counter()
                    slice_end = now + (deadline - now) / (len(targets) - index)

                    def grid_check():
                        check()
                        if perf_counter() >= slice_end:
                            raise _WindowTimeSlice

                    try:
                        path = grid_path_between(evaluator, start, end, step=step, max_length=allowances[i],
                                                 limits=grid_limits, stats=stats, scale_stats={}, check=grid_check,
                                                 incoming=directions[i][0], outgoing=directions[i][1])
                    except _WindowTimeSlice:
                        continue
                    if path is not None:
                        candidate = add_section(i, path.towers, "grid")
                        if candidate is not None:
                            stats["step_m"] = step
                            return finish("found", candidate)
    except SearchBudgetExhausted as exc:
        stats["budget"] = str(exc)
        return finish("budget_exhausted")
    return finish("no_candidate")
