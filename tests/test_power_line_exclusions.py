import json
import shutil

import numpy as np

from config.routing_task import PowerLinePin
from experiments import power_line_catalog as catalog
from experiments.scene_store import publish_scene_directory
from modeling.routing.existing_lines import overlay_existing_lines, tower_hits_existing_line
from test_routing_context import make_problem
from test_shared_power_lines import archive, confirm, preview, source_scene


def test_scene_republication_keeps_exclusions_confirmed_after_staging(source_scene, tmp_path):
    client, scene, frame, _ = source_scene
    staged = tmp_path / "staged"
    shutil.copytree(scene, staged)
    line = ("line", "110", [[(2, 9), (28, 9)]])
    source = confirm(client, preview(client, scene, archive(frame, [line]))).json()
    before = catalog.scene_sources(scene, frame, 3)
    url = f"/api/v1/scenes/{scene.name}/power-line-exclusions"
    request = {"dataset_id": source["id"], "version": source["version"], "record_id": 1,
               "frame_id": before["pin"]["frame_id"], "revision": before["exclusion_revision"], "reach_m": 3}
    client.post(url, json=request).raise_for_status()
    excluded = catalog.scene_sources(scene, frame, 3)
    assert excluded["active_exclusions"] == 1 and excluded["features"]["features"] == []
    publish_scene_directory(staged, scene)
    assert catalog.scene_sources(scene, frame, 3) == excluded


def test_scene_exclusion_preview_split_snapshot_and_republication(source_scene):
    client, scene, frame, task = source_scene
    other = scene.with_name("second-scene")
    shutil.copytree(scene, other)
    parts = [[(3, 4), (10, 4), (10, 15), (22, 15)], [(3, 26), (22, 26)]]
    contents = archive(frame, [("line", "110", parts)])
    confirm(client, preview(client, scene, contents, name="older")).raise_for_status()
    source = confirm(client, preview(client, scene, contents, name="active")).json()
    url = f"/api/v1/scenes/{scene.name}/power-line-exclusions"

    def layer(path=scene):
        response = client.get(f"/api/v1/scenes/{path.name}/power-lines", params={"reach_m": 3})
        response.raise_for_status()
        return response.json()

    before = layer()
    identity = {"dataset_id": source["id"], "version": source["version"], "record_id": 1,
                "frame_id": before["pin"]["frame_id"], "reach_m": 3}
    cut = {**identity, "revision": before["exclusion_revision"], "part": 1, "points": [[16, 15], [6, 4]]}
    result = client.post(url + "/preview", json=cut)
    result.raise_for_status()
    assert len(result.json()["features"]["features"]) == 1
    assert len(result.json()["features"]["features"][0]["geometry"]["coordinates"]) == 4
    assert before == layer()
    assert client.post(url, json={**cut, "points": [[6, 4], [6, 4]]}).status_code == 422
    assert client.post(url, json=cut).json() == {"changed": True}
    assert client.post(url, json=cut).json() == {"changed": False}
    after = layer()
    assert after["active_exclusions"] == 1 and len(after["features"]["features"]) == 3
    assert after["pin"] != before["pin"] and layer(other)["pin"] == before["pin"]
    for path in (url, url + "/preview"):
        conflict = client.post(path, json={**identity, "revision": before["exclusion_revision"]})
        assert conflict.status_code == 409
        assert conflict.json()["detail"]["code"] == "power_line_source_changed"
        assert "重新预览" in conflict.json()["detail"]["message"]
    assert client.post(url, json={**cut, "part": 12}).status_code == 422

    def records(layer_value):
        return catalog.extract_snapshot(scene.parent, frame, PowerLinePin.model_validate(layer_value["pin"]), 3)["records"]

    old = records(before)
    trimmed = records(after)
    assert len(old[0]["parts"]) == 2 and len(trimmed[0]["parts"]) == 3
    expected = [[(3, 4), (6, 4)], [(16, 15), (22, 15)], parts[1]]
    for segment, points in zip(trimmed[0]["parts"], expected, strict=True):
        np.testing.assert_allclose(segment["points"], points, atol=1e-6)
    base = make_problem()
    full = overlay_existing_lines(base, [], 0, imported=old)
    cropped = overlay_existing_lines(base, [], 0, imported=trimmed)
    assert tower_hits_existing_line((10, 10), full)
    assert not tower_hits_existing_line((10, 10), cropped)
    assert tower_hits_existing_line((4, 4), cropped)

    job = client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2", "config": {**task.model_dump(exclude_unset=True), "voltage_kv": 110, "icing_return_period_years": 30}})
    assert job.status_code == 202 and job.json()["config"]["shared_power_lines"] == after["pin"]
    whole = {**identity, "revision": after["exclusion_revision"]}
    client.post(url + "/preview", json=whole).raise_for_status()
    client.post(url, json=whole).raise_for_status()
    empty = layer()
    assert empty["selected"] is None and empty["pin"]["line_source"] is None and empty["status"] == "no_hits"
    assert empty["pin"]["versions"] == {source["id"]: source["version"]} and records(empty) == []
    assert empty["features"]["features"] == [] and len(records(after)[0]["parts"]) == 3
    assert layer(other)["pin"] == before["pin"]
    finished = client.app.state.job_service.execute_job(job.json()["job_id"])
    assert finished.status.value == "succeeded", finished.error
    saved = json.loads((scene.parent.parent / "runs" / task.experiment_name / "data_metadata.json").read_text())
    assert saved["shared_power_snapshot"]["pin"] == after["pin"]
    assert len(saved["shared_power_snapshot"]["records"][0]["parts"]) == 3

    new_bytes = archive(frame, [("line", "220", parts)])
    confirm(client, preview(client, scene, new_bytes, dataset_id=source["id"])).raise_for_status()
    latest = layer()
    assert latest["active_exclusions"] == 0 and latest["stale_exclusions"] == 1
    assert len(latest["features"]["features"]) == 2
    assert client.post(url, json=whole).status_code == 409
    confirm(client, preview(client, scene, contents, dataset_id=source["id"])).raise_for_status()
    assert layer()["stale_exclusions"] == 1 and len(layer()["features"]["features"]) == 2


def test_readonly_scene_and_overlapping_exclusions(source_scene):
    client, scene, frame, _ = source_scene
    line = ("line", "110", [[(0, 9), (30, 9)]])
    source = confirm(client, preview(client, scene, archive(frame, [line]))).json()
    url = f"/api/v1/scenes/{scene.name}/power-line-exclusions"
    def selection(a, b):
        layer = catalog.scene_sources(scene, frame, 3)
        return {"dataset_id": source["id"], "version": source["version"], "record_id": 1, "part": 1,
                "points": [[a, 9], [b, 9]], "reach_m": 3, "frame_id": layer["pin"]["frame_id"],
                "revision": layer["exclusion_revision"]}
    for a, b in [(5, 12), (16, 20), (10, 18)]:
        client.post(url, json=selection(a, b)).raise_for_status()
    layer = catalog.scene_sources(scene, frame, 3)
    assert layer["active_exclusions"] == 1 and len(layer["features"]["features"]) == 2
    assert len(catalog.extract_snapshot(scene.parent, frame, PowerLinePin.model_validate(layer["pin"]), 3)["records"][0]["parts"]) == 2
    request = selection(21, 25)
    (scene / "scene.json").write_text(json.dumps({"read_only": True}))
    assert client.post(url, json=request).status_code == 422
    assert catalog.scene_sources(scene, frame, 3)["exclusion_revision"] == request["revision"]
