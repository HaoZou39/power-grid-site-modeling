"""Construct a strictly eligible seed from coarse-to-fine whole-map corridors."""

import math
from time import perf_counter

import numpy as np

from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from .recovery_corridors import find_recovery_corridors
from .recovery_links import _connect_landings, meet_in_middle
from .recovery_repair import repair_connection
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
        methods = [("forward", _connect_landings)]
        if limits.bidirectional and len(pools) > 3:
            methods.append(("bidirectional", meet_in_middle))
        if limits.local_repair:
            methods.append(("repair", repair_connection))
        for name, search in methods:
            check()
            for route in search(pools, fast, limits, cap, stats, attempt, check):
                check()
                attempt["tested_routes"] += 1
                accepted = eligible(problem, route, reference.evaluate(route), max_tortuosity)
                check()
                if accepted:
                    if name == "repair":
                        attempt["repair_status"] = "found"
                    attempt.update(status="found", method=name)
                    return route
    finally:
        attempt.pop("_prefix", None)
        attempt["connection_s"] = perf_counter() - started
    attempt["status"] = "route_tower_limit" if attempt["over_tower_limit"] else "no_eligible_connection"
    return None


def recover_global_seed(evaluator, *, max_tortuosity, limits, checkpoint=None, guides=None):
    """Supply one independently verified whole-map seed under the configured work limits."""
    start = perf_counter()
    stats = dict(cover={}, attempts=[], span_checks=0)
    next_notification = start

    def finish(status, route=None):
        stats.pop("_screen", None)
        stats.pop("_repaired", None)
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
                    stats["length_limited_disconnected"] = True
                    return finish("no_candidate")
                queue.extend(options.pop("alternatives", []))
                stats["strategies"] = [name for name, _ in queue]
            else:
                stats.setdefault("alternative_covers", {})[strategy] = cover
            stats["_screen"] = options.pop("screen", None)
            if guides is not None and corridors:
                guides.append(corridors[0])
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
