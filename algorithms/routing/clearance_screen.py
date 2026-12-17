"""Select a clearance-qualified front from the full search archive."""

import numpy as np

from algorithms.routing.pareto import routing_front_indices
from modeling.routing.geometry import checkpoint_tower_indices


def meets_clearance(problem, routes):
    threshold = problem.building_clearance_filter_m
    if threshold is None:
        return np.ones(len(routes), dtype=bool)
    towers = []
    for route in routes:
        xy = route.towers
        if problem.checkpoint is not None and len(xy) >= 2:
            indices = checkpoint_tower_indices(xy, problem.checkpoint)
            if indices is not None:
                keep = np.ones(len(xy), dtype=bool)
                keep[list(indices)] = False
                xy = xy[keep]
        towers.append(xy)
    counts = np.array([len(xy) for xy in towers], dtype=np.intp)
    xy = np.concatenate(towers) if len(towers) else np.empty((0, 2), dtype=float)
    gaps = problem.building_index.gaps(xy, problem.constraints.tower_radius_m, threshold) if len(xy) else np.empty(0, dtype=float)
    # A leading zero in the prefix sum also handles routes with no new towers.
    failures = np.r_[0, np.cumsum(gaps < threshold)]
    ends = np.r_[0, np.cumsum(counts)]
    return np.diff(failures[ends]) == 0


def clearance_front(result, evaluator, batch_size):
    problem = evaluator.problem
    feasible = np.fromiter((e.is_feasible for e in result.evaluations), dtype=bool)
    eligible = np.flatnonzero(feasible)
    for start in range(0, len(eligible), batch_size):
        batch = eligible[start:start + batch_size]
        feasible[batch] = meets_clearance(problem, [result.routes[i] for i in batch])

    objectives = np.array([e.objectives for e in result.evaluations])
    checked = {}
    while True:
        front = routing_front_indices(objectives, feasible)
        pending = [i for i in front if i not in checked]
        if not pending:
            return front, checked, int(feasible.sum())
        # Replacing approximate values can expose a previously dominated candidate.
        for i in pending:
            evaluation = evaluator.evaluate(result.routes[i], report=True)
            checked[i] = evaluation
            feasible[i] = evaluation.is_feasible
            objectives[i] = evaluation.objectives
