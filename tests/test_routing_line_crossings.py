from dataclasses import replace

import numpy as np
import pytest
import torch
from shapely.geometry import LineString

from algorithms.routing.archive import merge_similar_front
from algorithms.routing.pareto import routing_front_indices
from algorithms.routing.similarity import a5_keep
from algorithms.routing.terrain_refinement import TowerTerrainRefiner
from config.project_config import load_default_config
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.existing_lines import overlay_existing_lines
from modeling.routing.line_crossings import LineCrossingIndex, reference_crossings
from modeling.routing.multi_device_evaluator import MultiDeviceRouteEvaluator
from modeling.routing.tensor_evaluator import TensorRouteEvaluator
from modeling.routing.tensor_types import TowerBatch
from modeling.routing.types import BUILDING_DEFICIT, EXISTING_LINE_CROSSINGS, OBJECTIVE_NAMES, Route, RoutingConstraints
from test_routing_context import make_problem


@pytest.mark.parametrize("route,lines,expected", [
    ([(2, 0), (4, 0), (6, 0)], [[(0, 0), (3, 0), (5, 0), (8, 0)]], [(4, 0)]),
    ([(0, 0), (6, 0)], [[(0, 0), (2, 0), (3, 2), (4, 0), (6, 0)]], [(1, 0), (5, 0)]),
    ([(0, 0), (4, 4), (8, 0)], [[(0, 4), (4, 4), (8, 4)]], [(4, 4)]),
    ([(0, 0), (8, 8)], [[(4, 0), (4, 8)], [(0, 4), (8, 4)]], [(4, 4), (4, 4)]),
    ([(0, 0), (8, 8), (0, 0), (8, 0)], [[(4, 2), (4, 8)]], [(4, 4)]),
    ([(0, 0), (8, 8)], [[(0, 4), (8, 4), (4, 8), (4, 0)]], [(4, 4), (6, 6)]),
    ([(0, 4), (8, 4)], [[(4, 4), (4, 8)]], [(4, 4)]),
    ([(0, 4), (8, 4), (4, 4), (4, 8)], [[(0, 4), (8, 4), (4, 4), (4, 8)]], [(4, 4), (4, 6)]),
    ([(0, 4), (8, 4)], [[(0, 4.000000000001), (8, 4.000000000001)]], []),
])
def test_unique_contacts_and_markers(route, lines, expected):
    lines = tuple(map(LineString, lines))
    points = np.asarray(route, dtype=float)
    index = LineCrossingIndex(lines)
    assert index.count(points) == reference_crossings(points, lines) == len(expected)
    marks = reference_crossings(points, lines, markers=True)
    assert sorted((p["x"], p["y"]) for p in marks) == sorted(expected)


@pytest.mark.parametrize("devices", [["cpu"], ["cuda:0"], ["cuda:0", "cuda:1"]])
def test_batch_oracle_padding_and_multiple_segment_blocks(devices):
    if devices != ["cpu"] and torch.cuda.device_count() < len(devices):
        pytest.skip("requested CUDA devices unavailable")
    rng = np.random.default_rng(940)
    lines = (LineString([(x, 16 + 7 * (-1)**i) for i, x in enumerate(np.linspace(.1, 31., 46))]),
             LineString([(2, 4), (12, 8), (23, 12)]))
    problem = replace(make_problem(start=(2, 4), end=(30, 26)), existing_lines=lines, building_clearance_target_m=5.)
    routes = [Route(rng.uniform(1, 31, size=(i % 7, 2))) for i in range(40)]
    routes.extend([Route(np.array([[12., 8.]])), Route(np.array([[12., 8.], [20., 14.], [12., 8.]]))])
    expected = np.array([RouteEvaluator(problem).evaluate(r).objectives for r in routes])
    assert problem.objective_names == (*OBJECTIVE_NAMES, BUILDING_DEFICIT, EXISTING_LINE_CROSSINGS)
    assert np.ptp(expected[:, -1]) > 1
    compiled = CompiledRouteEvaluator(problem)
    np.testing.assert_allclose([r.objectives for r in compiled.evaluate_many(routes, details=False)], expected, atol=1e-8)
    engine = MultiDeviceRouteEvaluator if len(devices) > 1 else TensorRouteEvaluator
    ev = engine(problem, replace(load_default_config().routing, devices=devices))
    try:
        batch = TowerBatch.from_routes(routes, torch.device(devices[0]), capacity=17)
        batch.xy[~batch.valid] = torch.nan
        np.testing.assert_allclose(ev.evaluate_tensors(batch).objectives.cpu(), expected, atol=1e-8)
        assert ev.evaluate_tensors(TowerBatch(batch.xy[:0], batch.counts[:0])).objectives.shape == (0, 5)
    finally:
        ev.close()


def test_zero_width_adds_a_search_tradeoff_and_keeps_distinct_representatives():
    base = make_problem(start=(2, 12), end=(30, 12), constraints=RoutingConstraints(40, .4, 140, 0, 0))
    p = overlay_existing_lines(base, [{"id": "line", "points": [[14, 9], [14, 13]]}], 0)
    routes = [Route(np.array([[18., 12.]])), Route(np.array([[18., 14.]]))]
    values = RouteEvaluator(p).evaluate_many(routes)
    matrix = np.array([r.objectives for r in values])
    feasible = np.array([r.is_feasible for r in values])
    assert feasible.all() and matrix[:, 2].tolist() == [0, 0]
    assert matrix[:, -1].tolist() == [1, 0]
    assert routing_front_indices(matrix[:, :-1], feasible).tolist() == [0]
    assert routing_front_indices(matrix, feasible).tolist() == [0, 1]
    assert a5_keep(np.zeros((2, 2)), matrix, [], objective_names=p.objective_names)[0] == [0, 1]
    assert merge_similar_front(routes, values, [0, 1], 20, objective_names=p.objective_names) == [0, 1]


def test_count_grouped_front_preserves_duplicates_and_order():
    rng = np.random.default_rng(75)
    records = rng.integers(0, 6, size=(900, 5)).astype(float)
    records[:4] = [[0, 0, 0, 0, 4], [0, 0, 0, 0, 3], [0, 0, 0, 0, 3], [0, 0, 0, 0, 5]]
    feasible = rng.random(len(records)) > .18
    feasible[:4] = True
    expected = [i for i, row in enumerate(records) if feasible[i] and not np.any(
        feasible & np.all(records <= row, axis=1) & np.any(records < row, axis=1))]
    assert routing_front_indices(records, feasible).tolist() == expected
    assert expected[:2] == [1, 2]


@pytest.mark.parametrize("towers,max_span", [([[16, 12]], 20), ([[8, 12], [16, 12], [24, 12]], 8)])
def test_flattening_cannot_add_crossings(towers, max_span):
    dem = np.maximum(0., 14 - np.indices((32, 32))[0])
    base = make_problem(dem=dem, start=(4, 12), end=(28, 12), constraints=RoutingConstraints(max_span, .4, 100, 0, 0))
    base = replace(base, tower_pricing=replace(base.tower_pricing, straight_turn_limit_deg=180))
    problem = overlay_existing_lines(base, [{"id": "barrier", "points": [[1, 14], [31, 14]]}], 0)
    config = replace(load_default_config().routing_result, terrain_step_m=[4], terrain_directions=4, terrain_expansion_stages_m=[])
    route = Route(np.asarray(towers))
    moved, _ = TowerTerrainRefiner(RouteEvaluator(base), config).refine(route)
    assert RouteEvaluator(problem).evaluate(moved).objectives[-1] == 2
    guarded, _ = TowerTerrainRefiner(RouteEvaluator(problem), config).refine(route)
    assert RouteEvaluator(problem).evaluate(guarded).objectives[-1] == 0


def test_refinement_protects_the_last_accepted_count():
    problem = overlay_existing_lines(make_problem(start=(2, 8), end=(28, 8),
        constraints=RoutingConstraints(40, .4, 160, 0, 0)), [{"id": "line", "points": [[1, 14], [31, 14]]}], 0)
    ev = RouteEvaluator(problem)
    config = replace(load_default_config().routing_result, max_tortuosity=2., terrain_step_m=[1], terrain_expansion_stages_m=[])
    refiner = TowerTerrainRefiner(ev, config)
    route = Route(np.array([[9., 20.], [21., 8.]]))

    def sites(x, y):
        candidate = [x, 9. if x == 9 else 20.]
        return np.array([[x, y], candidate]), np.array([[10. if x == 9 else 5., 1.], [0., 0.]]), np.array([1, 0])

    refiner.neighborhood = sites
    assert ev.evaluate(route).objectives[-1] == 2
    refined, _ = refiner.refine(route)
    np.testing.assert_array_equal(refined.towers, [[9, 9], [21, 8]])
    assert ev.evaluate(refined).objectives[-1] == 0
