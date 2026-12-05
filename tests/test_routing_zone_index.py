from dataclasses import replace

import numpy as np
import pytest
import shapely
import torch
from shapely.geometry import Polygon, box

from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.compiled_geometry import span_misses_zones
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.existing_lines import overlay_existing_lines
from modeling.routing.geometry import DISTANCE_TOL_M
from modeling.routing.tensor_evaluator import TensorRouteEvaluator
from modeling.routing.tensor_geometry import boxes_meet_zones
from modeling.routing.tensor_queries import TensorRouteGeometry
from modeling.routing.types import Route, RoutingConstraints
from test_pilot_tensor_runtime import native_config
from test_routing_context import make_problem


def zone_problem():
    landuse = np.zeros((64, 64), dtype=np.int32)
    landuse[23, 42] = 2
    problem = make_problem(landuse=landuse, constraints=RoutingConstraints(30, 2, 90, 0, 0))
    outer = box(12, 12, 32, 32)
    courtyard = Polygon(outer.exterior.coords, holes=[box(17, 17, 27, 27).exterior.coords])
    sliver = box(41.9999999, 11, 42.0000001, 35)
    # Overlapping exclusion regions contribute only one hit per tower or span.
    zones = (courtyard, box(12, 12, 17, 32), sliver)
    return overlay_existing_lines(replace(problem, no_tower_zones=zones, no_cross_zones=zones),
                                  [{"id": "line", "points": [[5, 40], [45, 40]]}], 0)


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_repair_and_route_evaluation_match_exact_zone_boundaries(device):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    problem = zone_problem()
    # The sliver crosses no pixel center. The last tower also hits a blocked cell.
    towers = np.array([[42, 16], [10 - DISTANCE_TOL_M / 2, 20], [10 - 2 * DISTANCE_TOL_M, 20],
                       [22, 22], [19, 22], [23, 42], [42, 23]], dtype=float)
    starts = np.array([[20, 22], [20, 22], [6, 18], [37, 28], [6, 37], [0, 5], [0, 5]])
    ends = np.array([[26, 22], [27, 22], [18, 6], [47, 28], [6, 43],
                     [30 + DISTANCE_TOL_M, 5], [np.nextafter(30 + DISTANCE_TOL_M, np.inf), 5]])
    routes = [Route(tower[None]) for tower in towers]
    reference = RouteEvaluator(problem)
    tower_allowed = [reference.tower_allowed(t) for t in towers]
    span_allowed = [reference.span_allowed(a, b) for a, b in zip(starts, ends)]
    assert tower_allowed == [False, False, True, True, False, False, False]
    assert span_allowed == [True, False, False, False, True, True, False]

    def zone_counts(value):
        return value.violations["blocked_tower_count"], value.violations["forbidden_crossing_count"]

    expected = [zone_counts(reference.evaluate(r)) for r in routes]
    engine = TensorRouteEvaluator(problem, native_config(device))
    try:
        engine.workspace_bytes = 1024
        geom = TensorRouteGeometry(engine)
        a, b, t = [torch.as_tensor(x, dtype=torch.float64, device=device) for x in (starts, ends, towers)]
        assert geom.towers(t).tolist() == tower_allowed
        assert geom.spans(a, b).tolist() == span_allowed
        compiled = CompiledRouteEvaluator(problem)
        assert [compiled.tower_allowed(x) for x in towers] == tower_allowed
        assert [compiled.span_allowed(x, y) for x, y in zip(starts, ends)] == span_allowed
        for evaluator in (compiled, engine):
            for details in (True, False):
                assert [zone_counts(e) for e in evaluator.evaluate_many(routes, details=details)] == expected
    finally:
        engine.close()


def test_zone_box_screen_tiles_rows_and_zones_with_closed_contact():
    lo = torch.tensor([[[0, 0], [0, 2]], [[2, 2], [4, 4]]], dtype=torch.float64)
    zones = lo.new_tensor([[1, 1, 1.5, 1.5], [8, 8, 9, 9], [5, 5, 6, 6]])
    assert boxes_meet_zones(lo, lo + 1, zones, 8).tolist() == [[True, False], [False, True]]
    assert not boxes_meet_zones(lo, lo + 1, zones[:0], 8).any()


def test_repeated_spans_preserve_holes_contact_direction_and_input_order(monkeypatch):
    problem = zone_problem()
    lo = np.nextafter(12., -np.inf)
    # Include an edge touch, a one-ULP miss, a hole, overlapping zones and a subpixel strip.
    endpoints = np.array([[[6, 12], [12, 12]], [[6, lo], [12, lo]], [[19, 22], [25, 22]],
                          [[45, 20], [39, 20]], [[39, 20], [45, 20]], [[12, 12], [12, 12]],
                          [[14, 14], [14, 14]], [[6, 6], [6, 6]]])
    order = np.random.default_rng(431).permutation(np.tile(np.arange(len(endpoints)), 40))
    starts, ends = endpoints[order].transpose(1, 0, 2)
    expected = [problem.zone_index.span_hit(a, b) for a, b in zip(starts, ends)]
    constructed = []
    linestrings = shapely.linestrings

    def counted(coords, *args, **kwargs):
        constructed.append(len(coords))
        return linestrings(coords, *args, **kwargs)

    monkeypatch.setattr(shapely, "linestrings", counted)
    np.testing.assert_array_equal(problem.zone_index.span_hits(starts, ends), expected)
    assert sum(constructed) == len(endpoints)


def test_replaced_problem_keeps_each_tasks_tower_and_span_zones_separate():
    first = zone_problem()
    second = replace(first, no_tower_zones=(), no_cross_zones=(box(4, 38, 7, 42),))
    point = np.array([13., 16.])
    a, b = np.array([6., 37.]), np.array([6., 43.])
    for problem, tower_ok, span_ok in ((first, False, True), (second, True, False), (first, False, True)):
        evaluator = CompiledRouteEvaluator(problem)
        assert evaluator.tower_allowed(point) == tower_ok
        assert evaluator.span_allowed(a, b) == span_ok


def test_centerlines_without_a_raster_distance_use_exact_tower_geometry():
    problem = replace(zone_problem(), existing_line_distance=None, no_tower_zones=(), no_cross_zones=())
    tower = np.array([[23., 42.]])
    ref = RouteEvaluator(problem)
    assert not ref.tower_allowed(tower[0])
    engine = TensorRouteEvaluator(problem, native_config("cpu"))
    try:
        assert not TensorRouteGeometry(engine).towers(torch.from_numpy(tower)).item()
        value, = engine.evaluate_many([Route(tower)])
        assert value.violations["blocked_tower_count"] == ref.evaluate(Route(tower)).violations["blocked_tower_count"] == 1
    finally:
        engine.close()


def test_span_distance_cover_certifies_only_clear_segments_of_this_task():
    from shapely.geometry import LineString

    original = zone_problem()
    assert original.span_zone_distance is original.tower_zone_distance
    assert replace(original, no_cross_zones=()).span_zone_distance is None
    # The target spans touch the courtyard boundary and cross the subpixel strip respectively.
    task = replace(original, no_tower_zones=(box(2, 2, 4, 4),))
    field = task.span_zone_distance
    assert field is not task.tower_zone_distance
    assert not span_misses_zones(field, 22., 22., 27., 22.)
    assert not span_misses_zones(field, 37., 28., 47., 28.)
    assert span_misses_zones(field, 4., 45., 40., 45.)
    assert not span_misses_zones(np.empty((0, 0), np.float32), 4., 45., 40., 45.)
    rng = np.random.default_rng(17)
    for start, end in rng.uniform(0, 64, (256, 2, 2)):
        if span_misses_zones(field, *start, *end):
            span = LineString((start, end))
            assert all(span.disjoint(zone) for zone in task.no_cross_zones)


def test_indexed_tower_distances_retain_every_candidate_within_each_limit():
    from shapely.geometry import Point

    task = zone_problem()
    points = np.array([[10., 18.], [22., 22.], [42., 25.], [6., 41.], [0., 55.]])
    limits = np.array([2., 5., .1, 1., .5])
    exact = [min(Point(xy).distance(z) for z in (*task.no_tower_zones, *task.existing_lines)) for xy in points]
    for workspace in (1, 2**18):
        distances = task.zone_index.tower_distances(points, limits, workspace)
        np.testing.assert_array_equal(np.minimum(distances, limits), np.minimum(exact, limits))
        np.testing.assert_array_equal(distances <= limits, exact <= limits)


@pytest.mark.skipif(torch.cuda.device_count() < 2, reason="two CUDA devices required")
def test_zone_decisions_keep_candidate_order_on_both_devices():
    from test_routing_multi_device import _assert_same_evaluations, _mixed_routes

    problem, routes = zone_problem(), _mixed_routes()
    for devices in (["cuda:0", "cuda:1"], ["cuda:1", "cuda:0"]):
        _assert_same_evaluations(problem, routes, devices)
