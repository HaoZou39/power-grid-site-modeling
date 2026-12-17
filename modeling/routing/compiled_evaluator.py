"""Compiled raster evaluation with exact Shapely polygon checks."""

import math

import numpy as np

from .compiled_geometry import batch_tower_flags, clearance_tower_flags, evaluate_route, evaluate_routes_compact, placeable_points, water_setback_hit
from .context import needs_exact_tower
from .evaluator import RouteEvaluator
from .geometry import DISTANCE_TOL_M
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

    def _pricing_args(self, towers):
        pricing = self.problem.tower_pricing
        costs = self.problem.icing_costs
        icing = None if costs is None else (costs.thresholds, costs.rates, costs.region_ids(towers))
        return (self.problem.pricing_terrain, pricing.unit_prices, math.radians(pricing.straight_turn_limit_deg),
                self.problem.icing_price_limit_m, self.problem.water_query, icing,
                self.problem.terrain_classification_mode == "dem_semantic_fusion", self.problem.missing_distance is not None)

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
        if outside or hit or missing or water_setback_hit(p.water_query, x, y, radius):
            return False
        return not (needs_exact_tower(p) and p.zone_index.tower_hit(x, y, radius + DISTANCE_TOL_M))

    def towers_allowed(self, points):
        """Exact CPU fallback for a batch of finite tower centers."""
        p = self.problem
        radius = p.constraints.tower_radius_m
        blocked_distance, missing_distance = self._distance_fields()
        allowed = placeable_points(points, blocked_distance, missing_distance, self._dem, self._blocked, radius, p.water_query)
        if needs_exact_tower(p):
            allowed[allowed] = ~p.zone_index.tower_hits(points[allowed], radius + DISTANCE_TOL_M)
        return allowed

    def _spans_in_range(self, starts, ends):
        x, y = starts.T
        ex, ey = ends.T
        frame = self.problem.frame
        within = ((x >= 0) & (x <= frame.width) & (ex >= 0) & (ex <= frame.width)
                  & (y >= 0) & (y <= frame.height) & (ey >= 0) & (ey <= frame.height))
        dx, dy = ex - x, ey - y
        length2 = dx * dx + dy * dy
        maximum = self.problem.constraints.max_span_m + DISTANCE_TOL_M
        return within & (length2 > 0) & (length2 <= maximum * maximum)

    def span_allowed(self, start, end):
        if not len(self.problem.span_exclusion_bounds):
            return super().span_allowed(start, end)
        a, b = np.asarray(start, dtype=float), np.asarray(end, dtype=float)
        if a.shape != (2,) or b.shape != (2,):
            raise ValueError("span endpoints must be [2, 2]")
        return bool(self._spans_in_range(a, b)) and not self.problem.span_hit(a, b)

    def spans_allowed(self, starts, ends):
        allowed = self._spans_in_range(starts, ends)
        if len(self.problem.span_exclusion_bounds):
            allowed[allowed] = ~self.problem.span_hits(starts[allowed], ends[allowed])
        return allowed

    def _heading_args(self):
        sh, eh = self.problem.start_heading, self.problem.end_heading
        return (sh is not None, float(sh[0]) if sh is not None else 0., float(sh[1]) if sh is not None else 0.,
                eh is not None, float(eh[0]) if eh is not None else 0., float(eh[1]) if eh is not None else 0.,
                self.problem.start_tower_prices or (0., 0.), self.problem.end_tower_prices or (0., 0.))

    def evaluate(self, route, *, report=False, details=True, tower_types=None):
        if report or tower_types is not None or self.problem.checkpoint is not None:
            checked = super().evaluate(route, report=report, tower_types=tower_types)
            return checked if details or report else checked.compact()
        p, c = self.problem, self.problem.constraints
        points = route.points(p.start, p.end)
        objectives, values, elevations, spans, hits = evaluate_route(points, p.dem, p.tower_blocked,
            p.crossing_mask, c.tower_radius_m, c.max_span_m, math.radians(c.max_turn_deg), *self._pricing_args(route.towers), *self._heading_args())
        if p.building_clearance_target_m is not None:
            objectives = np.append(objectives, self.building_deficit(route.towers))
        if p.existing_lines:
            objectives = np.append(objectives, p.line_crossings.count(points))
        self._count_zone_hits(points, values, hits)
        return RouteEvaluation(objectives, dict(zip(VIOLATION_NAMES, values)),
            total_violation(values, c.tower_radius_m, c.max_span_m), elevations if details else np.empty(0),
            [dict(zip(("horizontal_m", "length_3d_m", "crossing_3d_m"), row)) for row in spans] if details else [], [])

    def evaluate_many(self, routes, *, details=True):
        if self.problem.checkpoint is not None:
            return super().evaluate_many(routes, details=details)
        vector = self.problem.no_tower_zones or self.problem.no_cross_zones or self.problem.existing_lines
        if details or len(routes) < 4:
            return [self.evaluate(route, details=details) for route in routes]
        evaluations = self._evaluate_many_compact(routes)
        if not vector:
            return evaluations
        p = self.problem
        for route, evaluation in zip(routes, evaluations):
            values = np.array([evaluation.violations[name] for name in VIOLATION_NAMES])
            self._count_zone_hits(route.points(p.start, p.end), values)
            evaluation.violations = dict(zip(VIOLATION_NAMES, values))
            evaluation.violation = total_violation(values, p.constraints.tower_radius_m, p.constraints.max_span_m)
        return evaluations

    def _count_zone_hits(self, points, values, blocked=None):
        p = self.problem
        if needs_exact_tower(p):
            radius = p.constraints.tower_radius_m
            towers = points[1:-1] if blocked is None else points[1:-1][~blocked]
            hits = p.zone_index.tower_hits(towers, radius + DISTANCE_TOL_M)
            if blocked is None and hits.any():
                # Compact raster evaluation retains only the total. Count each blocked tower once.
                hits[hits] = ~batch_tower_flags(towers[hits], p.dem, p.tower_blocked, radius, p.water_query)[:, 1]
            values[2] += hits.sum()
        if len(p.span_exclusion_bounds):
            within = ((points >= 0) & (points <= [p.frame.width, p.frame.height])).all(axis=1)
            active = within[:-1] & within[1:] & (np.linalg.norm(np.diff(points, axis=0), axis=1) > 0)
            values[7] += p.span_hits(points[:-1][active], points[1:][active]).sum()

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
            self.problem.constraints.max_span_m, math.radians(self.problem.constraints.max_turn_deg), *self._pricing_args(towers), *self._heading_args())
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
