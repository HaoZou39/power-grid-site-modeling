from dataclasses import replace
from time import perf_counter
import math

import numpy as np
import pytest
from shapely.geometry import LineString, box

from algorithms.routing.geometry_seed import tube_decoder as tube
from algorithms.routing.geometry_seed import map_guide, search
from algorithms.routing import initial_recovery
from algorithms.routing.search import routing_search
from modeling.routing.types import Route
from test_routing_initial_recovery import fixed_initial_route
from test_routing_search import small_config
from test_pilot_tensor_driver import full_config
from algorithms.routing.strict_seed import eligible
from config.project_config import load_default_config
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import RoutingConstraints
from test_routing_context import make_problem


def decode(p, **kwargs):
    result = tube.TubeDecoder(p).decode([p.start, p.end], **kwargs)
    if result is not None:
        ev = RouteEvaluator(p).evaluate(result.route, report=True)
        assert eligible(p, result.route, ev) and not any(ev.violations.values())
        np.testing.assert_array_equal(ev.objectives, result.evaluation.objectives)
        if not kwargs:
            assert ev.objectives[0] == pytest.approx(result.graph_score)
    return result


def test_removes_unnecessary_towers_and_prices_all_remaining_as_straight():
    straight = make_problem(start=(2, 10), end=(28, 10))
    assert len(decode(straight).route.towers) == 0
    p = replace(straight, constraints=RoutingConstraints(10, .4, 90, 0, 0))
    result = decode(p)
    assert len(result.route.towers) == 2
    assert result.graph_score == 2 * p.tower_pricing.flat_straight_wan
    assert [r["tower_type"] for r in result.evaluation.tower_costs] == ["straight", "straight"]


@pytest.mark.parametrize("extra,kind", [(0., "straight"), (1e-6, "turn")])
def test_exact_price_discontinuity_and_icing(monkeypatch, extra, kind):
    limit = load_default_config().routing_tower_pricing.straight_turn_limit_deg
    angle = math.radians(limit + extra)
    p = make_problem(start=(2, 10), end=(12 + 10*math.cos(angle), 10 + 10*math.sin(angle)),
                     constraints=RoutingConstraints(11, .4, 90, 0, 0), dem=np.full((32, 32), 5000.))
    monkeypatch.setattr(tube, "tube_sites", lambda *args: np.array([[12., 10.]]))
    got = decode(p)
    assert got.evaluation.tower_costs[0]["tower_type"] == kind
    assert got.graph_score == 2 * getattr(p.tower_pricing, f"flat_{kind}_wan")


@pytest.mark.parametrize("which", ["start_heading", "end_heading"])
def test_fixed_directions_are_checked_even_on_direct_span(which):
    base = make_problem(constraints=RoutingConstraints(30, .4, 0, 0, 0))
    assert decode(replace(base, **{which: np.array([1., 0.])})) is not None
    assert decode(replace(base, **{which: np.array([-1., 0.])})) is None


def test_exact_span_checks_enforce_tangency_and_clearance():
    zone = box(10, 11, 20, 16)
    p = replace(make_problem(), no_cross_zones=(zone,), no_tower_zones=(zone,),
                building_cluster_zones=(zone,), engineering_rules_version=1, highrise_clearance_m=3.)
    assert len(decode(p).route.towers) == 0
    detour = decode(replace(p, highrise_clearance_m=3.001))
    assert len(detour.route.towers) > 0
    assert LineString(detour.route.points(p.start, p.end)).distance(zone) >= 3.001
    assert decode(make_problem(no_cross_zones=[[(12, 0), (18, 0), (18, 32), (12, 32)]])) is None


def test_forbidden_landings_and_building_screen_are_distinct_from_spans():
    landuse = np.zeros((32, 32), np.int32)
    landuse[9, 14] = 2
    p = make_problem(landuse=landuse, constraints=RoutingConstraints(15, .4, 90, 0, 0))
    assert decode(p) is not None
    assert decode(replace(p, building_clearance_filter_m=50.)) is None
    p = make_problem(landuse=np.full_like(landuse, 2))
    assert len(decode(p).route.towers) == 0


def test_weighted_search_prices_crossing_distance_on_3d_spans():
    landuse = np.zeros((32, 32), np.int32)
    landuse[:, 12:18] = 2
    p = make_problem(landuse=landuse, dem=np.tile(np.arange(32.), (32, 1)))
    result = decode(p, weights=[.2, .5, .3, 0], scales=[1., 10., 2., 1.])
    assert result.graph_score == pytest.approx(result.evaluation.objectives @ [.2, .05, .15])


def test_endpoint_only_search_on_detour_rechecks_whole_route():
    p = make_problem(no_cross_zones=[[(12, 0), (18, 0), (18, 18), (12, 18)]])
    decoder = tube.TubeDecoder(p)
    weights = decoder.geometry.weights[0]
    path = map_guide.GeometryGuides(decoder, 42).propose(weights, mode="few", penalize=False)
    result = decoder.decode(map_guide.resample(path, decoder.settings.guide_points))
    assert result is not None and result.evaluation.violation == 0
    assert result.node_count <= decoder.settings.max_nodes


def test_invalid_inputs_fail_loudly():
    p = make_problem()
    with pytest.raises(ValueError, match="checkpoint"):
        tube.TubeDecoder(replace(p, checkpoint=(np.array([10., 8.]), np.array([14., 8.]))))
    with pytest.raises(ValueError, match="endpoints"):
        tube.TubeDecoder(p).decode([p.end, p.start])
    with pytest.raises(ValueError, match="weights"):
        decode(p, weights=[1, 2, 0, 0], scales=[1, 1, 1, 1])
    with pytest.raises(ValueError, match="steps"):
        replace(load_default_config().routing_tube_decoder, steps_m=[1, 4])


def test_reload_can_reject_a_boundary_landing_without_moving_the_endpoint(monkeypatch):
    p = make_problem(start=(2, 10), end=(28, 10), constraints=RoutingConstraints(20, .4, 90, 0, 0))
    route = tube.Route(np.array([[14., .4]]))
    assert RouteEvaluator(p).evaluate(route).is_feasible
    monkeypatch.setattr(type(p.frame), "to_local", lambda *args: np.array([14., .4 - 1e-10]))
    assert tube.TubeDecoder(p).checked(route) is None


def test_nonadjacent_disks_are_checked_before_acceptance():
    from algorithms.routing.geometry_seed.edge_search import search

    # A valid sequence of turns can wind back onto the first tower.
    xy = np.array([[0., 0.], [2., 0.], [5., 0.], [5., 3.], [2., 3.], [2., 1.], [0., 1.]])
    src = np.arange(len(xy)-1)
    delta = np.diff(xy, axis=0)
    lengths = np.linalg.norm(delta, axis=1)
    offsets = np.r_[src, len(src), len(src)]
    args = (xy, src, src+1, offsets, delta/lengths[:, None], lengths, lengths, np.ones((len(xy), 2)),
            np.ones(len(src), bool), np.zeros(len(xy)), math.pi/2, 0.)
    assert not len(search(*args, 4.)[0])
    assert len(search(*args, 1.)[0]) == len(src)


def test_one_roundtrip_bad_span_does_not_discard_other_connections(monkeypatch):
    p = make_problem(start=(2, 10), end=(28, 10), constraints=RoutingConstraints(14, .4, 90, 0, 0))
    cfg = replace(load_default_config().routing_tube_decoder, half_widths_m=[4.], steps_m=[1])
    monkeypatch.setattr(tube, "tube_sites", lambda *args: np.array([[14., 10.], [15., 12.]]))
    local = type(p.frame).to_local

    def restore(frame, lng, lat):
        xy = local(frame, lng, lat)
        if abs(xy[0] - 14.) < 1e-6:
            xy = np.array([14. - 1e-8, 10.])
        return xy

    monkeypatch.setattr(type(p.frame), "to_local", restore)
    result = tube.TubeDecoder(p, cfg).decode([p.start, p.end])
    np.testing.assert_array_equal(result.route.towers, [[15., 12.]])


def test_graph_crops_large_maps_and_coarsens_instead_of_rejecting(monkeypatch):
    p = make_problem(landuse=np.zeros((512,512),np.int32), start=(220,272), end=(290,272))
    decoder = tube.TubeDecoder(p)
    defaults = load_default_config()
    capped = replace(defaults.routing_global_recovery, max_grid_cells=96)
    decoder.limits = capped
    xy = map_guide.map_samples(decoder)
    assert 40 < len(xy) <= 96 and xy.min() > 100 and xy.max() < 410


def test_penalized_replans_use_both_sides():
    p = replace(make_problem(start=(2,16),end=(30,16),constraints=RoutingConstraints(16,.4,90,0,0)),
                no_cross_zones=(box(12.,9.,19.,23.),))
    decoder = tube.TubeDecoder(p)
    samples = np.array([[9.,7.], [22.,7.], [9.,25.], [22.,25.]])
    graph = map_guide.GeometryGuides(decoder, 41, samples=samples)
    sides = set()
    for w in decoder.geometry.weights:
        path = graph.propose(w)
        assert graph.fast.spans_allowed(path[:-1],path[1:]).all()
        sides.add(int(np.sign(path[1, 1] - p.start[1])))
    assert sides == {-1, 1}


def test_deadline_rejects_expired_guides_and_does_not_change_ordinary_decoding():
    p = make_problem()
    decoder = tube.TubeDecoder(p)
    with pytest.raises(tube.GuideTimeout):
        decoder.decode([p.start, p.end], deadline=perf_counter()-1.)
    assert decoder.decode([p.start, p.end]).evaluation.violation == 0.


def test_expired_graph_stops_before_sampling_the_endpoint_patches():
    decoder = tube.TubeDecoder(make_problem())
    with pytest.raises(tube.GuideTimeout):
        map_guide.GeometryGuides(decoder, 1, samples=np.empty((0, 2)), deadline=perf_counter()-1.)


def test_geometry_and_existing_line_objective_reach_publication(tmp_path, monkeypatch):
    import json
    from experiments.launch_routing_run import launch_routing_run
    from test_routing_output import routing_task

    task, _ = routing_task(
        tmp_path, monkeypatch, no_cross_zones=[[[12, 4], [18, 4], [18, 14], [12, 14]]],
        existing_power_lines=[{"id": "existing", "points": [[15, 0], [15, 32]]}],
        existing_line_crossing_buffer_m=1,
    )
    output = launch_routing_run(task, lambda *_: None, output_root=tmp_path/"runs")
    summary = json.loads((output/"run_summary.json").read_text())
    diag = summary["execution_details"]["initialization_recovery"]["geometry_seed"]
    assert diag["trigger"] == "restricted_zones" and diag["accepted"] > 0
    assert sum(diag["by_preference"]) >= diag["accepted"]
    routes = json.loads((output/"routes.json").read_text())["routes"]
    assert routes and all(r["objectives"]["existing_line_crossing_count"] >= 1 for r in routes)


@pytest.mark.parametrize("backend", ["numpy", "tensor", "pilot_tensor"])
def test_multiple_geometric_seeds_reach_evolution_and_archive_once(monkeypatch, backend):
    p = replace(make_problem(start=(2,16),end=(30,16)), no_cross_zones=(box(12.,11.,19.,21.),))
    original = Route(np.empty((0,2)))
    a, b = (Route(np.array([[9.,y],[22.,y]])) for y in (9.,23.))
    assert all(tube.TubeDecoder(p).checked(r) is not None for r in [a,b])
    observed = fixed_initial_route(monkeypatch, original)
    monkeypatch.setattr(search, "geometry_seeds", lambda *args: ([a,b,a],{}))
    monkeypatch.setattr(initial_recovery, "recover_strict_seed", lambda *a,**k: pytest.fail("short seed missed"))
    cfg = (full_config(["cpu"], generations=1) if backend == "pilot_tensor" else
           replace(small_config(), evolution_backend=backend, max_generations=1))
    result = routing_search(p, cfg)
    recovery = result.execution["initialization_recovery"]
    assert recovery["selected_stage"] == "geometry_seed" and recovery["geometry_seed"]["accepted"] == 2
    assert result.initialization_evaluations == 3 and result.generation_count == 1
    assert result.execution["phase_evaluations"]["geometry_seed"] == 2
    population = observed["initial"]
    assert population.bounds.initial_upper == 2 and len(population.population) == cfg.popsize
    for index, r in enumerate((a,b), 1):
        assert any(np.array_equal(i.genes, r.towers) for i in population.population)
        assert any(np.array_equal(route.towers, r.towers) for route,_ in population.candidates)
        assert any(np.array_equal(route.towers, r.towers) for route in result.routes)
        if backend == "pilot_tensor":
            assert population.run_state.lookup(r).evaluation_index == index
            assert population.run_state.origins[r.towers.tobytes()] == "geometry_seed"


@pytest.mark.parametrize("obstacle", ["cluster", "manual", "none"])
def test_only_restricted_tasks_run_additional_search_with_existing_short_line(monkeypatch, obstacle):
    zone = box(12., 19., 18., 26.)
    p = replace(make_problem(), no_cross_zones=(zone,) if obstacle != "none" else (),
                building_cluster_zones=(zone,) if obstacle == "cluster" else ())
    route = Route(np.empty((0,2)))
    fixed_initial_route(monkeypatch,route)
    calls = []

    def observe(problem, settings, seed, checkpoint):
        calls.append(seed)
        return [route], {}

    monkeypatch.setattr(search,"geometry_seeds",observe)
    cfg = small_config()
    result = routing_search(p, cfg)
    assert calls == ([] if obstacle == "none" else [cfg.seed])
    assert result.initialization_evaluations == 1 and result.pareto_indices
    assert result.execution["phase_evaluations"].get("geometry_seed",0) == 0


def test_geometric_detour_remains_available_when_preferred_short_search_fails(monkeypatch):
    from algorithms.routing import corridor_recovery, feasibility_precheck, global_recovery

    zone = box(12.,0.,18.,26.)
    p = replace(make_problem(), no_cross_zones=(zone,))
    route = Route(np.array([[3., 27.], [27., 27.]]))
    assert tube.TubeDecoder(p).checked(route) is not None
    fixed_initial_route(monkeypatch,Route(np.empty((0,2))))
    monkeypatch.setattr(search, "geometry_seeds", lambda *args: ([route],{}))
    monkeypatch.setattr(global_recovery,"recover_global_seed",lambda *a,**kw:(None,{"status":"no_candidate"}))
    monkeypatch.setattr(feasibility_precheck,"check_connectivity",lambda *a:pytest.fail("a route exists"))
    monkeypatch.setattr(corridor_recovery,"additional_search",lambda *a:pytest.fail("already have a detour"))
    result = routing_search(p,small_config())
    diag = result.execution["initialization_recovery"]
    assert diag["retained_detour"] and diag["selected_stage"] == "geometry_seed"
    assert "global_recovery" in diag and result.pareto_indices


@pytest.mark.parametrize("outcome", ["found", "duplicate", "timeout", "existing_detour"])
def test_only_new_geometric_detour_gets_a_bounded_outlet_comparison(monkeypatch, outcome):
    from algorithms.routing import corridor_recovery, global_recovery, outlet_search
    from algorithms.routing.strict_seed import SearchBudgetExhausted

    zone = box(12., 0., 18., 26.)
    p = replace(make_problem(), no_cross_zones=(zone,), building_cluster_zones=(zone,),
                highrise_clearance_m=.5)
    geom = Route(np.array([[3., 29.], [15., 29.], [27., 29.]]))
    other = Route(np.array([[3., 27.], [27., 27.]]))
    initial = other if outcome == "existing_detour" else Route(np.empty((0, 2)))
    observed = fixed_initial_route(monkeypatch, initial)
    cfg = load_default_config()
    cfg = replace(cfg, routing_safe_corridor=replace(cfg.routing_safe_corridor, mode="discrete"))
    monkeypatch.setattr(initial_recovery, "load_default_config", lambda: cfg)
    monkeypatch.setattr(search, "geometry_seeds", lambda *a: ([geom], {}))
    monkeypatch.setattr(global_recovery, "recover_global_seed", lambda *a, **kw: (None, {"status": "no_candidate"}))

    def unexpected(*a, **kw):
        pytest.fail("must not run expanded A* or full-domain chains with a retained detour")

    def attempt(grid, settings, seed, stats, check):
        assert outcome != "existing_detour"
        check()
        if outcome == "timeout":
            raise SearchBudgetExhausted("time")
        stats["outlet"] = {"status": "found", "step_m": 1}
        route = geom if outcome == "duplicate" else other
        return route.points(p.start, p.end)

    monkeypatch.setattr(corridor_recovery, "recover_strict_seed", unexpected)
    monkeypatch.setattr(corridor_recovery, "_try_chains", unexpected)
    monkeypatch.setattr(outlet_search, "outlet_chain", attempt)
    result = routing_search(p, small_config())
    diag = result.execution["initialization_recovery"]
    assert diag["retained_detour"] and diag["geometry_seed"]["accepted"] == 1
    assert any(np.array_equal(r.towers, geom.towers) for r, _ in observed["records"])
    assert result.pareto_indices
    if outcome == "existing_detour":
        assert "safe_corridor" not in diag
        return
    extra = diag["safe_corridor"]
    assert extra["outlet_only"] and extra["max_seconds"] <= cfg.routing_recovery.max_seconds
    if outcome == "found":
        assert diag["selected_stage"] == "outlet"
        for route in (geom, other):
            assert any(np.array_equal(item.genes, route.towers) for item in observed["initial"].population)
        assert len(observed["records"]) == 3
    else:
        assert extra["status"] == ("budget_exhausted" if outcome == "timeout" else "duplicate")
        assert diag["selected_stage"] == "geometry_seed" and len(observed["records"]) == 2


def test_self_intersections_do_not_enter_geometric_seeds():
    p = make_problem(start=(5, 15), end=(27, 15), constraints=RoutingConstraints(30,.4,180,0,0))
    loop = Route(np.array([[18., 10.], [9., 10.], [19., 22.]]))
    assert RouteEvaluator(p).evaluate(loop).is_feasible
    assert tube.TubeDecoder(p).checked(loop) is None


def test_cancel_during_map_sampling_propagates():
    from backend.app.domain.jobs import JobCancelled
    def stop():
        raise JobCancelled("cancel")
    with pytest.raises(JobCancelled):
        map_guide.map_samples(tube.TubeDecoder(make_problem()),checkpoint=stop)


def test_real_geometric_seed_is_used_without_model_or_imagery(monkeypatch):
    p = replace(make_problem(), no_cross_zones=(box(12., 4., 18., 14.),))
    fixed_initial_route(monkeypatch, Route(np.empty((0,2))))
    result = routing_search(p,replace(small_config(),max_generations=1))
    info = result.execution["initialization_recovery"]
    assert info["geometry_seed"]["accepted"] >= 1 and info["selected_stage"] == "geometry_seed"
    assert result.pareto_indices and "flow_matching" not in result.execution


@pytest.mark.parametrize("change", [dict(max_seconds=0),dict(seconds_per_guide=np.nan),dict(weights=[]),
                                    dict(weights=[[0., 1., 0., 0.],[1.,0.,-1.,1.]]),dict(graph_nodes=2)])
def test_invalid_geometry_settings_fail_before_search(change):
    with pytest.raises(ValueError):
        replace(load_default_config().routing_geometry_seed,**change)
