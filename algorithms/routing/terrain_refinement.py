"""Bounded local search on tower footprints for the first displayed representatives."""

import math
from functools import lru_cache, partial

import numpy as np

from algorithms.routing.three_mode import horizontal_tortuosity
from modeling.routing.geometry import DISTANCE_TOL_M, turn_angles
from modeling.routing.terrain import terrain_scorer
from modeling.routing.types import Route


class TowerTerrainRefiner:
    def __init__(self, evaluator, config):
        self.evaluator = evaluator
        self.config = config
        rings = [np.zeros((1, 2))]
        self.stage_ends = []
        for stage, distances in enumerate([config.terrain_step_m, *config.terrain_expansion_stages_m]):
            count = config.terrain_directions if stage == 0 else config.terrain_expansion_directions
            angles = np.arange(count) * (2 * np.pi / count)
            directions = np.column_stack([np.cos(angles), np.sin(angles)])
            directions[np.abs(directions) < np.finfo(float).eps] = 0
            rings.extend(step * directions for step in distances)
            self.stage_ends.append(sum(len(ring) for ring in rings))
        offsets = np.vstack(rings)
        score = terrain_scorer(evaluator, config.terrain_cache_sites)
        self.neighborhood = lru_cache(maxsize=config.terrain_cache_sites)(partial(self._neighborhood, score, offsets))

    def _neighborhood(self, score, offsets, x, y):
        sites = offsets + [x, y]
        scores = score(sites)
        p = self.evaluator.problem
        if p.clearance_distance is not None:
            gaps = p.building_index.gaps(sites, p.constraints.tower_radius_m, p.clearance_distance)
            scores = np.column_stack((scores, -gaps))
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
        before = np.array([scores[0, :2] for _, scores, _ in neighborhoods]).reshape(count, 2)
        crossings = problem.line_crossings
        current_count = crossings.count(points) if crossings is not None else 0
        for end in self.stage_ends:
            for _ in range(self.config.terrain_passes):
                changed = False
                slopes = [scores[current[i], 0] for i, (_, scores, _) in enumerate(neighborhoods)]
                for i in np.argsort(-np.asarray(slopes), kind="stable"):
                    moved, current_count = self._visit(int(i), neighborhoods, current, points, end, crossings, current_count)
                    changed |= moved
                if not changed:
                    break
        after = np.array([scores[current[i], :2] for i, (_, scores, _) in enumerate(neighborhoods)]).reshape(count, 2)
        return Route(points[1:-1]), {
            "moved_towers": int(np.count_nonzero(current)),
            "max_slope_before_deg": float(before[:, 0].max()) if count else None,
            "max_slope_after_deg": float(after[:, 0].max()) if count else None,
            "mean_range_before_m": float(before[:, 1].mean()) if count else None,
            "mean_range_after_m": float(after[:, 1].mean()) if count else None,
            "tower_ranges_before_m": before[:, 1].tolist(),
            "tower_ranges_after_m": after[:, 1].tolist(),
        }

    def _visit(self, i, neighborhoods, current, points, end, crossings, current_count):
        _, scores, order = neighborhoods[i]
        old = scores[current[i]]
        if not np.isfinite(old).all() or (old[:2] == 0).all():
            return False, current_count
        neighbors = [j for j in (i - 1, i + 1) if 0 <= j < len(current)]
        groups = [[i], *[sorted((i, j)) for j in neighbors]]
        if len(neighbors) == 2:
            groups.append([i - 1, i, i + 1])
        eligible = (scores <= old).all(axis=1) & (scores[:, :2] < old[:2]).any(axis=1)
        for offset in order[(order < end) & eligible[order]]:
            for group in groups:
                if any(j != i and not np.all(neighborhoods[j][1][offset] <= neighborhoods[j][1][current[j]]) for j in group):
                    continue
                indices = np.asarray(group) + 1  # points includes the two fixed endpoints
                previous = points[indices].copy()
                points[indices] = [neighborhoods[j][0][offset] for j in group]
                if self._can_move(points, indices):
                    count = current_count
                    if crossings is not None:
                        # Include both fixed neighbours. The swept box encloses old and new spans.
                        local = points[indices[0] - 1:indices[-1] + 2]
                        if crossings.may_touch(np.vstack((local, previous))):
                            count = crossings.count(points)
                    if count <= current_count:
                        current[group] = offset
                        return True, count
                points[indices] = previous
        return False, current_count
