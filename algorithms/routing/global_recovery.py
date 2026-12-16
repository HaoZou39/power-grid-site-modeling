"""Construct a strictly eligible seed from coarse-to-fine whole-map corridors."""

import math
from time import perf_counter

import numpy as np

from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.geometry import DISTANCE_TOL_M
from modeling.routing.types import Route
from .recovery_corridors import find_recovery_corridors
from .recovery_guidance import crosses_core
from .strict_seed import SearchBudgetExhausted, eligible


def _sample_landings(problem, evaluator, corridor, limits, attempt, check):
    if len(corridor) == 2:
        return [problem.start[None], problem.end[None]]
    raw_points = 1  # The corridor center is always a candidate.
    for radius, step in limits.sampling_windows:
        side = (radius + step / 2 + radius) / step
        if side > math.isqrt(limits.max_grid_cells - raw_points):
            raise SearchBudgetExhausted("sampling_points")
        raw_points += math.ceil(side) ** 2
    rng = np.random.default_rng(limits.sampling_seed)
    windows = []
    for radius, step in limits.sampling_windows:
        check()
        x, y = np.mgrid[-radius:radius + step / 2:step, -radius:radius + step / 2:step]
        windows.append((step, np.column_stack((x.ravel(), y.ravel()))))
    pools = [problem.start[None]]
    clearance = problem.building_clearance_filter_m
    for center in corridor[1:-1]:
        check()
        samples = [center[None]]
        for step, offsets in windows:
            jitter = rng.uniform(-limits.sampling_jitter_fraction, limits.sampling_jitter_fraction, offsets.shape)
            samples.append(center + offsets + jitter * step)
        # Seven decimal places in local metres keep the same candidate ordering across overlapping windows.
        xy = np.unique(np.round(np.vstack(samples), 7), axis=0)
        sampled = len(xy)
        xy = xy[evaluator.towers_allowed(xy)]
        placeable = len(xy)
        if clearance is not None and placeable:
            gaps = problem.building_index.gaps(xy, problem.constraints.tower_radius_m, clearance)
            xy = xy[gaps >= clearance]
        cleared = len(xy)
        if cleared > limits.max_landings:
            ordered = np.argsort(np.linalg.norm(xy - center, axis=1))
            count = int(limits.max_landings * limits.nearest_landing_fraction)
            other = rng.choice(ordered[count:], limits.max_landings - count, replace=False)
            xy = xy[np.r_[ordered[:count], other]]
        attempt["landings"].append(dict(sampled=sampled, placeable=placeable,
                                        clearance_eligible=cleared, retained=len(xy)))
        if placeable and not cleared:
            attempt["empty_after_clearance"] += 1
        pools.append(xy)
    pools.append(problem.end[None])
    return pools


class _HeadingLayer:
    def __init__(self, index, xy, bins):
        self.index = index
        self.order = None
        self.xy = xy
        self.costs = np.full((len(xy), bins), np.inf)
        self.directions = np.zeros((len(xy), bins, 2))
        self.parents = np.full((len(xy), bins, 3), -1, dtype=np.int32)


def _count(attempt, key, n):
    attempt[key] = attempt.get(key, 0) + int(n)


def _allowed(evaluator, starts, ends, limits, stats, attempt):
    screen = stats.get("_screen")
    blocked = crosses_core(starts, ends, *screen) if screen is not None else None
    if blocked is not None and blocked.any():
        _count(attempt, "interior_rejected", blocked.sum())
        result = ~blocked
        if not result.any():
            return result
        starts, ends = starts[result], ends[result]
    else:
        result = None
    if stats["span_checks"] + len(ends) > limits.max_span_checks:
        raise SearchBudgetExhausted("span_checks")
    stats["span_checks"] += len(ends)
    attempt["span_checks"] += len(ends)
    allowed = evaluator.spans_allowed(starts, ends)
    attempt["allowed_spans"] += int(allowed.sum())
    if result is not None:
        result[result] = allowed
        return result
    return allowed


def _prioritize(layer, pools, evaluator, limits, cap, stats, attempt, check):
    """Probe real exits through the next layers. Order work without dropping unpromising arrivals."""
    live = np.isfinite(layer.costs)
    ids = np.flatnonzero(live.any(axis=1))
    layer.order = ids
    if not limits.lookahead_layers or len(ids) < 2:
        return
    c = evaluator.problem.constraints
    min_cos = np.cos(np.deg2rad(c.max_turn_deg)) - 1e-12
    quality = np.zeros(len(ids))
    exits = np.zeros(len(ids), dtype=int)
    last = min(len(pools) - 1, layer.index + min(limits.lookahead_layers, limits.max_layer_jump))
    start = layer.xy[ids]
    for j in range(layer.index + 1, last + 1):
        xy = pools[j]
        if not len(xy):
            continue
        # Probe the near centre and separated representatives, not three near-identical neighbours.
        order = np.argsort(xy[:, 0] + xy[:, 1], kind="stable")
        samples = np.linspace(0, len(order) - 1, min(limits.probe_width, len(order)), dtype=int)
        for end in xy[order[samples]]:
            check()
            delta = end - start
            dist = np.linalg.norm(delta, axis=1)
            valid = (dist > 0) & (dist <= c.max_span_m + DISTANCE_TOL_M)
            if j < len(pools) - 1:
                valid &= dist >= 2 * c.tower_radius_m - DISTANCE_TOL_M
            direction = delta / np.maximum(dist[:, None], 1e-12)
            cosine = np.einsum('ij,ikj->ik', direction, layer.directions[ids])
            enough = layer.costs[ids] + (dist + np.linalg.norm(pools[-1][0] - end))[:, None] <= cap + DISTANCE_TOL_M
            alignment = np.max(np.where(enough, cosine, -np.inf), axis=1)
            rows = np.flatnonzero(valid & (alignment >= min_cos))
            if not len(rows) or stats["span_checks"] + len(rows) >= limits.max_span_checks:
                continue
            starts = start[rows]
            rows = rows[_allowed(evaluator, starts, np.broadcast_to(end, starts.shape), limits, stats, attempt)]
            exits[rows] += 1
            quality[rows] += (alignment[rows] - min_cos) / (j - layer.index)
    _count(attempt, "preview_exits", exits.sum())
    length = layer.costs[ids].min(axis=1)
    layer.order = ids[np.lexsort((length, -(exits + limits.guidance_strength * quality)))]


def _extend_heading_paths(previous, current, last_span, evaluator, limits, cap, stats, attempt, check,
                          destination=None):
    p = evaluator.problem
    c = p.constraints
    goal = p.end if destination is None else destination
    distance_to_end = np.linalg.norm(current.xy - goal, axis=1)
    min_cos = np.cos(np.deg2rad(c.max_turn_deg)) - 1e-12
    order = previous.order if previous.order is not None else np.flatnonzero(np.isfinite(previous.costs).any(axis=1))
    for index in order:
        check()
        start = previous.xy[index]
        delta = current.xy - start
        length = np.linalg.norm(delta, axis=1)
        usable = (length > 0) & (length <= c.max_span_m + DISTANCE_TOL_M)
        if previous.index and not last_span:
            usable &= length >= 2 * c.tower_radius_m - DISTANCE_TOL_M
        neighbors = np.flatnonzero(usable)
        _count(attempt, "distance_rejected", len(length) - len(neighbors))
        if not len(neighbors):
            continue
        unit = delta[neighbors] / length[neighbors, None]
        # The shortest arrival may not be able to turn. Test every live direction first.
        live = np.flatnonzero(np.isfinite(previous.costs[index]))
        turns = unit @ previous.directions[index, live].T >= min_cos
        if not previous.index:
            turns[:] = True
        cost = np.where(turns, previous.costs[index, live], np.inf)
        choice = cost.argmin(axis=1)
        incoming = live[choice]
        path = cost[np.arange(len(choice)), choice] + length[neighbors]
        can_turn = np.isfinite(path)
        keep = path + distance_to_end[neighbors] <= cap + DISTANCE_TOL_M
        _count(attempt, "turn_rejected", (~can_turn).sum())
        _count(attempt, "length_rejected", (can_turn & ~keep).sum())
        if not keep.any():
            continue
        direction = unit[keep]
        bins = np.floor((np.arctan2(direction[:, 1], direction[:, 0]) + np.pi)
                        * limits.heading_bins / (2 * np.pi)).astype(int) % limits.heading_bins
        ids = neighbors[keep]
        # A longer prefix in the same bin could never overwrite this state in the original DP.
        improve = path[keep] < current.costs[ids, bins]
        _count(attempt, "dominated", (~improve).sum())
        if not improve.any():
            continue
        selected = ids[improve]
        valid = _allowed(evaluator, np.broadcast_to(start, (len(selected), 2)), current.xy[selected],
                         limits, stats, attempt)
        if not valid.any():
            continue
        ids, heads = selected[valid], bins[improve][valid]
        current.costs[ids, heads] = path[keep][improve][valid]
        current.directions[ids, heads] = direction[improve][valid]
        current.parents[ids, heads, 0] = previous.index
        current.parents[ids, heads, 1] = index
        current.parents[ids, heads, 2] = incoming[keep][improve][valid]


def _connect_landings(pools, evaluator, limits, cap, stats, attempt, check):
    """Yield candidates by ascending final length, retaining a shortest prefix per arrival heading."""
    start = _HeadingLayer(0, pools[0], limits.heading_bins)
    start.costs[0, 0] = 0.
    recent = {0: start}
    predecessors = [None]
    for layer, target in enumerate(pools[1:], 1):
        check()
        if layer > limits.max_layer_jump:
            del recent[layer - limits.max_layer_jump - 1]
        current = _HeadingLayer(layer, target, limits.heading_bins)
        for previous in recent.values():
            _extend_heading_paths(previous, current, layer == len(pools) - 1,
                                  evaluator, limits, cap, stats, attempt, check)
        if np.isfinite(current.costs).any():
            attempt["furthest_layer"] = layer
            _prioritize(current, pools, evaluator, limits, cap, stats, attempt, check)
        elif not any(np.isfinite(item.costs).any() for key, item in recent.items()
                     if layer - key < limits.max_layer_jump):
            attempt["blocked_after_layer"] = attempt.get("furthest_layer", 0)
            return
        recent[layer] = current
        predecessors.append(current.parents)
    for last in np.argsort(current.costs[0]):
        if not np.isfinite(current.costs[0, last]):
            break
        layer, index, heading = len(pools) - 1, 0, last
        points = []
        while layer > 0:
            layer, index, heading = predecessors[layer][index, heading]
            if layer > 0:
                points.append(pools[layer][index])
        if len(points) <= limits.max_route_towers:
            yield Route(np.asarray(points[::-1], dtype=float).reshape(-1, 2))
        else:
            attempt["over_tower_limit"] += 1


def _try_corridor(problem, fast, reference, corridor, limits, cap, max_tortuosity, stats, attempt, check):
    # Each span advances by at most max_layer_jump layers. Longer chains cannot fit the tower budget.
    if len(corridor) - 1 > (limits.max_route_towers + 1) * limits.max_layer_jump:
        attempt["status"] = "route_tower_limit"
        return None
    started = perf_counter()
    try:
        pools = _sample_landings(problem, fast, corridor, limits, attempt, check)
    finally:
        attempt["sampling_s"] = perf_counter() - started
    empty_run = 0
    for pool in pools[1:-1]:
        empty_run = 0 if len(pool) else empty_run + 1
        if empty_run >= limits.max_layer_jump:
            attempt["status"] = "disconnected_landing_layers"
            return None
    started = perf_counter()
    try:
        for route in _connect_landings(pools, fast, limits, cap, stats, attempt, check):
            check()
            attempt["tested_routes"] += 1
            accepted = eligible(problem, route, reference.evaluate(route), max_tortuosity)
            check()
            if accepted:
                attempt["status"] = "found"
                return route
    finally:
        attempt["connection_s"] = perf_counter() - started
    attempt["status"] = "route_tower_limit" if attempt["over_tower_limit"] else "no_eligible_connection"
    return None


def recover_global_seed(evaluator, *, max_tortuosity, limits, checkpoint=None):
    """Supply one independently verified whole-map seed under the configured work limits."""
    start = perf_counter()
    stats = dict(cover={}, attempts=[], span_checks=0)
    next_notification = start

    def finish(status, route=None):
        stats.pop("_screen", None)
        stats.update(status=status, elapsed_s=perf_counter() - start)
        return route, stats

    def check():
        nonlocal next_notification
        now = perf_counter()
        if checkpoint is not None and now >= next_notification:
            checkpoint()
            now = perf_counter()
            next_notification = now + .25
        if now - start >= limits.max_seconds:
            raise SearchBudgetExhausted("time")

    if not limits.enabled:
        stats["reason"] = "disabled"
        return finish("skipped")
    if not math.isfinite(max_tortuosity) or max_tortuosity <= 0:
        raise ValueError("max_tortuosity must be positive and finite")
    problem = evaluator.problem
    direct = float(np.linalg.norm(problem.end - problem.start))
    if direct == 0:
        raise ValueError("endpoints must be distinct")
    if max_tortuosity < 1:
        return finish("no_candidate")
    try:
        check()
        fast = evaluator if isinstance(evaluator, CompiledRouteEvaluator) else CompiledRouteEvaluator(problem)
        reference = RouteEvaluator(problem)
        options = {}
        queue = [("shortest", None)]
        stats["cover_s"] = 0.
        for strategy, guide in queue:
            check()
            stats.pop("_screen", None)
            started = perf_counter()
            try:
                corridors, cover = find_recovery_corridors(problem, max_tortuosity, limits, check, options, guide)
            finally:
                stats["cover_s"] += perf_counter() - started
            if guide is None:
                stats["cover"] = cover
                if cover["levels"] and cover["levels"][-1]["status"] == "no_corridor":
                    stats["proven_infeasible"] = True
                    return finish("no_candidate")
                queue.extend(options.pop("alternatives", []))
                stats["strategies"] = [name for name, _ in queue]
            else:
                stats.setdefault("alternative_covers", {})[strategy] = cover
            stats["_screen"] = options.pop("screen", None)
            for corridor in corridors:
                check()
                attempt = dict(strategy=strategy, layers=len(corridor) - 2, landings=[], empty_after_clearance=0,
                               span_checks=0, allowed_spans=0, tested_routes=0, over_tower_limit=0,
                               sampling_s=0., connection_s=0.)
                stats["attempts"].append(attempt)
                route = _try_corridor(problem, fast, reference, corridor, limits, direct * max_tortuosity,
                                      max_tortuosity, stats, attempt, check)
                if route is not None:
                    stats["selected_strategy"] = strategy
                    return finish("found", route)
        check()
    except SearchBudgetExhausted as error:
        stats["budget"] = str(error)
        if stats["attempts"] and "status" not in stats["attempts"][-1]:
            stats["attempts"][-1]["status"] = "budget_exhausted"
        return finish("budget_exhausted")
    stats["budget"] = stats["cover"].get("budget")
    if stats.get("alternative_covers") and not stats["budget"]:
        stats["budget"] = "corridor_band"
    if stats["budget"] is None and any(a["status"] == "route_tower_limit" for a in stats["attempts"]):
        stats["budget"] = "route_towers"
    return finish("budget_exhausted" if stats["budget"] else "no_candidate")
