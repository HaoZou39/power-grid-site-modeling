"""One source of routing objectives, feasibility and final diagnostics."""

from __future__ import annotations

import math
from collections import OrderedDict
import numpy as np
import torch
from shapely.geometry import Point, LineString

from .context import RoutingProblem
from .existing_lines import tower_hits_existing_line
from .line_crossings import reference_crossings
from .building_clearance import reference_gaps
from .geometry import (CHECKPOINT_DISTANCE_TOL_M, DISTANCE_TOL_M, checkpoint_tower_indices,
                       circle_cells, footprint_terrain,
                       heading_turn_angle, mask_intersection_length, sample_dem, turn_angles,
                       validate_checkpoint_footprints)
from .pricing import TURN_TOL_RAD, price_towers
from .terrain_classification import point_terrain_classes
from .types import Route, RouteEvaluation


def tower_cache_budget(problem, context_cache_mib):
    raster_bytes = sum(getattr(problem, name).nbytes for name in ("dem", "landuse", "road_control", "tower_blocked", "crossing_mask"))
    return min(64 * 1024**2, max(0, context_cache_mib * 1024**2 - raster_bytes) // 2)


def _remember(cache, key, value, capacity):
    cache[key] = value
    if len(cache) > capacity:
        cache.popitem(last=False)
    return value


class RouteEvaluator:
    def __init__(self, problem: RoutingProblem):
        self.problem = problem
        self._tower_cache = OrderedDict()
        self._tower_cache_capacity = 0
        self._crossing_cache = OrderedDict()
        self._crossing_cache_capacity = 0
        if not np.isfinite(sample_dem(problem.dem, np.vstack([problem.start, problem.end]))).all():
            raise ValueError("fixed connection points require valid DEM elevations")
        if problem.checkpoint is not None:
            validate_checkpoint_footprints(problem.dem, problem.checkpoint, problem.constraints.tower_radius_m)

    def cache_tower_checks(self, budget_bytes):
        radius = self.problem.constraints.tower_radius_m
        side = 2 * math.ceil(radius) + 5
        window_cells = min(side, self.problem.frame.width) * min(side, self.problem.frame.height)
        self._tower_cache_capacity = budget_bytes // (16 * window_cells + 1024)
        self._tower_cache.clear()
        return self

    def cache_geometry_checks(self, budget_bytes):
        self.cache_tower_checks(budget_bytes // 2)
        self._crossing_cache_capacity = (budget_bytes - budget_bytes // 2) // 512
        self._crossing_cache.clear()
        return self

    def crossing_length(self, start, end):
        if not self._crossing_cache_capacity:
            return mask_intersection_length(start, end, self.problem.crossing_mask)
        # Ordered endpoints preserve the reference's direction-dependent rounding.
        key = (float(start[0]), float(start[1]), float(end[0]), float(end[1]))
        if key in self._crossing_cache:
            self._crossing_cache.move_to_end(key)
            return self._crossing_cache[key]
        value = mask_intersection_length(start, end, self.problem.crossing_mask)
        return _remember(self._crossing_cache, key, value, self._crossing_cache_capacity)

    def tower_check(self, point: np.ndarray):
        key = (float(point[0]), float(point[1]))
        if self._tower_cache_capacity and key in self._tower_cache:
            self._tower_cache.move_to_end(key)
            return self._tower_cache[key]
        problem, radius = self.problem, self.problem.constraints.tower_radius_m
        rows, cols = circle_cells(point, radius, problem.dem.shape)
        outside = not (radius <= point[0] <= problem.frame.width - radius and radius <= point[1] <= problem.frame.height - radius)
        blocked = bool(problem.tower_blocked[rows, cols].any())
        if not blocked and problem.constraints.water_setback_m > 0:
            setback = problem.constraints.water_setback_m
            gap = reference_gaps(problem.landuse, [point], radius, setback, land_class=5)[0]
            blocked = gap < setback
        blocked |= self.tower_hits_vector_exclusion(point)
        missing = not np.isfinite(sample_dem(problem.dem, np.asarray(point).reshape(1, 2))).all()
        missing |= not np.isfinite(problem.dem[rows, cols]).all()
        result = rows, cols, outside, blocked, missing
        if self._tower_cache_capacity:
            rows.flags.writeable = cols.flags.writeable = False
            _remember(self._tower_cache, key, result, self._tower_cache_capacity)
        return result

    def tower_hits_vector_exclusion(self, point: np.ndarray) -> bool:
        problem = self.problem
        limit = problem.constraints.tower_radius_m + DISTANCE_TOL_M
        return (any(Point(point).distance(zone) <= limit for zone in problem.no_tower_zones)
                or tower_hits_existing_line(point, problem))

    def tower_allowed(self, point: np.ndarray) -> bool:
        return not any(self.tower_check(point)[2:])

    def span_allowed(self, start, end) -> bool:
        start, end = np.asarray(start, dtype=float), np.asarray(end, dtype=float)
        if start.shape != (2,) or end.shape != (2,):
            raise ValueError("span endpoints must be [2, 2]")
        if (not np.isfinite(start).all() or not np.isfinite(end).all()
                or (start < 0).any() or (end < 0).any()
                or (start > [self.problem.frame.width, self.problem.frame.height]).any()
                or (end > [self.problem.frame.width, self.problem.frame.height]).any()):
            return False
        delta = end - start
        length2 = float(delta[0] * delta[0] + delta[1] * delta[1])
        max_length = self.problem.constraints.max_span_m + DISTANCE_TOL_M
        if not (0 < length2 <= max_length * max_length):
            return False
        return not self.problem.span_hit(start, end)

    def extension_allowed(self, points, target, *, fixed_endpoint=False) -> bool:
        """Check one extension of an already valid prefix, including its last turn."""
        points, target = np.asarray(points, dtype=float), np.asarray(target, dtype=float)
        if points.ndim != 2 or points.shape[1] != 2 or len(points) < 1 or target.shape != (2,):
            raise ValueError("path prefix and target must contain 2D coordinates")
        if not self.span_allowed(points[-1], target):
            return False
        if fixed_endpoint:
            if not np.array_equal(target, self.problem.end):
                raise ValueError("fixed extension must end at the configured connection point")
        elif not self.tower_allowed(target):
            return False
        if not fixed_endpoint and len(points) > 1:
            minimum = 2 * self.problem.constraints.tower_radius_m - DISTANCE_TOL_M
            if minimum > 0 and (np.sum((points[1:] - target) ** 2, axis=1) < minimum * minimum).any():
                return False
        max_turn = math.radians(self.problem.constraints.max_turn_deg)
        if len(points) == 1 and self.problem.start_heading is not None:
            if heading_turn_angle(self.problem.start_heading, target - points[0]) - max_turn > 1e-12:
                return False
        if len(points) > 1:
            previous = points[-1] - points[-2]
            current = target - points[-1]
            if heading_turn_angle(previous, current) - max_turn > 1e-12:
                return False
        if fixed_endpoint and self.problem.end_heading is not None:
            if heading_turn_angle(target - points[-1], self.problem.end_heading) - max_turn > 1e-12:
                return False
        return True

    def evaluate(self, route: Route, *, report: bool = False, tower_types=None) -> RouteEvaluation:
        problem, towers = self.problem, route.towers
        constraints = problem.constraints
        radius = constraints.tower_radius_m
        points = route.points(problem.start, problem.end)
        lengths = np.linalg.norm(np.diff(points, axis=0), axis=1)
        cp_pair = checkpoint_tower_indices(towers, problem.checkpoint)
        cp_span = cp_pair[0] + 1 if cp_pair is not None else -1
        missing_checkpoint = problem.checkpoint is not None and cp_pair is None
        self_crossing = problem.checkpoint is not None and not LineString(points).is_simple
        violations = {
            "invalid_geometry": float(np.count_nonzero(lengths == 0)) + float(missing_checkpoint) + float(self_crossing),
            "outside_tower_count": 0.0,
            "blocked_tower_count": 0.0, "invalid_dem_count": 0.0,
            "tower_overlap_m": 0.0, "span_excess_m": 0.0, "turn_excess_rad": 0.0,
            "forbidden_crossing_count": 0.0,
        }
        elevations = sample_dem(problem.dem, points)
        violations["invalid_dem_count"] = float(np.count_nonzero(~np.isfinite(elevations[[0, -1]])))
        # Same predicates as the totals above. Indexes are collected only for a report.
        details = [] if report else None
        slopes = []
        ranges = [] if report else None
        if report:
            for endpoint, elevation in (("start", elevations[0]), ("end", elevations[-1])):
                if not np.isfinite(elevation):
                    details.append({"kind": "invalid_dem", "endpoint": endpoint})
            if self_crossing:
                details.append({"kind": "self_intersection"})
            if missing_checkpoint:
                details.append({"kind": "missing_checkpoint"})
            for index in np.flatnonzero(lengths == 0):
                details.append({"kind": "invalid_geometry", "span": int(index) + 1})
        for index, point in enumerate(towers):
            is_cp = cp_pair is not None and index in cp_pair
            rows, cols, outside, blocked, missing = self.tower_check(point)
            violations["outside_tower_count"] += int(outside)
            if not is_cp:
                violations["blocked_tower_count"] += int(blocked)
            relief, slope = footprint_terrain(problem.dem, point, radius, cells=(rows, cols))
            missing |= not np.isfinite(slope)
            violations["invalid_dem_count"] += int(missing)
            slopes.append(slope)
            if ranges is not None:
                ranges.append(relief)
                number = index + 1
                if blocked and not is_cp:
                    detail = {"kind": "blocked", "tower": number}
                    setback = constraints.water_setback_m
                    if setback > 0:
                        gap = reference_gaps(problem.landuse, [point], radius, setback, land_class=5)[0]
                        if gap < setback:
                            detail.update(water_gap_m=float(gap), limit_m=setback)
                    details.append(detail)
                if outside:
                    details.append({"kind": "outside", "tower": number})
                if missing:
                    details.append({"kind": "invalid_dem", "tower": number})
        if len(towers) > 1:
            left, right = np.triu_indices(len(towers), 1)
            overlap = 2 * radius - np.linalg.norm(towers[left] - towers[right], axis=1)
            if cp_pair is not None:
                fixed = (left == cp_pair[0]) & (right == cp_pair[1])
                overlap[fixed & (overlap <= CHECKPOINT_DISTANCE_TOL_M)] = 0.
            violations["tower_overlap_m"] = float(overlap[overlap > DISTANCE_TOL_M].sum())
            if report:
                for index in np.flatnonzero(overlap > DISTANCE_TOL_M):
                    details.append({"kind": "tower_overlap", "towers": [int(left[index]) + 1, int(right[index]) + 1],
                                    "overlap_m": float(overlap[index])})
        excess = lengths - constraints.max_span_m
        if cp_span >= 0:
            excess[cp_span] = 0.0
        violations["span_excess_m"] = float(excess[excess > DISTANCE_TOL_M].sum())
        if report:
            for index in np.flatnonzero(excess > DISTANCE_TOL_M):
                details.append({"kind": "span_excess", "span": int(index) + 1,
                                "length_m": float(lengths[index]), "limit_m": float(constraints.max_span_m)})
        angles = turn_angles(points)
        max_turn_rad = math.radians(constraints.max_turn_deg)
        angle_excess = angles - max_turn_rad
        violations["turn_excess_rad"] = float(angle_excess[angle_excess > 1e-12].sum())
        if report:
            limit_deg = float(constraints.max_turn_deg)
            for index in np.flatnonzero(angle_excess > 1e-12):
                details.append({"kind": "turn_excess", "tower": int(index) + 1,
                                "angle_deg": float(np.degrees(angles[index])), "limit_deg": limit_deg})
        endpoint_cost = 0.
        straight_limit = math.radians(problem.tower_pricing.straight_turn_limit_deg)
        if problem.start_heading is not None and lengths[0] > 0:
            boundary = heading_turn_angle(problem.start_heading, points[1] - points[0])
            if problem.start_tower_prices is not None:
                endpoint_cost += problem.start_tower_prices[int(boundary - straight_limit > TURN_TOL_RAD)]
            if boundary - max_turn_rad > 1e-12:
                violations["turn_excess_rad"] += boundary - max_turn_rad
                if report:
                    details.append({"kind": "turn_excess", "endpoint": "start",
                                    "angle_deg": float(np.degrees(boundary)), "limit_deg": float(constraints.max_turn_deg)})
        if problem.end_heading is not None and lengths[-1] > 0:
            boundary = heading_turn_angle(points[-1] - points[-2], problem.end_heading)
            if problem.end_tower_prices is not None:
                endpoint_cost += problem.end_tower_prices[int(boundary - straight_limit > TURN_TOL_RAD)]
            if boundary - max_turn_rad > 1e-12:
                violations["turn_excess_rad"] += boundary - max_turn_rad
                if report:
                    details.append({"kind": "turn_excess", "endpoint": "end",
                                    "angle_deg": float(np.degrees(boundary)), "limit_deg": float(constraints.max_turn_deg)})
        spatial = np.hypot(lengths, np.diff(elevations))
        spans, crossing = [], 0.0
        # Outside points are invalid before crossing traversal; do not allocate an unbounded walk.
        within = ((points >= 0).all(axis=1) & (points[:, 0] <= problem.frame.width) & (points[:, 1] <= problem.frame.height))
        for index, (start, end) in enumerate(zip(points[:-1], points[1:])):
            amount = 0.0
            cluster_measure = None
            is_cp_span = index == cp_span
            if lengths[index] > 0 and within[index:index + 2].all():
                horizontal = self.crossing_length(start, end)
                amount = float(spatial[index] * horizontal / lengths[index])
                if not is_cp_span:
                    if report and problem.engineering_rules_version == 1 and problem.building_cluster_zones:
                        line = LineString((start, end))
                        nearest, gap = problem.building_cluster_index.nearest_span_zone(line)
                        cluster_measure = {"cluster_id": problem.building_cluster_ids[nearest] if problem.building_cluster_ids else str(nearest + 1),
                                           "gap_m": gap, "limit_m": problem.highrise_clearance_m}
                        crossed = any(line.intersects(zone) for zone in problem.manual_span_zones)
                        if crossed:
                            details.append({"kind": "forbidden_crossing", "span": index + 1})
                        if gap == 0 or gap < problem.highrise_clearance_m:
                            crossed = True
                            details.append({"kind": "highrise_clearance", "span": index + 1, **cluster_measure})
                    else:
                        crossed = bool(problem.no_cross_zones) and problem.zone_index.span_hit(start, end)
                        if report and crossed:
                            details.append({"kind": "forbidden_crossing", "span": index + 1})
                    if problem.check_parallel_lines:
                        gap, angle = problem.line_crossings.parallel_conflict(start, end, constraints)
                        if math.isfinite(gap):
                            crossed = True
                            if report:
                                details.append({"kind": "parallel_clearance", "span": index + 1, "gap_m": gap,
                                                "angle_deg": angle, "limit_m": constraints.parallel_line_clearance_m,
                                                "limit_deg": constraints.parallel_line_angle_deg})
                    violations["forbidden_crossing_count"] += int(crossed)
            crossing += amount
            span_row = {"horizontal_m": float(lengths[index]), "length_3d_m": float(spatial[index]), "crossing_3d_m": amount}
            if is_cp_span:
                span_row["checkpoint_exempt"] = True
            if cluster_measure is not None:
                span_row["highrise_clearance"] = cluster_measure
            spans.append(span_row)
        violation = sum(value for key, value in violations.items() if key not in {"tower_overlap_m", "span_excess_m", "turn_excess_rad"})
        violation += violations["tower_overlap_m"] / (2 * radius) + violations["span_excess_m"] / constraints.max_span_m + violations["turn_excess_rad"] / math.pi
        terrain_classes = (point_terrain_classes(problem.pricing_terrain, towers)
                           if problem.terrain_classification_mode == "dem_semantic_fusion" else None)
        investment, costs = price_towers(problem.tower_pricing, angles, slopes, elevations[1:-1],
                                         icing_limit_m=problem.icing_price_limit_m, icing_costs=problem.icing_costs,
                                         xy=towers, report=report, tower_types=tower_types,
                                         terrain_classes=terrain_classes)
        objectives = np.array([investment + endpoint_cost, spatial.sum(), crossing], dtype=float)
        target = problem.building_clearance_target_m
        if target is not None:
            free_towers = np.delete(towers, list(cp_pair), axis=0) if cp_pair is not None else towers
            gaps = reference_gaps(problem.landuse, free_towers, radius, target)
            objectives = np.append(objectives, target - gaps.min(initial=target))
        if problem.existing_lines:
            objectives = np.append(objectives, reference_crossings(points, problem.existing_lines))
        objectives[~np.isfinite(objectives)] = math.inf
        return RouteEvaluation(objectives, violations, float(violation), elevations, spans, slopes if report else [],
                               tower_ranges_m=ranges, violation_details=details or [], tower_costs=costs)

    def batch(self, routes: list[Route]) -> tuple[torch.Tensor, torch.Tensor]:
        evaluations = self.evaluate_many(routes)
        return (torch.as_tensor(np.array([item.objectives for item in evaluations]).reshape(-1, len(self.problem.objective_names))),
                torch.tensor([item.violation for item in evaluations], dtype=torch.float64))

    def evaluate_many(self, routes, *, details=True):
        results = [self.evaluate(route) for route in routes]
        return results if details else [value.compact() for value in results]

    def padded_batch(self, towers: torch.Tensor, counts: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        if towers.ndim != 3 or towers.shape[2] != 2 or counts.shape != (len(towers),):
            raise ValueError("expected towers [B, K, 2] and counts [B]")
        if counts.dtype not in (torch.int32, torch.int64) or torch.any(counts < 0) or torch.any(counts > towers.shape[1]):
            raise ValueError("tower counts must be integers within [0, K]")
        return self.batch([Route(row[:int(count)].detach().cpu().numpy()) for row, count in zip(towers, counts)])
