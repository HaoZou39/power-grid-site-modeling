from fastapi.testclient import TestClient
import json
import time

from backend.app.main import create_app


def test_api_root_opens_the_frontend() -> None:
    client = TestClient(create_app("sqlite://:memory:", ""))
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "http://127.0.0.1:5176"


def test_openapi_describes_route_deletion_as_json() -> None:
    client = TestClient(create_app("sqlite://:memory:", ""))
    response = client.get("/openapi.json")
    assert response.status_code == 200
    document = response.json()
    operation = document["paths"]["/api/v1/experiments/{experiment_id}/routing-edits/delete"]["post"]
    model = operation["requestBody"]["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
    assert set(document["components"]["schemas"][model]["required"]) == {
        "route_id", "expected_edit_revision", "scene_name", "frame_id"}


def test_delete_route_from_workspace_checks_revision_and_preserves_original(tmp_path) -> None:
    directory = tmp_path / "case-a"
    directory.mkdir()
    (directory / "run_summary.json").write_text(json.dumps({"scene_name": "scene-a", "problem_type": "routing"}))
    routes = directory / "routes.json"
    routes.write_text(json.dumps({"routes": [{"id": "line-a", "number": 1}, {"id": "line-b", "number": 2}]}))
    original = routes.read_bytes()
    with TestClient(create_app("sqlite://:memory:", "", experiment_root=tmp_path)) as client:
        url = "/api/v1/experiments/case-a/routing-edits/delete"
        body = {"route_id": "line-a", "expected_edit_revision": 0, "scene_name": "scene-a", "frame_id": "grid-a"}
        assert client.post(url, json={**body, "expected_edit_revision": -1}).status_code == 422
        response = client.post(url, json=body)
        assert response.status_code == 200, response.text
        assert response.json() == {"workspace_revision": 1}
        assert client.post(url, json={**body, "route_id": "line-b"}).status_code == 409
    assert json.loads((directory / "routes_edited.json").read_text())["deleted_route_ids"] == ["line-a"]
    assert routes.read_bytes() == original


def test_api_exposes_health_and_plugins() -> None:
    client = TestClient(create_app("sqlite://:memory:", ""))
    assert client.get("/api/v1/health").status_code == 200
    response = client.get("/api/v1/plugins")
    assert response.status_code == 200
    assert response.json()["items"][0]["id"] == "demo.algorithm"


def test_api_lists_default_scene_without_retired_preset_placeholders(monkeypatch) -> None:
    from experiments.scene_store import DEFAULT_SCENE
    frame = {
        "crs": "EPSG:32651",
        "transform": [1.0, 0.0, 100.0, 0.0, -1.0, 200.0],
        "width": 1800,
        "height": 1800,
    }
    monkeypatch.setattr("experiments.scene_store.source_scene_frame_info", lambda _name: frame)
    client = TestClient(create_app("sqlite://:memory:", ""))
    response = client.get("/api/v1/scenes")
    assert response.status_code == 200
    scenes = {item["id"]: item for item in response.json()}
    assert set(scenes) == {DEFAULT_SCENE}
    assert scenes[DEFAULT_SCENE]["default"] is True
    assert scenes[DEFAULT_SCENE]["frame"]["crs"] == "EPSG:32651"
    assert scenes[DEFAULT_SCENE]["frame"]["width"] == 1800


def test_api_creates_job_and_returns_status() -> None:
    client = TestClient(create_app("sqlite://:memory:", ""))
    response = client.post(
        "/api/v1/jobs",
        json={"plugin_id": "demo.algorithm", "config": {"values": [4, 6], "multiplier": 3}},
    )
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    status_response = client.get(f"/api/v1/jobs/{job_id}")
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "queued"


def test_job_submission_waits_for_a_scene_reader_then_reports_busy(tmp_path, monkeypatch) -> None:
    import threading
    from experiments.scene_lock import scene_write_lock

    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    monkeypatch.setattr("backend.app.application.service.SUBMIT_SCENE_LOCK_WAIT_SECONDS", 0.3)
    client = TestClient(create_app("sqlite://:memory:", ""))
    body = {"plugin_id": "demo.algorithm", "config": {"values": [4, 6], "multiplier": 3, "scene_name": "busy"}}
    held, release = threading.Event(), threading.Event()

    def hold():
        with scene_write_lock("busy", tmp_path):
            held.set()
            release.wait(5)

    holder = threading.Thread(target=hold)
    holder.start()
    try:
        assert held.wait(2)
        response = client.post("/api/v1/jobs", json=body)
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "scene_busy"
    finally:
        release.set()
        holder.join(timeout=5)
    assert client.post("/api/v1/jobs", json=body).status_code == 202


def test_job_submission_waits_for_short_preview_then_rechecks_scene(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor, wait
    from experiments.scene_lock import scene_compute_lock

    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    client = TestClient(create_app("sqlite://:memory:", ""))
    body = {"plugin_id": "demo.algorithm", "config": {"values": [1], "scene_name": "sample"}}
    with ThreadPoolExecutor(1) as pool:
        with scene_compute_lock("sample", tmp_path):
            pending = pool.submit(client.post, "/api/v1/jobs", json=body)
            assert not wait([pending], timeout=.15).done
        response = pending.result(timeout=3)
    assert response.status_code == 202, response.text
    assert client.post("/api/v1/jobs", json=body).status_code == 409


def test_api_rejects_unknown_plugin() -> None:
    client = TestClient(create_app("sqlite://:memory:", ""))
    response = client.post("/api/v1/jobs", json={"plugin_id": "missing", "config": {}})
    assert response.status_code == 400


def test_dev_app_embeds_worker_without_redis() -> None:
    with TestClient(create_app("sqlite://:memory:", "")) as client:
        response = client.post(
            "/api/v1/jobs",
            json={"plugin_id": "demo.algorithm", "config": {"values": [2, 4]}},
        )
        job_id = response.json()["job_id"]
        for _ in range(20):
            current = client.get(f"/api/v1/jobs/{job_id}").json()
            if current["status"] == "succeeded":
                break
            time.sleep(0.02)
        assert current["status"] == "succeeded"
