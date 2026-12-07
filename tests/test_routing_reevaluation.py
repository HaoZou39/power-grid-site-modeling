"""Submitted-route evaluation matches RouteEvaluator and does not search."""
import json
from pathlib import Path

import numpy as np
import pytest

from config.routing_task import RoutingRunConfig
from experiments.routing_reevaluation import evaluate_submitted_routes, validate_submitted_routes
from experiments.scene_version import scene_data_version
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import Route
from test_routing_context import make_problem


def _task(frame):
    start, end = frame.to_wgs84([2, 8]), frame.to_wgs84([28, 8])
    return RoutingRunConfig.model_validate({"scene_name": "routing-test", "experiment_name": "reevaluation",
        "start": {"lng": float(start[0]), "lat": float(start[1])},
        "end": {"lng": float(end[0]), "lat": float(end[1])},
        "max_span_m": 30, "tower_radius_m": 0.4, "max_turn_deg": 90,
        "road_setback_m": 0, "highway_setback_m": 0})


def _route(number, towers, route_id=None):
    points = [(2, 8), *towers, (28, 8)]
    roles = ["start", *["tower"] * len(towers), "end"]
    return {"id": route_id or f"route-{number}", "number": number, "points": [
        {"x": x, "y": y, "z": None, "role": role} for (x, y), role in zip(points, roles)]}


def test_reports_match_the_exact_evaluator_including_infeasible_geometry():
    problem = make_problem()
    routes = [_route(1, [(10, 8)]), _route(2, [(2, 30)]), _route(3, [])]
    reports, pareto_s = evaluate_submitted_routes(problem, routes)
    assert pareto_s == 0 and len(reports) == 3
    evaluator = RouteEvaluator(problem)
    for route, report in zip(routes, reports):
        towers = np.asarray([[point["x"], point["y"]] for point in route["points"][1:-1]], dtype=float)
        expected = evaluator.evaluate(Route(towers if len(towers) else np.empty((0, 2))), report=True)
        assert report["id"] == route["id"] and report["number"] == route["number"]
        assert report["points"][0]["role"] == "start" and report["points"][-1]["role"] == "end"
        assert [point["x"] for point in report["points"]] == [point["x"] for point in route["points"]]
        assert report["is_feasible"] is expected.is_feasible
        assert report["objectives"]["tower_investment_wan"] == expected.objectives[0]
        np.testing.assert_allclose(
            [report["objectives"][name] for name in problem.objective_names],
            expected.objectives, rtol=0, atol=1e-8)
        assert set(report["objectives"]) == set(problem.objective_names)
        assert "min_building_clearance_m" in report and "max_turn_deg" in report
        assert report["violations"] == expected.violations
        assert report["violation_details"] == expected.violation_details
        assert report["spans"] == expected.spans
        assert report["tower_slopes_deg"] == [float(value) for value in expected.tower_slopes_deg]
        assert report["tower_ranges_m"] == [0.0] * len(towers)
        assert report["tortuosity_status"] in {"ok", "invalid"}
    assert reports[0]["is_feasible"] is True
    assert reports[1]["is_feasible"] is False and reports[1]["violations"]["span_excess_m"] > 0
    assert reports[2]["objectives"]["tower_investment_wan"] == 0 and reports[2]["is_feasible"] is True
    assert all(route["is_pareto"] is False for route in reports)
    assert "manual_edit_pending_evaluation" not in reports[1]


def test_submitted_endpoint_and_its_elevation_share_the_same_geometry():
    y, x = np.indices((32, 32)) + 0.5
    problem = make_problem(dem=x + 2 * y)
    submitted = _route(1, [(8, 12)])
    submitted["points"][0]["x"] += 4e-6
    validate_submitted_routes(problem.frame, _task(problem.frame), [submitted])
    reports, _ = evaluate_submitted_routes(problem, [submitted])
    start = reports[0]["points"][0]
    assert start["x"] == submitted["points"][0]["x"]
    assert start["z"] == pytest.approx(start["x"] + 2 * start["y"], abs=1e-12, rel=0)
    assert reports[0]["spans"][0]["horizontal_m"] == pytest.approx(np.hypot(8 - start["x"], 4), abs=1e-12, rel=0)


def test_request_errors_are_not_engineering_violations():
    problem = make_problem()
    task = _task(problem.frame)
    valid = _route(1, [(10, 8)])
    validate_submitted_routes(problem.frame, task, [valid])
    outside = _route(1, [(10, 8)])
    outside["points"][1]["y"] = 40
    with pytest.raises(ValueError, match="超出场景范围"):
        validate_submitted_routes(problem.frame, task, [outside])
    duplicated = [_route(1, [(10, 8)]), _route(1, [(12, 8)], "route-1")]
    with pytest.raises(ValueError, match="编号无效或重复"):
        validate_submitted_routes(problem.frame, task, duplicated)
    broken = _route(1, [(10, 8)])
    broken["points"][1]["role"] = "end"
    with pytest.raises(ValueError, match="角色"):
        validate_submitted_routes(problem.frame, task, [broken])
    reports, _ = evaluate_submitted_routes(problem, [_route(1, [(2.2, 8.2), (2.5, 8.2)])])
    assert reports[0]["is_feasible"] is False
    assert reports[0]["violations"]["tower_overlap_m"] > 0


def _scene(tmp_path: Path):
    scene = tmp_path / "routing-test"
    scene.mkdir()
    frame = make_problem().frame
    for name, array in {"dem_1m.npy": np.zeros((32, 32)), "landuse_1m.npy": np.zeros((32, 32), dtype=np.int32),
                        "road_segments_local.npy": np.empty((0, 4)), "road_segment_kind.npy": np.empty(0, dtype=np.int8)}.items():
        np.save(scene / name, array)
    (scene / "data_metadata.json").write_text(json.dumps({"scene_revision": "rev-eval", "dem": {
        "reference_crs": frame.crs, "target_transform": frame.transform, "shape": [32, 32]}}), encoding="utf-8")
    return scene, frame


def test_plugin_evaluates_the_batch_once_and_refuses_a_stale_scene(tmp_path, monkeypatch):
    from backend.app.application.service import JobService
    from backend.app.infrastructure.queue import InMemoryTaskQueue
    from backend.app.infrastructure.repository import SQLiteJobRepository
    from experiments.scene_lock import SceneBusyError
    from plugins.routing_reevaluation_plugin import ReevaluateRoutesPlugin

    scene, frame = _scene(tmp_path)
    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    version = scene_data_version(scene)
    task = _task(frame).model_dump()
    config = {**task, "expected_revision": version["scene_revision"], "expected_frame_id": version["frame_id"],
              "routes": [_route(1, [(10, 8)]), _route(2, [(2, 30)])]}
    config["routes"][0]["points"][1].update(z=900, longitude_deg=0, latitude_deg=0)
    calls = []
    original = __import__("experiments.launch_routing_run", fromlist=["problem_from_snapshot"]).problem_from_snapshot

    def counted(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr("experiments.launch_routing_run.problem_from_snapshot", counted)
    messages = []
    result = ReevaluateRoutesPlugin().run(config, lambda progress, stage, message: messages.append(message))
    assert calls == [1]
    tower = result.data["routes"][0]["points"][1]
    assert tower["z"] == 0 and tower["longitude_deg"] > 120 and tower["latitude_deg"] > 27
    assert result.data["routes"][1]["is_feasible"] is False
    assert result.data["clearance_status"] == "净空未校核"
    assert any(message == "正在评价 1/2 条线路" for message in messages)
    cached = ReevaluateRoutesPlugin().run(config, lambda *args: None)
    assert calls == [1, 1]
    assert cached.data["timings"]["cache_hit"] is True
    service = JobService(SQLiteJobRepository(":memory:"), InMemoryTaskQueue(), __import__(
        "backend.app.application.registry", fromlist=["build_registry"]).build_registry())
    with pytest.raises(SceneBusyError, match="场景版本"):
        service.create_job("routing.reevaluate_routes", {**config, "expected_revision": "old"})
    with pytest.raises(SceneBusyError, match="坐标网格"):
        service.create_job("routing.reevaluate_routes", {**config, "expected_frame_id": "other-grid"})


@pytest.mark.parametrize("reverse", [False, True])
def test_reevaluation_objectives_match_all_rows_when_only_one_owns_a_favorite(tmp_path, monkeypatch, reverse):
    from plugins.routing_reevaluation_plugin import ReevaluateRoutesPlugin

    scene, frame = _scene(tmp_path)
    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    version = scene_data_version(scene)
    favorite = {"id": "favorite-route:one", "points": [[10, 2], [10, 20]]}
    routes = [_route(1, [(10, 8)]), _route(2, [(10, 8)])]
    config = {**_task(frame).model_dump(), "expected_revision": version["scene_revision"],
              "expected_frame_id": version["frame_id"], "existing_power_lines": [favorite],
              "favorite_line_by_route": {"route-1": favorite["id"]}, "routes": routes[::-1] if reverse else routes}
    data = ReevaluateRoutesPlugin().run(config, lambda *_: None).data
    assert "existing_line_crossing_count" in data["objective_names"]
    for row in data["routes"]:
        assert list(row["objectives"]) == data["objective_names"]
        assert row["objectives"]["existing_line_crossing_count"] == row["existing_line_crossing_count"]
        if row["id"] == "route-1":
            assert row["is_feasible"] and row["existing_line_crossing_count"] == 0
            assert row["excluded_favorite_line_id"] == favorite["id"]
        else:
            assert not row["is_feasible"] and row["existing_line_crossing_count"] == 1
            assert row["excluded_favorite_line_id"] is None


def test_edited_artifact_identifies_each_reports_evaluation_context(tmp_path):
    from fastapi.testclient import TestClient

    from backend.app.main import create_app
    from experiments.routing_edited_store import commit_route_reports

    directory = tmp_path / "historical-case"
    directory.mkdir()
    (directory / "run_summary.json").write_text(json.dumps({"scene_name": "routing-test", "problem_type": "routing"}))
    routes = [_route(1, [(10, 8)]), _route(2, [(12, 8)])]
    (directory / "routes.json").write_text(json.dumps({"routes": routes}))
    for revision, route in enumerate(routes):
        commit_route_reports(tmp_path, directory.name, scene_name="routing-test", frame_id="grid",
                             scene_revision="scene", evaluation={"max_span_m": 200 + revision},
                             routes=[route], expected_revision=revision)
    path = directory / "routes_edited.json"
    archived = path.read_bytes()
    with TestClient(create_app("sqlite://:memory:", "", experiment_root=tmp_path)) as client:
        url = f"/api/v1/experiments/{directory.name}/artifacts/{path.name}"
        response = client.get(url, params={"routing_table": "true"})
        assert response.status_code == 200, response.text
        table = response.json()
        assert table["routes"]["route-1"]["evaluation_hash"] != table["evaluation_hash"]
        assert table["routes"]["route-2"]["evaluation_hash"] == table["evaluation_hash"]
        assert client.get(url).content == archived
    assert path.read_bytes() == archived


def test_edit_number_comes_from_original_catalog_not_published_subset(tmp_path, monkeypatch):
    from experiments.routing_edited_store import EditedRoutesError, commit_route_reports, delete_route

    case = tmp_path / "auto"
    case.mkdir()
    (case / "run_summary.json").write_text(json.dumps({"scene_name": "routing-test"}))
    (case / "routing_portfolio_manifest.json").write_text('{"status":"complete"}')
    complete = {"routes": [{"id": "first"}, {"id": "second"}, {"id": "last"}],
                "screened_routes": [{"id": "extra", "number": 4}, {"id": "last", "number": 3}]}
    catalog = case / "routes_all_pareto.json"
    catalog.write_text(json.dumps(complete))
    (case / "routes.json").write_text('{"routes":[{"id":"last"}]}')
    reads = []
    read_text = Path.read_text

    def track_read(path, *args, **kwargs):
        if path == catalog:
            reads.append(path)
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", track_read)
    args = dict(scene_name="routing-test", frame_id="grid", scene_revision="scene", evaluation={})
    reports = [_route(3, [], "last"), _route(4, [(10, 8)], "extra")]
    stored = commit_route_reports(tmp_path, case.name, **args, routes=reports, expected_revision=0)
    assert stored["routes"]["last"]["report"]["points"] == reports[0]["points"]
    delete_route(tmp_path, case.name, scene_name="routing-test", frame_id="grid", route_id="first", expected_revision=1)
    with pytest.raises(EditedRoutesError, match="线路编号"):
        commit_route_reports(tmp_path, case.name, **args, routes=[_route(1, [], "last")], expected_revision=2)
    stored = commit_route_reports(tmp_path, case.name, **args, routes=reports, expected_revision=2)
    assert stored["deleted_route_ids"] == ["first"]
    assert stored["routes"]["extra"]["report"]["number"] == 4
    assert reads == [catalog]
    assert json.loads(catalog.read_bytes()) == complete


def test_edit_number_in_legacy_case_and_filtered_snapshot(tmp_path):
    from experiments.routing_edited_store import EditedRoutesError, commit_route_reports

    case = tmp_path / "case"
    case.mkdir()
    (case / "run_summary.json").write_text(json.dumps({"scene_name": "routing-test"}))
    path = case / "routes.json"
    path.write_text('{"routes":[{"id":"first"},{"id":"last"}]}')
    args = dict(scene_name="routing-test", frame_id="grid", scene_revision="scene", evaluation={})

    def submit(number, revision):
        return commit_route_reports(tmp_path, case.name, **args, routes=[_route(number, [], "last")], expected_revision=revision)

    assert submit(2, 0)["workspace_revision"] == 1
    path.write_text('{"routes":[{"id":"first","number":5},{"id":"last","number":27}]}')
    assert submit(27, 1)["workspace_revision"] == 2
    (case / "filter_snapshot.json").write_text('{"candidates":[{"id":"last","original_number":43,"data":{"id":"last"}}]}')
    assert submit(43, 2)["workspace_revision"] == 3
    with pytest.raises(EditedRoutesError, match="线路编号"):
        submit(27, 3)


def test_cancelled_batch_does_not_return_a_partial_result(tmp_path, monkeypatch):
    from plugins.routing_reevaluation_plugin import ReevaluateRoutesPlugin

    scene, frame = _scene(tmp_path)
    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    version = scene_data_version(scene)
    config = {**_task(frame).model_dump(), "expected_revision": version["scene_revision"],
              "expected_frame_id": version["frame_id"], "routes": [_route(1, [(10, 8)]), _route(2, [(12, 8)])]}

    def reporter(progress, stage, message):
        if message.startswith("正在评价 1/"):
            raise RuntimeError("cancelled")

    with pytest.raises(RuntimeError, match="cancelled"):
        ReevaluateRoutesPlugin().run(config, reporter)
