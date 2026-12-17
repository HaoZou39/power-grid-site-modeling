"""Convex inner regions around a sampled chain. Outer geometry is never used as a certificate."""

from dataclasses import replace
import math

import numpy as np
import shapely

from modeling.routing.building_clearance import reference_gaps
from modeling.routing.evaluator import RouteEvaluator


def _footprint_radius(p, point, bound, tolerance):
    """Moving a tower by d sweeps a subset of the footprint enlarged by d."""
    low, high = 0., bound
    while high - low > tolerance:
        movement = (low + high) / 2
        c = replace(p.constraints, tower_radius_m=p.constraints.tower_radius_m + movement)
        expanded = replace(p, constraints=c)
        gap = p.building_clearance_filter_m
        if RouteEvaluator(expanded).tower_allowed(point) and (
            gap is None or reference_gaps(p.landuse, [point], c.tower_radius_m, gap)[0] >= gap
        ):
            low = movement
        else:
            high = movement
    return low


def safe_radii(p, xy, settings, check):
    """Each span lies inside a capsule. Both landing disks must fit in the shared capsule."""
    radii = np.full(len(xy), float(settings.neighborhood_m))
    radii[[0, -1]] = 0.
    manual = shapely.union_all(p.manual_span_zones)
    highrise = shapely.union_all(p.building_cluster_zones)
    for i, pair in enumerate(zip(xy, xy[1:])):
        check()
        line = shapely.LineString(pair)
        gap = min(line.distance(manual) if not manual.is_empty else math.inf,
                  line.distance(highrise) - p.highrise_clearance_m if not highrise.is_empty else math.inf)
        radii[i:i + 2] = np.minimum(radii[i:i + 2], max(0., gap - 1e-6))
    for i in range(1, len(xy) - 1):
        check()
        radii[i] = _footprint_radius(p, xy[i], radii[i], settings.length_tolerance_m)
    return radii


def heading_bounds(xy, max_turn_deg, start_heading=None, end_heading=None):
    """Each incident pair shares a wedge of at most max_turn; intersect at internal spans."""
    dx, dy = np.diff(xy, axis=0).T
    angles = np.unwrap(np.arctan2(dy, dx))
    mid = (angles[1:] + angles[:-1]) / 2
    half = max(0., math.radians(max_turn_deg) / 2 - 1e-7)
    low = np.maximum(np.r_[-np.inf, mid], np.r_[mid, -np.inf]) - half
    high = np.minimum(np.r_[np.inf, mid], np.r_[mid, np.inf]) + half
    # Unwrap each fixed heading onto the same branch as the adjacent movable span.
    for i, heading in ((0, start_heading), (-1, end_heading)):
        if heading is not None:
            direction = math.atan2(heading[1], heading[0])
            center = angles[i] + math.remainder(direction - angles[i], 2 * math.pi)
            low[i] = max(low[i], center - 2 * half)
            high[i] = min(high[i], center + 2 * half)
    return low, high
