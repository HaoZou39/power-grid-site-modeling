from dataclasses import replace

import numpy as np
import pytest
import torch

from algorithms.common.pareto import feasible_front_indices
from algorithms.routing.similarity import member_accepts_representative
from config.project_config import load_default_config
from modeling.routing.building_clearance import BuildingIndex, clearance_report, reference_gaps
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.tensor_evaluator import TensorRouteEvaluator
from modeling.routing.tensor_types import TowerBatch
from modeling.routing.types import OBJECTIVE_NAMES, Route
from test_routing_context import make_problem


def test_closed_cells_radius_and_threshold():
    land = np.zeros((80, 120), np.uint8)
    land[10, 16] = 2
    land[10, 70] = 3
    xy = np.array([[17, 12], [20, 15], [68, 10], [90, 10], [16.5, 10.5], [15, 10.]])
    expected = [0, 4, 50, 50, 0, 0]
    np.testing.assert_equal(reference_gaps(land, xy, 1., 50.), expected)
    np.testing.assert_equal(BuildingIndex(land).gaps(xy, 1., 50.), expected)
    # Subtracting the radius from 1.2 rounds just below 0.2. A saturated gap stays exactly at target.
    single = np.array([[2]])
    tangent = np.array([[-1.2, .5]])
    assert reference_gaps(single, tangent, 1., .2)[0] == BuildingIndex(single).gaps(tangent, 1., .2)[0] == .2


@pytest.mark.parametrize("setting", [{}, {"building_clearance_target_m": 10.}, {"building_clearance_filter_m": 10.}])
def test_actual_minimum_is_independent_of_the_search_cap(setting):
    land = np.zeros((64, 80), np.uint8)
    land[10, 10] = 2
    land[10, 32] = 3
    problem = replace(make_problem(landuse=land, start=(10, 10)), **setting)
    for towers in (np.array([[48., 15.], [32.5, 10.]]), np.array([[-120.5, -6.]]), np.array([[10., 10.]])):
        report = clearance_report(problem, towers)
        expected = min(reference_gaps(land, towers, problem.constraints.tower_radius_m, 1000))
        assert report["min_building_clearance_m"] == pytest.approx(expected, abs=1e-12)
        if setting:
            assert min(report["building_clearance"]["capped_tower_gaps_m"]) == min(10., expected)
        else:
            assert "building_clearance" not in report
    assert clearance_report(problem, np.empty((0, 2)))["min_building_clearance_m"] is None
    assert clearance_report(replace(make_problem(), **setting), np.array([[2., 3.]]))["min_building_clearance_m"] is None


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_all_evaluators_and_active_towers(device):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    rng = np.random.default_rng(20261203)
    land = rng.choice([0, 2, 3], size=(64, 77), p=[.98, .01, .01])
    problem = replace(make_problem(landuse=land), building_clearance_target_m=12.4)
    routes = [Route(rng.uniform([1, 1], [74, 62], (n % 9, 2))) for n in range(24)]
    reference = [RouteEvaluator(problem).evaluate(r) for r in routes]
    expected = np.array([e.objectives for e in reference])
    engine = TensorRouteEvaluator(problem, replace(load_default_config().routing, devices=[device]))
    try:
        batch = TowerBatch.from_routes(routes, engine.device)
        batch.capacity(13)
        for i, r in enumerate(routes):
            batch.xy[i, len(r.towers):] = float("nan")
        actual = engine.evaluate_tensors(batch)
        np.testing.assert_allclose(actual.objectives.cpu(), expected, rtol=0, atol=1e-9)
        assert engine.evaluate_tensors(batch.take([])).objectives.shape == (0, 4)
    finally:
        engine.close()
    fast = CompiledRouteEvaluator(problem).evaluate_many(routes, details=False)
    np.testing.assert_allclose([r.objectives for r in fast], expected, rtol=0, atol=1e-9)
    assert clearance_report(problem, routes[0].towers)["building_clearance"]["status"] == "no_towers"


def test_clearance_changes_front_and_preserves_hard_exclusions():
    land = np.zeros((32, 32), np.int32)
    land[6, 15] = 2
    p = make_problem(landuse=land)
    routes = [Route(np.array([[15., y]])) for y in (8., 13.)]
    def front(problem):
        values = [RouteEvaluator(problem).evaluate(r) for r in routes]
        return feasible_front_indices(np.array([v.objectives for v in values]), np.array([v.is_feasible for v in values])).tolist()
    active = replace(p, building_clearance_target_m=5.)
    assert front(p) == [0] and front(active) == [0, 1]
    assert not RouteEvaluator(active).evaluate(Route(np.array([[15., 7.]]))).is_feasible
    assert clearance_report(replace(make_problem(), building_clearance_target_m=50.), routes[0].towers)["building_clearance"]["status"] == "no_buildings"
    objectives = np.array([[1, 20, 0, d] for d in [0, .01, 5.01, 5.02]])
    distance = np.zeros((4, 4))
    assert not member_accepts_representative(0, 1, objectives, distance, 5)
    assert member_accepts_representative(1, 2, objectives, distance, 5)
    assert not member_accepts_representative(1, 3, objectives, distance, 5)


@pytest.mark.parametrize("target", [10., 1e20])
def test_group_terrain_move_protects_each_towers_distance(target):
    from algorithms.routing.terrain_refinement import TowerTerrainRefiner
    from modeling.routing.types import RoutingConstraints

    land = np.zeros((32, 32), np.int32)
    land[19, 16] = 2
    dem = np.maximum(0., 14 - np.indices(land.shape)[0])
    problem = make_problem(landuse=land, dem=dem, start=(4, 12), end=(28, 12),
                           constraints=RoutingConstraints(8, .4, 100, 0, 0))
    config = replace(load_default_config().routing_result, terrain_step_m=[4], terrain_directions=4,
                     terrain_expansion_stages_m=[])
    route = Route(np.array([[8, 12], [16, 12], [24, 12]]))
    problem = replace(problem, tower_pricing=replace(problem.tower_pricing, straight_turn_limit_deg=180))
    unprotected, _ = TowerTerrainRefiner(RouteEvaluator(problem), config).refine(route)
    active = replace(problem, building_clearance_target_m=target)
    protected, _ = TowerTerrainRefiner(RouteEvaluator(active), config).refine(route)
    def gaps(r):
        return reference_gaps(land, r.towers, .4, target)
    assert np.any(gaps(unprotected) < gaps(route))
    assert np.all(gaps(protected) >= gaps(route))


@pytest.mark.skipif(torch.cuda.device_count() < 2, reason="two CUDA devices required")
def test_two_device_shards_keep_fourth_column_in_order():
    from modeling.routing.multi_device_evaluator import MultiDeviceRouteEvaluator

    land = np.zeros((32, 32), np.uint8)
    land[10, 16] = 2
    p = replace(make_problem(landuse=land), building_clearance_target_m=9.)
    routes = [Route(np.array([[x, 8.]])) for x in range(3, 28)]
    evaluator = MultiDeviceRouteEvaluator(p, replace(load_default_config().routing, devices=["cuda:0", "cuda:1"]))
    try:
        batch = TowerBatch.from_routes(routes, torch.device("cuda:0"))
        expected = np.array([RouteEvaluator(p).evaluate(r).objectives for r in routes])
        np.testing.assert_allclose(evaluator.evaluate_tensors(batch).objectives.cpu(), expected, atol=1e-9, rtol=0)
    finally:
        evaluator.close()


@pytest.mark.parametrize("invalid", [0, -1., float("inf"), float("nan"), True, "50"])
def test_task_rejects_invalid_building_distance(invalid):
    from config.routing_task import RoutingRunConfig

    task = dict(experiment_name="clearance", start=dict(lng=120., lat=28.), end=dict(lng=120.01, lat=28.),
                max_span_m=500, max_turn_deg=90, tower_radius_m=10)
    with pytest.raises(ValueError):
        RoutingRunConfig(**task, building_clearance_target_m=invalid)
    assert RoutingRunConfig(**task, building_clearance_target_m=None).building_clearance_target_m is None


def test_index_is_optional_and_reuses_only_the_same_scene_version(tmp_path, monkeypatch):
    from experiments.launch_routing_run import problem_from_snapshot, snapshot_routing_scene
    from test_routing_output import routing_task

    task, _ = routing_task(tmp_path, monkeypatch)
    snapshot = tmp_path / "snapshot"
    meta = snapshot_routing_scene(task.scene_name, snapshot)
    assert problem_from_snapshot(snapshot, task, meta).building_index is None
    target = task.model_copy(update={"building_clearance_target_m": 50.})
    first = problem_from_snapshot(snapshot, target, meta)
    second = problem_from_snapshot(snapshot, target.model_copy(update={"building_clearance_target_m": 100.}), meta)
    assert first.building_index is second.building_index
    changed = {**meta, "input_hashes": {**meta["input_hashes"], "landuse_1m.npy": "changed"}}
    assert problem_from_snapshot(snapshot, target, changed).building_index is not first.building_index


def test_standard_job_saves_and_reopens_with_four_objectives(tmp_path, monkeypatch):
    import csv
    import json
    from backend.app.application.registry import build_registry
    from backend.app.application.service import JobService
    from backend.app.infrastructure.queue import InMemoryTaskQueue
    from backend.app.infrastructure.repository import SQLiteJobRepository
    from experiments.save_routing_workspace import read_workspace_routes, save_routing_workspace
    from modeling.routing.types import BUILDING_DEFICIT, OBJECTIVE_NAMES
    from test_routing_output import routing_task

    task, scene = routing_task(tmp_path, monkeypatch, building_clearance_target_m=5., max_span_m=18.)
    land = np.zeros((32, 32), np.int32)
    land[9, 13] = 2
    np.save(scene / "landuse_1m.npy", land)
    root = tmp_path / "runs"
    monkeypatch.setenv("EXPERIMENT_OUTPUT_ROOT", str(root))
    service = JobService(SQLiteJobRepository(":memory:"), InMemoryTaskQueue(), build_registry())
    job = service.create_job("routing.nsga2", {**task.model_dump(), "voltage_kv": 110, "icing_return_period_years": 30})
    final = service.execute_job(job.id)
    assert final.status.value == "succeeded", final.error
    run = root / task.experiment_name
    def read(path):
        return json.loads(path.read_text())
    names = [*OBJECTIVE_NAMES, BUILDING_DEFICIT]
    assert read(run / "run_summary.json")["objective_names"] == names
    with (run / "solutions.csv").open(encoding="utf-8-sig") as source:
        columns = next(csv.reader(source))
        assert {BUILDING_DEFICIT, "min_building_clearance_m"} <= set(columns)
    rows = read_workspace_routes(run / "routes.json")["routes"]
    assert rows
    case, count = save_routing_workspace(root, "clearance", task, run / "routes.json")
    saved = read(root / case / "routes.json")
    assert count == len(rows) and saved["objective_names"] == names and saved["building_clearance_target_m"] == 5
    for expected, actual in zip(rows, saved["routes"], strict=True):
        assert list(actual["objectives"]) == names
        assert actual["building_clearance"] == expected["building_clearance"]
        towers = np.array([[p["x"], p["y"]] for p in actual["points"][1:-1]])
        assert actual["min_building_clearance_m"] == expected["min_building_clearance_m"] == pytest.approx(
            min(reference_gaps(land, towers, task.tower_radius_m, 100.)))
        gaps = actual["building_clearance"]["capped_tower_gaps_m"]
        assert actual["objectives"][BUILDING_DEFICIT] == 5 - min(gaps, default=5.)


def test_endpoints_and_nonbuilding_layers_do_not_contribute_to_the_deficit():
    land = np.zeros((32, 32), np.int32)
    land[8, 2] = 2  # fixed start is on a building
    land[10, 21] = 5
    p = replace(make_problem(landuse=land), building_clearance_target_m=6.)
    for xy, status in [(np.empty((0, 2)), "no_towers"), (np.array([[21., 9.]]), "met")]:
        route = Route(xy)
        value = RouteEvaluator(p).evaluate(route)
        assert value.objectives[-1] == 0
        assert value.violations["blocked_tower_count"] == len(xy)  # The added tower is too close to water.
        assert value.is_feasible == (len(xy) == 0)
        report = clearance_report(p, route.towers)["building_clearance"]
        assert report["status"] == status and report["nearest_tower"] is None and report["nearest_tower_gap_m"] is None


@pytest.mark.parametrize(("threshold", "expected"), [(4.0, [1]), (4.01, [])])
@pytest.mark.parametrize("with_lines", [False, True])
def test_secondary_screen_uses_all_candidates_and_includes_equality(threshold, expected, with_lines):
    from algorithms.routing.types import RoutingResult
    from experiments.routing_three_mode_output import build_from_result
    from modeling.routing.types import RoutingConstraints

    land = np.zeros((32, 32), dtype=np.int32)
    land[10, 15] = 2
    p = replace(make_problem(landuse=land, constraints=RoutingConstraints(30, 1, 90, 0, 0)),
                building_clearance_filter_m=threshold)
    if with_lines:
        from modeling.routing.existing_lines import overlay_existing_lines
        p = overlay_existing_lines(p, [{"id": "span", "points": [[7, 1], [7, 30]]}], 0)
    routes = [Route(np.array([[15., y]])) for y in (8., 5.)]
    evaluator = RouteEvaluator(p)
    evaluations = [evaluator.evaluate(r) for r in routes]
    assert all(e.is_feasible for e in evaluations)
    assert evaluations[0].objectives[1] < evaluations[1].objectives[1]
    result = RoutingResult(routes, evaluations, [0], 2, 1, 1, 1, [], "done", 1, 0)
    geometries, portfolio, screened = build_from_result(p, result, {"algorithm": {"evaluation_batch_size": 1}},
                                                        None, {}, evaluator)
    assert [r["id"] for r in geometries] == ["route-000001"]
    assert portfolio["clearance_screen"]["qualified"] == len(expected)
    assert portfolio["filtered_route_ids"] == [f"route-{i+1:06}" for i in expected]
    for row in screened:
        refined = row["terrain_variant"]
        assert refined["building_clearance"]["status"] == "met"
        assert list(refined["objectives"]) == list(p.objective_names)
        if with_lines:
            assert refined["objectives"]["existing_line_crossing_count"] == refined["existing_line_crossing_count"] == 1
        assert refined["number"] == 2


@pytest.mark.parametrize("scheduler", ["cd_rl", "cd_ql"])
@pytest.mark.parametrize("with_lines", [False, True])
def test_scheduler_uses_the_requested_objective_scales(scheduler, with_lines):
    from algorithms.routing.pilot_reference.cd_lookahead import CorridorDimensionLookahead
    from algorithms.routing.search import routing_search
    from test_pilot_tensor_driver import full_config, routed_problem

    p = replace(routed_problem(), building_clearance_target_m=50.)
    values = torch.tensor([[1., 30., 5., 10.], [1., 40., 4., 20.]])
    if with_lines:
        from modeling.routing.existing_lines import overlay_existing_lines
        p = overlay_existing_lines(p, [{"id": "span", "points": [[7, 2], [7, 15]]}], 0)
        values = torch.column_stack((values, torch.ones(2)))
    _, scale = CorridorDimensionLookahead._ideal_and_scale(values, torch.arange(2), p)
    assert scale[3] == 50.
    if with_lines:
        assert scale[4] == 1.
    config = full_config(["cpu"], generations=1)
    result = routing_search(p, replace(config, pilot=replace(config.pilot,
        enabled_mechanisms=[*config.pilot.enabled_mechanisms, scheduler])))
    assert result.generation_count == 1 and result.pareto_indices
    assert all(len(e.objectives) == len(p.objective_names) for e in result.evaluations)
