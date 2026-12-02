from dataclasses import replace

import numpy as np

from algorithms.routing.terrain_refinement import TowerTerrainRefiner
from config.project_config import load_default_config
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import Route, RoutingConstraints
from test_routing_context import make_problem


def terrain_problem(start, end):
    dem = np.maximum(0., 14 - np.indices((32, 32))[0])
    evaluator = RouteEvaluator(make_problem(dem=dem, start=start, end=end,
        constraints=RoutingConstraints(8, .4, 100, 0, 0)))
    config = replace(load_default_config().routing_result, terrain_step_m=[4], terrain_directions=4)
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
