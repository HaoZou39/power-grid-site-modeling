"""Bounded local search on tower footprints for the first displayed representatives."""

import math
from functools import lru_cache, partial

import numpy as np
from shapely.geometry import LineString

from algorithms.routing.three_mode import horizontal_tortuosity
from modeling.routing.geometry import (
    DISTANCE_TOL_M, checkpoint_tower_indices, footprint_terrain, sample_dem, turn_angles,
)
from modeling.routing.pricing import price_towers
from modeling.routing.terrain import terrain_scorer
from modeling.routing.terrain_classification import point_terrain_classes
from modeling.routing.types import Route


class TowerTerrainRefiner:
    def __init__(self, evaluator, config):
        self.evaluator = evaluator
        self.config = config
        rings = [np.zeros((1, 2))]
        radii = [0.]
        self.stage_ends = []
        for stage, distances in enumerate([config.terrain_step_m, *config.terrain_expansion_stages_m]):
            count = config.terrain_directions if stage == 0 else config.terrain_expansion_directions
            angles = np.arange(count) * (2 * np.pi / count)
            directions = np.column_stack([np.cos(angles), np.sin(angles)])
            directions[np.abs(directions) < np.finfo(float).eps] = 0
            rings.extend(step * directions for step in distances)
            radii.extend(distances)
            self.stage_ends.append(sum(len(ring) for ring in rings))
        offsets = np.vstack(rings)
        self.distances = np.repeat(radii, [len(ring) for ring in rings])
        score = terrain_scorer(evaluator, config.terrain_cache_sites)
        self.neighborhood = lru_cache(maxsize=config.terrain_cache_sites)(partial(self._neighborhood, score, offsets))

    def _neighborhood(self, score, offsets, x, y):
        sites = offsets + [x, y]
        scores = score(sites)
        p = self.evaluator.problem
        if p.clearance_distance is not None:
            gaps = p.building_index.gaps(sites, p.constraints.tower_radius_m, p.clearance_distance)
            scores = np.column_stack((scores, -gaps))
        order = np.argsort(scores[:, 1], kind="stable")
        return sites, scores, order

    def _can_move(self, points, indices, max_tortuosity, *, exempt_span=None):
        problem = self.evaluator.problem
        radius = problem.constraints.tower_radius_m
        first, last = indices[0], indices[-1]
        for i in indices:
            distances = np.linalg.norm(points[1:-1] - points[i], axis=1)
            distances[i - 1] = np.inf
            if np.any(distances < 2 * radius - DISTANCE_TOL_M):
                return False
        for i in range(first - 1, last + 1):
            if i == exempt_span:
                continue
            if not self.evaluator.span_allowed(points[i], points[i + 1]):
                return False
        local = points[max(first - 2, 0):last + 3]
        if np.any(turn_angles(local) > math.radians(problem.constraints.max_turn_deg) + 1e-12):
            return False
        if problem.checkpoint is not None and not LineString(points).is_simple:
            return False
        k = horizontal_tortuosity(points)
        return k is not None and (max_tortuosity is None or k <= max_tortuosity)

    def _fixed_neighborhood(self, point):
        problem = self.evaluator.problem
        relief, slope = footprint_terrain(problem.dem, point, problem.constraints.tower_radius_m)
        row = [slope, relief] if problem.clearance_distance is None else [slope, relief, 0.0]
        return np.asarray([point], dtype=float), np.asarray([row], dtype=float), np.zeros(1, dtype=int)

    def refine(self, route, *, max_tortuosity=None):
        problem = self.evaluator.problem
        points = route.points(problem.start, problem.end).copy()
        checkpoint_indices = checkpoint_tower_indices(route.towers, problem.checkpoint)
        locked = set(checkpoint_indices or ())
        exempt_span = checkpoint_indices[0] + 1 if checkpoint_indices is not None else None
        neighborhoods = [
            self._fixed_neighborhood(xy) if idx in locked else self.neighborhood(float(xy[0]), float(xy[1]))
            for idx, xy in enumerate(route.towers)
        ]
        count = len(neighborhoods)
        current = np.zeros(count, dtype=int)
        before = np.array([scores[0, :2] for _, scores, _ in neighborhoods]).reshape(count, 2)
        crossings = problem.line_crossings
        current_count = crossings.count(points) if crossings is not None else 0
        for end in self.stage_ends:
            for _ in range(self.config.terrain_passes):
                changed = False
                ranges = [scores[current[i], 1] for i, (_, scores, _) in enumerate(neighborhoods)]
                for i in np.argsort(-np.asarray(ranges), kind="stable"):
                    if int(i) in locked:
                        continue
                    moved, current_count = self._visit(
                        int(i), neighborhoods, current, points, end, crossings, current_count, max_tortuosity,
                        locked=locked, exempt_span=exempt_span,
                    )
                    changed |= moved
                if not changed:
                    break
        after = np.array([scores[current[i], :2] for i, (_, scores, _) in enumerate(neighborhoods)]).reshape(count, 2)
        displacements = np.linalg.norm(points[1:-1] - route.towers, axis=1)
        return Route(points[1:-1]), {
            "moved_towers": int(np.count_nonzero(displacements)),
            "max_slope_before_deg": float(before[:, 0].max()) if count else None,
            "max_slope_after_deg": float(after[:, 0].max()) if count else None,
            "mean_range_before_m": float(before[:, 1].mean()) if count else None,
            "mean_range_after_m": float(after[:, 1].mean()) if count else None,
            "tower_displacements_m": displacements.tolist(),
            "tower_ranges_before_m": before[:, 1].tolist(),
            "tower_ranges_after_m": after[:, 1].tolist(),
        }

    def _visit(self, i, neighborhoods, current, points, end, crossings, current_count, max_tortuosity, *, locked=(), exempt_span=None):
        _, scores, order = neighborhoods[i]
        relief = scores[:, 1]
        tolerance = self.config.terrain_range_tolerance_m
        old = scores[current[i]]
        if not np.isfinite(old[1]) or old[1] <= tolerance:
            return False, current_count
        eligible = ((order < end) & (old[1] - relief[order] > tolerance + DISTANCE_TOL_M)
                    & (scores[order, 2:] <= old[2:]).all(axis=1))
        offsets = order[eligible]
        if not len(offsets):
            return False, current_count

        # Each group is contiguous and includes the tower under consideration.
        groups = []
        for first in range(i, max(-1, i - 2), -1):
            for last in range(i, min(i + 2, len(current))):
                group = np.arange(first, last + 1)
                if any(int(j) in locked for j in group):
                    continue
                allowed = np.ones(len(offsets), dtype=bool)
                for j in group:
                    if j != i:
                        other = neighborhoods[j][1]
                        allowed &= (other[offsets, 1:] <= other[current[j], 1:]).all(axis=1)
                groups.append((group, allowed, self.distances[current[group]].sum()))

        problem = self.evaluator.problem
        slopes = np.array([neighborhood[1][current[j], 0] for j, neighborhood in enumerate(neighborhoods)])

        def budget(line, terrain):
            classes = (point_terrain_classes(problem.pricing_terrain, line[1:-1])
                       if problem.terrain_classification_mode == "dem_semantic_fusion" else None)
            return price_towers(problem.tower_pricing, turn_angles(line), terrain,
                                sample_dem(problem.dem, line[1:-1]), icing_limit_m=problem.icing_price_limit_m,
                                icing_costs=problem.icing_costs, xy=line[1:-1],
                                terrain_classes=classes)[0]

        current_budget = budget(points, slopes)
        best_relief = least_movement = math.inf
        moves = []
        for rank, offset in enumerate(offsets):
            if relief[offset] > best_relief + tolerance + DISTANCE_TOL_M:
                break
            for group, allowed, previous_distance in groups:
                movement = len(group) * self.distances[offset] - previous_distance
                if not allowed[rank] or movement > least_movement + DISTANCE_TOL_M:
                    continue
                trial = points.copy()
                indices = group + 1
                trial[indices] = [neighborhoods[j][0][offset] for j in group]
                if not self._can_move(trial, indices, max_tortuosity, exempt_span=exempt_span):
                    continue
                trial_slopes = slopes.copy()
                trial_slopes[group] = [neighborhoods[j][1][offset, 0] for j in group]
                if budget(trial, trial_slopes) > current_budget:
                    continue
                count = current_count
                if crossings is not None:
                    local = slice(indices[0] - 1, indices[-1] + 2)
                    if crossings.may_touch(np.vstack((trial[local], points[indices]))):
                        count = crossings.count(trial)
                        if count > current_count:
                            continue
                best_relief = min(best_relief, relief[offset])
                if movement < least_movement - DISTANCE_TOL_M:
                    moves.clear()
                    least_movement = movement
                moves.append((trial, group, offset, count))

        if not moves:
            return False, current_count
        trial, group, offset, count = self._break_ties(moves) if len(moves) > 1 else moves[0]
        points[:] = trial
        current[group] = offset
        return True, count

    def _break_ties(self, moves):
        # Only equal-displacement options need span costs. Skip raster traversal for unique shortest lines.
        spans = []
        for points, *_ in moves:
            horizontal = np.linalg.norm(np.diff(points, axis=0), axis=1)
            elevations = sample_dem(self.evaluator.problem.dem, points)
            spatial = np.hypot(horizontal, np.diff(elevations))
            spans.append((horizontal, spatial))
        lengths = [float(spatial.sum()) for _, spatial in spans]
        shortest = min(lengths)
        indices = [i for i, length in enumerate(lengths) if length <= shortest + DISTANCE_TOL_M]
        fewest = min(moves[i][3] for i in indices)
        tied = [i for i in indices if moves[i][3] == fewest]
        if len(tied) == 1:
            return moves[tied[0]]

        def crossing_length(i):
            points = moves[i][0]
            horizontal, spatial = spans[i]
            return sum(self.evaluator.crossing_length(a, b) * s / h
                       for a, b, h, s in zip(points, points[1:], horizontal, spatial))

        return moves[min(tied, key=crossing_length)]
