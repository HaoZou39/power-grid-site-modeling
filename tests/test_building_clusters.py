import json
import shutil

import numpy as np
import pytest
from shapely.geometry import LineString, Point, Polygon

from config.project_config import load_default_config
from data_tools.building_clusters import detect_building_clusters
from experiments import building_cluster_zones as clusters
from experiments.launch_routing_run import problem_from_snapshot
from experiments.scene_version import scene_data_version, write_scene_revision
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import Route, RoutingFrame
from test_routing_output import routing_task


def roofs():
    grid = np.zeros((123, 151), dtype=np.uint8)
    for y in (28, 44, 60, 76, 92):
        for x in (24, 40, 56, 72, 88, 104):
            if x in (24, 104) or y in (28, 92):
                grid[y:y + 12, x:x + 12] = 2
    return grid


def group_shapes(grid, roads=(), kinds=()):
    defaults = load_default_config().data.building_clusters
    zones = detect_building_clusters(grid, np.asarray(roads).reshape(-1, 4), np.asarray(kinds), defaults)
    return [(z, Polygon(z["rings"][0], z["rings"][1:])) for z in zones]


def test_dense_groups_preserve_holes_and_cut_water_and_surface_highways():
    grid = roofs()
    [(area, group)] = group_shapes(grid)
    assert len(group.interiors) == 1 and not group.covers(Point(72, 64))
    assert group.covers(Point(38, 33)) and 0 < area["coverage"] < 1
    assert area["patches"] == 18 and area["area_m2"] == group.area
    assert group_shapes(grid, [[65, 0, 65, 123]], [3])[0][0]["id"] == area["id"]
    for barrier in ("river", "highway"):
        masked = grid.copy()
        if barrier == "river":
            masked[:, 65:67] = 5
            regions = group_shapes(masked)
        else:
            regions = group_shapes(masked, [[65, 0, 65, 123]], [2])
        assert len(regions) == 2
        assert all(not polygon.intersects(LineString([(65, 0), (65, 123)])) for _, polygon in regions)


def test_single_roof_and_sparse_chain_are_not_dense_groups():
    grid = np.zeros((120, 221), dtype=np.uint8)
    grid[2:47, 4:83] = 2
    for x in range(8, 200, 28):
        grid[84:94, x:x + 10] = 2
    assert group_shapes(grid) == []


def test_local_extents_and_coverage_on_partial_edge_cells():
    grid = np.zeros((47, 67), dtype=np.uint8)
    for y in (6, 24, 38):
        for x in (23, 38, 55):
            grid[y:y + 10, x:x + 12] = 2
    zones = group_shapes(grid)
    assert zones
    for item, polygon in zones:
        assert polygon.is_valid and polygon.bounds[2] <= grid.shape[1] and polygon.bounds[3] <= grid.shape[0]
        assert item["coverage"] <= 1


def test_republishing_scene_requires_review_of_its_confirmed_zones(tmp_path, monkeypatch):
    from experiments.scene_store import publish_scene_directory

    task, scene = routing_task(tmp_path, monkeypatch)
    grid = roofs()
    np.save(scene / "landuse_1m.npy", grid)
    meta = json.loads((scene / "data_metadata.json").read_text())
    meta["dem"]["shape"] = list(grid.shape)
    write_scene_revision(scene, meta)
    preview = clusters.preview(scene)
    choice = clusters.publish(scene, preview["generation"], None, [preview["zones"][0]["id"]])
    staged = shutil.copytree(scene, tmp_path / "rebuilt", ignore=shutil.ignore_patterns(".building-clusters"))
    write_scene_revision(staged)

    publish_scene_directory(staged, scene)
    review = clusters.state(scene)
    assert review["needs_review"] and review["pin"] is None
    assert review["revision"] == choice["revision"]
    assert not (scene / ".building-clusters" / (preview["generation"] + ".json")).exists()
    with pytest.raises(clusters.SelectionChanged):
        clusters.bind_building_clusters(scene, task)
    updated = clusters.preview(scene)
    assert not clusters.publish(scene, updated["generation"], review["revision"], [])["needs_review"]


def test_review_revision_and_queued_geometry(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app.main import create_app

    task, scene = routing_task(tmp_path, monkeypatch)
    grid = roofs()
    np.save(scene / "landuse_1m.npy", grid)
    np.save(scene / "dem_1m.npy", np.zeros_like(grid, dtype=float))
    meta = json.loads((scene / "data_metadata.json").read_text())
    meta["dem"]["shape"] = list(grid.shape)
    meta = write_scene_revision(scene, meta)
    frame = RoutingFrame.from_metadata(meta)
    line = [frame.to_wgs84(pt) for pt in [(4., 50.), (141., 50.)]]
    params = {**task.model_dump(exclude_unset=True), "start": dict(zip(("lng", "lat"), line[0])),
              "end": dict(zip(("lng", "lat"), line[1])), "max_span_m": 160.}
    app = create_app("sqlite://:memory:", "", experiment_root=tmp_path / "out", favorite_db_path=tmp_path / "favorites")
    client = TestClient(app)
    path = f"/api/v1/scenes/{scene.name}/building-clusters"
    assert client.get(path).json()["pin"] is None
    preview = client.post(path + "/preview", json={}).json()
    assert len(preview["zones"]) == 1 and preview["pin"] is None
    assert client.post(path + "/preview", json={}).json() == preview
    ids = [preview["zones"][0]["id"]]
    request = {"generation": preview["generation"], "ids": ids, "expected_revision": None}
    assert client.put(path + "/selection", json={**request, "ids": ids * 2}).status_code == 422
    assert client.post(path + "/preview", json={"gap_m": 0}).status_code == 422
    saved = client.put(path + "/selection", json=request).json()
    assert saved["pin"] == client.get(path).json()["pin"]
    assert client.put(path + "/selection", json=request).status_code == 409
    from config.routing_task import RoutingRunConfig
    # A stale, explicitly empty selection cannot accidentally admit a new job.
    stale = client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2", "config": {**params, "building_cluster_zones": None}})
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "building_clusters_changed"
    version = scene_data_version(scene, meta)
    old_review = client.post("/api/v1/jobs", json={"plugin_id": "routing.reevaluate_routes", "config": {
        **params, "building_cluster_zones": None, "expected_revision": version["scene_revision"],
        "expected_frame_id": version["frame_id"], "routes": [{"id": "old", "number": 1, "points": [
            {"x": 4, "y": 50, "role": "start"}, {"x": 141, "y": 50, "role": "end"}]}]}})
    assert old_review.status_code == 409 and old_review.json()["detail"]["code"] == "building_clusters_changed"
    job = client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2", "config": params})
    assert job.status_code == 202
    queued = RoutingRunConfig.model_validate(job.json()["config"])
    assert queued.building_cluster_zones.model_dump(mode="json") == saved["pin"]
    clear = client.put(path + "/selection", json={**request, "expected_revision": saved["revision"], "ids": []})
    assert clear.status_code == 200 and clear.json()["pin"] is None
    live = clusters.bind_building_clusters(scene, queued)
    meta["data_version"] = scene_data_version(scene, meta)
    direct = Route(np.empty((0, 2)))
    before = RouteEvaluator(problem_from_snapshot(scene, live, meta))
    after = RouteEvaluator(problem_from_snapshot(scene, queued, meta))
    assert before.evaluate(direct).is_feasible
    assert after.evaluate(direct).violations["forbidden_crossing_count"] == 1
    # Previously clear gap between roof pixels, and untouched centre of the courtyard.
    assert before.tower_allowed(np.array([38., 33.])) and not after.tower_allowed(np.array([38., 33.]))
    assert after.tower_allowed(np.array([72., 64.]))
    from modeling.routing.tensor_evaluator import TensorRouteEvaluator
    tensor = TensorRouteEvaluator(after.problem, queued.algorithm)
    try:
        samples = [direct, Route(np.array([[38., 33.]])), Route(np.array([[72., 64.]]))]
        for actual, sample in zip(tensor.evaluate_many(samples), samples):
            expected = after.evaluate(sample)
            for key in ("blocked_tower_count", "forbidden_crossing_count"):
                assert actual.violations[key] == expected.violations[key]
    finally:
        tensor.close()
    assert client.put(path + "/selection", json={**request, "expected_revision": clear.json()["revision"]}).status_code == 200
    write_scene_revision(scene)
    assert client.get(path).json()["needs_review"] and client.get(path).json()["pin"] is None
    assert client.put(path + "/selection", json={**request, "expected_revision": client.get(path).json()["revision"]}).status_code == 409
    updated = client.post(path + "/preview", json={}).json()
    assert updated["generation"] != preview["generation"]
    with pytest.raises(clusters.SelectionChanged):
        clusters.bind_building_clusters(scene, live)
    released = client.put(path + "/selection", json={"generation": updated["generation"],
                         "expected_revision": updated["revision"], "ids": []}).json()
    assert not released["needs_review"] and released["pin"] is None
