"""Exact first-occurrence archive, CPU verification and Pareto extraction."""

import time
import numpy as np
from algorithms.common.pareto import feasible_front_indices
from config.project_config import load_default_config
from modeling.routing.evaluator import RouteEvaluator, tower_cache_budget
from .similarity import similar_building_deficits
from .types import RoutingResult


def _pareto_indices(objectives, feasible):
    return feasible_front_indices(objectives, feasible).tolist()


def merge_similar_front(routes, evaluations, pareto, distance_m, building_tolerance=None):
    """Keep objective extrema, then add balanced representatives of geometrically distinct routes."""
    if not pareto:
        return []
    values = np.array([evaluations[i].objectives for i in pareto], dtype=float)
    span = np.ptp(values, axis=0)
    minimum = values.min(axis=0)
    score = ((values - minimum) / np.where(span > 0, span, 1.)).sum(axis=1)
    order = np.argsort(score, kind="stable")
    anchors = {pareto[order[np.flatnonzero(values[order, column] == minimum[column])[0]]]
               for column in np.flatnonzero(span > 0)}
    kept = sorted(anchors)
    for position in order:
        index = pareto[position]
        if index in anchors:
            continue
        towers = routes[index].towers
        deficit = values[position, -1]
        if not any(len(routes[j].towers) == len(towers)
                   and (building_tolerance is None or similar_building_deficits(
                       deficit, evaluations[j].objectives[-1], building_tolerance))
                   and np.all(np.linalg.norm(routes[j].towers - towers, axis=1) <= distance_m) for j in kept):
            kept.append(index)
    return sorted(kept)


def archive_result(problem, config, budget, bounds, expansions, generation,
                   initialization_evaluations, execution, report, reporter):
    records, recorded_times = budget.records, budget.times
    unique = {}
    for index, (route, value) in enumerate(records):
        unique.setdefault(route.towers.tobytes(), (route, value, index + 1, recorded_times[index]))
    routes = [item[0] for item in unique.values()]
    evaluations = [item[1] for item in unique.values()]
    objectives = np.array([value.objectives for value in evaluations], dtype=float).reshape(-1, len(problem.objective_names))
    feasible = np.array([value.is_feasible for value in evaluations], dtype=bool)
    # Search decisions stay on the search evaluator. Only the reported front is checked on CPU.
    pareto = _pareto_indices(objectives, feasible)
    report("validation", "正在用 CPU 精确评价器复核最终帕累托线路")
    started = time.perf_counter()
    reference = RouteEvaluator(problem).cache_geometry_checks(tower_cache_budget(problem, config.context_cache_mib))
    seen = set()
    # 复核值替换后前沿只可能在容差内变动；新进入前沿的线路再补一轮复核。
    pending = list(pareto)
    while pending:
        for index in pending:
            seen.add(index)
            if reporter is not None and (len(seen) - 1) % config.evaluation_batch_size == 0:
                report("validation", f"CPU复核帕累托线路 {len(seen) - 1}/{len(pareto)}")
            checked = reference.evaluate(routes[index])
            if not checked.is_feasible or not np.allclose(checked.objectives, evaluations[index].objectives, rtol=1e-10, atol=1e-8):
                raise RuntimeError("final routing validation disagrees with search evaluation")
            evaluations[index] = checked.compact()
            objectives[index] = checked.objectives
        pareto = _pareto_indices(objectives, feasible)
        pending = [i for i in pareto if i not in seen]
    execution["validation_s"] = time.perf_counter() - started
    execution["validated_routes"] = len(seen)
    started = time.perf_counter()
    tolerance = (load_default_config().routing_result.building_clearance_merge_tolerance_m
                 if problem.building_clearance_target_m is not None else None)
    published = merge_similar_front(routes, evaluations, pareto, config.front_merge_distance_m, tolerance)
    execution["archive_s"] = time.perf_counter() - started
    return RoutingResult(routes, evaluations, pareto, len(records), bounds.lower, bounds.initial_upper,
                         bounds.upper, expansions, budget.stop_reason, generation, initialization_evaluations, execution,
                         np.array([item[2] for item in unique.values()]), np.array([item[3] for item in unique.values()]),
                         published)
