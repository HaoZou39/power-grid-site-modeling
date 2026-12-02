"""Bounded local search on tower footprints for the first displayed representatives."""

import math
from functools import lru_cache, partial

import numpy as np

from algorithms.routing.three_mode import horizontal_tortuosity
from modeling.routing.geometry import DISTANCE_TOL_M, footprint_slope, turn_angles
from modeling.routing.types import Route


class TowerTerrainRefiner:
    def __init__(self, evaluator, config):
        self.evaluator = evaluator
        self.config = config
        angles = np.arange(config.terrain_directions) * (2 * np.pi / config.terrain_directions)
        directions = np.column_stack([np.cos(angles), np.sin(angles)])
        directions[np.abs(directions) < np.finfo(float).eps] = 0
        offsets = np.vstack([np.zeros((1, 2)), *(step * directions for step in config.terrain_step_m)])
        self.neighborhood = lru_cache(maxsize=config.terrain_cache_sites)(partial(self._neighborhood, evaluator, offsets))

    @staticmethod
    def _neighborhood(evaluator, offsets, x, y):
        problem = evaluator.problem
        sites = offsets + [x, y]
        scores = np.full((len(sites), 2), np.inf)
        for i, point in enumerate(sites):
            rows, cols, outside, blocked, missing = evaluator.tower_check(point)
            if outside or blocked or missing:
                continue
            heights = problem.dem[rows, cols]
            slope = footprint_slope(problem.dem, rows, cols)
            scores[i] = slope, float(heights.max()) - float(heights.min())
        order = np.lexsort((np.arange(len(sites)), scores[:, 1], scores[:, 0]))
        return sites, scores, order

    def _can_move(self, points, indices):
        problem = self.evaluator.problem
        radius = problem.constraints.tower_radius_m
        first, last = indices[0], indices[-1]
        for i in indices:
            distances = np.linalg.norm(points[1:-1] - points[i], axis=1)
            distances[i - 1] = np.inf
            if np.any(distances < 2 * radius - DISTANCE_TOL_M):
                return False
        for i in range(first - 1, last + 1):
            if not self.evaluator.span_allowed(points[i], points[i + 1]):
                return False
        local = points[max(first - 2, 0):last + 3]
        if np.any(turn_angles(local) > math.radians(problem.constraints.max_turn_deg) + 1e-12):
            return False
        k = horizontal_tortuosity(points)
        return k is not None and k <= self.config.max_tortuosity

    def refine(self, route):
        problem = self.evaluator.problem
        points = route.points(problem.start, problem.end).copy()
        neighborhoods = [self.neighborhood(float(x), float(y)) for x, y in route.towers]
        count = len(neighborhoods)
        current = np.zeros(count, dtype=int)
        before = np.array([scores[0] for _, scores, _ in neighborhoods]).reshape(count, 2)
        for _ in range(self.config.terrain_passes):
            changed = False
            slopes = [scores[current[i], 0] for i, (_, scores, _) in enumerate(neighborhoods)]
            for i in np.argsort(-np.asarray(slopes), kind="stable"):
                changed |= self._visit(int(i), neighborhoods, current, points)
            if not changed:
                break
        after = np.array([scores[current[i]] for i, (_, scores, _) in enumerate(neighborhoods)]).reshape(count, 2)
        return Route(points[1:-1]), {
            "moved_towers": int(np.count_nonzero(current)),
            "max_slope_before_deg": float(before[:, 0].max()) if count else None,
            "max_slope_after_deg": float(after[:, 0].max()) if count else None,
            "mean_range_before_m": float(before[:, 1].mean()) if count else None,
            "mean_range_after_m": float(after[:, 1].mean()) if count else None,
            "tower_ranges_before_m": before[:, 1].tolist(),
            "tower_ranges_after_m": after[:, 1].tolist(),
        }

    def _visit(self, i, neighborhoods, current, points):
        _, scores, order = neighborhoods[i]
        old = scores[current[i]]
        if not np.isfinite(old).all() or (old == 0).all():
            return False
        neighbors = [j for j in (i - 1, i + 1) if 0 <= j < len(current)]
        groups = [[i], *[sorted((i, j)) for j in neighbors]]
        if len(neighbors) == 2:
            groups.append([i - 1, i, i + 1])
        for offset in order:
            score = scores[offset]
            if not np.all(score <= old) or not np.any(score < old):
                continue
            for group in groups:
                if any(j != i and not np.all(neighborhoods[j][1][offset] <= neighborhoods[j][1][current[j]]) for j in group):
                    continue
                indices = np.asarray(group) + 1  # points includes the two fixed endpoints
                previous = points[indices].copy()
                points[indices] = [neighborhoods[j][0][offset] for j in group]
                if self._can_move(points, indices):
                    current[group] = offset
                    return True
                points[indices] = previous
        return False
