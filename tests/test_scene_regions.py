"""Scene-owned map regions survive edits, new clients, new grids and historic task loads."""

import json
from concurrent.futures import ThreadPoolExecutor
from shutil import copytree

import pytest
from fastapi.testclient import TestClient
from shapely.geometry import Polygon

from backend.app.main import create_app
from data_tools.scene_coordinates import local_to_lonlat
from experiments.scene_store import scene_frame_info
from test_road_import import road_trial


RING = [[0.25, 0.75], [2.75, 0.75], [2.75, 2.25], [0.25, 2.25]]
KINDS = ("exclusion", "feasible", "no_cross", "no_tower")
URL = "/api/v1/scenes/demo/regions"


@pytest.fixture
def scene_clients(road_trial, tmp_path, monkeypatch):
    directory, _ = road_trial
    monkeypatch.setenv("SCENE_ROOT", str(directory.parent))
    monkeypatch.setenv("EXPERIMENT_OUTPUT_ROOT", str(tmp_path / "runs"))

    def new_client():
        # No lifespan worker: inspect submitted jobs before an optimizer consumes them.
        return TestClient(create_app("sqlite://:memory:", "", favorite_db_path=tmp_path / "user.sqlite3"))

    return directory, scene_frame_info(directory), new_client


def edit(client, frame, operation, *, add=(), remove=(), restore=None, url=URL):
    return client.patch(url, json={"frame_id": frame["frame_id"], "operation_id": operation,
                                  "add": list(add), "remove": list(remove), "restore": restore})


def region(kind, points=RING):
    return {"kind": kind, "id": kind + "-1", "points": points}


def test_scene_ownership_restart_retries_and_explicit_deletion(scene_clients):
    directory, frame, new_client = scene_clients
    copytree(directory, directory.parent / "peer")
    peer = URL.replace("demo", "peer")
    client = new_client()
    assert client.get(URL).json() == []
    additions = [region(k) for k in KINDS]
    made = edit(client, frame, "draw", add=additions)
    assert made.status_code == 200, made.text
    records = made.json()
    assert [r["kind"] for r in records] == list(KINDS)
    for stored in records:
        assert stored["points"] == RING and stored["frame_id"] == frame["frame_id"]
        for local, geo in zip(RING, stored["geographic_points"], strict=True):
            assert geo == pytest.approx(local_to_lonlat(frame, *local), abs=1e-12)
    assert client.get(peer).json() == []
    assert edit(client, frame, "draw", add=additions[:1], url=peer).status_code == 200

    after_restart = new_client()
    assert after_restart.get(URL).json() == records
    assert edit(after_restart, frame, "erase", remove=["feasible-1"]).json() == [records[0], *records[2:]]
    assert edit(client, frame, "draw", add=additions).json() == [records[0], *records[2:]]
    assert edit(client, frame, "draw", add=additions[:1]).status_code == 409
    assert after_restart.get(peer).json() == records[:1]
    (directory / "scene.json").write_text(json.dumps({"read_only": True}))
    assert edit(client, frame, "read-only", remove=["exclusion-1"]).status_code == 409
    assert client.get(URL).json() == [records[0], *records[2:]]
    (directory / "scene.json").write_text("{}")
    deleted = client.delete("/api/v1/scenes/demo")
    assert deleted.status_code == 200 and deleted.json()["regions_removed"] == 3
    copytree(directory.parent / "peer", directory)
    assert new_client().get(URL).json() == []
    assert new_client().get(peer).json() == records[:1]


def test_invalid_batch_rolls_back_and_frame_change_reprojects_without_deleting(scene_clients):
    directory, frame, new_client = scene_clients
    client = new_client()
    invalid = region("no_cross", [[0, 0], [2, 2], [0, 2], [2, 0]])
    assert edit(client, frame, "batch", add=[region("feasible"), invalid]).status_code == 422
    assert client.get(URL).json() == []
    assert edit(client, frame, "stale", add=[region("exclusion")], remove=["gone"]).status_code == 409
    assert client.get(URL).json() == []
    assert edit(client, frame, "batch", add=[region("feasible")]).status_code == 200
    saved = client.get(URL).json()
    metadata = directory / "data_metadata.json"
    values = json.loads(metadata.read_text())
    values["dem"]["target_transform"][2] -= 0.5
    metadata.write_text(json.dumps(values))
    repository = client.app.state.scene_regions
    live = repository.bind("demo", "site", {})["feasible_zones"][0]["points"]
    for old, new in zip(RING, live, strict=True):
        assert new == pytest.approx([old[0] + 0.5, old[1]], abs=1e-8)
    assert edit(client, frame, "old-grid", remove=["feasible-1"]).status_code == 409

    values["dem"]["target_transform"][2] += 20
    metadata.write_text(json.dumps(values))
    with pytest.raises(ValueError, match="超出当前场景"):
        repository.bind("demo", "site", {})
    assert repository.bind("demo", "routing", {}) == {}
    assert client.get(URL).json() == saved
    assert edit(client, scene_frame_info(directory), "confirmed", remove=["feasible-1"]).json() == []
    assert repository.bind("demo", "site", {})["feasible_zones"] == []

    undo = {"operation_id": "confirmed", "region": saved[0]}
    wrong = {**undo, "region": {**saved[0], "points": [[0, 0], [1, 0], [0, 1]]}}
    current = scene_frame_info(directory)
    assert edit(client, current, "undo", restore=wrong).status_code == 409
    assert client.get(URL).json() == []
    assert edit(client, current, "undo", restore=undo).json() == saved
    assert new_client().get(URL).json() == saved
    assert edit(client, current, "erase-again", remove=["feasible-1"]).json() == []
    assert edit(client, current, "undo", restore=undo).json() == []
    assert edit(client, current, "old-receipt", restore=undo).status_code == 409


def test_jobs_use_current_regions_and_keep_original_snapshot(scene_clients):
    _, frame, new_client = scene_clients
    client = new_client()
    assert edit(client, frame, "draw", add=[region(k) for k in KINDS]).status_code == 200
    base = {"scene_name": "demo", "experiment_name": "region-trial"}

    def submit(config, **options):
        return client.post("/api/v1/jobs", json={"plugin_id": "site.guided_search", "config": {**base, **config}, **options})

    first = submit({})
    assert first.status_code == 202, first.text
    job_id = first.json()["job_id"]
    assert first.json()["config"]["exclusion_zones"] == [{"points": RING}]
    assert "no_cross_zones" not in first.json()["config"]
    client.post(f"/api/v1/jobs/{job_id}/cancel")
    assert edit(client, frame, "erase", remove=["exclusion-1"]).status_code == 200
    historic = client.get(f"/api/v1/jobs/{job_id}").json()
    assert historic["config"] == first.json()["config"]
    assert "场景区域已变化" in submit(historic["config"]).text
    window = [[1, 1], [3, 1], [3, 3], [1, 3]]
    refined = submit({"feasible_zones": [{"points": window}]}, refine_within_scene=True)
    assert refined.status_code == 202, refined.text
    config = refined.json()["config"]
    assert config["exclusion_zones"] == []
    assert Polygon(config["feasible_zones"][0]["points"]).equals(Polygon(RING).intersection(Polygon(window)))
    assert client.app.state.scene_regions.bind("demo", "routing", {}) == {"no_tower_zones": [RING], "no_cross_zones": [RING]}
    client.post("/api/v1/jobs/" + refined.json()["job_id"] + "/cancel")
    disjoint = [[3, 1], [3.5, 1], [3.5, 2], [3, 2]]
    assert "没有相交面积" in submit({"feasible_zones": [{"points": disjoint}]}, refine_within_scene=True).text


def test_routing_admission_and_site_evaluation_read_current_regions(scene_clients, monkeypatch):
    from experiments import launch_site_run, scene_overlays
    from experiments.scene_version import scene_data_version

    directory, frame, new_client = scene_clients
    client = new_client()
    assert edit(client, frame, "draw", add=[region(k) for k in KINDS]).status_code == 200

    def endpoint(x, y):
        lon, lat = local_to_lonlat(frame, x, y)
        return {"lng": lon, "lat": lat}

    task = {"scene_name": "demo", "experiment_name": "routing-region-trial", "voltage_kv": 110, "icing_return_period_years": 30,
            "start": endpoint(0, 0), "end": endpoint(3, 2), "algorithm": {"devices": ["cpu"], "cpu_threads": 1}}

    def job(plugin, config):
        return client.post("/api/v1/jobs", json={"plugin_id": plugin, "config": config})

    queued = job("routing.nsga2", task)
    assert queued.status_code == 202, queued.text
    assert queued.json()["config"]["no_cross_zones"] == queued.json()["config"]["no_tower_zones"] == [RING]
    assert "feasible_zones" not in queued.json()["config"]
    client.post("/api/v1/jobs/" + queued.json()["job_id"] + "/cancel")
    assert "场景区域已变化" in job("routing.nsga2", {**task, "no_cross_zones": []}).text

    form = {"rect_w_m": 1, "rect_h_m": 1, "mountain_policy": "allowed", "field_policy": "allowed",
            "field_cost": 0.5, "exclusion_zones": [{"points": RING}], "feasible_zones": [{"points": RING}],
            "include_demand": False}
    poses = [{"id": "p", "x": 2, "y": 2, "theta": 0}]
    scene_url = URL.removesuffix("/regions")
    received = []
    monkeypatch.setattr(launch_site_run, "evaluate_form_poses", lambda inputs, poses: received.append(inputs) or [{}])
    assert client.post(scene_url + "/pose-objectives", json={**form, "poses": poses}).status_code == 200
    assert received[0]["feasible_zones"] == received[0]["exclusion_zones"] == [{"points": RING}]
    assert "场景区域已变化" in client.post(scene_url + "/pose-objectives", json={**form, "poses": poses, "feasible_zones": []}).text
    assert len(received) == 1
    review = job("site.reevaluate_poses", {**form, "scene_name": "demo", "experiment_name": "site-review-trial", "poses": poses,
                                          "expected_revision": scene_data_version(directory)["scene_revision"]})
    assert review.status_code == 202, review.text
    client.post("/api/v1/jobs/" + review.json()["job_id"] + "/cancel")
    assert "场景区域已变化" in client.post("/api/v1/experiments",
        json={**form, "scene_name": "demo", "name": "old-form", "poses": poses, "exclusion_zones": []}).text
    assert "场景区域已变化" in client.post(scene_url + "/site-report", json={
        "x": 2, "y": 2, "mountain_policy":"allowed", "field_policy":"allowed", "field_cost":0.5,
        "exclusion_zones":[], "feasible_zones":[{"points":RING}]}).text
    monkeypatch.setattr(scene_overlays, "construction_feasibility_png", lambda *_: pytest.fail("old constraints reached renderer"))
    assert "场景区域已变化" in client.post(scene_url + "/construction-feasibility-overlay", json={
        "mountain_policy":"allowed", "field_policy":"allowed", "field_cost":0.5,
        "exclusion_zones": [], "feasible_zones": []}).text


def test_concurrent_scene_edits_keep_both_additions(scene_clients):
    _, frame, new_client = scene_clients
    clients = [new_client(), new_client()]
    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(edit, client, frame, kind, add=[region(kind)])
                   for client, kind in zip(clients, ("exclusion", "feasible"), strict=True)]
        responses = [future.result(timeout=10) for future in futures]
    for client, kind, response in zip(clients, ("exclusion", "feasible"), responses, strict=True):
        if response.status_code == 409:
            response = edit(client, frame, kind, add=[region(kind)])
        assert response.status_code == 200, response.text
    assert {r["kind"] for r in clients[0].get(URL).json()} == {"exclusion", "feasible"}
