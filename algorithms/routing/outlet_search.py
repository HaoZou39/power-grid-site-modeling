"""Search backwards from a narrow outlet to the fixed connection point."""

import math
from time import perf_counter

import numpy as np
import shapely
from numba import njit

from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import Route
from .outlet_graph import OutletGraph
from .strict_seed import SearchBudgetExhausted, eligible


@njit(cache=True)
def _preceding(points, start, tail, path, minimum, span, cosine, first):
    """Filter a batch of predecessors by spacing and both turns at the final step."""
    n = len(path)
    a = points[path[-1]] if n else tail[0]
    b = points[path[-2]] if n > 1 else tail[0] if n else tail[1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    limit = cosine * math.hypot(dx, dy)
    keep = np.zeros(len(points), np.bool_)
    for i in range(len(points)):
        x, y = points[i]
        ux, uy = a[0] - x, a[1] - y
        length = math.hypot(ux, uy)
        if length < minimum or length > span or dx * ux + dy * uy < limit * length:
            continue
        if first:
            vx, vy = x - start[0], y - start[1]
            offset = math.hypot(vx, vy)
            if offset == 0 or offset > span or vx * ux + vy * uy < cosine * length * offset:
                continue
        if n and math.hypot(x - tail[0, 0], y - tail[0, 1]) < minimum:
            continue
        keep[i] = True
        for j in range(n - 1):
            q = points[path[j]]
            if math.hypot(x - q[0], y - q[1]) < minimum:
                keep[i] = False
                break
    return np.flatnonzero(keep)


def _prefixes(start, points, tail, depth, c, check, first_allowed=None):
    """Enumerate exactly depth towers in reverse, starting at the outlet."""
    cosine = math.cos(math.radians(c.max_turn_deg)) - 1e-12
    stack = [()]
    while stack:
        check()
        path = stack.pop()
        if len(path) == depth:
            yield np.vstack((start, points[list(reversed(path))], tail))
            continue
        prev = _preceding(points, start, tail, np.asarray(path, dtype=np.int64),
                          2 * c.tower_radius_m, c.max_span_m, cosine, len(path) + 1 == depth)
        if first_allowed is not None and len(path) + 1 == depth:
            prev = prev[first_allowed[prev]]
        stack.extend(path + (j,) for j in prev[::-1])


def _join(graph, inside, tails, reverse):
    p = graph.p
    start = p.end if reverse else p.start
    reference = RouteEvaluator(p)
    first_allowed = graph.approach_allowed(start, inside)
    direct = graph.approach_allowed(start, np.asarray([tail[0] for tail in tails]))
    for depth in range(graph.extra.prefix_towers + 1):
        for i, tail in enumerate(tails):
            if depth == 0 and not direct[i]:
                continue
            if len(tail) - 1 + depth > graph.grid.limits.max_route_towers:
                continue
            for xy in _prefixes(start, inside, tail, depth, p.constraints, graph.check, first_allowed):
                if reverse:
                    xy = xy[::-1]
                if not graph.clear(xy[:-1], xy[1:]).all() or not shapely.is_simple(shapely.LineString(xy)):
                    continue
                route = Route(xy[1:-1])
                if eligible(p, route, reference.evaluate(route)):
                    return xy
    return None


def outlet_chain(grid, settings, seed, stats, check):
    """A miss, including a hit on a local resource limit, falls through to the other guides."""
    started = perf_counter()
    info = dict(status="no_candidate", attempts=[])
    stats["outlet"] = info

    def bounded():
        check()
        if perf_counter() - started >= settings.routing_recovery.max_seconds:
            raise SearchBudgetExhausted("time")

    graph = OutletGraph(grid, settings, stats, bounded)
    try:
        for reverse, inside, outside in graph.patches():
            row = dict(endpoint="end" if reverse else "start", patch_nodes=len(inside))
            info["attempts"].append(row)
            bridges = graph.bridges(inside, outside)
            row.update(links=len(bridges), exits=len(np.unique(bridges[:, :2], axis=0)))
            if not len(bridges):
                continue
            end = grid.p.start if reverse else grid.p.end
            for step in graph.extra.landing_steps_m:
                bounded()
                tails = graph.tails(outside, bridges, end, step, seed)
                if not tails:
                    continue
                xy = _join(graph, inside, tails, reverse)
                if xy is not None:
                    info.update(status="found", step_m=step, endpoint=row["endpoint"])
                    return xy
    except SearchBudgetExhausted as exc:
        info.update(status="budget_exhausted", budget=str(exc))
    finally:
        info["elapsed_s"] = perf_counter() - started
    return None
