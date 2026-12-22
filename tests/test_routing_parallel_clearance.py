"""Parallel clearance is a local, finite-segment, horizontal constraint."""
from dataclasses import replace
import math

import numpy as np
import pytest
import torch
from shapely.geometry import LineString, MultiLineString

from config.project_config import load_default_config
from experiments.routing_reevaluation import evaluate_submitted_routes
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.tensor_evaluator import TensorRouteEvaluator
from modeling.routing.tensor_queries import TensorRouteGeometry
from modeling.routing.tensor_types import TowerBatch
from modeling.routing.types import Route, RoutingConstraints
from test_routing_context import make_problem


def problem_with(line, gap=5., angle=30., zones=()):
    base = make_problem(start=(2, 12), end=(30, 12), no_cross_zones=zones,
                        constraints=RoutingConstraints(40, .4, 180, 0, 0, parallel_line_clearance_m=gap,
                                                       parallel_line_angle_deg=angle))
    return replace(base, existing_lines=(line,))


@pytest.mark.parametrize("points,clearance,angle,passes,crossings", [
    ([(29, 16.9999), (4, 16.9999)], 5, 30, False, 0),
    ([(4, 17), (29, 17)], 5, 30, True, 0),
    ([(4, 17.0001), (29, 17.0001)], 5, 30, True, 0),
    ([(34, 15), (50, 15)], 5, 30, True, 0),  # nearest endpoint, 3-4-5 triangle
    ([(33.99, 15), (50, 15)], 5, 30, False, 0),
    ([(8, 12), (24, 12)], 0, 30, True, 1),
    ([(8, 12), (24, 12)], 1, 0, False, 1),
    ([(16, 3), (16, 21)], 5, 30, True, 1),
    ([(16, 3), (16, 21)], 5, 90, False, 1),
    ([(6, 11), (26, 13)], 5, 30, False, 1),
    ([(6, 11), (26, 13)], 5, 0, True, 1),
    ([(10, 12 - 6 / math.sqrt(3)), (22, 12 + 6 / math.sqrt(3))], 5, 30., False, 1),
    ([(10, 12 - 6 / math.sqrt(3)), (22, 12 + 6 / math.sqrt(3))], 5, 29.99999, True, 1),
])
def test_span_boundaries_and_crossing_objective(points, clearance, angle, passes, crossings):
    p = problem_with(LineString(points), clearance, angle)
    direct = Route(np.empty((0, 2)))
    compiled = CompiledRouteEvaluator(p)
    assert compiled.span_allowed(p.start, p.end) == passes
    assert compiled.spans_allowed(p.end[None], p.start[None]).tolist() == [passes]
    report = RouteEvaluator(p).evaluate(direct, report=True)
    assert report.is_feasible == passes
    assert report.violations["forbidden_crossing_count"] == int(not passes)
    assert report.objectives[-1] == crossings
    if not passes:
        detail, = report.violation_details
        assert detail["kind"] == "parallel_clearance" and detail["span"] == 1
        assert detail["gap_m"] == pytest.approx(LineString([p.start, p.end]).distance(LineString(points)))


@pytest.mark.parametrize("vertical", [False, True])
@pytest.mark.parametrize("offset,allowed", [
    (math.nextafter(17., -math.inf), False),
    (17., True),
    (math.nextafter(17., math.inf), True),
])
def test_axis_aligned_clearance_at_exact_limit(vertical, offset, allowed):
    # Multiplying the exact gap by 25.64 and dividing back rounds it down.
    def point(x, y):
        return (y, x) if vertical else (x, y)

    p = problem_with(LineString([point(6., offset), point(19., offset)]))
    p = replace(p, start=np.array(point(2., 12.)), end=np.array(point(27.64, 12.)))
    report = RouteEvaluator(p).evaluate(Route(np.empty((0, 2))), report=True)
    assert report.is_feasible == allowed
    assert CompiledRouteEvaluator(p).spans_allowed(p.end[None], p.start[None]).tolist() == [allowed]


def test_bend_and_manual_review_locate_both_reasons_once():
    p = problem_with(MultiLineString([[(16, 4), (16, 15), (25, 15)], [(8, 17), (25, 17)]]),
                     zones=[[(10, 11), (12, 11), (12, 13), (10, 13)]])
    points = [dict(x=x, y=y, role=r) for (x, y), r in zip((p.start, p.end), ("start", "end"))]
    reports, _ = evaluate_submitted_routes(p, [dict(id="direct", number=1, points=points)])
    report, = reports
    assert report["violations"]["forbidden_crossing_count"] == 1
    assert report["existing_line_crossing_count"] == 1
    assert report["violation_details"] == [dict(kind="forbidden_crossing", span=1),
        dict(kind="parallel_clearance", span=1, gap_m=3., limit_m=5., angle_deg=0., limit_deg=30.)]


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_batched_route_and_search_queries_match_independent_geos_distances(device):
    if device != "cpu" and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    rng = np.random.default_rng(125)
    segments = rng.uniform(3., 29., (40, 2, 2))
    p = problem_with(MultiLineString(segments.tolist()), 1.75, 20.)
    routes = [Route(rng.uniform(1., 31., (n % 5, 2))) for n in range(23)]
    routes.append(Route([[1., 12.], [1., 1.], [31., 1.], [31., 12.]]))

    def conflicts(a, b):
        u = b - a
        for c, d in segments:
            v = d - c
            angle = math.degrees(math.acos(min(1., abs(u @ v) / (np.linalg.norm(u) * np.linalg.norm(v)))))
            if angle <= 20 and LineString([a, b]).distance(LineString([c, d])) < 1.75:
                return True
        return False
    expected, spans, span_ok = [], [], []
    for route in routes:
        points = route.points(p.start, p.end)
        pairs = list(zip(points[:-1], points[1:]))
        failed = [conflicts(a, b) for a, b in pairs]
        expected.append(sum(failed))
        spans.extend(pairs)
        span_ok.extend(not hit for hit in failed)
    assert max(expected) > 0 and min(expected) == 0
    compiled = CompiledRouteEvaluator(p)
    assert [r.violations["forbidden_crossing_count"] for r in compiled.evaluate_many(routes, details=False)] == expected
    engine = TensorRouteEvaluator(p, replace(load_default_config().routing, devices=[device]))
    try:
        batch = TowerBatch.from_routes(routes, device, capacity=8)
        batch.xy[~batch.valid] = float("nan")
        result = engine.evaluate_tensors(batch)
        np.testing.assert_array_equal(result.violations[:, 7].cpu(), expected)
        starts, ends = torch.as_tensor(np.array(spans), device=device).unbind(1)
        np.testing.assert_array_equal(TensorRouteGeometry(engine).spans(starts, ends).cpu(), span_ok)
    finally:
        engine.close()
