from dataclasses import replace

import numpy as np
import pytest
from shapely.geometry import LineString

from algorithms.routing.terrain_refinement import TowerTerrainRefiner
from config.project_config import load_default_config
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.geometry import footprint_slope
from modeling.routing.terrain import terrain_scorer
from modeling.routing.types import Route, RoutingConstraints
from test_routing_context import make_problem


def terrain_problem(start, end, *, compare_turn_prices=False):
    dem = np.maximum(0., 14 - np.indices((32, 32))[0])
    evaluator = RouteEvaluator(make_problem(dem=dem, start=start, end=end,
        constraints=RoutingConstraints(8, .4, 100, 0, 0)))
    if not compare_turn_prices:
        evaluator = RouteEvaluator(replace(evaluator.problem,
            tower_pricing=replace(evaluator.problem.tower_pricing, straight_turn_limit_deg=180)))
    config = replace(load_default_config().routing_result, terrain_step_m=[4], terrain_directions=4,
                     terrain_expansion_stages_m=[])
    return evaluator, TowerTerrainRefiner(evaluator, config)


def test_neighbor_move_reaches_flat_ground_when_single_moves_break_span_limit():
    evaluator, refiner = terrain_problem((4, 12), (28, 12))
    route = Route(np.array([[8, 12], [16, 12], [24, 12]]))
    for i in range(3):
        towers = route.towers.copy()
        towers[i, 1] += 4
        assert not evaluator.evaluate(Route(towers)).is_feasible
    refined, report = refiner.refine(route)
    np.testing.assert_array_equal(refined.towers, route.towers + [0, 4])
    assert evaluator.evaluate(refined, report=True).is_feasible
    assert report["moved_towers"] == 3
    assert report["max_slope_before_deg"] > report["max_slope_after_deg"] == 0
    assert report["mean_range_before_m"] > report["mean_range_after_m"] == 0


def test_flatter_group_move_that_raises_neighbor_turn_cost_is_rejected():
    evaluator, refiner = terrain_problem((4, 12), (28, 12), compare_turn_prices=True)
    route = Route(np.array([[8, 12], [16, 12], [24, 12]]))
    alternative = Route(route.towers + [0, 4])
    before = evaluator.evaluate(route, report=True)
    after = evaluator.evaluate(alternative, report=True)
    assert after.is_feasible and max(after.tower_ranges_m) < min(before.tower_ranges_m)
    assert after.objectives[0] > before.objectives[0]
    np.testing.assert_equal(refiner.refine(route)[0].towers, route.towers)


def controlled_terrain(monkeypatch, readings, *, landuse=None, no_cross_zones=()):
    # Isolate candidate choice from the raster kernel. Geometry and engineering checks are real.
    def scorer(evaluator, capacity):
        return lambda sites: np.array([readings.get(tuple(site), (5., 4.)) for site in sites])
    monkeypatch.setattr("algorithms.routing.terrain_refinement.terrain_scorer", scorer)
    problem = make_problem(start=(3, 16), end=(29, 16), landuse=landuse, no_cross_zones=no_cross_zones)
    problem = replace(problem, tower_pricing=replace(problem.tower_pricing, straight_turn_limit_deg=180))
    config = replace(load_default_config().routing_result, terrain_step_m=[4, 8], terrain_directions=4,
                     terrain_passes=1, terrain_expansion_stages_m=[], terrain_range_tolerance_m=.2)
    return TowerTerrainRefiner(RouteEvaluator(problem), config).refine(Route(np.array([[16., 16.]])))


@pytest.mark.parametrize("after, expected", [(1.01, 0.), (1., 0.), (.99, 4.), (.9, 4.)])
def test_only_move_for_meaningful_footprint_range_reduction(monkeypatch, after, expected):
    _, report = controlled_terrain(monkeypatch, {(16, 16): (4, 1.2), (20, 16): (2, after)})
    assert report["tower_displacements_m"] == [expected]


def test_relief_precedes_slope_and_similar_footprints_prefer_less_movement(monkeypatch):
    readings = {(16, 16): (5, 1.4), (16, 20): (1, .9), (20, 16): (8, .31), (24, 16): (7, .15)}
    route, metrics = controlled_terrain(monkeypatch, readings)
    np.testing.assert_array_equal(route.towers, [[20, 16]])
    assert metrics["tower_ranges_after_m"] == [.31] and metrics["max_slope_after_deg"] == 8
    # The absolute best candidate lies behind a forbidden crossing. Use the best feasible band.
    readings[(16, 20)] = (5, .7)
    readings[(20, 16)] = (5, .8)
    readings[(16, 24)] = (8, 0.)
    zone = [[[15, 21], [17, 21], [17, 26], [15, 26]]]
    route, _ = controlled_terrain(monkeypatch, {**readings, (24, 16): (7, 4)}, no_cross_zones=zone)
    np.testing.assert_array_equal(route.towers, [[20, 16]])


def test_similar_candidates_rank_by_line_length_then_crossing_length(monkeypatch):
    readings = {(16, 16): (10, 2.), (16, 20): (3, .1), (16, 12): (3, .05), (20, 16): (3, .15)}
    route, _ = controlled_terrain(monkeypatch, readings)
    np.testing.assert_array_equal(route.towers, [[20, 16]])
    # Symmetric detours have equal line length. Only the upper detour passes through buildings.
    landuse = np.zeros((32, 32), dtype=int)
    landuse[11:16, 7:10] = 2
    route, _ = controlled_terrain(monkeypatch, {**readings, (20, 16): (3, 4.)}, landuse=landuse)
    np.testing.assert_array_equal(route.towers, [[16, 20]])


def test_visits_towers_by_their_own_footprint_range(monkeypatch):
    _, refiner = terrain_problem((4, 12), (28, 12))

    def neighborhood(x, y):
        slope, relief = {8: (18, .3), 16: (4, 2.4), 24: (9, 1.2)}[x]
        return np.array([[x, y]]), np.array([[slope, relief]]), np.array([0])

    visits = []

    def visit(i, neighborhoods, current, points, end, crossings, count, max_tortuosity, *, locked, exempt_span):
        assert not locked and exempt_span is None
        visits.append(i)
        return False, count
    monkeypatch.setattr(refiner, "neighborhood", neighborhood)
    monkeypatch.setattr(refiner, "_visit", visit)
    refiner.refine(Route(np.array([[8, 12], [16, 12], [24, 12]])))
    assert visits == [1, 2, 0]


def test_flat_footprints_at_different_elevations_stay_put():
    dem = np.zeros((32, 32))
    dem[:, 16:] = 60.
    evaluator = RouteEvaluator(make_problem(dem=dem))
    route = Route(np.array([[8., 8.], [24., 8.]]))
    refined, report = TowerTerrainRefiner(evaluator, load_default_config().routing_result).refine(route)
    np.testing.assert_array_equal(refined.towers, route.towers)
    assert report["tower_ranges_before_m"] == report["tower_ranges_after_m"] == [0., 0.]
    assert report["tower_displacements_m"] == [0., 0.]


def test_no_slack_or_no_towers_preserves_original_geometry():
    evaluator, refiner = terrain_problem((1, 12), (25, 12))
    route = Route(np.array([[9, 12], [17, 12]]))
    improved, report = refiner.refine(route)
    np.testing.assert_array_equal(improved.towers, route.towers)
    assert report["moved_towers"] == 0 and evaluator.evaluate(improved).is_feasible
    _, refiner = terrain_problem((4, 12), (10, 12))
    direct, report = refiner.refine(Route(np.empty((0, 2))))
    assert direct.towers.shape == (0, 2) and report["max_slope_after_deg"] is None


def test_outer_ring_finds_flat_tower_footprint_beyond_near_ring():
    dem = np.maximum(0., 28 - np.indices((80, 80))[0])
    problem = make_problem(dem=dem, landuse=np.zeros(dem.shape, dtype=int),
        start=(6, 16), end=(74, 16), constraints=RoutingConstraints(45, 1, 90, 0, 0))
    evaluator = RouteEvaluator(replace(problem, tower_pricing=replace(problem.tower_pricing, straight_turn_limit_deg=180)))
    route = Route(np.array([[40., 16.]]))
    config = replace(load_default_config().routing_result, terrain_directions=4, terrain_step_m=[2],
                     terrain_expansion_stages_m=[], terrain_expansion_directions=4)
    near, _ = TowerTerrainRefiner(evaluator, config).refine(route)
    np.testing.assert_array_equal(near.towers, route.towers)
    wide, report = TowerTerrainRefiner(evaluator, replace(config, terrain_expansion_stages_m=[[10], [18]])).refine(route)
    np.testing.assert_array_equal(wide.towers, route.towers + [0, 18])
    checked = evaluator.evaluate(wide, report=True)
    assert checked.is_feasible and checked.tower_slopes_deg[0] == 0
    assert checked.tower_ranges_m == report["tower_ranges_after_m"] == [0]


@pytest.mark.parametrize("dtype", [np.float16, np.float32])
def test_tiled_terrain_matches_individual_disk_checks(dtype):
    rng = np.random.default_rng(65)
    dem = rng.normal(size=(260, 270)).astype(dtype)
    dem[100, 100] = np.nan
    landuse = np.zeros(dem.shape, dtype=int)
    landuse[75, 75] = 2
    problem = make_problem(dem=dem, landuse=landuse, constraints=RoutingConstraints(60, 1, 90, 0, 0),
                           no_tower_zones=[[[30, 30], [32, 30], [32, 32]]])
    evaluator = RouteEvaluator(replace(problem, existing_lines=(LineString([(60, 20), (60, 70)]),)))
    sites = np.vstack([rng.uniform([0, 0], [270, 260], size=(120, 2)),
        [[1, 1], [.9, 1], [269, 259], [127.9, 128], [128, 127.9], [256, 256],
         [100, 100], [98.5, 100.5], [74, 75], [29, 30], [61, 45]]])
    expected = np.full((len(sites), 2), np.inf)
    for i, point in enumerate(sites):
        rows, cols, outside, blocked, missing = evaluator.tower_check(point)
        if not (outside or blocked or missing):
            expected[i] = footprint_slope(problem.dem, rows, cols), np.ptp(problem.dem[rows, cols].astype(float))
    for capacity in [0, 4]:
        actual = terrain_scorer(evaluator, capacity)(sites)
        np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-12, equal_nan=True)


@pytest.mark.parametrize("changes", [
    {"terrain_range_tolerance_m": -1}, {"terrain_range_tolerance_m": float("nan")}, {"terrain_range_tolerance_m": True},
    {"terrain_expansion_stages_m": [[0]]}, {"terrain_expansion_stages_m": [[]]},
    {"terrain_expansion_stages_m": [[20], [20]]}, {"terrain_expansion_directions": 2},
])
def test_invalid_expansion_config(changes):
    with pytest.raises(ValueError, match="terrain"):
        replace(load_default_config().routing_result, **changes)


def test_last_short_representative_survives_but_others_still_move():
    from experiments.routing_output import evaluated_route_report
    from experiments.routing_three_mode_output import refine_display_routes

    evaluator, refiner = terrain_problem((4, 12), (28, 12))
    config = replace(refiner.config, max_tortuosity=1.05)
    line = Route(np.array([[8., 12.], [16., 12.], [24., 12.]]))
    checked = evaluator.evaluate(line, report=True)
    original = evaluated_route_report(evaluator.problem, line, checked, "a", is_pareto=True)
    rows = [original, dict(original, id="b")]
    refine_display_routes(rows, ["a", "b"], evaluator, config)
    first, second = [r["terrain_variant"] for r in rows]
    assert first["tortuosity_k"] <= config.max_tortuosity < second["tortuosity_k"]
    assert first["terrain_refinement"]["moved_towers"] == 0
    assert second["terrain_refinement"]["moved_towers"] == 3
    assert first["is_feasible"] and second["is_feasible"]

    # With an existing straight connection, the companion is free to move to the flatter shelf.
    direct = Route(np.empty((0, 2)))
    wide = RouteEvaluator(replace(evaluator.problem, constraints=replace(evaluator.problem.constraints, max_span_m=28)))
    straight = evaluated_route_report(wide.problem, direct, wide.evaluate(direct, report=True), "c", is_pareto=True)
    fresh = {k: v for k, v in original.items() if k != "terrain_variant"}
    refine_display_routes([fresh, straight], ["a", "c"], wide, config)
    assert fresh["terrain_variant"]["tortuosity_k"] > config.max_tortuosity
    assert straight["terrain_variant"]["tortuosity_k"] == 1
