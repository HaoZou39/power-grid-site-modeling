from dataclasses import replace

import numpy as np
import pytest

from algorithms.routing.strict_seed import eligible, recover_strict_seed
from config.project_config import load_default_config
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.geometry import horizontal_tortuosity
from modeling.routing.types import Route, RoutingConstraints
from test_routing_context import make_problem


@pytest.fixture
def limits():
    return replace(load_default_config().routing_recovery, steps_m=[2.], max_seconds=30.)


def test_strict_seed_can_detour_around_a_no_cross_zone(limits):
    p = make_problem(no_cross_zones=[[[12, 4], [18, 4], [18, 14], [12, 14]]])
    evaluator = CompiledRouteEvaluator(p)
    route, stats = recover_strict_seed(evaluator, max_tortuosity=1.5, limits=limits)
    assert stats["status"] == "found"
    assert evaluator.evaluate(route, report=True).is_feasible
    assert horizontal_tortuosity(route.points(p.start, p.end)) <= 1.5
    assert max(route.towers[:, 1]) >= 14 or min(route.towers[:, 1]) <= 4


def test_enforces_building_clearance_filter(limits):
    land = np.zeros((32, 32), dtype=int)
    land[:, ::6] = 2
    p = make_problem(landuse=land, start=(2, 8), end=(28, 8),
                     constraints=RoutingConstraints(11, .4, 90, 0, 0))
    accepted, _ = recover_strict_seed(CompiledRouteEvaluator(p), max_tortuosity=1.3, limits=limits)
    assert accepted is not None
    filtered = CompiledRouteEvaluator(replace(p, building_clearance_filter_m=8))
    value = filtered.evaluate(accepted)
    assert value.is_feasible and not eligible(filtered.problem, accepted, value, 1.3)
    route, stats = recover_strict_seed(filtered, max_tortuosity=1.3, limits=limits)
    assert route is None and stats["status"] == "no_candidate"


def test_budget_and_cancellation_are_distinct_from_no_path(limits):
    ev = CompiledRouteEvaluator(make_problem())
    limits = replace(limits, max_cells_per_scale=1)
    route, stats = recover_strict_seed(ev, max_tortuosity=1.5, limits=limits)
    assert route is None and stats["status"] == "budget_exhausted" and stats["budget"] == "grid_cells"

    def cancel():
        raise RuntimeError("cancelled")

    with pytest.raises(RuntimeError, match="cancelled"):
        recover_strict_seed(ev, max_tortuosity=1.5, limits=limits, checkpoint=cancel)


def test_full_width_forbidden_band_and_budget_ends_are_reported_separately(limits):
    p = make_problem(no_cross_zones=[[[12, 0], [18, 0], [18, 32], [12, 32]]])
    ev = CompiledRouteEvaluator(p)
    route, stats = recover_strict_seed(ev, max_tortuosity=1.5, limits=limits)
    assert route is None and stats["status"] == "no_candidate"
    for name, limited in (("expansions", replace(limits, max_expansions=1)),
                          ("span_checks", replace(limits, max_span_checks=1)),
                          ("time", replace(limits, max_seconds=1e-12))):
        route, stats = recover_strict_seed(ev, max_tortuosity=1.5, limits=limited)
        assert route is None and stats["status"] == "budget_exhausted" and stats["budget"] == name


def test_publish_gate_distinguishes_hard_constraints_and_tortuosity(limits):
    p = make_problem(no_cross_zones=[[[12, 4], [18, 4], [18, 14], [12, 14]]])
    evaluator = RouteEvaluator(p)
    direct = Route(np.empty((0, 2)))
    assert not eligible(p, direct, evaluator.evaluate(direct), 1.5)
    route, stats = recover_strict_seed(evaluator, max_tortuosity=1.5, limits=limits)
    assert stats["status"] == "found"
    value = evaluator.evaluate(route)
    assert eligible(p, route, value, 1.5)
    assert not eligible(p, route, value, 1.)
    no_route, stats = recover_strict_seed(evaluator, max_tortuosity=.9, limits=limits)
    assert no_route is None and stats["status"] == "no_candidate" and stats["expansions"] == 0


def test_route_tower_budget_is_checked_before_quadratic_exact_validation(limits):
    p = make_problem(constraints=RoutingConstraints(8, .4, 90, 0, 0))
    route, stats = recover_strict_seed(CompiledRouteEvaluator(p), max_tortuosity=1.5,
                                       limits=replace(limits, max_route_towers=1))
    assert route is None and stats["budget"] == "route_towers"


def test_long_search_polls_cancellation_without_notifying_on_every_expansion(limits, monkeypatch):
    ticks = iter(i / 100 for i in range(400))
    calls = []
    def clock():
        now = next(ticks)
        calls.append(now)
        return now

    monkeypatch.setattr("algorithms.routing.strict_seed.perf_counter", clock)
    notifications = []
    def cancel_after_first_update():
        notifications.append(calls[-1])
        if len(notifications) == 2:
            raise RuntimeError("cancelled")

    p = make_problem(no_cross_zones=[[[12, 0], [18, 0], [18, 32], [12, 32]]])
    with pytest.raises(RuntimeError, match="cancelled"):
        recover_strict_seed(CompiledRouteEvaluator(p), max_tortuosity=1.5, limits=limits,
                            checkpoint=cancel_after_first_update)
    assert notifications[1] - notifications[0] >= .25
