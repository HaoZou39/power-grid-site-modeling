from dataclasses import replace

import numpy as np
import pytest

from algorithms.routing.pilot_reference.cost_search import _savings, search_lower_costs
from algorithms.routing.pilot_reference.straight_sites import _chord_sites
from config.project_config import load_default_config
from experiments.routing_icing import task_icing_profile
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.geometry import turn_angles
from modeling.routing.pricing import TURN_TOL_RAD
from modeling.routing.types import Route, RoutingConstraints
from test_pilot_components import state_for
from test_routing_context import make_problem
from test_routing_icing_costs import new_task


def _problem(**kwargs):
    return make_problem(landuse=np.zeros((100, 260), dtype=np.int32), start=(10, 50), end=(210, 50),
                        constraints=RoutingConstraints(110, .4, 90, 0, 0), **kwargs)


def _search(problem, route, limit=256):
    state = state_for(problem, limit=limit)
    original = state.budget.evaluate_many([route], "initialization")[0]
    assert original.is_feasible
    stats = search_lower_costs(problem, state.config, state.budget, state.report)
    assert state.budget.records[0][0] is route and state.budget.records[0][1] is original
    assert len(state.budget.records) == stats["evaluations"] + 1 <= limit
    assert stats["evaluations"] == state.budget.counts.get("straighten_cost", 0)
    for candidate, value in state.budget.records[1:]:
        assert value.is_feasible and value.objectives[0] < original.objectives[0]
    return state.budget.records[1:]


def test_off_axis_straight_avoids_blocked_chord_and_respects_legacy_zero():
    obstacle = [[90, 49], [130, 49], [130, 51], [90, 51]]
    p = _problem(no_tower_zones=[obstacle], no_cross_zones=[obstacle])
    original = Route([[110, 55]])
    assert not RouteEvaluator(p).evaluate(Route([[110, 50]])).is_feasible
    saved = _search(p, original, limit=2)
    assert len(saved) == 1
    candidate, value = saved[0]
    angle = np.degrees(turn_angles(candidate.points(p.start, p.end))[0])
    assert 0 < angle <= p.tower_pricing.straight_turn_limit_deg + 1e-10
    assert value.objectives[0] == p.tower_pricing.flat_straight_wan
    assert _search(replace(p, tower_pricing=replace(p.tower_pricing, straight_turn_limit_deg=0)), original) == []
    assert _search(p, original, limit=1) == []


def test_savings_include_both_neighbors_and_match_every_full_price():
    p = _problem()
    source = Route([[60, 53.8], [110, 57.6], [160, 53.8]])
    points = source.points(p.start, p.end)
    sites = np.array([[110, 53.8], [110, 55.1], [62, 54], [164, 54]])
    index = np.array([2, 2, 1, 3])
    gains = _savings(p, points, np.zeros(3), index, sites, np.zeros(len(sites)))
    # Exact alignment makes both neighbors expensive. A slight bend keeps all three straight.
    assert gains[0] < 0 < gains[1]
    ev = RouteEvaluator(p)
    for i, site, gain in zip(index, sites, gains, strict=True):
        trial = points.copy()
        trial[i] = site
        assert gain == ev.evaluate(source).objectives[0] - ev.evaluate(Route(trial[1:-1])).objectives[0]
    best, value = _search(p, source)[0]
    assert value.objectives[0] == 3 * p.tower_pricing.flat_straight_wan
    assert best.towers[1, 1] != 53.8


def test_terrain_and_custom_ice_prices_can_change_best_site_without_changing_type():
    task = new_task()
    profile = task_icing_profile(task)
    profile.cost_multipliers["flat_straight"][1] = 2.
    dem = np.full((100, 260), 50.)
    dem[:, :114] = 200.
    p = replace(_problem(dem=dem), tower_pricing=task.tower_pricing,
                icing_profile=profile, engineering_rules_version=1)
    original = Route([[110, 50]])
    best, value = _search(p, original, limit=2)[0]
    assert best.towers[0, 0] >= 113
    assert value.objectives[0] == p.tower_pricing.mountain_straight_wan
    assert RouteEvaluator(p).evaluate(original).objectives[0] == 2 * p.tower_pricing.flat_straight_wan


@pytest.mark.parametrize("angle", [0, .01, 3, 45, 90, 120, 180])
def test_sampled_positions_respect_both_spans_and_task_angle(angle):
    line = np.array([[10., 50.], [72., 56.], [160., 49.], [200., 40.]])
    ids, xy = _chord_sites(line, 110., np.deg2rad(angle), load_default_config().routing.pilot.core)
    assert set(ids) == {1, 2}
    windows = np.stack((line[ids - 1], xy, line[ids + 1]), axis=1)
    assert np.all(np.linalg.norm(np.diff(windows, axis=1), axis=2) <= 110 + 1e-10)
    assert np.all(turn_angles(windows) <= np.deg2rad(angle) + 1e-12)


def test_can_straighten_a_fixed_pivot_with_only_its_neighbor_free_to_move():
    landuse = np.full((100, 260), 2, dtype=np.int32)
    for x, y in [(90, 50), (150, 80), (150, 50)]:
        landuse[y-3:y+3, x-3:x+3] = 0
    p = make_problem(landuse=landuse, start=(10, 50), end=(210, 80),
                     constraints=RoutingConstraints(110, .4, 90, 0, 0))
    original = Route([[90, 50], [150, 80]])
    trial, value = _search(p, original)[0]
    np.testing.assert_array_equal(trial.towers[0], original.towers[0])
    assert abs(trial.towers[1, 1] - 50) < 3
    assert value.objectives[0] == p.tower_pricing.flat_straight_wan + p.tower_pricing.flat_turn_wan
    reverse = replace(p, start=p.end, end=p.start)
    reflected, _ = _search(reverse, Route(original.towers[::-1]))[0]
    np.testing.assert_allclose(reflected.towers, trial.towers[::-1])


def test_clearance_screen_applies_to_seeds_and_new_locations():
    landuse = np.zeros((100, 260), dtype=np.int32)
    landuse[45:47, 85:135] = 2
    p = make_problem(landuse=landuse, start=(10, 50), end=(210, 50),
                     constraints=RoutingConstraints(110, .4, 90, 0, 0))
    original = Route([[110, 58]])
    assert _search(p, original)
    filtered = replace(p, building_clearance_filter_m=6.)
    assert _search(filtered, original) == []
    assert _search(replace(filtered, building_clearance_filter_m=12.), original) == []


def test_ice_and_neighbors_do_not_displace_a_cheaper_original():
    task = new_task()
    profile = task_icing_profile(task)
    profile.cost_multipliers["flat_straight"][1] = 3.
    p = replace(_problem(dem=np.full((100, 260), 200.)), tower_pricing=task.tower_pricing,
                icing_profile=profile, engineering_rules_version=1)
    assert _search(p, Route([[110, 60]])) == []


def test_cost_search_preserves_the_original_evolution_archive_and_can_be_disabled():
    from algorithms.routing.search import routing_search

    p = make_problem(constraints=RoutingConstraints(11, .4, 90, 0, 0))
    config = replace(state_for(p).config, popsize=8, reference_count=2, max_generations=2)
    pilot = config.pilot
    off = routing_search(p, replace(config, pilot=replace(pilot, core=replace(
        pilot.core, straighten_cost_search=False))))
    on = routing_search(p, config)
    assert "straighten_cost" not in off.execution
    extra = on.execution["straighten_cost"]["evaluations"]
    assert on.evaluation_count == off.evaluation_count + extra
    assert on.execution["phase_evaluations"].get("straighten_cost", 0) == extra
    for i, route in enumerate(off.routes):
        np.testing.assert_array_equal(on.routes[i].towers, route.towers)
        assert on.evaluation_indices[i] == off.evaluation_indices[i]
    assert min(on.evaluations[i].objectives[0] for i in on.pareto_indices) <= min(
        off.evaluations[i].objectives[0] for i in off.pareto_indices)
    disabled = routing_search(p, replace(config, pilot=replace(pilot, core=replace(
        pilot.core, straighten_probability=0))))
    assert "straighten_cost" not in disabled.execution


def test_new_straight_towers_keep_their_type_after_wgs84_roundtrip():
    p = _problem()
    source = Route([[110., 55.]])
    trials = _search(p, source)
    assert trials
    for trial, _ in trials:
        line = trial.points(p.start, p.end)
        rebuilt = np.array([p.frame.to_local(*p.frame.to_wgs84(point)) for point in line])
        assert turn_angles(rebuilt)[0] <= np.deg2rad(p.tower_pricing.straight_turn_limit_deg) + TURN_TOL_RAD


@pytest.mark.parametrize("side", ["start", "end"])
def test_fixed_turn_prices_and_heading_limits_guide_cheap_neighbor_search(side):
    # A small bend can make the fixed tower straight without changing the movable tower's type.
    angle = np.radians(4. if side == "start" else -4.)
    p = replace(_problem(), **{side + "_heading": np.array([np.cos(angle), np.sin(angle)]),
                               side + "_tower_prices": (65., 110.)})
    p = replace(p, constraints=replace(p.constraints, max_turn_deg=5.))
    original = Route([[110., 50.]])
    sites = np.array([[110., 52.], [110., 48.]])
    gains = _savings(p, original.points(p.start, p.end), np.zeros(1), np.array([1, 1]), sites, np.zeros(2))
    assert gains[0] == 45. and gains[1] == -np.inf
    candidate, value = _search(p, original, limit=2)[0]
    assert candidate.towers[0, 1] > 50.
    assert value.objectives[0] == 65. + p.tower_pricing.flat_straight_wan
