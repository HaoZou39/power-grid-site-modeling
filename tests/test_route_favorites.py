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
    assert saved["as_existing_line"] is False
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
    assert reopened.patch(url + "/" + saved["id"], json={"as_existing_line": True}).status_code == 409
    assert reopened.get(url).json() == [saved]
    (scene / "scene.json").unlink()
    assert reopened.patch(url + "/missing", json={"as_existing_line": True}).status_code == 404
    assert reopened.patch(url + "/" + saved["id"], json={"as_existing_line": "yes"}).status_code == 422
    switched = reopened.patch(url + "/" + saved["id"], json={"as_existing_line": True})
    assert switched.status_code == 200 and switched.json() == {**saved, "as_existing_line": True}
    assert client.post(url, json=body).json()["as_existing_line"] is True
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
    assert with_route_favorites(config, repository)["existing_power_lines"] == [manual]
    repository.set_existing_line(task.scene_name, saved["id"], True)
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
    repository.set_existing_line(task.scene_name, saved["id"], False)
    assert with_route_favorites(snapshot, repository)["existing_power_lines"] == [manual]
    repository.set_existing_line(task.scene_name, saved["id"], True)
    repository.delete(task.scene_name, saved["id"])
    assert with_route_favorites(snapshot, repository)["existing_power_lines"] == [manual]
    assert len(snapshot["existing_power_lines"]) == 2


def test_outside_favorite_is_retained_and_rejects_submission(tmp_path, monkeypatch):
    task, _ = routing_task(tmp_path, monkeypatch)
    repository = RouteFavoriteRepository(tmp_path / "favorites.sqlite3")
    outside = repository.create(task.scene_name, [{"lng": 0, "lat": 0}, {"lng": 1, "lat": 1}])
    assert with_route_favorites(task.model_dump(mode="json"), repository)["existing_power_lines"] == []
    repository.set_existing_line(task.scene_name, outside["id"], True)
    with pytest.raises(ValueError, match="收藏超出当前场景范围"):
        with_route_favorites(task.model_dump(mode="json"), repository)
    assert len(repository.list_for_scene(task.scene_name)) == 1


def test_jobs_and_save_api_capture_server_favorites(tmp_path, monkeypatch):
    task, _ = routing_task(tmp_path, monkeypatch)
    runs = tmp_path / "runs"
    monkeypatch.setenv("EXPERIMENT_OUTPUT_ROOT", str(runs))
    app = create_app(experiment_root=runs, favorite_db_path=tmp_path / "favorites.sqlite3", redis_url="")
    favorite = app.state.route_favorite_repository.create(task.scene_name,
        points_for(make_problem().frame, [[2, 16], [30, 16]]), experiment_id="source", route_id="route")
    app.state.route_favorite_repository.set_existing_line(task.scene_name, favorite["id"], True)
    client = TestClient(app)
    created = client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2", "config": {**task.model_dump(mode="json"), "voltage_kv": 110, "icing_return_period_years": 30}})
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
    from plugins.routing_reevaluation_plugin import ReevaluateRoutesConfig
    repository = app.state.route_favorite_repository
    repository.set_existing_line(task.scene_name, favorite["id"], False)
    # A switched-off favorite leaves the constraint snapshot but still follows its own route's edits.
    off = with_route_favorites(review.json()["config"], repository, ReevaluateRoutesConfig)
    assert not any(line["id"].startswith(PREFIX) for line in off["existing_power_lines"])
    assert off["favorite_line_by_route"] == {"route": PREFIX + favorite["id"]}
    app.state.route_favorite_repository.delete(task.scene_name, favorite["id"])
    reviewed = app.state.job_service.get_job(review.json()["job_id"]).config
    assert reviewed["favorite_line_by_route"] == {"route": PREFIX + favorite["id"]}
    assert reviewed["existing_power_lines"] == frozen["existing_power_lines"]


def test_snapshot_survives_restart_and_updates_with_its_towers(tmp_path, monkeypatch):
    from dataclasses import asdict
    from experiments.routing_reevaluation import evaluate_submitted_routes
    from experiments.scene_store import SCENE_ARRAYS
    from experiments.scene_version import scene_data_version
    from test_routing_reevaluation import _route

    task, scene = routing_task(tmp_path, monkeypatch)
    for file in SCENE_ARRAYS:
        (scene / file).touch(exist_ok=True)
    root = tmp_path / "outputs"
    source = root / "original"
    source.mkdir(parents=True)
    monkeypatch.setenv("EXPERIMENT_OUTPUT_ROOT", str(root))
    db = tmp_path / "favorites.sqlite3"
    app = create_app("sqlite://:memory:", "", experiment_root=root, favorite_db_path=db)
    client = TestClient(app)
    base = make_problem()
    old = evaluate_submitted_routes(base, [_route(1, [(10, 8)])])[0][0]
    version = scene_data_version(scene)
    data = {"scene_name": scene.name, "data_version": version, "frame": asdict(base.frame), "routes": [old]}
    (source / "routes.json").write_text(json.dumps(data))
    (source / "run_summary.json").write_text(json.dumps({"scene_name": scene.name, "problem_type": "routing"}))
    url = f"/api/v1/scenes/{scene.name}/route-favorites"
    terrain = {"terrain_classification_mode": "dem_semantic_fusion",
               "terrain_options": {"relief_factor": 1.5, "valley_strength": "conservative"}}
    snapshot = {"report": old, "parameters": {"tower_radius_m": task.tower_radius_m, **terrain}, "data_version": version}
    body = {"points": points_for(base.frame, [[2, 8], [10, 8], [28, 8]]), "snapshot": snapshot,
            "experiment_id": source.name, "route_id": old["id"]}
    saved = client.post(url, json=body)
    assert saved.status_code == 201, saved.text
    detail_url = url + "/" + saved.json()["id"]
    assert "snapshot" not in client.get(url).json()[0]
    assert client.get(detail_url).json()["snapshot"] == snapshot
    assert client.post(url, json={**body, "route_id": "other"}).status_code == 422
    assert client.post(url, json={**body, "points": body["points"][::-1]}).status_code == 422
    stale = {**snapshot, "report": {**old, "constraint_review_pending": True}}
    assert client.post(url, json={**body, "snapshot": stale}).status_code == 422
    assert client.get(detail_url).json()["snapshot"] == snapshot

    next_route = _route(1, [(2, 30)])
    queued = client.post("/api/v1/jobs", json={"plugin_id": "routing.reevaluate_routes", "config": {
        **task.model_dump(mode="json"), "expected_revision": version["scene_revision"], "expected_frame_id": version["frame_id"],
        "source_experiment_id": source.name, "expected_edit_revision": 0, "routes": [next_route]}})
    assert queued.status_code == 202, queued.text
    outcome = app.state.job_service.execute_job(queued.json()["job_id"])
    assert outcome.status.value == "succeeded", outcome.error
    evaluated = outcome.result["data"]["routes"][0]
    assert not evaluated["is_feasible"] and evaluated["violation_details"]
    reopened = TestClient(create_app("sqlite://:memory:", "", experiment_root=tmp_path / "empty", favorite_db_path=db))
    record = reopened.get(detail_url).json()
    assert record["snapshot"]["report"]["objectives"] == evaluated["objectives"]
    assert record["snapshot"]["report"]["violation_details"] == evaluated["violation_details"]
    assert record["snapshot"]["report"]["spans"] == evaluated["spans"]
    assert record["snapshot"]["report"]["tower_ranges_m"] == evaluated["tower_ranges_m"]
    assert record["points"] == points_for(base.frame, [[2, 8], [2, 30], [28, 8]])
    assert record["snapshot"]["report"]["is_feasible"] is False
    assert record["snapshot"]["data_version"] == version
    assert len(reopened.get(url).json()) == 1

    assert reopened.delete(detail_url).status_code == 204
    replacement = client.post(url, json=body).json()
    assert replacement["id"] != saved.json()["id"]
    repo = app.state.route_favorite_repository
    assert not repo.sync_bound(scene.name, source.name, old["id"], record["points"], record["geometry_hash"],
                               favorite_id=saved.json()["id"], snapshot=record["snapshot"])
    assert repo.detail(scene.name, replacement["id"])["snapshot"] == snapshot


def test_legacy_database_recovers_only_matching_source_and_variant(tmp_path, monkeypatch):
    import sqlite3
    from dataclasses import asdict
    from experiments.scene_store import SCENE_ARRAYS
    from experiments.routing_reevaluation import evaluate_submitted_routes
    from test_routing_reevaluation import _route

    task, scene = routing_task(tmp_path, monkeypatch)
    for file in SCENE_ARRAYS:
        (scene / file).touch(exist_ok=True)
    base = make_problem()
    original, refined = [evaluate_submitted_routes(base, [_route(1, [xy])])[0][0] for xy in [(10,8), (14,10)]]
    root = tmp_path / "outputs"
    source = root / "case"
    source.mkdir(parents=True)
    (source / "run_summary.json").write_text(json.dumps({"scene_name": scene.name, "problem_type": "routing"}))
    bundle = {"scene_name": scene.name, "frame": asdict(base.frame), "data_version": {"scene_revision":"old"}}
    (source / "routes.json").write_text(json.dumps({**bundle, "routes":[original]}))
    (source / "routes_all_pareto.json").write_text(json.dumps({**bundle, "routes":[{**original, "terrain_variant":refined}]}))
    (source / "resolved_config.json").write_text(json.dumps(task.model_dump(mode="json")))
    db = tmp_path / "old.sqlite3"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE route_favorites (id TEXT PRIMARY KEY, scene_id TEXT, points TEXT, created_at TEXT, experiment_id TEXT, route_id TEXT)")
        for key, xy, exp in [("match",(14,10),source.name), ("wrong",(14,11),source.name), ("incomplete",(10,8),source.name),
                             ("missing",(14,10),"removed"), ("unbound",(14,10),None)]:
            points = points_for(base.frame, [[2,8], xy, [28,8]])
            conn.execute("INSERT INTO route_favorites VALUES (?,?,?,?,?,?)", (key, scene.name, json.dumps(points), "old", exp, original["id"] if exp else None))
    url = f"/api/v1/scenes/{scene.name}/route-favorites"
    client = TestClient(create_app(experiment_root=root, favorite_db_path=db))
    assert [row["as_existing_line"] for row in client.get(url).json()] == [False] * 5
    for key in ["wrong", "missing", "unbound"]:
        assert client.get(url + "/" + key).json()["snapshot"] is None
    recovered = client.get(url + "/match").json()["snapshot"]
    assert recovered["report"] == refined and recovered["parameters"]["tower_radius_m"] == task.tower_radius_m
    assert recovered["data_version"] == bundle["data_version"]
    reopened = TestClient(create_app(experiment_root=tmp_path / "empty", favorite_db_path=db))
    assert reopened.get(url + "/match").json()["snapshot"] == recovered

    (source / "routes_all_pareto.json").write_text("{}")
    (source / "routes.json").write_text(json.dumps({**bundle, "routes":[{**original, "is_feasible": True, "objectives": {}}]}))
    incomplete = client.get(url + "/incomplete").json()
    assert incomplete["snapshot"] is None and incomplete["points"] == points_for(base.frame, [[2,8], [10,8], [28,8]])
    (source / "routes.json").write_text(json.dumps({**bundle, "routes": [original]}))
    assert client.get(url + "/incomplete").json()["snapshot"]["report"] == original


def test_source_deletion_keeps_open_lock_handles_outside_source(tmp_path, monkeypatch):
    import shutil
    from contextlib import contextmanager
    from experiments import routing_edited_store as edits
    from backend.app.infrastructure.experiment_catalog import ExperimentCatalog

    source = tmp_path / "source"
    source.mkdir()
    (source / "run_summary.json").write_text("{}")
    locked = set()
    original_lock, original_remove = edits.file_lock, shutil.rmtree

    @contextmanager
    def track_open_lock(path, **kwargs):
        with original_lock(path, **kwargs):
            locked.add(path)
            try:
                yield
            finally:
                locked.remove(path)

    def windows_remove(path):
        assert locked and not any(open_path.is_relative_to(path) for open_path in locked)
        original_remove(path)

    monkeypatch.setattr(edits, "file_lock", track_open_lock)
    monkeypatch.setattr(shutil, "rmtree", windows_remove)
    ExperimentCatalog(tmp_path).delete_experiment(source.name)
    assert not source.exists()

@pytest.mark.parametrize("recovery", ["read", "delete_experiment", "unpublished", "sqlite_failure", "relocated"])
def test_interrupted_favorite_publication_recovers_on_read_and_retry(tmp_path, monkeypatch, recovery):
    from experiments import routing_edited_store as edits
    from experiments.scene_version import scene_data_version
    from plugins.routing_reevaluation_plugin import ReevaluateRoutesPlugin
    from test_routing_reevaluation import _route

    task, scene = routing_task(tmp_path, monkeypatch)
    root = tmp_path / "runs"
    source = root / "original"
    source.mkdir(parents=True)
    monkeypatch.setenv("EXPERIMENT_OUTPUT_ROOT", str(root))
    db = tmp_path / "favorites.sqlite3"
    repo = RouteFavoriteRepository(db)
    frame = make_problem().frame
    before = points_for(frame, [[2, 8], [28, 8]])
    routes = [_route(1, [(15, 10)]), _route(2, [(15, 12)])]
    (source / "routes.json").write_text(json.dumps({"routes": routes}))
    (source / "run_summary.json").write_text(json.dumps({"scene_name": scene.name}))
    favorites = [repo.create(scene.name, before, experiment_id=source.name, route_id=r["id"]) for r in routes]
    version = scene_data_version(scene)
    config = {**task.model_dump(), "expected_revision": version["scene_revision"], "expected_frame_id": version["frame_id"],
              "source_experiment_id": source.name, "expected_edit_revision": 0, "routes": routes,
              "favorite_line_by_route": {r["id"]: PREFIX + f["id"] for r, f in zip(routes, favorites)}}
    write = edits._write

    def die_immediately_after_publish(directory, document):
        if recovery != "unpublished":
            write(directory, document)
        raise SystemExit(91)

    with monkeypatch.context() as crash:
        if recovery == "sqlite_failure":
            import sqlite3
            from backend.app.infrastructure import route_favorite_edits as journal

            update = journal.update_bound_favorite

            def fail_on_second(*args):
                if args[3] == routes[1]["id"]:
                    raise sqlite3.OperationalError("injected write failure")
                return update(*args)

            crash.setattr(journal, "update_bound_favorite", fail_on_second)
            with pytest.raises(ValueError, match="收藏线路"):
                ReevaluateRoutesPlugin(repo).run(config, lambda *_: None)
            with sqlite3.connect(db) as connection:
                assert [json.loads(row[0]) for row in connection.execute("SELECT points FROM route_favorites")] == [before, before]
        else:
            crash.setattr(edits, "_write", die_immediately_after_publish)
            with pytest.raises(SystemExit):
                ReevaluateRoutesPlugin(repo).run(config, lambda *_: None)

    if recovery == "relocated":
        restored = tmp_path / "restored-output"
        root.rename(restored)
        root, source = restored, restored / source.name
    reopened = RouteFavoriteRepository(db, root)
    if recovery == "unpublished":
        assert edits.read_edited_routes(source) is None
        assert all(f["points"] == before for f in reopened.list_for_scene(scene.name))
        retried = ReevaluateRoutesPlugin(reopened).run(config, lambda *_: None)
        assert retried.data["workspace_revision"] == 1 and len(retried.data["synced_favorites"]) == 2
        return

    published = edits.read_edited_routes(source)
    assert published["workspace_revision"] == 1
    if recovery == "delete_experiment":
        app = create_app("sqlite://:memory:", "", experiment_root=root, favorite_db_path=db)
        assert TestClient(app).delete("/api/v1/experiments/original").status_code == 200
        assert not source.exists()
        for route, favorite in zip(routes, favorites):
            assert reopened.detail(scene.name, favorite["id"])["snapshot"]["report"] == published["routes"][route["id"]]["report"]
        return

    assert reopened.delete(scene.name, favorites[1]["id"])
    # A list read on a reopened database reconciles the remaining favorite before returning geometry.
    listed = {r["id"]: r for r in reopened.list_for_scene(scene.name)}
    assert listed[favorites[0]["id"]]["points"] == points_for(frame, [[2, 8], [15, 10], [28, 8]])
    replacement = reopened.create(scene.name, before, experiment_id=source.name, route_id=routes[1]["id"])
    listed = {r["id"]: r for r in reopened.list_for_scene(scene.name)}
    assert listed[replacement["id"]]["points"] == before
    detail = reopened.detail(scene.name, favorites[0]["id"])
    assert detail["snapshot"]["report"]["points"] == edits.read_edited_routes(source)["routes"][routes[0]["id"]]["report"]["points"]
    result = ReevaluateRoutesPlugin(reopened).run(config, lambda *_: None)
    assert result.data["workspace_revision"] == 1
    assert reopened.detail(scene.name, favorites[0]["id"]) == detail
    assert result.data["synced_favorites"] == [{"route_id": routes[0]["id"], "geometry_hash": detail["geometry_hash"]}]
    config["routes"] = [_route(1, [(17, 10)]), routes[1]]
    with pytest.raises(ValueError, match="修订"):
        ReevaluateRoutesPlugin(reopened).run(config, lambda *_: None)
