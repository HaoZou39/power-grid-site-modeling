"""Deterministic, price-guided additions to the completed PILOT search."""

import math

import numpy as np

from algorithms.routing.clearance_screen import meets_clearance
from config.project_config import load_default_config
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.geometry import DISTANCE_TOL_M, heading_deflections, sample_dem, turn_angles
from modeling.routing.pricing import TURN_TOL_RAD, tower_costs
from modeling.routing.terrain import terrain_scorer
from modeling.routing.terrain_classification import point_terrain_classes
from modeling.routing.types import Route
from .straight_sites import straight_sites


def _amounts(problem, xy, angles, slopes):
    classes = (point_terrain_classes(problem.pricing_terrain, xy)
               if problem.terrain_classification_mode == "dem_semantic_fusion" else None)
    return tower_costs(problem.tower_pricing, angles, slopes, sample_dem(problem.dem, xy),
                       icing_limit_m=problem.icing_price_limit_m, icing_costs=problem.icing_costs,
                       xy=xy, terrain_classes=classes)[0]


def _savings(problem, points, slopes, index, sites, site_slopes):
    # The two affected spans change at most three prices, including a fixed checkpoint.
    window = points[np.clip(index[:, None] + np.arange(-2, 3), 0, len(points) - 1)]
    window[:, 2] = sites
    angles = turn_angles(window)
    old = _amounts(problem, points[1:-1], turn_angles(points), slopes)
    local = index[:, None] + np.arange(-1, 2)
    interior = (local > 0) & (local < len(points) - 1)
    positions = local[interior] - 1
    local_slopes = np.pad(slopes, 1)[local]
    local_slopes[:, 1] = site_slopes
    amounts = _amounts(problem, window[:, 1:-1][interior], angles[interior], local_slopes[interior])
    delta = np.zeros_like(angles)
    delta[interior] = old[positions] - amounts
    for endpoint, column, neighbor, sign, heading, rates in (
        (0, 0, 1, 1., problem.start_heading, problem.start_tower_prices),
        (-1, 2, len(points) - 2, -1., problem.end_heading, problem.end_tower_prices),
    ):
        if heading is None:
            continue
        at_edge = index == neighbor
        after = heading_deflections(sign * (sites[at_edge] - points[endpoint]), heading)
        angles[at_edge, column] = after
        if rates is not None:
            limit = math.radians(problem.tower_pricing.straight_turn_limit_deg)
            before = heading_deflections(sign * (points[neighbor] - points[endpoint]), heading)
            old_rate = rates[int(before - limit > TURN_TOL_RAD)]
            delta[at_edge, column] = old_rate - np.where(after - limit > TURN_TOL_RAD, rates[1], rates[0])
    within = (angles <= math.radians(problem.constraints.max_turn_deg) + TURN_TOL_RAD).all(axis=1)
    return np.where(within, delta.sum(axis=1), -np.inf)


def _trials(route, evaluator, terrain, core):
    p = evaluator.problem
    points = route.points(p.start, p.end)
    limit = math.radians(min(p.tower_pricing.straight_turn_limit_deg, p.constraints.max_turn_deg))
    # Keep sampled straight towers just inside the price boundary after a WGS84 round trip.
    angle = limit - min(limit / 2, math.sqrt(np.finfo(float).eps))
    index, sites = straight_sites(points, p.constraints.max_span_m, angle, core,
                                  start_heading=p.start_heading, end_heading=p.end_heading)
    if not len(index):
        return []
    slopes = terrain(sites)[:, 0]
    valid = np.isfinite(slopes)
    radius = p.constraints.tower_radius_m
    if p.building_clearance_filter_m is not None:
        threshold = p.building_clearance_filter_m
        valid[valid] = p.building_index.gaps(sites[valid], radius, threshold) >= threshold
    index, sites = index[valid], sites[valid]
    if not len(index):
        return []
    gain = _savings(p, points, terrain(route.towers)[:, 0], index, sites, slopes[valid])
    cheaper = np.flatnonzero(gain > 0)
    if not len(cheaper):
        return []
    index, sites = index[cheaper], sites[cheaper]
    valid = evaluator.spans_allowed(points[index - 1], sites)
    valid[valid] = evaluator.spans_allowed(sites[valid], points[index[valid] + 1])
    distance = np.linalg.norm(sites - points[index], axis=1)
    trials = []
    for row in np.lexsort((distance, -gain[cheaper])):
        if not valid[row]:
            continue
        i = index[row] - 1
        gaps = np.linalg.norm(route.towers - sites[row], axis=1)
        gaps[i] = np.inf
        if np.any(gaps < 2 * radius - DISTANCE_TOL_M):
            continue
        towers = route.towers.copy()
        towers[i] = sites[row]
        trials.append(Route(towers))
        if len(trials) == core.straighten_cost_trials:
            break
    return trials


def _seeds(problem, config, records):
    feasible = [(r, e) for r, e in records if len(r.towers) and e.is_feasible]
    feasible.sort(key=lambda item: (item[1].objectives[0], item[1].objectives[1]))
    selected = []
    seen = set()
    for start in range(0, len(feasible), config.evaluation_batch_size):
        batch = feasible[start:start + config.evaluation_batch_size]
        allowed = meets_clearance(problem, [r for r, _ in batch])
        for (route, value), ok in zip(batch, allowed, strict=True):
            if not ok:
                continue
            key = route.towers.tobytes()
            if key in seen:
                continue
            seen.add(key)
            if any(value.objectives[0] == e.objectives[0] and len(route.towers) == len(r.towers)
                   and np.all(np.linalg.norm(route.towers - r.towers, axis=1) <= config.front_merge_distance_m)
                   for r, e in selected):
                continue
            selected.append((route, value))
            if len(selected) == config.pilot.core.straighten_cost_routes:
                return selected
    return selected


def search_lower_costs(problem, config, budget, report):
    """Append alternatives without changing any existing record or drawing from a generator."""
    core = config.pilot.core
    active = _seeds(problem, config, budget.records)
    stats = {"seeds": len(active), "evaluations": 0, "improvements": 0}
    if not active:
        return stats
    geometry = CompiledRouteEvaluator(problem)
    terrain = terrain_scorer(geometry, load_default_config().routing_result.terrain_cache_sites)
    for step in range(core.straighten_cost_passes):
        if not active or not budget.remaining_for("straighten_cost"):
            break
        report("validation", f"正在复核近直线塔位和整线预算 {step + 1}/{core.straighten_cost_passes}")
        groups = [_trials(route, geometry, terrain, core) for route, _ in active]
        trials = [route for group in groups for route in group]
        if not trials:
            break
        evaluated = budget.evaluate_many(trials, "straighten_cost")
        stats["evaluations"] += len(evaluated)
        following = []
        start = 0
        for (_, old), group in zip(active, groups, strict=True):
            values = evaluated[start:start + len(group)]
            options = [(route, value) for route, value in zip(group, values)
                       if value.is_feasible and value.objectives[0] < old.objectives[0]]
            if options:
                following.append(min(options, key=lambda item: tuple(item[1].objectives)))
            start += len(group)
        active = following
        stats["improvements"] += len(active)
    return stats
