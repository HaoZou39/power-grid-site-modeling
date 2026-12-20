"""Full-domain certificates and automatic outlet recovery on small, deterministic scenes."""

from dataclasses import replace

import numpy as np
import pytest

from algorithms.routing import global_recovery, initial_recovery
from algorithms.routing.corridor_recovery import additional_search
from algorithms.routing.feasibility_precheck import check_connectivity
from algorithms.routing.landing_grid import LandingGrid
from algorithms.routing.outlet_search import _prefixes, outlet_chain
from algorithms.routing.search import routing_search
from algorithms.routing.strict_seed import eligible
from config.project_config import load_default_config
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import Route, RoutingConstraints
from test_routing_context import make_problem
from test_routing_initial_recovery import fixed_initial_route
from test_routing_search import small_config


def islands(*, block=False, subpixel=False, missing=None):
    # Only two small landing islands. The line may freely span the intervening farmland.
    farmland = np.ones((76, 118), bool)
    size = 12 if subpixel else 13
    for tag, col in (("start", 21), ("end", 60)):
        if tag != missing:
            farmland[30:30 + size, col:col + size] = False
    y = 29 if block else 4
    cluster = [[[41, y], [50, y], [50, y + 16], [41, y + 16]]]
    p = make_problem(landuse=np.zeros(farmland.shape, int), farmland=farmland, start=(7., 36.), end=(95., 36.),
                     no_tower_zones=cluster, no_cross_zones=cluster,
                     constraints=RoutingConstraints(43., 5.8 if subpixel else 5., 90., 0., 0.))
    return replace(p, building_cluster_zones=p.no_cross_zones, highrise_clearance_m=7.)


def settings(**updates):
    cfg = load_default_config()
    return replace(cfg, routing_safe_corridor=replace(cfg.routing_safe_corridor, **updates),
                   routing_recovery=replace(cfg.routing_recovery, max_cells_per_scale=1))


@pytest.mark.parametrize("field", ["partition_step_m", "cover_step_m", "outlet_step_m", "prefix_towers"])
def test_invalid_outlet_settings(field):
    for n in [False, 0, 1.5]:
        with pytest.raises(ValueError, match=field):
            settings(**{field: n})


def test_disconnected_samples_with_real_solution_between_grid_points():
    p = islands(subpixel=True)
    cfg = settings()
    grid = LandingGrid(CompiledRouteEvaluator(p), cfg.routing_global_recovery)
    route = Route(np.array([[27., 36.], [66., 36.]]))
    assert RouteEvaluator(p).evaluate(route, report=True).is_feasible
    assert not len(grid.points(lambda: None))
    info = check_connectivity(p, cfg, lambda: None, grid)
    assert info["status"] == "unknown", info


def test_direct_span_remains_possible_without_any_intermediate_landing():
    p = replace(islands(), end=np.array([24., 36.]), tower_blocked=np.ones((76, 118), bool),
                blocked_distance=np.zeros((76, 118), np.float32))
    assert RouteEvaluator(p).evaluate(Route(np.empty((0, 2)))).is_feasible
    assert check_connectivity(p, settings(), lambda: None)["status"] == "unknown"


@pytest.mark.parametrize("missing,expected", [(None, "tower_cut"), ("start", "start_span"), ("end", "end_span")])
def test_certificate_is_based_on_all_continuous_positions(missing, expected):
    p = islands(block=True, missing=missing)
    info = check_connectivity(p, settings(), lambda: None)
    assert info["status"] == "disconnected" and info["reason"] == expected, info
    assert info["partitions"][-1]["levels"][-1]["remaining"] == 0


@pytest.mark.parametrize("missing", ["start", "end"])
def test_precheck_starts_at_the_constrained_endpoint_without_reversing_the_label(missing):
    p = islands(block=True, missing=missing)
    info = check_connectivity(p, settings(), lambda: None)
    assert info["checked_from"] == [missing]
    assert info["reason"] == f"{missing}_span"
    assert info["partitions"][-1][f"{missing}_cells"] == 0


def test_landing_budget_is_unknown_and_search_continues():
    cfg = settings()
    cfg = replace(cfg, routing_global_recovery=replace(cfg.routing_global_recovery, max_grid_cells=1))
    info = check_connectivity(islands(block=True), cfg, lambda: None)
    assert info["status"] == "unknown" and info["reason"] == "landing_cells"
    ev = RouteEvaluator(islands())
    _, stats = additional_search(ev, cfg, [], 20, lambda: None)
    assert stats["outlet"]["status"] == "budget_exhausted"
    assert stats["levels"]


def test_cancellation_in_an_outlet_attempt_propagates():
    cfg = settings()
    grid = LandingGrid(CompiledRouteEvaluator(islands()), cfg.routing_global_recovery)
    def abort():
        raise RuntimeError("cancelled")
    with pytest.raises(RuntimeError, match="cancelled"):
        outlet_chain(grid, cfg, 0, dict(span_checks=0), abort)


@pytest.mark.parametrize("mode", ["discrete", "continuous"])
def test_outlet_is_passed_to_driver_and_exact_archive(monkeypatch, mode):
    cfg = settings(mode=mode)
    p = islands()
    monkeypatch.setattr(initial_recovery, "load_default_config", lambda: cfg)
    monkeypatch.setattr(global_recovery, "recover_global_seed", lambda *a, **kw: (None, {"status": "no_candidate"}))
    observed = fixed_initial_route(monkeypatch, Route(np.empty((0, 2))))
    result = routing_search(p, replace(small_config(), max_generations=1))
    stats = result.execution["initialization_recovery"]
    assert stats["selected_stage"] == "outlet", stats
    assert stats["safe_corridor"]["outlet"]["attempts"][0]["links"] > 0
    assert stats["safe_corridor"]["chains"][0]["guide"] == "outlet"
    assert result.execution["phase_evaluations"]["initialization_recovery"] == 1
    route, checked = observed["records"][1]
    assert eligible(p, route, checked)
    assert eligible(p, route, RouteEvaluator(p).evaluate(route, report=True))
    assert result.pareto_indices and result.generation_count == 1


def test_backwards_prefix_uses_configured_angle_and_does_not_overlap():
    start = np.array([0., 0.])
    points = np.array([[5., 0.], [5., 1.]])
    tail = np.array([[5., 5.], [10., 5.]])
    c = RoutingConstraints(7., 2., 90., 0., 0.)
    def paths(depth, limit):
        return list(_prefixes(start, points, tail, depth, replace(c, max_turn_deg=limit), lambda: None))
    assert paths(1, 90)
    assert not paths(1, 89)
    assert not paths(2, 180)


@pytest.mark.parametrize("reverse", [False, True])
def test_outlet_shortest_path_excludes_incompatible_last_heading(reverse):
    from algorithms.routing.outlet_graph import OutletGraph

    angle = np.radians(40.)
    direction = np.array([np.cos(angle), np.sin(angle)])
    p = make_problem(constraints=RoutingConstraints(18., .4, 45., 0., 0.))
    if reverse:
        p = replace(p, start=p.end, end=p.start, start_heading=-direction)
    else:
        p = replace(p, end_heading=direction)
    cfg = settings()
    grid = LandingGrid(CompiledRouteEvaluator(p), cfg.routing_global_recovery)
    graph = OutletGraph(grid, cfg, dict(span_checks=0), lambda: None)
    # The cheapest direct tail is invalid. The intermediate site makes the final approach legal.
    lines = graph.tails(np.array([[15., 12.], [21., 8.]]), np.array([[10., 12., 15., 12.]]),
                        p.start if reverse else p.end, 1., 123)
    assert len(lines) == 1
    np.testing.assert_equal(lines[0][-2], [21., 8.])
