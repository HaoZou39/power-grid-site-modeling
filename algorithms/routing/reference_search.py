"""Bounded diagnostics after an empty hard-feasible search. No relaxation enters the archive."""

from dataclasses import asdict, replace
from heapq import nsmallest
from time import perf_counter

import numpy as np
from shapely.geometry import LineString

from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.geometry import checkpoint_tower_indices
from modeling.routing.reference_issues import violation_profile
from modeling.routing.types import Route

from .clearance_screen import meets_clearance
from .reference_graph import proposals
from .types import ReferenceLine


class _Deadline(Exception):
    pass


def _baseline(p, limit):
    anchors = (p.start, *(p.checkpoint or ()), p.end)
    parts = []
    for i, (a, b) in enumerate(zip(anchors, anchors[1:])):
        count = 1 if i == 1 else min(limit, max(1, int(np.ceil(np.linalg.norm(a-b) / p.constraints.max_span_m))))
        parts.append(np.linspace(a, b, count, endpoint=False))
    return np.vstack([*parts, p.end])


def _neighbors(line, step):
    p = line.problem
    xy = line.route.points(p.start, p.end)
    fixed = checkpoint_tower_indices(line.route.towers, p.checkpoint)
    locked = {i + 1 for i in fixed} if fixed is not None else set()
    indices = set()
    for issue in line.profile.details:
        if "span" in issue:
            i = issue["span"]
            indices.update((i - 1, i))
            yield np.insert(xy, i, (xy[i-1] + xy[i]) / 2, axis=0)
        elif "tower" in issue:
            indices.add(issue["tower"])
        else:
            indices.update(issue.get("towers", ()))
    for i in sorted(indices - locked - {0, len(xy)-1}):
        yield np.delete(xy, i, axis=0)
        shifted = xy.copy()
        shifted[i] = (xy[i-1] + xy[i+1]) / 2
        yield shifted
        for axis in np.eye(2):
            for offset in (step, -step):
                moved = xy.copy()
                moved[i] += offset * axis
                yield moved


def _key(item):
    return (*item.profile.key, len(item.profile.details), *item.evaluation.objectives[:3])


def _diverse(lines, limit):
    chosen = {}
    ordered = sorted(lines, key=_key)
    for item in ordered:
        if item.profile.severe_count and not ordered[0].profile.severe_count:
            break
        chosen.setdefault(item.profile.kinds, item)
        if len(chosen) == limit:
            break
    return list(chosen.values())


def _promote(result, item, elapsed):
    # A passing line under the unchanged task belongs in the ordinary portfolio.
    idx = len(result.routes)
    result.routes.append(item.route)
    result.evaluations.append(item.evaluation)
    result.pareto_indices = [idx]
    result.published_indices = [idx]
    if "checkpoint" in result.execution:
        # Per-segment phases do not cover the full combined search.
        result.execution["phase_evaluations"] = {"checkpoint_search": result.evaluation_count}
        result.execution["checkpoint"].pop("no_route_message", None)
    result.execution.setdefault("phase_evaluations", {})["reference_recovered"] = 1
    result.evaluation_count += 1
    result.evaluation_indices = np.append(result.evaluation_indices, result.evaluation_count)
    result.evaluation_times_s = np.append(result.evaluation_times_s, elapsed)
    result.stop_reason = "reference_recovered"
    result.unreachable_endpoints = ()
    result.execution["validated_routes"] = 1


def search_references(problem, result, limits, *, seed, checkpoint_min_distance=0., reporter=None, search_elapsed=0.):
    if result.published_indices or any(e.is_feasible for e in result.evaluations):
        return
    started = perf_counter()
    last = -np.inf
    stats = result.execution["reference_search"] = {
        "limits": asdict(limits), "evaluated": 0, "sampling_rounds": 0, "timed_out": False,
    }
    evaluator = RouteEvaluator(problem)
    candidates = {}
    trials = {}
    fallback = None
    recovered = None

    def check():
        nonlocal last
        now = perf_counter()
        if reporter is not None and now - last >= .25:
            reporter("正在复核参考线的冲突位置和单端试移条件")
            last = now
        if now - started >= limits.max_seconds:
            raise _Deadline

    def consider(xy, endpoint=None):
        nonlocal fallback, recovered
        check()
        key = xy.tobytes()
        if key in candidates or len(xy) < 2 or not np.isfinite(xy).all():
            return
        if (xy < 0).any() or (xy > (problem.frame.width, problem.frame.height)).any() or not LineString(xy).is_simple:
            return
        route = Route(xy[1:-1])
        p, engine = problem, evaluator
        if endpoint:
            moved_index, fixed_index = (0, -1) if endpoint == "start" else (-1, 0)
            other = p.end if endpoint == "start" else p.start
            point = xy[moved_index]
            if not np.array_equal(xy[fixed_index], other) or np.array_equal(point, other):
                return
            distance = np.linalg.norm(point - getattr(p, endpoint))
            if not 0 < distance <= p.constraints.max_span_m or distance >= trials.get(endpoint, (np.inf,))[0]:
                return
            if p.checkpoint is not None and (np.linalg.norm(xy[0] - xy[-1]) < checkpoint_min_distance
                                            or any(np.array_equal(point, t) for t in p.checkpoint)):
                return
            p = replace(p, **{endpoint: point.copy()})
            engine = RouteEvaluator(p)
        elif not (np.array_equal(xy[0], p.start) and np.array_equal(xy[-1], p.end)):
            return
        stats["evaluated"] += 1
        ev = engine.evaluate(route, report=True)
        if ev.is_feasible:
            if meets_clearance(p, [route])[0]:
                if endpoint:
                    trials[endpoint] = distance, ReferenceLine(p, route, ev, endpoint=endpoint)
                else:
                    recovered = ReferenceLine(p, route, ev)
            elif not endpoint and fallback is None:
                fallback = ReferenceLine(p, route, ev)
        elif not endpoint:
            profile = violation_profile(engine, route, ev)
            if profile:
                candidates[key] = ReferenceLine(p, route, ev, profile)

    def search():
        check()
        consider(_baseline(problem, limits.graph_nodes))
        best = nsmallest(limits.archive_size, range(len(result.routes)), key=lambda i: result.evaluations[i].violation)
        for i in best:
            if recovered:
                return
            consider(result.routes[i].points(problem.start, problem.end))
        if recovered:
            return
        fast = CompiledRouteEvaluator(problem)
        for iteration in range(limits.sampling_rounds):
            check()
            paths, shifts = proposals(fast, limits, seed + iteration, check)
            stats["sampling_rounds"] += 1
            for xy in paths:
                consider(xy)
                if recovered:
                    return
            if fallback is None:
                for which, xy in shifts:
                    consider(xy, which)
            for step in limits.refine_steps_m:
                for line in _diverse(candidates.values(), limits.max_routes):
                    for xy in _neighbors(line, step):
                        consider(xy)
                        if recovered:
                            return

    try:
        search()
    except _Deadline:
        stats["timed_out"] = True
    stats["elapsed_s"] = perf_counter() - started
    recovered = recovered or fallback
    stats["recovered"] = recovered is not None
    if recovered:
        _promote(result, recovered, search_elapsed + stats["elapsed_s"])
        return
    result.references = _diverse(candidates.values(), limits.max_routes)
    stats["near_count"] = len(result.references)
    stats["relocated_count"] = len(trials)
    result.references.extend(item for _, item in sorted(trials.values(), key=lambda pair: pair[0]))
