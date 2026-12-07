from dataclasses import replace

import numpy as np
import pytest
import torch

from config.project_config import load_default_config
from experiments.routing_reevaluation import evaluate_submitted_routes
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.tensor_evaluator import TensorRouteEvaluator
from modeling.routing.tensor_queries import TensorRouteGeometry
from modeling.routing.tensor_types import TowerBatch
from modeling.routing.types import Route, RoutingConstraints
from test_routing_context import make_problem


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_water_edge_distance_at_a_face_and_a_corner_on_all_backends(device):
    if device != "cpu" and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    land = np.zeros((80, 80), dtype=np.int32)
    land[40, 40] = 5
    radius, setback = 5., 5.
    problem = make_problem(landuse=land, constraints=RoutingConstraints(100, radius, 180, 0, 0, setback))
    # At (34,32) the nearest water is the corner at (40,40), exactly 10 m away.
    points = np.array([[30.001, 40.5], [30., 40.5], [29.999, 40.5],
                       [34.001, 32.], [34., 32.], [33.999, 32.], [40.5, 40.5]])
    allowed = np.array([False, True, True, False, True, True, False])
    routes = [Route([p]) for p in points] + [Route(np.empty((0, 2)))]
    blocked = [*~allowed, 0]
    reference = RouteEvaluator(problem)
    assert [reference.evaluate(r, report=True).violations["blocked_tower_count"] for r in routes] == blocked
    compiled = CompiledRouteEvaluator(problem)
    np.testing.assert_array_equal(compiled.towers_allowed(points), allowed)
    assert [r.violations["blocked_tower_count"] for r in compiled.evaluate_many(routes, details=False)] == blocked
    tensor = TensorRouteEvaluator(problem, replace(load_default_config().routing, devices=[device]))
    try:
        batch = TowerBatch.from_routes(routes, device, capacity=3)
        batch.xy[~batch.valid] = float("nan")
        native = tensor.evaluate_tensors(batch)
        np.testing.assert_array_equal(native.violations[:, 2].cpu(), blocked)
        valid = TensorRouteGeometry(tensor).towers(torch.as_tensor(points, device=device))
        np.testing.assert_array_equal(valid.cpu(), allowed)
    finally:
        tensor.close()


def test_actual_water_crossing_and_endpoints_are_independent_of_setback():
    land = np.zeros((32, 32), dtype=np.int32)
    land[:, 13:16] = 5
    defaults = load_default_config().routing_constraints
    problem = make_problem(landuse=land, start=(12, 8), end=(19, 8),
                           constraints=RoutingConstraints(30, 1, 180, 0, 0))
    assert problem.constraints.water_setback_m == defaults.water_setback_m
    for setback in (0., defaults.water_setback_m, 8.):
        evaluator = RouteEvaluator(replace(problem, constraints=replace(problem.constraints, water_setback_m=setback)))
        span = evaluator.evaluate(Route(np.empty((0, 2))))
        assert span.is_feasible and span.objectives[2] == pytest.approx(3.)
        assert not evaluator.tower_allowed((12., 8.))
        assert evaluator.tower_allowed((11.5, 8.)) == (setback <= .5)


def test_cached_snapshot_uses_current_water_setback_for_manual_reevaluation(tmp_path, monkeypatch):
    from experiments.launch_routing_run import problem_from_snapshot, snapshot_routing_scene
    from test_routing_output import routing_task

    task, scene = routing_task(tmp_path, monkeypatch, tower_radius_m=1., existing_power_lines=[])
    land = np.zeros((32, 32), dtype=np.int32)
    land[:, 16] = 5
    np.save(scene / "landuse_1m.npy", land)
    snapshot = tmp_path / "snapshot"
    metadata = snapshot_routing_scene(task.scene_name, snapshot)
    for setback, expected in ((0., True), (task.water_setback_m, False), (2., True)):
        problem = problem_from_snapshot(snapshot, task.model_copy(update={"water_setback_m": setback}), metadata)
        points = [dict(role=role, x=x, y=y) for role, (x, y) in
                  zip(("start", "tower", "end"), [problem.start, (13., 8.), problem.end])]
        reports, _ = evaluate_submitted_routes(problem, [dict(id="shore", number=1, points=points)])
        assert reports[0]["is_feasible"] == expected
        assert reports[0]["violations"]["blocked_tower_count"] == int(not expected)
        if not expected:
            assert reports[0]["violation_details"] == [dict(kind="blocked", tower=1, water_gap_m=2., limit_m=setback)]
