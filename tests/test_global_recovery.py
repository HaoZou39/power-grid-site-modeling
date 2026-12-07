import json
from dataclasses import replace

import numpy as np
import pytest

from algorithms.routing import global_recovery
from algorithms.routing.strict_seed import eligible
from config.project_config import load_default_config
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import RoutingConstraints
from test_routing_context import make_problem


@pytest.fixture
def limits():
    return replace(load_default_config().routing_global_recovery, sampling_windows=[[.02, .02]],
                   max_landings=5, max_layer_jump=1, max_seconds=30.)


def use_corridors(monkeypatch, *lines, budget=None):
    corridors = [np.asarray(line, dtype=float) for line in lines]
    monkeypatch.setattr(global_recovery, "find_recovery_corridors",
                        lambda *args: (corridors, {"levels": [], "budget": budget}))


def test_detour_is_reproducible_and_strictly_eligible(monkeypatch, limits):
    p = make_problem(no_cross_zones=[[[12, 4], [18, 4], [18, 14], [12, 14]]])
    use_corridors(monkeypatch, [p.start, (11, 16), (20, 16), p.end])
    reference = RouteEvaluator(p)
    previous = None
    for evaluator in (reference, CompiledRouteEvaluator(p)):
        route, info = global_recovery.recover_global_seed(evaluator, max_tortuosity=1.5, limits=limits)
        assert eligible(p, route, reference.evaluate(route), 1.5)
        assert info["status"] == "found" and info["attempts"][0]["tested_routes"] == 1
        assert len(route.towers) == 2
        if previous is not None:
            np.testing.assert_array_equal(previous, route.towers)
        previous = route.towers
        json.dumps(info, allow_nan=False)


def test_empty_clearance_layers_cannot_be_bridged(monkeypatch, limits):
    land = np.zeros((32, 32), dtype=int)
    land[:, ::6] = 2
    p = make_problem(landuse=land, constraints=RoutingConstraints(11., .4, 90, 0, 0))
    use_corridors(monkeypatch, [p.start, (8, 8), (14, 8), (20, 8), p.end])
    ev = CompiledRouteEvaluator(p)
    route, _ = global_recovery.recover_global_seed(ev, max_tortuosity=1.5, limits=limits)
    assert eligible(p, route, ev.evaluate(route), 1.5)
    ev = CompiledRouteEvaluator(replace(p, building_clearance_filter_m=8))
    route, info = global_recovery.recover_global_seed(ev, max_tortuosity=1.5,
                                                     limits=replace(limits, max_layer_jump=3))
    assert route is None and info["status"] == "no_candidate" and info["span_checks"] == 0
    attempt, = info["attempts"]
    assert attempt["empty_after_clearance"] == 3 and attempt["status"] == "disconnected_landing_layers"
    for layer in attempt["landings"]:
        assert layer["sampled"] >= layer["placeable"] > 0 and layer["clearance_eligible"] == layer["retained"] == 0


def test_can_skip_one_empty_layer_and_exempts_fixed_endpoints(monkeypatch, limits):
    # Fixed connection points and the middle cell are in no-tower zones.
    zones = [[[x-1, 7], [x+1, 7], [x+1, 9], [x-1, 9]] for x in (2, 14, 28)]
    p = make_problem(no_tower_zones=zones)
    use_corridors(monkeypatch, [p.start, (14, 8), p.end])
    route, info = global_recovery.recover_global_seed(CompiledRouteEvaluator(p), max_tortuosity=1.0,
                                                     limits=replace(limits, max_layer_jump=2))
    assert route.towers.shape == (0, 2)
    assert info["status"] == "found" and info["attempts"][0]["landings"][0]["placeable"] == 0


def test_complete_route_rejects_overlap_with_nonadjacent_tower(monkeypatch, limits):
    p = make_problem(constraints=RoutingConstraints(30, 1, 180, 0, 0))
    use_corridors(monkeypatch, [p.start, (10, 10), (12, 13), (15, 10), (10.2, 10), p.end])
    route, info = global_recovery.recover_global_seed(CompiledRouteEvaluator(p), max_tortuosity=3., limits=limits)
    assert route is None and info["status"] == "no_candidate"
    assert info["attempts"][0]["tested_routes"] > 0


def test_span_budget_is_shared_and_coarse_corridor_can_still_succeed(monkeypatch, limits):
    p = make_problem(no_cross_zones=[[[12, 4], [18, 4], [18, 14], [12, 14]]])
    use_corridors(monkeypatch, [p.start, p.end], [p.start, (11, 16), (20, 16), p.end], budget="graph_pairs")
    ev = CompiledRouteEvaluator(p)
    route, info = global_recovery.recover_global_seed(ev, max_tortuosity=1.5,
                                                     limits=replace(limits, max_span_checks=1))
    assert route is None and info["status"] == "budget_exhausted" and info["budget"] == "span_checks"
    assert [attempt["span_checks"] for attempt in info["attempts"]] == [1, 0]
    assert info["attempts"][-1]["status"] == "budget_exhausted"
    route, info = global_recovery.recover_global_seed(ev, max_tortuosity=1.5, limits=limits)
    assert eligible(p, route, ev.evaluate(route), 1.5)
    assert len(info["attempts"]) == 2 and info["cover"]["budget"] == "graph_pairs"


def test_cancellation_time_tower_budget_and_disable(monkeypatch, limits):
    p = make_problem()
    use_corridors(monkeypatch, [p.start, (11, 16), (20, 16), p.end])
    ev = CompiledRouteEvaluator(p)
    for limited, budget in ((replace(limits, max_seconds=1e-12), "time"),
                            (replace(limits, max_route_towers=1), "route_towers")):
        route, info = global_recovery.recover_global_seed(ev, max_tortuosity=1.5, limits=limited)
        assert route is None and info["budget"] == budget and info["status"] == "budget_exhausted"
    def cancel():
        raise RuntimeError("cancelled")

    with pytest.raises(RuntimeError, match="cancelled"):
        global_recovery.recover_global_seed(ev, max_tortuosity=1.5, limits=limits, checkpoint=cancel)
    route, info = global_recovery.recover_global_seed(ev, max_tortuosity=1.5,
                                                     limits=replace(limits, enabled=False), checkpoint=cancel)
    assert route is None and info["reason"] == "disabled" and info["status"] == "skipped"


@pytest.mark.parametrize("windows,budget", [([[1., 1e-200]], 1000), ([[1., 1.], [1., 1.]], 18)])
def test_raw_sampling_budget_is_enforced_before_allocating_windows(monkeypatch, limits, windows, budget):
    p = make_problem()
    use_corridors(monkeypatch, [p.start, (14, 8), p.end])
    ev = CompiledRouteEvaluator(p)
    limited = replace(limits, sampling_windows=windows, max_grid_cells=budget)
    monkeypatch.setattr(global_recovery.np, "mgrid", None)
    route, info = global_recovery.recover_global_seed(ev, max_tortuosity=1.5, limits=limited)
    assert route is None and info["budget"] == "sampling_points" and info["status"] == "budget_exhausted"
    assert info["attempts"][0]["landings"] == []
    use_corridors(monkeypatch, [p.start, p.end])
    route, info = global_recovery.recover_global_seed(ev, max_tortuosity=1.5, limits=limited)
    assert route.towers.shape == (0, 2) and info["status"] == "found"
