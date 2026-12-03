"""Exact feasible fronts for the routing objective layouts."""

import numpy as np

from algorithms.common.four_objective_front import four_objective_front
from algorithms.common.pareto import feasible_front_indices


def routing_front_indices(objectives, feasible):
    """In the five-objective layout the last column is the discrete crossing count."""
    rows = np.flatnonzero(feasible)
    if not len(rows) or objectives.shape[1] != 5:
        return feasible_front_indices(objectives, feasible)
    values = objectives[rows]
    if not np.isfinite(values).all():
        raise ValueError("feasible objectives contain NaN or Inf")
    keep = np.zeros(len(rows), dtype=bool)
    skyline = np.empty((0, 4))
    order = values[:, -1].argsort(kind="stable")
    for group in np.split(order, np.flatnonzero(np.diff(values[order, -1])) + 1):
        combined = np.vstack((skyline, values[group, :4]))
        front = four_objective_front(combined)
        survivors = group[front[len(skyline):]]
        # Identical four-tuples with a smaller count strictly dominate.
        prior = set(map(tuple, skyline[front[:len(skyline)]]))
        keep[survivors] = [tuple(row) not in prior for row in values[survivors, :4]]
        skyline = np.unique(combined[front], axis=0)
    return rows[keep]
