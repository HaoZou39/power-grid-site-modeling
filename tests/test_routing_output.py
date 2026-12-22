from dataclasses import asdict, replace
import json

import numpy as np
import pytest

from config.project_config import load_default_config
from experiments.launch_routing_run import launch_routing_run
from modeling.routing.types import RoutingFrame
from plugins.routing_plugin import RoutingRunConfig


def routing_task(tmp_path, monkeypatch, **overrides):
    root = tmp_path / "scenes"; root.mkdir(exist_ok=True)
    scene = root / "routing-test"; scene.mkdir(exist_ok=True)
    monkeypatch.setenv("SCENE_ROOT", str(root))
    frame = RoutingFrame("EPSG:32651", (1, 0, 221000, 0, -1, 3046000), 32, 32)
    for name, array in {"dem_1m.npy": np.zeros((32, 32)), "landuse_1m.npy": np.zeros((32, 32), dtype=np.int32),
        "road_segments_local.npy": np.empty((0, 4)), "road_segment_kind.npy": np.empty(0, dtype=np.int8)}.items():
        np.save(scene / name, array)
    (scene / "data_metadata.json").write_text(json.dumps({"dem": {"reference_crs": frame.crs,
            "target_transform": frame.transform, "shape": [32, 32]}}), encoding="utf-8")
    start, end = frame.to_wgs84([2, 8]), frame.to_wgs84([28, 8])
    base = load_default_config().routing
    config = replace(base, search_strategy="standard", pilot=replace(base.pilot, enabled_mechanisms=[], initialization_mode="legacy"),
                     evaluation_backend="compiled_cpu", devices=["cpu"], popsize=8, max_generations=2, max_evaluations=32, reference_count=2, expansion_interval=1)
    data = {"scene_name": scene.name, "experiment_name": "routing-check", "start": dict(zip(["lng", "lat"], start)),
        "end": dict(zip(["lng", "lat"], end)), "max_span_m": 30, "tower_radius_m": .4,
        "max_turn_deg": 90, "road_setback_m": 0, "highway_setback_m": 0, "algorithm": asdict(config)}
    return RoutingRunConfig.model_validate({**data, **overrides}), scene


def test_run_roundtrip_and_independent_input_snapshot(tmp_path, monkeypatch):
    from collections import Counter
    from modeling.routing.evaluator import RouteEvaluator

    evaluations = Counter()
    evaluate = RouteEvaluator.evaluate

    def count_reports(self, route, *, report=False):
        if report:
            evaluations[route.towers.tobytes()] += 1
        return evaluate(self, route, report=report)

    monkeypatch.setattr(RouteEvaluator, "evaluate", count_reports)
    task, scene = routing_task(tmp_path, monkeypatch, experiment_name="  routing-check  ",
        existing_power_lines=[{"id": "existing-line-001", "points": [[15, 0], [15, 32]]}],
        existing_line_crossing_buffer_m=2)
    output = launch_routing_run(task, lambda *_: None, output_root=tmp_path / "runs")
    summary = json.loads((output / "run_summary.json").read_text(encoding="utf-8"))
    routes = json.loads((output / "routes.json").read_text(encoding="utf-8"))
    assert summary["problem_type"] == "routing" and summary["n_pareto"] > 0
    assert summary["generation_count"] == task.algorithm.max_generations
    assert summary["stop_reason"] == "generation_limit"
    assert 0 < summary["initialization_evaluations"] < summary["evaluation_count"]
    assert routes["routes"][0]["points"][0]["role"] == "start"
    straight = next(route for route in routes["routes"] if len(route["points"]) == 2)
    assert straight["tortuosity_k"] == 1 and straight["tortuosity_status"] == "ok"
    start_point = straight["points"][0]
    assert (start_point["longitude_deg"], start_point["latitude_deg"]) == pytest.approx(
        (task.start.lng, task.start.lat), rel=0, abs=1e-10)
    assert start_point["z"] == 0
    assert routes["objective_names"] == summary["objective_names"] == ["tower_investment_wan", "length_3d_m", "crossing_3d_m", "existing_line_crossing_count"]
    assert straight["existing_line_crossing_count"] == straight["objectives"]["existing_line_crossing_count"] == 1
    assert straight["existing_line_crossings"][0] == pytest.approx({"x": 15, "y": 8})
    assert straight["existing_line_crossing_length_m"] == pytest.approx(4)
    assert len(routes["routes"]) == summary["n_solutions"]
    assert 0 < summary["n_solutions"] <= summary["n_pareto"] <= summary["n_feasible"] <= summary["n_candidates"]
    assert all(route["is_pareto"] and route["is_feasible"] for route in routes["routes"])
    assert (output / "solutions.csv").read_text(encoding="utf-8") == (output / "pareto_solutions.csv").read_text(encoding="utf-8")
    for route in routes["routes"]:
        assert len(route["spans"]) == len(route["points"]) - 1
        if route["is_feasible"]:
            assert len(route["tower_slopes_deg"]) == len(route["points"]) - 2
    assert summary["timings"]["output_s"] > 0
    assert summary["requested_devices"] == ["cpu"] and summary["devices"] == ["cpu"]
    assert summary["requested_cpu_threads"] == task.algorithm.cpu_threads == summary["cpu_threads"]
    assert summary["torch_interop_threads"] == 1 and summary["numba_threads"] == task.algorithm.cpu_threads
    if summary.get("omp_threads") is not None:
        assert summary["omp_threads"] == task.algorithm.cpu_threads
    resolved = json.loads((output / "resolved_config.json").read_text(encoding="utf-8"))
    assert resolved["compute"]["requested_devices"] == ["cpu"] and resolved["compute"]["cpu_threads"] == task.algorithm.cpu_threads
    source = scene / "landuse_1m.npy"; snapshot = output / "scene_snapshot" / source.name
    before = snapshot.read_bytes()
    assert snapshot.stat().st_ino != source.stat().st_ino
    np.save(source, np.ones((32, 32), dtype=np.int32))
    assert snapshot.read_bytes() == before
    assert "NaN" not in (output / "routes.json").read_text(encoding="utf-8")
    assert "Infinity" not in (output / "routes.json").read_text(encoding="utf-8")
    pareto = json.loads((output / "routes_all_pareto.json").read_text(encoding="utf-8"))
    groups = json.loads((output / "routing_a5_groups.json").read_text(encoding="utf-8"))
    manifest = json.loads((output / "routing_portfolio_manifest.json").read_text(encoding="utf-8"))
    recommendations = json.loads((output / "routing_recommendations.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "complete"
    assert manifest["experiment_id"] == output.name == summary["experiment_name"]
    assert manifest["all_pareto_count"] == summary["n_pareto"] == len(pareto["routes"])
    assert summary["output_evaluations"] == len(evaluations) == len(pareto["routes"])
    assert set(evaluations.values()) == {1}
    assert summary["elapsed_s"] >= sum(summary["timings"][stage] for stage in (
        "snapshot_s", "context_s", "search_and_validation_s", "output_s", "three_mode_s",
    ))
    assert manifest["filtered_count"] == len(manifest["filtered_route_ids"])
    assert set(manifest["filtered_route_ids"]) <= {route["id"] for route in pareto["routes"]}
    assert recommendations["method"] == "unused" and recommendations["recommendations"] == []
    assert summary["optimization_completed"] is True
    assert summary["published_routes_saved"] is True
    assert summary["all_pareto_saved"] is True
    assert summary["filtered_saved"] is True
    assert summary["three_mode_counts"]["all_pareto"] == manifest["all_pareto_count"]
    assert summary["three_mode_counts"]["tortuosity_eligible"] >= summary["three_mode_counts"]["filtered"]
    published = {route["id"]: route for route in routes["routes"]}
    for number, route in enumerate(pareto["routes"], 1):
        assert route["number"] == number
        if "terrain_variant" in route:
            assert route["terrain_variant"]["number"] == number
        if route["id"] in published:
            assert {key: route[key] for key in published[route["id"]]} == published[route["id"]]
    assert all(group["representative_route_id"] in manifest["filtered_route_ids"] for group in groups["groups"])


def test_similar_front_routes_keep_the_most_balanced_one():
    from types import SimpleNamespace
    from algorithms.routing.archive import merge_similar_front
    from modeling.routing.types import Route
    towers = [[[0, 0]], [[5, 0]], [[30, 0]], [[0, 0], [5, 0]]]
    objectives = [(1, 100, 0, 10), (1, 101, 0, 9), (1, 99, 0, 20), (2, 120, .5, 5)]
    routes = [Route(np.array(item, dtype=float)) for item in towers]
    evaluations = [SimpleNamespace(objectives=value) for value in objectives]
    # Normalized sums are .381/.362/1/3, so route 1 represents routes 0 and 1.
    assert merge_similar_front(routes, evaluations, [0, 1, 2, 3], 10.) == [1, 2, 3]
    assert merge_similar_front(routes, evaluations, [0, 1, 2, 3], 4.) == [0, 1, 2, 3]
    assert merge_similar_front(routes, evaluations, [], 10.) == []


def test_similar_front_does_not_hide_any_objective_extreme():
    from types import SimpleNamespace
    from algorithms.routing.archive import merge_similar_front
    from modeling.routing.types import Route

    routes = [Route([[i, 0]]) for i in range(4)]
    values = np.asarray([[1, 90, 4, 5], [1, 98, 1, 7], [1, 100, 6, 0], [1, 95, 3, 3]])
    evaluations = [SimpleNamespace(objectives=objectives) for objectives in values]
    kept = merge_similar_front(routes, evaluations, list(range(len(routes))), 10.)
    assert kept == [0, 1, 2]
    np.testing.assert_array_equal(values[kept].min(0), values.min(0))


def test_recovered_route_counts_once_and_does_not_inflate_main_search_speed(tmp_path, monkeypatch):
    from algorithms.routing import reference_search, search
    from algorithms.routing.types import RoutingResult

    def no_solution(*args, **kwargs):
        return RoutingResult([], [], [], 20, 1, 2, 2, [], "generation_limit", 2, 4,
                             execution={"phase_evaluations": {"initialization": 4, "offspring": 16}})

    def proposals(engine, limits, seed, check):
        p = engine.problem
        return [np.vstack((p.start, [15., 7.], p.end))], []

    monkeypatch.setattr(search, "routing_search", no_solution)
    monkeypatch.setattr(reference_search, "proposals", proposals)
    task, scene = routing_task(tmp_path, monkeypatch, max_span_m=15., building_clearance_filter_m=2.)
    land = np.zeros((32, 32), dtype=np.int32)
    land[10, 15] = 2
    np.save(scene / "landuse_1m.npy", land)
    output = launch_routing_run(task, lambda *_: None, output_root=tmp_path / "runs")
    summary = json.loads((output / "run_summary.json").read_text(encoding="utf-8"))
    details = summary["execution_details"]
    assert summary["stop_reason"] == "reference_recovered"
    assert details["reference_search"]["evaluated"] == 2
    assert summary["three_mode_counts"]["filtered"] == 1
    assert sum(details["phase_evaluations"].values()) == summary["evaluation_count"] == 21
    assert details["phase_evaluations"]["reference_recovered"] == 1
    timings = summary["timings"]
    assert timings["evaluations_per_search_second"] * timings["search_and_validation_s"] == pytest.approx(20)


def test_plugin_publishes_certified_empty_routing_result(tmp_path, monkeypatch):
    from plugins.routing_plugin import RoutingPlugin

    task, scene = routing_task(tmp_path, monkeypatch, max_span_m=8)
    landuse = np.zeros((32, 32), dtype=np.int32)
    landuse[:, 16:] = 5
    np.save(scene / "landuse_1m.npy", landuse)
    monkeypatch.setenv("EXPERIMENT_OUTPUT_ROOT", str(tmp_path / "runs"))
    updates = []
    result = RoutingPlugin().run(task.model_dump(), lambda *args: updates.append(args))
    assert result.status == "succeeded" and result.data["optimizer_executed"] is False
    output = tmp_path / "runs" / result.data["experiment_id"]
    summary = json.loads((output / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["stop_reason"] == "endpoint_unreachable"
    assert summary["unreachable_endpoints"] == ["end"]
    assert summary["evaluation_count"] == summary["generation_count"] == summary["n_solutions"] == 0
    assert json.loads((output / "routes.json").read_text(encoding="utf-8"))["routes"] == []
    assert json.loads((output / "routes_all_pareto.json").read_text(encoding="utf-8"))["routes"] == []
    manifest = json.loads((output / "routing_portfolio_manifest.json").read_text(encoding="utf-8"))
    assert summary["three_mode_status"] == manifest["status"] == "complete"
    assert manifest["filtered_route_ids"] == []
    assert "终点" in updates[-1][2]


def test_cancel_before_publication_preserves_finished_experiment(tmp_path, monkeypatch):
    from backend.app.domain.jobs import JobCancelled
    task, _ = routing_task(tmp_path, monkeypatch)
    output = launch_routing_run(task, lambda *_: None, output_root=tmp_path / "runs")
    before = (output / "routes.json").read_bytes()
    def cancel(_progress, stage, _message):
        if stage == "publishing":
            raise JobCancelled("test")
    with pytest.raises(JobCancelled):
        launch_routing_run(task.model_copy(update={"overwrite_existing": True}), cancel, output_root=tmp_path / "runs")
    assert (output / "routes.json").read_bytes() == before
    assert not list(output.parent.glob(".experiment-run-*"))


def test_cancel_during_streamed_report_preserves_previous_result(tmp_path, monkeypatch):
    from backend.app.domain.jobs import JobCancelled
    task, _ = routing_task(tmp_path, monkeypatch)
    output = launch_routing_run(task, lambda *_: None, output_root=tmp_path / "runs")
    before = (output / "routes.json").read_bytes()
    def cancel(_progress, stage, _message):
        if stage == "report":
            raise JobCancelled("cancel while streaming")
    with pytest.raises(JobCancelled):
        launch_routing_run(task.model_copy(update={"overwrite_existing": True}), cancel, output_root=tmp_path / "runs")
    assert (output / "routes.json").read_bytes() == before
    assert not list(output.parent.glob(".experiment-run-*"))


def test_cancel_during_batched_reference_validation(tmp_path, monkeypatch):
    from backend.app.domain.jobs import JobCancelled
    task, _ = routing_task(tmp_path, monkeypatch)
    task.algorithm.evaluation_batch_size = 1
    visited = []
    def cancel(_progress, stage, message):
        if stage == "validation" and message.startswith("CPU复核"):
            visited.append(message)
            raise JobCancelled("cancel during validation")
    with pytest.raises(JobCancelled):
        launch_routing_run(task, cancel, output_root=tmp_path / "runs")
    assert visited
    assert not list((tmp_path / "runs").glob(".experiment-run-*"))


def test_invalid_input_and_same_name_do_not_replace_results(tmp_path, monkeypatch):
    task, _ = routing_task(tmp_path, monkeypatch)
    root = tmp_path / "runs"
    output = launch_routing_run(task, lambda *_: None, output_root=root)
    with pytest.raises(ValueError):
        launch_routing_run(task, lambda *_: None, output_root=root)
    assert (output / "run_summary.json").is_file()


def test_registered_farmland_cannot_silently_disappear(tmp_path, monkeypatch):
    from experiments.protected_farmland import META_NAME
    task, scene = routing_task(tmp_path, monkeypatch)
    (scene / META_NAME).write_text("{}", encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="protected_farmland_mask"):
        launch_routing_run(task, lambda *_: None, output_root=tmp_path / "runs")


@pytest.mark.parametrize("wall_height", [26, 32])
def test_full_width_barrier_and_unrestricted_bypass(tmp_path, monkeypatch, wall_height):
    wall = [[12, 0], [18, 0], [18, wall_height], [12, wall_height]]
    task, _ = routing_task(tmp_path, monkeypatch, no_cross_zones=[wall])
    output = launch_routing_run(task, lambda *_: None, output_root=tmp_path / "runs")
    summary = json.loads((output / "run_summary.json").read_bytes())
    manifest = json.loads((output / "routing_portfolio_manifest.json").read_bytes())
    assert manifest["status"] == "complete"
    assert manifest["max_tortuosity"] is None and manifest["tortuosity_rejected_count"] == 0
    result = json.loads((output / "routes.json").read_bytes())
    if wall_height == 32:
        assert result["routes"] == [] and summary["no_feasible_solution"]
        assert summary["execution_details"]["reference_search"]["near_count"] > 0
        assert "references" not in json.loads((output / "routes_all_pareto.json").read_bytes())
        for item in result["references"]:
            line = item["route"]
            assert not line["is_pareto"] and line["id"].startswith("reference-")
            if item["kind"] == "near":
                assert not line["is_feasible"] and item["severe_count"] > 0
                assert any(d["severe"] for d in line["violation_details"])
            else:
                assert item["kind"] == "relocated" and line["is_feasible"]
                assert item["original"]["longitude_deg"] and item["distance_m"] > 0
        assert summary["stop_reason"] == "engineering_disconnected"
        assert summary["generation_count"] == manifest["filtered_count"] == 0
        assert summary["min_display_k"] is None
    else:
        assert "references" not in result and "reference_search" not in summary["execution_details"]
        assert summary["generation_count"] == task.algorithm.max_generations
        assert manifest["filtered_count"] > 0
        assert summary["min_display_k"] == manifest["min_display_k"] > summary["search_preferred_k"]
