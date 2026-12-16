from dataclasses import replace
import json
from types import SimpleNamespace

import numpy as np
import pytest
import shapely
import torch
from shapely.geometry import LineString, Polygon, box

from algorithms.routing.flow_matching.zone_potential import ZonePotential
from config.project_config import load_default_config
from experiments.routing_constraints import validate_highrise_endpoints
from experiments.routing_reevaluation import evaluate_submitted_routes
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.tensor_evaluator import TensorRouteEvaluator
from modeling.routing.tensor_queries import TensorRouteGeometry
from modeling.routing.tensor_types import TowerBatch
from modeling.routing.types import Route, RoutingConstraints
from test_routing_context import make_problem


def clustered(zone, *, start=(2, 8), end=(28, 8), gap=3., manual=()):
    base = make_problem(start=start, end=end, constraints=RoutingConstraints(48., .4, 180., 0., 0.))
    return replace(base, no_cross_zones=(*manual, zone), no_tower_zones=(zone,), building_cluster_zones=(zone,),
                   building_cluster_ids=("cluster-a",), highrise_clearance_m=gap, engineering_rules_version=1)


@pytest.mark.parametrize("boundary,limit,feasible", [
    (11.00001, 3., True), (11., 3., True), (10.99999, 3., False),
    (8., 0., False), (7.9, 0., False), (8.0001, 0., True),
])
def test_direct_span_uses_exact_centerline_distance(boundary, limit, feasible):
    p = clustered(box(10, boundary, 20, 16), gap=limit)
    route = Route(np.empty((0, 2)))
    expected = LineString((p.start, p.end)).distance(p.building_cluster_zones[0])
    compiled = CompiledRouteEvaluator(p)
    assert compiled.span_allowed(p.start, p.end) == feasible
    assert compiled.spans_allowed(p.end[None], p.start[None]).tolist() == [feasible]
    assert RouteEvaluator(p).evaluate(route).is_feasible == feasible
    row, = evaluate_submitted_routes(p, [dict(id="direct", number=1, points=[
        dict(x=2., y=8., role="start"), dict(x=28., y=8., role="end")])])[0]
    assert row["is_feasible"] == feasible and row["edge_conductor_clearance_status"] == "pending_verification"
    measure = {"cluster_id": "cluster-a", "gap_m": expected, "limit_m": limit}
    assert row["spans"][0]["highrise_clearance"] == measure
    assert row["violation_details"] == ([] if feasible else [dict(kind="highrise_clearance", span=1, **measure)])


@pytest.mark.parametrize("boundary,feasible", [(18., True), (np.nextafter(18., 0.), False)])
def test_parallel_span_at_exact_setback_preserves_its_axis_gap(boundary, feasible):
    # These X coordinates cause GEOS to report 9.999999999999998 for a 10 m vertical gap.
    p = clustered(box(10., boundary, 20., 24.), gap=10.,
                  start=(4.590793186606723, 8.), end=(22.959716808550372, 8.))
    route = Route(np.empty((0, 2)))
    assert p.span_hit(p.start, p.end) != feasible
    a = np.array([p.start, p.end, p.start])
    assert p.span_hits(a, a[[1, 0, 1]]).tolist() == [not feasible] * 3
    for evaluator in [RouteEvaluator(p), CompiledRouteEvaluator(p)]:
        assert evaluator.evaluate(route).is_feasible == feasible
        row = evaluator.evaluate(route, report=True)
        assert row.is_feasible == feasible
        assert row.spans[0]["highrise_clearance"]["gap_m"] == boundary - 8.


def test_hole_and_manual_polygon_keep_separate_thresholds_and_tower_radius():
    cluster = Polygon(box(1, 1, 31, 31).exterior.coords, [box(4, 4, 28, 28).exterior.coords])
    p = clustered(cluster, start=(8, 12), end=(24, 12), gap=4., manual=(box(13, 13, 18, 15),))
    evaluator = RouteEvaluator(p)
    assert evaluator.span_allowed(p.start, p.end)
    assert evaluator.tower_allowed([5., 12.])
    assert not evaluator.span_allowed([5., 12.], p.end)
    # A diagonal endpoint-to-corner distance at a positive threshold passes.
    corner = clustered(box(10, 14, 16, 20), start=(1, 10), end=(7, 10), gap=5.)
    assert not corner.span_hit(corner.start, corner.end)
    assert corner.span_hit(corner.start, [7.00001, 10.])
    # Guidance widens only confirmed clusters, while tower geometry stays original.
    potential = ZonePotential.from_problem(corner)
    assert potential.spans.query(shapely.Point(8, 14), predicate="intersects").size == 1
    assert potential.tower_tree.query(shapely.Point(8, 14), predicate="intersects").size == 0
    legacy = replace(p, engineering_rules_version=None, highrise_clearance_m=0.)
    assert not legacy.span_hit([5., 12.], legacy.end)
    record = RouteEvaluator(legacy).evaluate(Route(np.empty((0, 2))), report=True)
    assert "highrise_clearance" not in record.spans[0]


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_tensor_queries_and_compiled_population_match_independent_geometry(device):
    if device != "cpu" and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    cluster = Polygon(box(7, 6, 23, 25).exterior.coords, [box(11, 10, 20, 21).exterior.coords])
    p = clustered(cluster, gap=2.5, manual=(box(22, 3, 23, 7),))
    random = np.random.default_rng(441)
    routes = [Route(random.uniform(1, 31, (i % 5, 2))) for i in range(23)]
    routes.append(Route([[2., 2.], [28., 2.]]))
    starts, ends, hits, counts = [], [], [], []
    for route in routes:
        points = route.points(p.start, p.end)
        failed = []
        for a, b in zip(points[:-1], points[1:]):
            line = LineString((a, b))
            failed.append(line.distance(cluster) < 2.5 or line.intersects(p.no_cross_zones[0]))
            starts.append(a)
            ends.append(b)
        hits.extend(failed)
        counts.append(sum(failed))
    assert max(counts) and min(counts) == 0
    compiled = CompiledRouteEvaluator(p)
    assert [r.violations["forbidden_crossing_count"] for r in compiled.evaluate_many(routes, details=False)] == counts
    np.testing.assert_array_equal(p.building_cluster_index.span_hits(np.array(starts), np.array(ends)), [
        LineString((a, b)).distance(cluster) < 2.5 for a, b in zip(starts, ends)])
    engine = TensorRouteEvaluator(p, replace(load_default_config().routing, devices=[device]))
    try:
        tensors = engine.evaluate_tensors(TowerBatch.from_routes(routes, device, capacity=8))
        np.testing.assert_array_equal(tensors.violations[:, 7].cpu(), counts)
        a, b = (torch.as_tensor(np.array(rows), device=device) for rows in (starts, ends))
        np.testing.assert_array_equal(TensorRouteGeometry(engine).spans(a, b).cpu(), ~np.array(hits))
    finally:
        engine.close()


def test_precheck_labels_both_endpoints_and_legacy_skips_check(tmp_path):
    p = clustered(box(3, 6, 27, 10))
    metadata = {"dem": {"shape": p.dem.shape, "target_transform": p.frame.transform, "reference_crs": p.frame.crs}}
    (tmp_path / "data_metadata.json").write_text(json.dumps(metadata))
    def endpoint(xy):
        lng, lat = p.frame.to_wgs84(xy)
        return SimpleNamespace(lng=lng, lat=lat)
    zone = SimpleNamespace(id="confirmed", polygon=lambda: p.building_cluster_zones[0])
    task = SimpleNamespace(engineering_rules_version=1, highrise_clearance_m=3., start=endpoint(p.start),
                           end=endpoint(p.end), building_cluster_zones=SimpleNamespace(zones=[zone]))
    with pytest.raises(ValueError, match=r"起点.*confirmed.*1.000 米.*终点.*confirmed.*1.000 米"):
        validate_highrise_endpoints(tmp_path, task)
    task.engineering_rules_version = None
    validate_highrise_endpoints(tmp_path, task)


def test_manual_and_cluster_overlap_report_both_reasons_but_count_one_span():
    zone = box(10, 7, 16, 14)
    p = clustered(zone, manual=(zone,))
    record = RouteEvaluator(p).evaluate(Route(np.empty((0, 2))), report=True)
    assert [d["kind"] for d in record.violation_details] == ["forbidden_crossing", "highrise_clearance"]
    assert record.violations["forbidden_crossing_count"] == 1
    assert p.span_hits(p.start[None], p.end[None]).tolist() == [True]


def test_rrt_distance_field_cannot_skip_the_setback():
    from modeling.routing.compiled_geometry import span_misses_zones
    zone = box(1., 1., 5., 30.)
    p = clustered(zone, start=(12., 9.), end=(12., 20.), gap=10.)
    assert span_misses_zones(p.span_zone_distance, *p.start, *p.end)
    assert not span_misses_zones(p.span_zone_distance, *p.start, *p.end, p.highrise_clearance_m)
    assert p.span_hit(p.start, p.end)


def test_relaxed_pilot_seed_gets_checked_before_it_can_be_feasible():
    from algorithms.routing.evaluation_budget import EvaluationBudget
    from algorithms.routing.pilot_reference.rrt import corridor_extension_allowed
    from algorithms.routing.strict_seed import eligible
    p = clustered(box(10, 10, 20, 16), gap=3.)
    route = Route(np.empty((0, 2)))
    evaluator = CompiledRouteEvaluator(p)
    assert corridor_extension_allowed(evaluator, p.start[None], p.end, fixed_endpoint=True)
    result = EvaluationBudget(evaluator, 4, 0.).window("initialization", 4).evaluate(route)
    assert result.violations["forbidden_crossing_count"] == 1
    assert not eligible(p, route, result, 1.5)
