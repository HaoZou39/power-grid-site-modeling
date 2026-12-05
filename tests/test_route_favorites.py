import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.infrastructure.route_favorites import PREFIX, RouteFavoriteRepository, with_route_favorites
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.existing_lines import existing_line_report, overlay_existing_lines
from modeling.routing.types import Route
from test_routing_context import make_problem
from test_routing_output import routing_task


def points_for(frame, points):
    return [dict(zip(("lng", "lat"), frame.to_wgs84(point))) for point in points]


def test_api_persistence_duplicate_validation_and_isolation(tmp_path, monkeypatch):
    _, scene = routing_task(tmp_path, monkeypatch)
    from experiments.scene_store import SCENE_ARRAYS, SCENE_METADATA
    for name in (*SCENE_ARRAYS, SCENE_METADATA):
        if not (scene / name).exists():
            (scene / name).touch()
    from modeling.routing.types import RoutingFrame
    frame = RoutingFrame.from_metadata(json.loads((scene / "data_metadata.json").read_text()))
    database = tmp_path / "favorites.sqlite3"
    client = TestClient(create_app(favorite_db_path=database, redis_url=""))
    url = f"/api/v1/scenes/{scene.name}/route-favorites"
    body = {"points": points_for(frame, [[2, 16], [16, 18], [30, 16]])}
    created = client.post(url, json=body)
    assert created.status_code == 201, created.text
    saved = created.json()
    assert client.post(url, json=body).json() == saved
    reopened = TestClient(create_app(favorite_db_path=database, redis_url=""))
    assert reopened.get(url).json() == [saved]
    assert reopened.get("/api/v1/scenes/cangnan/route-favorites").json() == []
    for points in [[], body["points"][:1], [body["points"][0]] * 2, [{"lng": 181, "lat": 20}, body["points"][0]],
                   [{"lng": 0, "lat": 0}, body["points"][0]]]:
        assert reopened.post(url, json={"points": points}).status_code == 422
    assert reopened.delete(url + "/missing").status_code == 404
    (scene / "scene.json").write_text(json.dumps({"read_only": True}))
    assert reopened.delete(url + "/" + saved["id"]).status_code == 409
    assert reopened.get(url).json() == [saved]
    (scene / "scene.json").unlink()
    assert reopened.delete(url + "/" + saved["id"]).status_code == 204
    assert client.get(url).json() == []


def test_snapshot_replaces_deleted_favorites_and_matches_manual_calculation(tmp_path, monkeypatch):
    task, _ = routing_task(tmp_path, monkeypatch)
    base = make_problem(start=(16, 2), end=(16, 30))
    repository = RouteFavoriteRepository(tmp_path / "favorites.sqlite3")
    geometry = [[2, 16], [30, 16]]
    saved = repository.create(task.scene_name, points_for(base.frame, geometry))
    manual = {"id": "manual", "points": [[3, 4], [28, 4]]}
    config = {**task.model_dump(mode="json"), "existing_power_lines": [manual]}
    snapshot = with_route_favorites(config, repository)
    assert snapshot["existing_power_lines"][0] == manual
    favorite_line = snapshot["existing_power_lines"][1]
    assert favorite_line["id"] == PREFIX + saved["id"]
    np.testing.assert_allclose(favorite_line["points"], geometry, atol=1e-8)
    a = overlay_existing_lines(base, [favorite_line], 5)
    b = overlay_existing_lines(base, [{"id": "manual", "points": geometry}], 5)
    route = Route(np.empty((0, 2)))
    left, right = RouteEvaluator(a).evaluate(route), RouteEvaluator(b).evaluate(route)
    np.testing.assert_allclose(left.objectives, right.objectives, atol=1e-8)
    assert left.is_feasible == right.is_feasible
    assert not RouteEvaluator(a).tower_allowed([16, 16])
    assert not RouteEvaluator(b).tower_allowed([16, 16])
    report_a = existing_line_report(a, route.points(a.start, a.end), left.elevations)
    report_b = existing_line_report(b, route.points(b.start, b.end), right.elevations)
    assert report_a["existing_line_crossing_count"] == report_b["existing_line_crossing_count"]
    assert report_a["existing_line_crossing_length_m"] == pytest.approx(report_b["existing_line_crossing_length_m"])
    assert len(with_route_favorites(snapshot, repository)["existing_power_lines"]) == 2
    repository.delete(task.scene_name, saved["id"])
    assert with_route_favorites(snapshot, repository)["existing_power_lines"] == [manual]
    assert len(snapshot["existing_power_lines"]) == 2


def test_outside_favorite_is_retained_and_rejects_submission(tmp_path, monkeypatch):
    task, _ = routing_task(tmp_path, monkeypatch)
    repository = RouteFavoriteRepository(tmp_path / "favorites.sqlite3")
    repository.create(task.scene_name, [{"lng": 0, "lat": 0}, {"lng": 1, "lat": 1}])
    with pytest.raises(ValueError, match="收藏线路超出"):
        with_route_favorites(task.model_dump(mode="json"), repository)
    assert len(repository.list_for_scene(task.scene_name)) == 1


def test_jobs_and_save_api_capture_server_favorites(tmp_path, monkeypatch):
    task, _ = routing_task(tmp_path, monkeypatch)
    runs = tmp_path / "runs"
    monkeypatch.setenv("EXPERIMENT_OUTPUT_ROOT", str(runs))
    app = create_app(experiment_root=runs, favorite_db_path=tmp_path / "favorites.sqlite3", redis_url="")
    favorite = app.state.route_favorite_repository.create(task.scene_name,
        points_for(make_problem().frame, [[2, 16], [30, 16]]), experiment_id="source", route_id="route")
    client = TestClient(app)
    created = client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2", "config": task.model_dump(mode="json")})
    assert created.status_code == 202, created.text
    frozen = created.json()["config"]
    assert frozen["existing_power_lines"][0]["id"] == PREFIX + favorite["id"]
    assert app.state.job_service.get_job(created.json()["job_id"]).config == frozen
    completed = app.state.job_service.execute_job(created.json()["job_id"])
    assert completed.status.value == "succeeded", completed.error
    saved = client.post("/api/v1/routing-experiments", json={"name": "test", "task": task.model_dump(mode="json"),
                                                              "source_experiment_id": task.experiment_name})
    assert saved.status_code == 201, saved.text
    stored = json.loads((runs / saved.json()["id"] / "resolved_config.json").read_text())
    assert stored["existing_power_lines"] == frozen["existing_power_lines"]
    from experiments.scene_version import scene_data_version
    from experiments.scene_store import scene_directory, scenes_root
    version = scene_data_version(scene_directory(scenes_root(), task.scene_name))
    review = client.post("/api/v1/jobs", json={"plugin_id": "routing.reevaluate_routes", "config": {
        **task.model_dump(mode="json"), "expected_revision": version["scene_revision"], "expected_frame_id": version["frame_id"],
        "source_experiment_id": "source", "favorite_line_by_route": {"unrelated": "forged"},
        "routes": [{"id": "route", "number": 1, "points": [
            {"x": 2, "y": 8, "role": "start"}, {"x": 28, "y": 8, "role": "end"}]}],
    }})
    assert review.status_code == 202, review.text
    assert review.json()["config"]["existing_power_lines"] == frozen["existing_power_lines"]
    assert review.json()["config"]["expected_revision"] == version["scene_revision"]
    app.state.route_favorite_repository.delete(task.scene_name, favorite["id"])
    reviewed = app.state.job_service.get_job(review.json()["job_id"]).config
    assert reviewed["favorite_line_by_route"] == {"route": PREFIX + favorite["id"]}
    assert reviewed["existing_power_lines"] == frozen["existing_power_lines"]
