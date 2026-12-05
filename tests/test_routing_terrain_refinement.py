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


def terrain_problem(start, end):
    dem = np.maximum(0., 14 - np.indices((32, 32))[0])
    evaluator = RouteEvaluator(make_problem(dem=dem, start=start, end=end,
        constraints=RoutingConstraints(8, .4, 100, 0, 0)))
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
    evaluator = RouteEvaluator(make_problem(dem=dem, landuse=np.zeros(dem.shape, dtype=int),
        start=(6, 16), end=(74, 16), constraints=RoutingConstraints(45, 1, 90, 0, 0)))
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
    {"terrain_expansion_stages_m": [[0]]}, {"terrain_expansion_stages_m": [[]]},
    {"terrain_expansion_stages_m": [[20], [20]]}, {"terrain_expansion_directions": 2},
])
def test_invalid_expansion_config(changes):
    with pytest.raises(ValueError, match="terrain"):
        replace(load_default_config().routing_result, **changes)
