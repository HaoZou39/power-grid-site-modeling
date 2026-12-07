from dataclasses import replace

import numpy as np
import pytest

from algorithms.routing.local_detour import repair_local_detour
from algorithms.routing.strict_seed import eligible
from config.project_config import load_default_config
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import Route, RoutingConstraints
from test_routing_context import make_problem


ZONE = [[13, 5], [17, 5], [17, 13], [13, 13]]


@pytest.fixture
def limits():
    return replace(load_default_config().routing_detour, max_seconds_per_attempt=10.)


def route(points):
    return Route(np.asarray(points, dtype=float).reshape(-1, 2))


def test_guide_replaces_crossed_spans_and_blocked_tower_only(limits):
    p = make_problem(no_cross_zones=[ZONE], no_tower_zones=[ZONE])
    damaged = route([[7, 8], [14, 9], [24, 8]])
    guide = route([[6, 7], [12, 18], [19, 18], [25, 7]])
    evaluator = RouteEvaluator(p)
    violations = evaluator.evaluate(damaged).violations
    assert violations["forbidden_crossing_count"] == 2
    assert violations["blocked_tower_count"] == 1
    repaired, info = repair_local_detour(evaluator, damaged, limits=limits, guides=[guide],
                                          max_tortuosity=1.7, max_towers=4)
    assert info["method"] == "guide" and info["windows"] == ((1, 3),)
    np.testing.assert_array_equal(repaired.towers, [[7, 8], [12, 18], [19, 18], [24, 8]])
    assert eligible(p, repaired, evaluator.evaluate(repaired), 1.7)
    np.testing.assert_array_equal(damaged.towers, [[7, 8], [14, 9], [24, 8]])


def test_grid_repairs_single_span_and_leaves_both_anchors_in_place(limits):
    p = make_problem(no_cross_zones=[ZONE])
    damaged = route([[9, 8], [23, 8]])
    repaired, info = repair_local_detour(CompiledRouteEvaluator(p), damaged, limits=limits,
                                          max_tortuosity=2, max_towers=8)
    assert info["method"] == "grid" and info["windows"] == ((1, 2),)
    np.testing.assert_array_equal(repaired.towers[[0, -1]], damaged.towers)
    assert eligible(p, repaired, RouteEvaluator(p).evaluate(repaired), 2)


def test_two_windows_repair_both_ends_and_keep_the_original_middle_span(limits):
    zones = [[[5, 6], [7, 6], [7, 9], [5, 9]], [[24, 6], [26, 6], [26, 9], [24, 9]]]
    p = make_problem(end=(30, 8), no_cross_zones=zones, constraints=RoutingConstraints(30., .4, 140, 0, 0))
    damaged, guide = route([[12, 8], [20, 8]]), route([[6, 14], [25, 14]])
    repaired, info = repair_local_detour(RouteEvaluator(p), damaged, limits=limits,
                                          guides=[guide], max_tortuosity=1.7, max_towers=4)
    assert info["windows"] == ((0, 1), (2, 3)) and info["method"] == "guide+guide"
    np.testing.assert_array_equal(repaired.towers, [[6, 14], [12, 8], [20, 8], [25, 14]])
    assert eligible(p, repaired, RouteEvaluator(p).evaluate(repaired), 1.7)
    rejected, info = repair_local_detour(RouteEvaluator(p), damaged, limits=replace(limits, max_window_spans=1),
                                         guides=[guide], max_tortuosity=1.7, max_towers=4)
    assert rejected is None and info["status"] == "no_window"


def test_clearance_filter_applies_to_preserved_towers_and_the_spliced_route(limits):
    landuse = np.zeros((32, 32), dtype=int)
    landuse[20, 12] = 2
    p = make_problem(no_cross_zones=[ZONE], landuse=landuse)
    damaged, guide = route([[7, 8], [14, 9], [24, 8]]), route([[6, 7], [12, 18], [19, 18], [25, 7]])
    p = replace(p, building_clearance_filter_m=4.)
    e = RouteEvaluator(p)
    repaired, info = repair_local_detour(e, damaged, limits=limits, guides=[guide],
                                          max_tortuosity=1.7, max_towers=8)
    assert repaired is not None and eligible(p, repaired, e.evaluate(repaired), 1.7)
    assert [12, 18] not in repaired.towers.tolist()


@pytest.mark.parametrize("k,upper,turn", [(1., 8, 90), (2., 2, 90), (2., 8, 1)])
def test_rejects_excess_length_tower_count_or_anchor_turn(limits, k, upper, turn):
    p = make_problem(no_cross_zones=[ZONE], constraints=RoutingConstraints(30., .4, turn, 0, 0))
    guide = route([[12, 18], [19, 18]])
    repaired, info = repair_local_detour(RouteEvaluator(p), route([[9, 8], [23, 8]]), limits=limits,
                                          guides=[guide], max_tortuosity=k, max_towers=upper)
    assert repaired is None and info["status"] == "no_candidate"


def test_join_checks_unmodified_tower_overlap(limits):
    p = make_problem(no_cross_zones=[ZONE])
    damaged = route([[7.9, 8], [8, 8], [23, 8]])
    repaired, info = repair_local_detour(RouteEvaluator(p), damaged, limits=limits,
                                          max_tortuosity=2, max_towers=8)
    assert repaired is None and info["status"] == "no_window"


def test_skips_nonlocal_and_feasible_inputs_and_propagates_cancellation(limits):
    p = make_problem(no_cross_zones=[ZONE])
    evaluator = CompiledRouteEvaluator(p)
    for candidate in (route([]), route([[9, 17], [22, 17]])):
        repaired, info = repair_local_detour(evaluator, candidate, limits=limits,
                                              max_tortuosity=2, max_towers=8)
        assert repaired is None and info["status"] == "no_window"
    damaged = route([[9, 8], [23, 8]])

    def cancel():
        raise RuntimeError("task cancelled")

    with pytest.raises(RuntimeError, match="task cancelled"):
        repair_local_detour(evaluator, damaged, limits=limits, max_tortuosity=2, max_towers=8, checkpoint=cancel)
    repaired, info = repair_local_detour(evaluator, damaged, limits=replace(limits, max_seconds_per_attempt=1e-12),
                                          max_tortuosity=2, max_towers=8)
    assert repaired is None and info["status"] == "budget_exhausted"
