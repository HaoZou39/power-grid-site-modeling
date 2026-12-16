"""Bounded A* recovery using the task's full tower and span constraints."""

import heapq
import math
from time import perf_counter

import numpy as np

from config.project_config import RoutingRecoveryConfig
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.geometry import DISTANCE_TOL_M, horizontal_tortuosity
from modeling.routing.types import Route


class SearchBudgetExhausted(Exception):
    pass


def eligible(problem, route, evaluation, max_tortuosity=None):
    """Apply engineering and clearance checks, optionally within a short-path search."""
    if not evaluation.is_feasible:
        return False
    k = horizontal_tortuosity(route.points(problem.start, problem.end))
    if k is None or (max_tortuosity is not None and k > max_tortuosity):
        return False
    clearance = problem.building_clearance_filter_m
    return clearance is None or bool((problem.building_index.gaps(
        route.towers, problem.constraints.tower_radius_m, clearance) >= clearance).all())


def _grid(evaluator, start, end, step, max_length, max_cells, check):
    p = evaluator.problem
    separation = end - start
    distance = np.linalg.norm(separation)
    direction = separation / distance
    # The start/end distance sum is a lower bound on every route visiting the point.
    centre = (start + end) / 2
    size = np.array([p.frame.width, p.frame.height])
    # Twice the map diagonal covers every point, even for a very loose user limit.
    bound = min(max_length, 2 * np.linalg.norm(size))
    extent = .5 * np.sqrt((bound * direction) ** 2 +
                           max(0., bound ** 2 - distance ** 2) * direction[::-1] ** 2)
    first = np.maximum(0, np.floor((centre - extent) / step).astype(int))
    last = np.minimum(np.ceil(size / step).astype(int) - 1,
                      np.floor((centre + extent) / step).astype(int))
    shape = last - first + 1
    cells = int(shape[0]) * int(shape[1])
    if cells > max_cells:
        return None, cells
    accepted = [np.stack([start, end])]
    for lo in range(0, cells, 1024):
        check()
        ids = np.arange(lo, min(lo + 1024, cells))
        origin = (np.column_stack([ids % shape[0], ids // shape[0]]) + first) * step
        xy = (origin + np.minimum(size, origin + step)) / 2
        left = np.linalg.norm(xy - start, axis=1)
        right = np.linalg.norm(xy - end, axis=1)
        xy = xy[(left + right <= max_length + DISTANCE_TOL_M) & (left > 0) & (right > 0)]
        if len(xy):
            valid = xy[evaluator.towers_allowed(xy)]
            if p.building_clearance_filter_m is not None and len(valid):
                gaps = p.building_index.gaps(valid, p.constraints.tower_radius_m, p.building_clearance_filter_m)
                valid = valid[gaps >= p.building_clearance_filter_m]
            accepted.append(valid)
    return np.vstack(accepted), cells


def _turn_allowed(vector, deltas, limit):
    cross = vector[0] * deltas[:, 1] - vector[1] * deltas[:, 0]
    dot = vector[0] * deltas[:, 0] + vector[1] * deltas[:, 1]
    return np.arctan2(np.abs(cross), dot) <= limit


def _search(evaluator, xy, max_length, limits, stats, check, incoming, outgoing):
    from scipy.spatial import cKDTree

    p = evaluator.problem
    tree = cKDTree(xy)
    remaining = np.linalg.norm(xy - xy[1], axis=1)
    costs = np.full(len(xy), np.inf)
    costs[0] = 0.
    parents = np.full(len(xy), -1, dtype=int)
    heap = [(remaining[0], 0., 0)]
    turn_limit = math.radians(p.constraints.max_turn_deg) + 1e-12
    while heap:
        check()
        _, cost, i = heapq.heappop(heap)
        if cost > costs[i]:
            continue
        if i == 1:
            path = []
            while i >= 0:
                path.append(i)
                i = parents[i]
            return Route(xy[path[::-1]][1:-1])
        if stats["expansions"] >= limits.max_expansions:
            raise SearchBudgetExhausted("expansions")
        stats["expansions"] += 1
        neighbors = np.asarray(tree.query_ball_point(xy[i], p.constraints.max_span_m + DISTANCE_TOL_M))
        deltas = xy[neighbors] - xy[i]
        lengths = np.linalg.norm(deltas, axis=1)
        tentative = cost + lengths
        usable = (tentative < costs[neighbors]) & (tentative + remaining[neighbors] <= max_length + DISTANCE_TOL_M)
        previous = xy[i] - xy[parents[i]] if i != 0 else incoming
        if previous is not None:
            usable &= _turn_allowed(previous, deltas, turn_limit)
            spaced = lengths >= 2 * p.constraints.tower_radius_m - DISTANCE_TOL_M
            usable &= spaced if outgoing is not None else (neighbors == 1) | spaced
        if outgoing is not None:
            end_edge = neighbors == 1
            usable[end_edge] &= _turn_allowed(outgoing, deltas[end_edge], turn_limit)
        neighbors, tentative = neighbors[usable], tentative[usable]
        for lo in range(0, len(neighbors), 256):
            check()
            group, distances = neighbors[lo:lo + 256], tentative[lo:lo + 256]
            if stats["span_checks"] + len(group) > limits.max_span_checks:
                raise SearchBudgetExhausted("span_checks")
            stats["span_checks"] += len(group)
            clear = evaluator.spans_allowed(np.broadcast_to(xy[i], (len(group), 2)), xy[group])
            for j, value in zip(group[clear], distances[clear]):
                costs[j], parents[j] = value, i
                heapq.heappush(heap, (value + remaining[j], value, j))
    return None


def grid_path_between(evaluator, start, end, *, step, max_length, limits, stats, scale_stats,
                      check, incoming=None, outgoing=None):
    """Search one grid scale between fixed anchors, enforcing their exterior turn directions."""
    xy, cells = _grid(evaluator, start, end, step, max_length, limits.max_cells_per_scale, check)
    scale_stats["grid_cells"] = cells
    if xy is None:
        scale_stats["status"] = "cell_limit"
        return None
    scale_stats["graph_nodes"] = len(xy)
    route = _search(evaluator, xy, max_length, limits, stats, check, incoming, outgoing)
    if route is None:
        scale_stats["status"] = "no_path"
    return route


def recover_strict_seed(evaluator, *, max_tortuosity: float | None, limits: RoutingRecoveryConfig, checkpoint=None):
    """Return one independently eligible route and counters. A miss is not an infeasibility proof.

    One incoming direction is retained per tower during A*. Alternative directions
    at the same node can lead to a different feasible turn. The wall-time cap is
    cooperative between batches; a running geometry call or JIT can overrun it.
    """
    started = perf_counter()
    stats = {"scales": [], "expansions": 0, "span_checks": 0}

    def finish(status, route=None):
        stats.update(status=status, elapsed_s=perf_counter() - started)
        return route, stats

    if max_tortuosity is not None and (not math.isfinite(max_tortuosity) or max_tortuosity <= 0):
        raise ValueError("max_tortuosity must be positive and finite")
    if max_tortuosity is not None and max_tortuosity < 1:
        return finish("no_candidate")
    p = evaluator.problem
    direct = float(np.linalg.norm(p.end - p.start))
    if not direct:
        raise ValueError("endpoints must be distinct")
    max_length = math.inf if max_tortuosity is None else direct * max_tortuosity

    # Bound CPU work between checks; job notifications are independently throttled.
    next_notification = started
    deadline = started + limits.max_seconds

    def check():
        nonlocal next_notification
        now = perf_counter()
        if checkpoint is not None and now >= next_notification:
            checkpoint()
            now = perf_counter()
            next_notification = now + 0.25
        if now >= deadline:
            raise SearchBudgetExhausted("time")

    try:
        check()
        from modeling.routing.compiled_evaluator import CompiledRouteEvaluator

        if not isinstance(evaluator, CompiledRouteEvaluator):
            evaluator = CompiledRouteEvaluator(p)
        for step in limits.steps_m:
            check()
            row = {"step_m": step}
            stats["scales"].append(row)
            route = grid_path_between(evaluator, p.start, p.end, step=step, max_length=max_length,
                                      limits=limits, stats=stats, scale_stats=row, check=check,
                                      incoming=p.start_heading, outgoing=p.end_heading)
            if route is None:
                continue
            check()
            # The exact evaluator checks all pairs of tower footprints.
            if len(route.towers) > limits.max_route_towers:
                row["status"] = "route_tower_limit"
                continue
            result = RouteEvaluator(p).evaluate(route)
            line = route.points(p.start, p.end)
            k = horizontal_tortuosity(line)
            row.update(violations=result.violations, tortuosity=k)
            qualified = eligible(p, route, result, max_tortuosity)
            check()
            if qualified:
                row["status"] = "eligible"
                return finish("found", route)
            row["status"] = "failed_recheck"
    except SearchBudgetExhausted as exc:
        if stats["scales"] and "status" not in stats["scales"][-1]:
            stats["scales"][-1]["status"] = "budget_exhausted"
        stats["budget"] = str(exc)
        return finish("budget_exhausted")
    if any(row["status"] == "cell_limit" for row in stats["scales"]):
        stats["budget"] = "grid_cells"
        return finish("budget_exhausted")
    if any(row["status"] == "route_tower_limit" for row in stats["scales"]):
        stats["budget"] = "route_towers"
        return finish("budget_exhausted")
    return finish("no_candidate")
