"""Select a clearance-qualified front from the full three-objective search archive."""

import numpy as np

from algorithms.common.pareto import feasible_front_indices


def clearance_front(result, evaluator, batch_size):
    problem = evaluator.problem
    threshold = problem.building_clearance_filter_m
    feasible = np.fromiter((e.is_feasible for e in result.evaluations), dtype=bool)
    eligible = np.flatnonzero(feasible)
    for start in range(0, len(eligible), batch_size):
        batch = eligible[start:start + batch_size]
        towers = [result.routes[i].towers for i in batch]
        counts = np.array([len(xy) for xy in towers])
        xy = np.concatenate(towers)
        gaps = problem.building_index.gaps(xy, problem.constraints.tower_radius_m, threshold)
        # A leading zero in the prefix sum also handles routes with no new towers.
        failures = np.r_[0, np.cumsum(gaps < threshold)]
        ends = np.r_[0, np.cumsum(counts)]
        feasible[batch] = np.diff(failures[ends]) == 0

    objectives = np.array([e.objectives for e in result.evaluations])
    checked = {}
    while True:
        front = feasible_front_indices(objectives, feasible)
        pending = [i for i in front if i not in checked]
        if not pending:
            return front, checked, int(feasible.sum())
        # Replacing approximate values can expose a previously dominated candidate.
        for i in pending:
            evaluation = evaluator.evaluate(result.routes[i], report=True)
            checked[i] = evaluation
            feasible[i] = evaluation.is_feasible
            objectives[i] = evaluation.objectives
