"""Report-only tower and span diagnostics keep the existing violation totals."""

import math

import numpy as np
import pytest

from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import Route, RoutingConstraints
from test_routing_context import make_problem

KINDS = {
    "invalid_geometry": "invalid_geometry",
    "outside_tower_count": "outside",
    "blocked_tower_count": "blocked",
    "invalid_dem_count": "invalid_dem",
    "tower_overlap_m": "tower_overlap",
    "span_excess_m": "span_excess",
    "turn_excess_rad": "turn_excess",
    "forbidden_crossing_count": "forbidden_crossing",
}


def _checked(problem, towers):
    route = Route(np.asarray(towers, dtype=float))
    evaluator = RouteEvaluator(problem)
    fast, full = evaluator.evaluate(route), evaluator.evaluate(route, report=True)
    assert fast.violation_details == []
    assert fast.violations == full.violations
    assert fast.violation == full.violation
    assert fast.is_feasible is full.is_feasible
    present = {item["kind"] for item in full.violation_details}
    for name, kind in KINDS.items():
        assert (full.violations[name] != 0) == (kind in present)
    return full


def _of(report, kind):
    return [item for item in report.violation_details if item["kind"] == kind]


def test_each_constraint_names_the_tower_or_span_and_search_totals_stay_unchanged():
    landuse = np.zeros((32, 32), dtype=np.int32)
    landuse[8, 10] = 2
    landuse[8, 20] = 2
    blocked = _checked(make_problem(landuse=landuse), [[9.6, 8.5], [19.6, 8.5]])
    assert [item["tower"] for item in _of(blocked, "blocked")] == [1, 2]

    zones = [[[4, 7], [6, 7], [6, 9], [4, 9]], [[22, 7], [24, 7], [24, 9], [22, 9]]]
    crossing = _checked(make_problem(no_cross_zones=zones), [[14, 8]])
    assert [item["span"] for item in _of(crossing, "forbidden_crossing")] == [1, 2]

    span = _checked(make_problem(constraints=RoutingConstraints(10, 0.4, 180, 0, 0)), [[12, 8]])
    assert _of(span, "span_excess") == [{"kind": "span_excess", "span": 2, "length_m": 16.0, "limit_m": 10.0}]

    turn = _checked(make_problem(start=(5, 5), end=(15, 15), constraints=RoutingConstraints(30, 0.4, 89, 0, 0)), [[15, 5]])
    item = _of(turn, "turn_excess")[0]
    assert item["tower"] == 1 and item["limit_deg"] == 89
    assert item["angle_deg"] == pytest.approx(90)

    overlap = _checked(make_problem(constraints=RoutingConstraints(30, 1, 180, 0, 0)), [[10, 8], [11.5, 8]])
    pair = _of(overlap, "tower_overlap")[0]
    assert pair["towers"] == [1, 2] and pair["overlap_m"] == pytest.approx(0.5)

    outside = _checked(make_problem(constraints=RoutingConstraints(30, 0.4, 180, 0, 0)), [[0.2, 8]])
    assert _of(outside, "outside") == [{"kind": "outside", "tower": 1}]

    dem = np.zeros((32, 32))
    dem[8, 12] = np.nan
    missing = _checked(make_problem(dem=dem), [[12.5, 8.5]])
    assert _of(missing, "invalid_dem") == [{"kind": "invalid_dem", "tower": 1}]

    broken = _checked(make_problem(constraints=RoutingConstraints(30, 0.4, 180, 0, 0)), [[2, 8]])
    assert _of(broken, "invalid_geometry") == [{"kind": "invalid_geometry", "span": 1}]

    feasible = _checked(make_problem(landuse=landuse), [[8, 8.5]])
    assert feasible.is_feasible and feasible.violation_details == []


def test_one_route_can_violate_several_constraints_and_a_later_position_can_clear_them():
    landuse = np.zeros((32, 32), dtype=np.int32)
    landuse[8, 10] = 2
    problem = make_problem(landuse=landuse, no_cross_zones=[[[20, 7], [24, 7], [24, 9], [20, 9]]],
                           constraints=RoutingConstraints(10, 0.4, 180, 0, 0))
    report = _checked(problem, [[9.6, 8.5]])
    assert {item["kind"] for item in report.violation_details} >= {"blocked", "span_excess", "forbidden_crossing"}
    excess = sum(item["length_m"] - item["limit_m"] for item in _of(report, "span_excess"))
    assert report.violations["span_excess_m"] == pytest.approx(excess)
    assert report.violations["blocked_tower_count"] == len(_of(report, "blocked"))

    cleared = make_problem(landuse=landuse)
    moved = _checked(cleared, [[8, 8.5]])
    assert moved.is_feasible and moved.violation_details == []
    assert math.isfinite(moved.violation)
