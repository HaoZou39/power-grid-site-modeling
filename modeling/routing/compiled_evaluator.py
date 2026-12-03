"""Compiled raster evaluation with exact Shapely polygon checks."""

import math

import numpy as np
from shapely.geometry import LineString, Point

from .compiled_geometry import clearance_tower_flags, evaluate_route, evaluate_routes_compact
from .evaluator import RouteEvaluator
from .existing_lines import tower_hits_existing_line
from .geometry import DISTANCE_TOL_M, box_gap
from .types import RouteEvaluation

VIOLATION_NAMES = ("invalid_geometry", "outside_tower_count", "blocked_tower_count", "invalid_dem_count",
                   "tower_overlap_m", "span_excess_m", "turn_excess_rad", "forbidden_crossing_count")


def violation_sum(values, radius, max_span):
    return (values[0] + values[1] + values[2] + values[3] + values[7]
            + values[4] / (2 * radius) + values[5] / max_span + values[6] / math.pi)


def total_violation(values, radius, max_span):
    return float(violation_sum(values, radius, max_span))


class CompiledRouteEvaluator(RouteEvaluator):
    def __init__(self, problem):
        super().__init__(problem)
        self._blocked_distance = self._missing_distance = None

    def building_deficit(self, towers):
        p = self.problem
        target = p.building_clearance_target_m
        gaps = p.building_index.gaps(towers, p.constraints.tower_radius_m, target)
        return target - gaps.min(initial=target)

    def _distance_fields(self):
        if self._blocked_distance is None:
            self._dem, self._blocked = np.asarray(self.problem.dem), np.asarray(self.problem.tower_blocked, dtype=bool)
            empty = np.zeros(1, np.float32)
            self._blocked_distance = empty if self.problem.blocked_distance is None else self.problem.blocked_distance
            self._missing_distance = empty if self.problem.missing_distance is None else self.problem.missing_distance
        return self._blocked_distance, self._missing_distance

    def tower_allowed(self, point):
        p = self.problem
        radius = p.constraints.tower_radius_m
        x, y = float(point[0]), float(point[1])
        blocked_distance, missing_distance = self._distance_fields()
        outside, hit, missing = clearance_tower_flags(
            blocked_distance, missing_distance, self._dem, self._blocked, x, y, radius)
        if outside or hit or missing:
            return False
        if tower_hits_existing_line((x, y), p):
            return False
        limit = radius + DISTANCE_TOL_M
        return not any(box_gap(x, y, zone.bounds) <= limit and Point((x, y)).distance(zone) <= limit
                       for zone in p.no_tower_zones)

    def evaluate(self, route, *, report=False, details=True):
        if report:
            return super().evaluate(route, report=True)
        p, c = self.problem, self.problem.constraints
        points = route.points(p.start, p.end)
        objectives, values, elevations, spans, hits = evaluate_route(points, p.dem, p.tower_blocked,
            p.crossing_mask, c.tower_radius_m, c.max_span_m, math.radians(c.max_turn_deg))
        if p.building_clearance_target_m is not None:
            objectives = np.append(objectives, self.building_deficit(route.towers))
        if p.existing_lines:
            objectives = np.append(objectives, p.line_crossings.count(points))
        if p.no_tower_zones or p.existing_lines:
            for i, point in enumerate(route.towers):
                if hits[i]:
                    continue
                limit = c.tower_radius_m + DISTANCE_TOL_M
                x, y = float(point[0]), float(point[1])
                zone_hit = any(box_gap(x, y, zone.bounds) <= limit and Point((x, y)).distance(zone) <= limit
                               for zone in p.no_tower_zones)
                if zone_hit or tower_hits_existing_line(point, p):
                    values[2] += 1
        if p.no_cross_zones:
            for start, end in zip(points[:-1], points[1:]):
                if (np.linalg.norm(end - start) > 0 and (start >= 0).all() and (end >= 0).all()
                        and (start <= [p.frame.width, p.frame.height]).all() and (end <= [p.frame.width, p.frame.height]).all()):
                    values[7] += any(LineString([start, end]).intersects(zone) for zone in p.no_cross_zones)
        return RouteEvaluation(objectives, dict(zip(VIOLATION_NAMES, values)),
            total_violation(values, c.tower_radius_m, c.max_span_m), elevations if details else np.empty(0),
            [dict(zip(("horizontal_m", "length_3d_m", "crossing_3d_m"), row)) for row in spans] if details else [], [])

    def evaluate_many(self, routes, *, details=True):
        vector = self.problem.no_tower_zones or self.problem.no_cross_zones or self.problem.existing_lines
        if details or len(routes) < 4:
            return [self.evaluate(route, details=details) for route in routes]
        evaluations = self._evaluate_many_compact(routes)
        if not vector:
            return evaluations
        return [self._add_vector_constraints(route, evaluation) for route, evaluation in zip(routes, evaluations)]

    def _disk_meets(self, point, bounds, radius):
        x, y = float(point[0]), float(point[1])
        return x + radius >= bounds[0] and x - radius <= bounds[2] and y + radius >= bounds[1] and y - radius <= bounds[3]

    def _segment_meets(self, start, end, bounds):
        lo = np.minimum(start, end)
        hi = np.maximum(start, end)
        return hi[0] >= bounds[0] and lo[0] <= bounds[2] and hi[1] >= bounds[1] and lo[1] <= bounds[3]

    def _add_vector_constraints(self, route, evaluation):
        """Raster totals stay from the compact kernel. Polygons and centerlines are exact and only where a box can meet them."""
        from .compiled_geometry import tower_flags

        p, c = self.problem, self.problem.constraints
        values = np.array([evaluation.violations[name] for name in VIOLATION_NAMES], dtype=np.float64)
        radius = c.tower_radius_m + DISTANCE_TOL_M
        if p.no_tower_zones or p.existing_lines:
            dem, blocked = np.asarray(p.dem), np.asarray(p.tower_blocked, dtype=bool)
            zone_bounds = [zone.bounds for zone in p.no_tower_zones]
            line_bounds = [line.bounds for line in p.existing_lines]
            for point in route.towers:
                if not any(self._disk_meets(point, bounds, radius) for bounds in (*zone_bounds, *line_bounds)):
                    continue
                _, hit, _ = tower_flags(dem, blocked, float(point[0]), float(point[1]), c.tower_radius_m)
                if hit:
                    continue
                x, y = float(point[0]), float(point[1])
                zone_hit = any(box_gap(x, y, bounds) <= radius and Point((x, y)).distance(zone) <= radius
                               for zone, bounds in zip(p.no_tower_zones, zone_bounds))
                if zone_hit or tower_hits_existing_line(point, p):
                    values[2] += 1
        if p.no_cross_zones:
            points = route.points(p.start, p.end)
            zone_bounds = [zone.bounds for zone in p.no_cross_zones]
            limit = np.array([p.frame.width, p.frame.height], dtype=float)
            for start, end in zip(points[:-1], points[1:]):
                if not any(self._segment_meets(start, end, bounds) for bounds in zone_bounds):
                    continue
                if (np.linalg.norm(end - start) > 0 and (start >= 0).all() and (end >= 0).all()
                        and (start <= limit).all() and (end <= limit).all()
                        and any(LineString([start, end]).intersects(zone) for zone in p.no_cross_zones)):
                    values[7] += 1
        return RouteEvaluation(evaluation.objectives, dict(zip(VIOLATION_NAMES, values)),
                               total_violation(values, c.tower_radius_m, c.max_span_m), np.empty(0), [], [])

    def _evaluate_many_compact(self, routes):
        capacity = max((len(route.towers) for route in routes), default=0)
        towers = np.zeros((len(routes), capacity, 2), dtype=np.float64)
        counts = np.empty(len(routes), dtype=np.int64)
        for index, route in enumerate(routes):
            counts[index] = len(route.towers)
            towers[index, :counts[index]] = route.towers
        objectives, values = evaluate_routes_compact(
            towers, counts, np.asarray(self.problem.start), np.asarray(self.problem.end),
            np.asarray(self.problem.dem), np.asarray(self.problem.tower_blocked, dtype=bool),
            np.asarray(self.problem.crossing_mask, dtype=bool), self.problem.constraints.tower_radius_m,
            self.problem.constraints.max_span_m, math.radians(self.problem.constraints.max_turn_deg))
        if self.problem.building_clearance_target_m is not None:
            objectives = np.column_stack((objectives, [self.building_deficit(route.towers) for route in routes]))
        if self.problem.existing_lines:
            points = np.empty((len(routes), capacity + 2, 2))
            points[:, 0] = self.problem.start
            points[:, 1:-1] = towers
            points[np.arange(len(routes)), counts + 1] = self.problem.end
            objectives = np.column_stack((objectives, self.problem.line_crossings.counts(points, counts)))
        names = VIOLATION_NAMES
        radius, max_span = self.problem.constraints.tower_radius_m, self.problem.constraints.max_span_m
        return [RouteEvaluation(objectives[index], dict(zip(names, values[index])),
                                total_violation(values[index], radius, max_span),
                                np.empty(0), [], []) for index in range(len(routes))]
