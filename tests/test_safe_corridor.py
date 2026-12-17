from dataclasses import replace

import numpy as np
import pytest

from algorithms.routing import initial_recovery
from algorithms.routing.feasibility_precheck import check_connectivity
from algorithms.routing.search import routing_search
from algorithms.routing.strict_seed import eligible, recover_strict_seed
from config.project_config import load_default_config
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.geometry import horizontal_tortuosity
from modeling.routing.types import Route, RoutingConstraints
from test_routing_context import make_problem
from test_routing_initial_recovery import fixed_initial_route
from test_routing_search import small_config

WALL = [[[12, 0], [18, 0], [18, 32], [12, 32]]]
DETOUR = [[[12, 0], [18, 0], [18, 26], [12, 26]]]


def settings(**changes):
    cfg = load_default_config()
    return replace(cfg, routing_safe_corridor=replace(cfg.routing_safe_corridor, **changes))


def test_full_map_pass_finds_real_detour_and_preserves_it(monkeypatch):
    p = make_problem(no_cross_zones=DETOUR)
    cfg = settings(precheck="stop")
    short = cfg.routing_result.max_tortuosity
    steps = replace(cfg.routing_recovery, steps_m=[2])
    cfg = replace(cfg, routing_recovery=steps,
                  routing_geometry_seed=replace(cfg.routing_geometry_seed, enabled=False))
    ev = RouteEvaluator(p)
    assert recover_strict_seed(ev, max_tortuosity=short, limits=steps)[0] is None
    route, stats = recover_strict_seed(ev, max_tortuosity=None, limits=steps)
    assert stats["status"] == "found" and eligible(p, route, ev.evaluate(route))
    assert horizontal_tortuosity(route.points(p.start, p.end)) > short
    monkeypatch.setattr(initial_recovery, "load_default_config", lambda: cfg)
    fixed_initial_route(monkeypatch, Route(np.empty((0, 2))))
    result = routing_search(p, replace(small_config(), max_generations=1))
    diag = result.execution["initialization_recovery"]
    assert diag["selected_stage"] == "expanded" and result.generation_count == 1
    assert result.pareto_indices and result.execution["phase_evaluations"]["initialization_recovery"] == 1


@pytest.mark.parametrize("mode", ["observe", "stop"])
def test_complete_proof_is_required_before_ending_search(monkeypatch, mode):
    p = make_problem(no_cross_zones=WALL)
    cfg = settings(precheck=mode)
    monkeypatch.setattr(initial_recovery, "load_default_config", lambda: cfg)
    result = routing_search(p, small_config())
    diag = result.execution["initialization_recovery"]["feasibility_check"]
    assert diag["status"] == "disconnected" and diag["scope"] == "full_map"
    assert (result.stop_reason == "engineering_disconnected") == (mode == "stop")
    assert (result.generation_count == 0) == (mode == "stop")
    assert not result.pareto_indices


def test_no_tower_is_not_no_span_and_tiny_budget_is_unknown():
    p = make_problem(no_tower_zones=WALL)
    assert check_connectivity(p, settings(), lambda: None)["status"] == "unknown"
    check = check_connectivity(make_problem(no_cross_zones=WALL), settings(precheck_seconds=1e-10), lambda: None)
    assert check["status"] == "unknown" and check["reason"] == "time"
    # An empty raster of admissible landings is conclusive only if a direct span is also impossible.
    blocked = make_problem(landuse=np.full((32, 32), 2), constraints=RoutingConstraints(8, 8, 90, 0, 0))
    assert check_connectivity(blocked, settings(precheck_seconds=30), lambda: None)["reason"] == "tower_cells"


def test_precheck_respects_cancellation():
    def cancel():
        raise RuntimeError("cancel requested")
    with pytest.raises(RuntimeError, match="cancel requested"):
        check_connectivity(make_problem(), settings(), cancel)


@pytest.mark.parametrize("change", [dict(mode="invalid"), dict(precheck="maybe"), dict(max_nodes=True),
                                     dict(precheck_seconds=0), dict(landing_steps_m=[1, 2])])
def test_safe_corridor_configuration(change):
    with pytest.raises(ValueError):
        settings(**change)


def test_cones_shift_overspan_tower_without_changing_endpoints():
    from time import perf_counter
    from algorithms.routing.continuous_siting import optimize_chain
    p = make_problem(constraints=RoutingConstraints(14., .4, 90., 0., 0.))
    original = Route(np.array([[10., 8.]]))
    ev = RouteEvaluator(p)
    assert not ev.evaluate(original).is_feasible
    stats = {}
    route = optimize_chain(p, original.points(p.start, p.end), settings().routing_safe_corridor,
                           perf_counter() + 20, lambda: None, stats)
    assert len(stats["solver_status"]) == 2
    assert route is not None and 14 < route.towers[0, 0] < 16
    assert ev.evaluate(route).is_feasible


def test_shared_capsule_and_no_tower_strip():
    from algorithms.routing.safe_corridor import safe_radii
    zone = [[[10, 10], [21, 10], [21, 16], [10, 16]]]
    p = make_problem(no_cross_zones=zone, no_tower_zones=WALL)
    xy = np.array([p.start, [8., 8.], [24., 8.], p.end])
    radii = safe_radii(p, xy, settings().routing_safe_corridor, lambda: None)
    assert 1.9 < radii[1] < 2 and 1.9 < radii[2] < 2
    assert radii[0] == radii[-1] == 0
    assert RouteEvaluator(p).evaluate(Route(xy[1:-1])).is_feasible


@pytest.mark.parametrize("mode", ["continuous", "discrete"])
def test_corridor_recovery_returns_only_independently_verified_samples(mode):
    from algorithms.routing.corridor_recovery import additional_search
    p = make_problem(no_cross_zones=DETOUR)
    cfg = settings(mode=mode, landing_steps_m=[4, 2])
    cfg = replace(cfg, routing_recovery=replace(cfg.routing_recovery, max_cells_per_scale=1))
    ev = RouteEvaluator(p)
    route, stats = additional_search(ev, cfg, [], 30, lambda: None)
    assert stats["method"] == mode, stats
    assert route is not None and ev.evaluate(route).is_feasible
    assert stats["chains"] and stats["span_checks"] > 0


def test_continuous_can_repair_a_missing_discrete_connection():
    from algorithms.routing.corridor_recovery import additional_search
    p = make_problem(start=(2., 8.), end=(28., 8.), constraints=RoutingConstraints(14., .4, 90., 0., 0.))
    # Coarse grid has no exact connecting tower. Continuous movement toward x=15 closes the gap.
    cfg = settings(mode="continuous", landing_steps_m=[18])
    cfg = replace(cfg, routing_recovery=replace(cfg.routing_recovery, max_cells_per_scale=1))
    ev = RouteEvaluator(p)
    route, stats = additional_search(ev, cfg, [], 30, lambda: None)
    assert route is not None and ev.evaluate(route).is_feasible, stats
    assert stats["method"] == "continuous" and not stats["chains"][-1]["sample_feasible"]


def test_missing_shortcut_retains_initial_route_without_extra_budget(monkeypatch):
    from algorithms.routing import corridor_recovery, feasibility_precheck

    def unexpected(*args):
        pytest.fail("an eligible detour already exists")

    monkeypatch.setattr(corridor_recovery, "additional_search", unexpected)
    monkeypatch.setattr(feasibility_precheck, "check_connectivity", unexpected)
    p = make_problem(no_cross_zones=DETOUR)
    ev = RouteEvaluator(p)
    cfg = settings()
    route, _ = recover_strict_seed(ev, max_tortuosity=None, limits=replace(cfg.routing_recovery, steps_m=[2]))
    fixed_initial_route(monkeypatch, route)
    result = routing_search(p, replace(small_config(), max_generations=1))
    stats = result.execution["initialization_recovery"]
    assert stats["retained_detour"] and stats["status"] == "retained_detour"
    assert "global_recovery" in stats and "safe_corridor" not in stats
    assert result.evaluations[0].is_feasible and result.generation_count == 1 and result.pareto_indices


def test_fewer_towers_take_priority_over_first_shortest_guide(monkeypatch):
    from algorithms.routing import tower_connectivity as graph

    short = np.array([[0, 0], [1, 0], [2, 0], [3, 0], [4, 0]])
    few = np.array([[0, 0], [1, 1], [3, 1], [4, 0]])
    other = np.array([[0, 0], [1, 2], [3, 2], [4, 0]])
    monkeypatch.setattr(graph, "shortest_guides", lambda *args: iter([("shortest", short)]))
    monkeypatch.setattr(graph, "directional_chains", lambda *args: iter([("heading", few), ("heading", other)]))
    ranked = graph.ranked_chains(None, None, None, [], None, lambda: None)
    assert [name for name, _ in ranked] == ["heading", "shortest", "heading"]


@pytest.mark.parametrize(("entry_x", "segment"), [(21., "prefix"), (5., "suffix")])
def test_checkpoint_keeps_proof_for_mandatory_segment(entry_x, segment):
    p = make_problem(no_cross_zones=WALL)
    checkpoint = np.array([entry_x, 8.]), np.array([entry_x + 3., 8.])
    messages = []
    result = routing_search(replace(p, checkpoint=checkpoint), small_config(),
                            lambda _p, _stage, message: messages.append(message))
    assert result.stop_reason == "engineering_disconnected"
    assert not result.routes and not result.published_indices
    info = result.execution["checkpoint"]
    assert info["disconnected_segment"] == segment
    proof = result.execution["initialization_recovery"]["feasibility_check"]
    assert proof["status"] == "disconnected" and proof["reason"] == "span_barrier"
    if segment == "prefix":
        assert info.get("suffix") is None and result.generation_count == 0
        assert not any("后段（" in message for message in messages)
    else:
        assert result.generation_count == info["prefix"]["generation_count"] > 0


@pytest.mark.parametrize("side", ["start", "end"])
def test_cones_keep_the_boundary_heading_while_shortening(side):
    from time import perf_counter
    from algorithms.routing.continuous_siting import optimize_chain

    angle = np.radians(26. if side == "start" else -26.)
    p = replace(make_problem(constraints=RoutingConstraints(16., .4, 20., 0., 0.)),
                **{side + "_heading": np.array([np.cos(angle), np.sin(angle)])})
    initial = Route([[15., 10.]])
    ev = RouteEvaluator(p)
    assert ev.evaluate(initial).is_feasible
    result = optimize_chain(p, initial.points(p.start, p.end), settings().routing_safe_corridor,
                            perf_counter() + 10., lambda: None, {})
    assert result is not None and ev.evaluate(result).is_feasible
    assert 8. < result.towers[0, 1] < 10.
