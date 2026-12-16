from dataclasses import asdict
import hashlib
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from config.project_config import load_default_config
from config.routing_task import RoutingRunConfig
from data_tools.metric_grid import frame_id
from experiments.routing_table_metrics import routing_table_artifact
from modeling.routing.compiled_evaluator import VIOLATION_NAMES
from modeling.routing.types import RoutingFrame


@pytest.fixture
def routing_workspace(tmp_path, monkeypatch):
    scene_root = tmp_path / "scenes"
    scene = scene_root / "routing-test"
    scene.mkdir(parents=True)
    monkeypatch.setenv("SCENE_ROOT", str(scene_root))
    frame = RoutingFrame("EPSG:32651", (1, 0, 221000, 0, -1, 3046000), 32, 32)
    for name, array in {"dem_1m.npy": np.zeros((32, 32)), "landuse_1m.npy": np.zeros((32, 32), dtype=np.int32),
                        "road_segments_local.npy": np.empty((0, 4)), "road_segment_kind.npy": np.empty(0, dtype=np.int8)}.items():
        np.save(scene / name, array)
    (scene / "data_metadata.json").write_text(json.dumps({"dem": {"reference_crs": frame.crs,
        "target_transform": frame.transform, "shape": [32, 32]}}), encoding="utf-8")
    start, end = frame.to_wgs84([2, 8]), frame.to_wgs84([28, 8])
    task = RoutingRunConfig.model_validate({"scene_name": scene.name, "experiment_name": "original",
        "start": dict(zip(["lng", "lat"], start)), "end": dict(zip(["lng", "lat"], end)),
        "max_span_m": 30, "tower_radius_m": .4, "max_turn_deg": 90,
        "road_setback_m": 0, "highway_setback_m": 0}).model_dump()
    root = tmp_path / "outputs"
    source = root / "routing-check"
    source.mkdir(parents=True)
    original = {"schema_version": 1, "problem_type": "routing", "scene_name": scene.name, "frame": asdict(frame),
        "routes": [{"id": "route-1", "points": [{"x": 2, "y": 8}, {"x": 10, "y": 8}, {"x": 28, "y": 8}]}]}
    (source / "routes.json").write_text(json.dumps(original), encoding="utf-8")
    (source / "run_summary.json").write_text('{"problem_type":"routing"}', encoding="utf-8")
    (source / "data_metadata.json").write_text('{"input_hashes":{"dem_1m.npy":"old-source-hash"}}', encoding="utf-8")
    app = create_app("sqlite://:memory:", "", experiment_root=root, favorite_db_path=tmp_path / "favorites.sqlite3")
    with TestClient(app) as client:
        yield client, root, scene, source, task


def save(client, source, task, name="线路案例"):
    return client.post("/api/v1/routing-experiments", json={"name": name, "source_experiment_id": source, "task": task})


def install_filtered_portfolio(source):
    original = json.loads((source / "routes.json").read_text(encoding="utf-8"))
    routes = [{**original["routes"][0], "id": f"route-{index}", "points": [
        {"x": 2, "y": 8}, {"x": 10 + index, "y": 8}, {"x": 28, "y": 8},
    ]} for index in (1, 2, 3)]
    (source / "routes_all_pareto.json").write_text(json.dumps({**original, "routes": routes}), encoding="utf-8")
    manifest = {"status": "complete", "filtered_count": 2, "filtered_route_ids": ["route-3", "route-2"]}
    (source / "routing_portfolio_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return manifest


def test_save_uses_filtered_list_instead_of_published_routes(routing_workspace):
    client, root, _, source, task = routing_workspace
    install_filtered_portfolio(source)
    before = (source / "routes.json").read_bytes()
    response = save(client, source.name, task)
    assert response.status_code == 201, response.text
    assert response.json()["solution_count"] == 2
    case = root / response.json()["id"]
    routes = json.loads((case / "routes.json").read_text(encoding="utf-8"))["routes"]
    assert [route["id"] for route in routes] == ["route-3", "route-2"]
    assert [route["number"] for route in routes] == [3, 2]
    table = (case / "solutions.csv").read_text(encoding="utf-8")
    assert table.startswith("number,") and "route-" not in table
    assert routes[0]["points"][1]["x"] == 13
    assert (source / "routes.json").read_bytes() == before
    reopened = save(client, case.name, task)
    assert reopened.status_code == 201 and reopened.json()["solution_count"] == 2
    again = json.loads((root / reopened.json()["id"] / "routes.json").read_text(encoding="utf-8"))
    assert [route["number"] for route in again["routes"]] == [3, 2]


@pytest.mark.parametrize("fault", ["empty", "failed", "missing_ids", "unknown_id", "duplicate", "wrong_count", "missing_geometry"])
def test_invalid_filtered_list_never_falls_back_to_published(routing_workspace, fault):
    client, _, _, source, task = routing_workspace
    manifest = install_filtered_portfolio(source)
    if fault == "empty":
        manifest.update(filtered_route_ids=[], filtered_count=0)
    elif fault == "failed":
        manifest["status"] = "failed"
    elif fault == "missing_ids":
        manifest.pop("filtered_route_ids")
    elif fault == "unknown_id":
        manifest["filtered_route_ids"][0] = "missing"
    elif fault == "duplicate":
        manifest["filtered_route_ids"] = ["route-2", "route-2"]
    elif fault == "wrong_count":
        manifest["filtered_count"] = 99
    else:
        (source / "routes_all_pareto.json").unlink()
    (source / "routing_portfolio_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    response = save(client, source.name, task)
    assert response.status_code == 422, response.text
    assert client.get("/api/v1/experiments?cases_only=true").json() == []


def test_standard_save_can_read_reopened_filter_case(routing_workspace):
    client, root, scene, source, task = routing_workspace
    task["existing_power_lines"] = [{"id": "existing", "points": [[15, 0], [15, 32]]}]
    task["existing_line_crossing_buffer_m"] = 2
    original = json.loads((source / "routes.json").read_text(encoding="utf-8"))
    route = original["routes"][0]
    route.update(objectives={"tower_count": 1, "length_3d_m": 26, "bend_sum_rad": 0, "crossing_3d_m": 0},
                 is_feasible=True, is_pareto=True, violations={})
    excluded = {**route, "id": "route-excluded", "points": [
        {"x": 2, "y": 8}, {"x": 10, "y": 8}, {"x": 20, "y": 8}, {"x": 28, "y": 8}],
        "objectives": {**route["objectives"], "tower_count": 2}}
    response = client.post("/api/v1/filter-cases", json={"name": "筛选快照", "snapshot": {
        "schema_version": 1, "problem_type": "routing", "scene_name": scene.name,
        "source_experiment_id": source.name, "scene_version": {}, "captured_at": "2026-11-19T00:00:00Z",
        "scope": {}, "context": {"frame": original["frame"], "task": task},
        "candidates": [{"id": item["id"], "original_number": number,
                        "metrics": {"tower_count": item["objectives"]["tower_count"]},
                        "geometry": {"points": item["points"]}, "data": item}
                       for number, item in [(4, route), (9, excluded)]],
        "retained_ids": [route["id"]],
        "stages": [{"key": "tower_count", "direction": "ascending", "lower": 0, "upper": 1, "retained_count": 1}],
        "display_sort": None,
    }})
    assert response.status_code == 201, response.text
    filter_id = response.json()["id"]
    assert response.json()["solution_count"] == 1
    retained = json.loads((root / filter_id / "routes.json").read_text(encoding="utf-8"))
    assert [item["id"] for item in retained["routes"]] == [route["id"]]
    snapshot_before = (root / filter_id / "filter_snapshot.json").read_bytes()
    client.delete(f"/api/v1/experiments/{source.name}")
    result = save(client, filter_id, task)
    assert result.status_code == 201, result.text
    assert result.json()["solution_count"] == 2
    saved = json.loads((root / result.json()["id"] / "routes.json").read_text(encoding="utf-8"))
    assert [item["id"] for item in saved["routes"]] == [route["id"], excluded["id"]]
    assert [item["number"] for item in saved["routes"]] == [4, 9]
    assert [len(item["tower_costs"]) for item in saved["routes"]] == [1, 2]
    assert all(item["objectives"]["tower_investment_wan"] == sum(c["investment_wan"] for c in item["tower_costs"])
               for item in saved["routes"])
    for route in saved["routes"]:
        assert route["existing_line_crossing_length_m"] == pytest.approx(4)
        assert route["existing_line_crossing_count"] == 1
        assert route["existing_line_crossings"][0] == pytest.approx({"x": 15, "y": 8})
    assert (root / filter_id / "filter_snapshot.json").read_bytes() == snapshot_before


def test_case_rechecks_current_constraints_and_round_trips(routing_workspace):
    client, root, scene, source, task = routing_workspace
    source_bytes = (source / "routes.json").read_bytes()
    task["no_cross_zones"] = [[[14, 0], [16, 0], [16, 32], [14, 32]]]
    assert client.get("/api/v1/experiments?cases_only=true").json() == []
    result = save(client, source.name, task, "线路/案例")
    assert result.status_code == 201, result.text
    case = root / result.json()["id"]
    routes = json.loads((case / "routes.json").read_text(encoding="utf-8"))["routes"]
    assert len(routes) == 1 and not routes[0]["is_feasible"]
    summary = json.loads((case / "run_summary.json").read_text(encoding="utf-8"))
    config = json.loads((case / "resolved_config.json").read_text(encoding="utf-8"))
    metadata = json.loads((case / "data_metadata.json").read_text(encoding="utf-8"))
    assert summary["schema_version"] == 1 and summary["is_case"] is True
    assert config["experiment_name"] == summary["display_name"] == "线路/案例"
    assert summary["source_experiment_id"] == source.name
    assert metadata["input_hashes"]["dem_1m.npy"] == hashlib.sha256((scene / "dem_1m.npy").read_bytes()).hexdigest()
    assert metadata["source_input_hashes"]["dem_1m.npy"] == "old-source-hash"
    assert not (case / "scene_snapshot").exists()
    assert (source / "routes.json").read_bytes() == source_bytes
    assert [item["id"] for item in client.get("/api/v1/experiments?cases_only=true").json()] == [case.name]
    changed = dict(task, start=task["end"], end=task["start"])
    assert save(client, source.name, changed).status_code == 422
    assert client.delete(f"/api/v1/experiments/{source.name}").status_code == 200
    assert client.get(f"/api/v1/experiments/{case.name}/artifacts/routes.json").json()["routes"] == routes
    again = save(client, case.name, task, "再次另存")
    assert again.status_code == 201 and again.json()["id"] != case.name


@pytest.mark.parametrize("source_name", ["missing", "no-routes"])
def test_missing_source_is_rejected(routing_workspace, source_name):
    client, root, _, _, task = routing_workspace
    if source_name == "no-routes":
        directory = root / source_name
        directory.mkdir()
        (directory / "run_summary.json").write_text('{}', encoding="utf-8")
    assert save(client, source_name, task).status_code == 422
    assert client.get("/api/v1/experiments?cases_only=true").json() == []


def test_changed_grid_is_rejected(routing_workspace):
    client, _, scene, source, task = routing_workspace
    path = scene / "data_metadata.json"
    metadata = json.loads(path.read_text(encoding="utf-8"))
    metadata["dem"]["target_transform"][2] += 1
    path.write_text(json.dumps(metadata), encoding="utf-8")
    result = save(client, source.name, task)
    assert result.status_code == 422 and "坐标网格" in result.text


def test_zero_tower_route_is_valid(routing_workspace):
    client, root, _, source, task = routing_workspace
    path = source / "routes.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["routes"][0]["points"] = [data["routes"][0]["points"][0], data["routes"][0]["points"][-1]]
    path.write_text(json.dumps(data), encoding="utf-8")
    result = save(client, source.name, task)
    assert result.status_code == 201, result.text
    route = json.loads((root / result.json()["id"] / "routes.json").read_text(encoding="utf-8"))["routes"][0]
    assert route["is_feasible"] and route["objectives"]["tower_investment_wan"] == 0


def complete_route(route_id, number, *, pareto=False):
    points = [(2, 8), (10, 8), (28, 8)]
    price = load_default_config().routing_tower_pricing.flat_straight_wan
    return {"id": route_id, "number": number,
        "tower_costs": [{"tower_number": 1, "terrain": "flat", "tower_type": "straight", "iced": False,
                         "turn_deg": 0., "max_slope_deg": 1., "elevation_m": 4., "base_wan": price, "investment_wan": price}],
        "objectives": {"tower_investment_wan": price, "length_3d_m": 12345.6,
        "crossing_3d_m": 3.5}, "max_turn_deg": 0., "max_turn_tower": 1, "is_feasible": True, "is_pareto": pareto,
        "violations": {name: 0.0 for name in VIOLATION_NAMES}, "existing_line_crossing_length_m": 1.5,
        "existing_line_crossing_count": 0, "existing_line_crossings": [],
        "points": [{"x": x, "y": y, "z": 4.0, "role": role} for (x, y), role in zip(points, ("start", "tower", "end"))],
        "spans": [{"horizontal_m": 8.0, "length_3d_m": 8.0, "crossing_3d_m": 0.0},
                  {"horizontal_m": 18.0, "length_3d_m": 18.0, "crossing_3d_m": 0.0}],
        "turns_deg": [0.0], "tower_slopes_deg": [1.0], "tortuosity_k": 1.25, "tortuosity_status": "ok"}


def install_trusted(scene, source, task, routes, *, manifest=True):
    path = scene / "data_metadata.json"
    metadata = json.loads(path.read_text(encoding="utf-8"))
    metadata["scene_revision"] = "rev-fast"
    path.write_text(json.dumps(metadata), encoding="utf-8")
    metadata = json.loads(path.read_text(encoding="utf-8"))
    dem = metadata["dem"]
    version = {"frame_id": frame_id({"crs": dem["reference_crs"], "transform": dem["target_transform"],
        "height": dem["shape"][0], "width": dem["shape"][1]}), "scene_revision": "rev-fast"}
    document = {"schema_version": 1, "problem_type": "routing", "scene_name": scene.name,
        "frame": json.loads(json.dumps(asdict(RoutingFrame.from_metadata(metadata)))),
        "data_version": version, "routes": routes}
    (source / "routes.json").write_text(json.dumps(document), encoding="utf-8")
    (source / "resolved_config.json").write_text(json.dumps(task), encoding="utf-8")
    if manifest:
        (source / "routes_all_pareto.json").write_text(json.dumps(document), encoding="utf-8")
        ids = [route["id"] for route in reversed(routes)]
        (source / "routing_portfolio_manifest.json").write_text(json.dumps({
            "status": "complete", "filtered_count": len(ids), "filtered_route_ids": ids}), encoding="utf-8")
    return version


def test_archived_clearance_uses_each_geometry_and_the_original_landuse(routing_workspace):
    client, _, scene, source, task = routing_workspace
    raw = complete_route("r1", 1)
    moved = {**raw, "points": [raw["points"][0], {**raw["points"][1], "x": 15.5}, raw["points"][2]]}
    raw["terrain_variant"] = moved
    pending = {**moved, "id": "edited", "manual_edit_pending_evaluation": True}
    version = install_trusted(scene, source, task, [raw, pending])
    path = source / "routes_all_pareto.json"
    document = json.loads(path.read_text())
    document["screened_routes"] = [moved]
    path.write_text(json.dumps(document))
    original = path.read_bytes()
    land = np.zeros((32, 32), np.uint8)
    land[8, 31] = 2
    np.save(scene / "landuse_1m.npy", land)
    url = f"/api/v1/experiments/{source.name}/artifacts/{path.name}"
    def table():
        response = client.get(url, params={"routing_table": True})
        assert response.status_code == 200, response.text
        return response.json()
    viewed = table()
    key = "min_building_clearance_m"
    assert viewed["routes"][0][key] == pytest.approx(20.6)
    assert viewed["routes"][0]["terrain_variant"][key] == viewed["screened_routes"][0][key] == pytest.approx(15.1)
    assert key not in viewed["routes"][1]
    metadata = json.loads((scene / "data_metadata.json").read_text())
    (scene / "data_metadata.json").write_text(json.dumps({**metadata, "scene_revision": "new"}))
    assert key not in table()["routes"][0]
    snapshot = source / "scene_snapshot"
    snapshot.mkdir()
    np.save(snapshot / "landuse_1m.npy", land)
    (snapshot / "data_metadata.json").write_text(json.dumps({"scene_id": scene.name, "data_version": version}))
    assert table()["routes"][0][key] == pytest.approx(20.6)
    assert path.read_bytes() == client.get(url).content == original

    case = source.parent / "archived-filter"
    case.mkdir()
    (case / "run_summary.json").write_text('{"problem_type":"routing"}')
    archived = {"problem_type": "routing", "scene_name": scene.name, "scene_version": version,
                "source_experiment_id": source.name, "context": {"task": task},
                "candidates": [{"data": moved, "metrics": {}}]}
    artifact = case / "filter_snapshot.json"
    artifact.write_text(json.dumps(archived))
    restored = client.get(f"/api/v1/experiments/{case.name}/artifacts/{artifact.name}?routing_table=true")
    assert restored.status_code == 200, restored.text
    candidate = restored.json()["candidates"][0]
    assert candidate["data"][key] == candidate["metrics"][key] == pytest.approx(15.1)
    assert json.loads(artifact.read_text()) == archived


def test_tower_geometry_uses_the_original_dem_in_legacy_and_filtered_cases(routing_workspace):
    client, root, scene, source, task = routing_workspace
    route = complete_route("r1", 1)
    route["points"][1].pop("z")
    version = install_trusted(scene, source, task, [route], manifest=False)
    artifact = source / "routes.json"
    archived = artifact.read_bytes()
    frame = json.loads(archived)["frame"]
    old = source / "scene_snapshot"
    old.mkdir()
    dem = np.full((32, 32), -3.25)
    dem[7:9, 9], dem[7:9, 10] = -4.25, -2.25
    dem[20, 20] = np.nan
    np.save(old / "dem_1m.npy", dem)
    metadata = json.loads((scene / "data_metadata.json").read_text())
    (scene / "data_metadata.json").write_text(json.dumps({**metadata, "scene_revision": "changed"}))
    url = f"/api/v1/experiments/{source.name}/artifacts/routes.json"
    unavailable = client.get(url, params={"routing_table": True}).json()["routes"][0]
    assert unavailable["points"][1]["z"] is None and "tower_ranges_m" not in unavailable
    (old / "data_metadata.json").write_text(json.dumps({**metadata, "scene_id": scene.name, "data_version": version}))
    legacy = client.get(url, params={"routing_table": True}).json()["routes"][0]
    assert legacy["points"][1]["z"] == -3.25 and legacy["tortuosity_k"] == 1
    assert legacy["tower_ranges_m"] == [2.0]
    assert artifact.read_bytes() == archived

    moved = {**route, "id": "r2", "number": 2, "tower_ranges_m": [123], "points": [route["points"][0],
        {**route["points"][1], "x": 20.5, "y": 20.5, "z": 110, "longitude_deg": 0}, route["points"][-1]]}
    candidates = [{"id": row["id"], "original_number": n, "data": row, "geometry": {"points": []},
                   "metrics": {"tower_count": 1, "tortuosity_k": 99}} for n, row in enumerate([route, moved], 1)]
    snapshot = {"schema_version": 1, "problem_type": "routing", "scene_name": scene.name, "scene_version": version,
        "source_experiment_id": source.name, "captured_at": "2026-12-05T00:00:00Z", "scope": {},
        "context": {"frame": frame, "task": task}, "candidates": candidates, "retained_ids": ["r1", "r2"],
        "stages": [], "display_sort": None}
    result = client.post("/api/v1/filter-cases", json={"name": "塔位核对", "snapshot": snapshot})
    assert result.status_code == 201, result.text
    case = root / result.json()["id"]
    rows = json.loads((case / "routes.json").read_text())["routes"]
    candidates = json.loads((case / "filter_snapshot.json").read_text())["candidates"]
    for row, candidate in zip(rows, candidates, strict=True):
        assert row["points"] == candidate["geometry"]["points"] == candidate["data"]["points"]
        assert row["tower_ranges_m"] == candidate["data"]["tower_ranges_m"]
        assert row["tortuosity_k"] == candidate["metrics"]["tortuosity_k"] == candidate["data"]["tortuosity_k"]
    assert rows[0]["tower_ranges_m"] == [2.0] and rows[1]["tower_ranges_m"] == [None]
    assert rows[0]["points"][1]["z"] == -3.25 and rows[1]["points"][1]["z"] is None
    assert rows[1]["points"][1]["longitude_deg"] != rows[0]["points"][1]["longitude_deg"]
    assert rows[1]["tortuosity_k"] > rows[0]["tortuosity_k"] == 1

    snapshot.update(stages=[{"key": "tortuosity_k", "direction": "ascending", "lower": 98, "upper": 100, "retained_count": 2}])
    assert client.post("/api/v1/filter-cases", json={"name": "过期筛选", "snapshot": snapshot}).status_code == 422
    assert list(root.glob("saved-*")) == [case]


def forbid_reevaluation(monkeypatch):
    def rejected(*_args, **_kwargs):
        raise AssertionError("fast save must not rebuild or re-evaluate")

    monkeypatch.setattr("experiments.save_routing_workspace.evaluate_submitted_routes", rejected)
    monkeypatch.setattr("experiments.save_routing_workspace.problem_from_snapshot", rejected)
    monkeypatch.setattr("experiments.save_routing_workspace.evaluation_metadata", rejected)


def test_fast_save_reuses_filtered_evaluations(routing_workspace, monkeypatch):
    client, root, scene, source, task = routing_workspace
    routes = [complete_route(f"route-{index + 1:06d}", index + 1, pareto=index == 0) for index in range(290)]
    version = install_trusted(scene, source, task, routes)
    forbid_reevaluation(monkeypatch)
    monkeypatch.setattr("algorithms.routing.pareto.routing_front_indices", lambda *_: pytest.fail("unchanged full set rebuilt Pareto"))
    changed = json.loads(json.dumps(task))
    changed["algorithm"]["popsize"] = 32
    changed["algorithm"]["max_generations"] = 3
    changed["algorithm"]["cpu_threads"] = 4
    changed["algorithm"]["devices"] = ["cpu"]
    first = save(client, source.name, changed, "吕溪方案")
    assert first.status_code == 201, first.text
    assert first.json()["solution_count"] == 290
    case = root / first.json()["id"]
    saved = json.loads((case / "routes.json").read_text(encoding="utf-8"))
    assert [route["id"] for route in saved["routes"]] == [route["id"] for route in reversed(routes)]
    assert [route["number"] for route in saved["routes"]] == list(range(290, 0, -1))
    assert saved["routes"][-1]["is_pareto"] is True
    assert saved["routes"][0]["is_pareto"] is False
    assert saved["routes"][0]["objectives"]["length_3d_m"] == 12345.6
    assert saved["routes"][0]["tortuosity_k"] == 1.0
    assert saved["routes"][0]["min_building_clearance_m"] is None
    assert all(route["tower_ranges_m"] == [0.0] for route in saved["routes"])
    tower = saved["routes"][0]["points"][1]
    assert (tower["x"], tower["y"], tower["z"], tower["role"]) == (10, 8, 4.0, "tower")
    lng, lat = RoutingFrame(**saved["frame"]).to_wgs84([10, 8])
    assert (tower["longitude_deg"], tower["latitude_deg"]) == pytest.approx((lng, lat), rel=0, abs=1e-10)
    assert saved["data_version"] == version
    summary = json.loads((case / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["evaluation_path"] == "fast_save"
    assert summary["data_version"] == version
    assert summary["n_solutions"] == 290 and summary["n_pareto"] == 1
    metadata = json.loads((case / "data_metadata.json").read_text(encoding="utf-8"))
    assert metadata["data_version"] == version
    assert metadata["input_hashes"]["dem_1m.npy"] == "old-source-hash"
    assert not (case / "scene_snapshot").exists()
    assert not list(case.glob("*.npy"))
    duplicate = save(client, source.name, changed, "吕溪方案")
    assert duplicate.status_code == 201 and duplicate.json()["id"] != first.json()["id"]
    again = save(client, case.name, task, "导入后再存")
    assert again.status_code == 201, again.text
    reopened = json.loads((root / again.json()["id"] / "routes.json").read_text(encoding="utf-8"))
    assert [route["number"] for route in reopened["routes"]] == list(range(290, 0, -1))
    assert reopened["routes"][0]["objectives"]["length_3d_m"] == 12345.6
    assert json.loads((root / again.json()["id"] / "run_summary.json").read_text(encoding="utf-8"))["evaluation_path"] == "fast_save"
    assert client.delete(f"/api/v1/experiments/{source.name}").status_code == 200
    assert client.get(f"/api/v1/experiments/{case.name}/artifacts/routes.json").json()["routes"][0]["id"] == "route-000290"
    third = save(client, case.name, task, "来源删除后")
    assert third.status_code == 201 and third.json()["solution_count"] == 290


def test_constraint_change_reevaluates(routing_workspace):
    client, root, scene, source, task = routing_workspace
    install_trusted(scene, source, task, [complete_route("route-1", 1)])
    task["no_cross_zones"] = [[[14, 0], [16, 0], [16, 32], [14, 32]]]
    result = save(client, source.name, task)
    assert result.status_code == 201, result.text
    case = root / result.json()["id"]
    route = json.loads((case / "routes.json").read_text(encoding="utf-8"))["routes"][0]
    summary = json.loads((case / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["evaluation_path"] == "reevaluation"
    assert route["objectives"]["length_3d_m"] != 12345.6
    assert route["is_feasible"] is False


def test_landuse_change_reevaluates(routing_workspace):
    client, root, scene, source, task = routing_workspace
    install_trusted(scene, source, task, [complete_route("route-1", 1, pareto=True)])
    landuse = np.full((32, 32), 5, dtype=np.int32)
    np.save(scene / "landuse_1m.npy", landuse)
    path = scene / "data_metadata.json"
    metadata = json.loads(path.read_text(encoding="utf-8"))
    metadata["scene_revision"] = "rev-landuse"
    path.write_text(json.dumps(metadata), encoding="utf-8")
    result = save(client, source.name, task)
    assert result.status_code == 201, result.text
    case = root / result.json()["id"]
    route = json.loads((case / "routes.json").read_text(encoding="utf-8"))["routes"][0]
    summary = json.loads((case / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["evaluation_path"] == "reevaluation"
    assert route["objectives"]["length_3d_m"] != 12345.6
    assert summary["data_version"]["scene_revision"] != "rev-fast"
    assert route["is_feasible"] is False


def test_submitted_workspace_geometry_is_evaluated_and_pending_is_rejected(routing_workspace):
    import csv
    from pyproj import Transformer

    client, root, scene, source, task = routing_workspace
    y, x = np.indices((32, 32)) + 0.5
    np.save(scene / "dem_1m.npy", x + 2 * y - 50)
    moved = {"id": "route-1", "number": 1, "points": [
        {"x": 2, "y": 8, "role": "start"}, {"x": 14, "y": 11, "role": "tower",
        "z": 999, "longitude_deg": 0, "latitude_deg": 0}, {"x": 28, "y": 8, "role": "end"}], "tortuosity_k": 99}
    rejected = client.post("/api/v1/routing-experiments", json={"name": "待评价", "source_experiment_id": source.name,
        "task": task, "routes": [{**moved, "manual_edit_pending_evaluation": True}]})
    assert rejected.status_code == 422 and "重新评价" in rejected.text
    accepted = client.post("/api/v1/routing-experiments", json={"name": "已评价", "source_experiment_id": source.name,
        "task": task, "routes": [moved]})
    assert accepted.status_code == 201, accepted.text
    case = root / accepted.json()["id"]
    saved = client.get(f"/api/v1/experiments/{case.name}/artifacts/routes.json").json()["routes"]
    assert saved == json.loads((case / "routes.json").read_text())["routes"]
    point = saved[0]["points"][1]
    assert (point["x"], point["y"], point["z"], point["role"]) == (14, 11, -14, "tower")
    expected = Transformer.from_crs(32651, 4326, always_xy=True).transform(221014, 3045989)
    assert (point["longitude_deg"], point["latitude_deg"]) == pytest.approx(expected, rel=0, abs=1e-11)
    assert saved[0]["tortuosity_k"] == pytest.approx((np.hypot(12, 3) + np.hypot(14, 3)) / 26, rel=1e-14)
    with (case / "solutions.csv").open() as table:
        assert float(next(csv.DictReader(table))["tortuosity_k"]) == saved[0]["tortuosity_k"]
    assert saved[0]["objectives"]["tower_investment_wan"] == task["mountain_turn_wan"]
    assert saved[0].get("manual_edit_pending_evaluation") is not True
    assert json.loads((source / "routes.json").read_text())["routes"][0]["points"][1]["x"] == 10


def test_save_reprices_a_changed_type_at_identical_coordinates(routing_workspace):
    client, root, scene, source, task = routing_workspace
    original = complete_route("r", 1)
    install_trusted(scene, source, task, [original])
    original["points"][1]["tower_type_override"] = "steel_pipe"
    response = client.post("/api/v1/routing-experiments", json={"name": "钢管塔", "source_experiment_id": source.name,
        "task": task, "routes": [original]})
    assert response.status_code == 201, response.text
    case = root / response.json()["id"]
    route, = json.loads((case / "routes.json").read_text())["routes"]
    assert route["points"][1]["tower_type_override"] == "steel_pipe"
    assert route["objectives"]["tower_investment_wan"] == task["steel_pipe_wan"]
    assert route["tower_costs"][0]["tower_type"] == "steel_pipe"
    response = client.post("/api/v1/routing-experiments", json={"name": "调整钢管塔", "source_experiment_id": case.name,
        "task": {**task, "steel_pipe_wan": 30}, "edited_towers": {"r": [[11, 9]]}})
    assert response.status_code == 201, response.text
    copied, = json.loads((root / response.json()["id"] / "routes.json").read_text())["routes"]
    assert copied["points"][1]["tower_type_override"] == "steel_pipe"
    assert copied["objectives"]["tower_investment_wan"] == 30


def test_edited_geometry_flag_is_rechecked_not_copied(routing_workspace):
    client, root, scene, source, task = routing_workspace
    route = complete_route("route-1", 1)
    route["manual_edit_pending_evaluation"] = True
    route["points"][1]["x"] = 12
    install_trusted(scene, source, task, [route], manifest=False)
    result = save(client, source.name, task)
    assert result.status_code == 201, result.text
    saved = json.loads((root / result.json()["id"] / "routes.json").read_text(encoding="utf-8"))["routes"][0]
    assert saved["points"][1]["x"] == 12
    assert saved["objectives"]["length_3d_m"] != 12345.6
    assert json.loads((root / result.json()["id"] / "run_summary.json").read_text(encoding="utf-8"))["evaluation_path"] == "reevaluation"


def test_untrusted_scene_version_reevaluates(routing_workspace):
    client, root, scene, source, task = routing_workspace
    install_trusted(scene, source, task, [complete_route("route-1", 1, pareto=True)], manifest=False)
    path = scene / "data_metadata.json"
    metadata = json.loads(path.read_text(encoding="utf-8"))
    metadata.pop("scene_revision")
    path.write_text(json.dumps(metadata), encoding="utf-8")
    result = save(client, source.name, task)
    assert result.status_code == 201, result.text
    summary = json.loads((root / result.json()["id"] / "run_summary.json").read_text(encoding="utf-8"))
    route = json.loads((root / result.json()["id"] / "routes.json").read_text(encoding="utf-8"))["routes"][0]
    assert summary["evaluation_path"] == "reevaluation"
    assert route["objectives"]["length_3d_m"] != 12345.6


def test_corrupt_source_is_rejected(routing_workspace):
    client, root, _scene, source, task = routing_workspace
    (source / "routes.json").write_text("{", encoding="utf-8")
    result = save(client, source.name, task)
    assert result.status_code == 422 and "损坏" in result.text
    assert client.get("/api/v1/experiments?cases_only=true").json() == []
    assert not list(root.glob(".saving-*"))


def test_legacy_and_explicit_cases_are_listed(routing_workspace):
    client, root, _, _, _ = routing_workspace
    for name, summary in [("legacy-site", {"algorithm": "workspace_snapshot"}),
                          ("legacy-routing", {"algorithm": "routing_workspace"}),
                          ("future-routing", {"algorithm": "routing_workspace_v2", "is_case": True})]:
        folder = root / name
        folder.mkdir()
        (folder / "run_summary.json").write_text(json.dumps(summary), encoding="utf-8")
        if name == "legacy-site":
            (folder / "workspace_solutions.json").write_text('{}', encoding="utf-8")
    assert {item["id"] for item in client.get("/api/v1/experiments?cases_only=true").json()} == {
        "legacy-site", "legacy-routing", "future-routing"}

def test_refined_case_uses_moved_towers_and_preserves_generation_report(routing_workspace):
    client, root, _, source, task = routing_workspace
    manifest = install_filtered_portfolio(source)
    manifest["terrain_refinement"] = {"seconds": 1}
    (source / "routing_portfolio_manifest.json").write_text(json.dumps(manifest))
    path = source / "routes_all_pareto.json"
    document = json.loads(path.read_text())
    for raw in document["routes"]:
        if raw["id"] in manifest["filtered_route_ids"]:
            points = [dict(p) for p in raw["points"]]
            points[1]["y"] += 1
            raw["terrain_variant"] = {**raw, "points": points, "terrain_refinement": {"moved_towers": 1}}
    path.write_text(json.dumps(document))
    res = save(client, source.name, task)
    assert res.status_code == 201, res.text
    actual = json.loads((root / res.json()["id"] / "routes.json").read_text())["routes"]
    assert [r["id"] for r in actual] == manifest["filtered_route_ids"]
    assert all(r["points"][1]["y"] == 9 and r["is_feasible"] and r["terrain_refinement"]["moved_towers"] == 1 for r in actual)
    assert all(r["terrain_refinement"]["tower_displacements_m"] == [1.] for r in actual)
    viewed = routing_table_artifact(path)
    for raw in viewed["routes"]:
        if raw["id"] in manifest["filtered_route_ids"]:
            assert raw["terrain_variant"]["terrain_refinement"]["tower_displacements_m"] == [1.]
    assert "tower_displacements_m" not in path.read_text()


def test_save_uses_submitted_edits_and_rechecks_objective_identity(routing_workspace):
    client, root, scene, source, task = routing_workspace
    land = np.zeros((32, 32), np.uint8)
    land[9, 31] = 2
    np.save(scene / "landuse_1m.npy", land)
    original = {**complete_route("r", 1), "min_building_clearance_m": 20.6}
    install_trusted(scene, source, task, [original])
    def save_edits(towers, parameters):
        response = client.post("/api/v1/routing-experiments", json={
            "name": "edited", "source_experiment_id": source.name, "task": parameters, "edited_towers": towers})
        assert response.status_code == 201, response.text
        case = root / response.json()["id"]
        return json.loads((case / "routes.json").read_text()), json.loads((case / "run_summary.json").read_text())
    result, info = save_edits({"r": [[10, 9], [18, 9]]}, task)
    row = result["routes"][0]
    assert info["evaluation_path"] == "reevaluation" and row["objectives"]["tower_investment_wan"] == 2 * task["flat_turn_wan"]
    assert [(p["x"], p["y"]) for p in row["points"][1:-1]] == [(10, 9), (18, 9)]
    assert row["min_building_clearance_m"] == pytest.approx(12.6)
    assert row["objectives"]["length_3d_m"] != original["objectives"]["length_3d_m"]
    assert not row.get("manual_edit_pending_evaluation") and "terrain_refinement" not in row
    result, info = save_edits({}, {**task, "building_clearance_target_m": 3})
    assert info["evaluation_path"] == "reevaluation" and info["objective_names"][-1] == "building_clearance_deficit_m"
    assert result["routes"][0]["building_clearance"]["target_m"] == 3
    original["objectives"]["bend_sum_rad"] = .25
    install_trusted(scene, source, task, [original])
    result, info = save_edits({}, task)
    assert info["evaluation_path"] == "reevaluation" and "bend_sum_rad" not in result["routes"][0]["objectives"]


@pytest.mark.parametrize("stored_count", [None, 3])
def test_save_rechecks_legacy_and_inconsistent_crossing_objectives(routing_workspace, stored_count):
    client, root, scene, source, task = routing_workspace
    task.update(existing_power_lines=[{"id": "line", "points": [[14, 7], [14, 9]]}], existing_line_crossing_buffer_m=0)
    route = complete_route("r", 7)
    if stored_count is not None:
        route["objectives"]["existing_line_crossing_count"] = stored_count
    install_trusted(scene, source, task, [route])
    response = save(client, source.name, task)
    assert response.status_code == 201, response.text
    case = root / response.json()["id"]
    summary = json.loads((case / "run_summary.json").read_text())
    row = json.loads((case / "routes.json").read_text())["routes"][0]
    assert summary["evaluation_path"] == "reevaluation"
    assert summary["objective_names"][-1] == "existing_line_crossing_count"
    assert row["number"] == 7 and row["existing_line_crossing_count"] == row["objectives"]["existing_line_crossing_count"] == 1
    assert row["existing_line_crossing_length_m"] == 0


def test_workspace_save_excludes_erased_routes_and_checks_requested_ids(routing_workspace):
    client, root, scene, source, task = routing_workspace
    install_trusted(scene, source, task, [complete_route("first", 1), complete_route("second", 2)])
    body = {"name": "subset", "source_experiment_id": source.name, "task": task}
    for ids in ([], ["unknown"], ["second", "second"]):
        assert client.post("/api/v1/routing-experiments", json={**body, "retained_route_ids": ids}).status_code == 422
    response = client.post("/api/v1/routing-experiments", json={**body, "retained_route_ids": ["second"]})
    assert response.status_code == 201, response.text
    case = root / response.json()["id"]
    routes = json.loads((case / "routes.json").read_text())["routes"]
    assert [(r["id"], r["number"], r["is_pareto"]) for r in routes] == [("second", 2, False)]
    assert json.loads((case / "run_summary.json").read_text())["evaluation_path"] == "fast_save"

def _review_payload(task, version, route):
    return {"data_version": version, "evaluation": task, "routes": [route]}


def test_separate_review_payloads_skip_evaluator(routing_workspace, monkeypatch):
    _client, root, scene, source, task = routing_workspace
    first = complete_route("route-1", 1)
    moved = complete_route("route-2", 2)
    moved["points"][1]["x"] = 14
    moved["objectives"]["length_3d_m"] = 22222.2
    install_trusted(scene, source, task, [first, complete_route("route-2", 2)])
    forbid_reevaluation(monkeypatch)
    version = json.loads((source / "routes.json").read_text(encoding="utf-8"))["data_version"]
    from experiments.save_routing_workspace import save_submitted_routes
    config = RoutingRunConfig.model_validate(task)
    experiment_id, count = save_submitted_routes(root, "两份评价", config, source / "routes.json", [first, moved],
        [_review_payload(task, version, first), _review_payload(task, version, moved)])
    saved = json.loads((root / experiment_id / "routes.json").read_text(encoding="utf-8"))["routes"]
    assert count == 2
    assert saved[1]["objectives"]["length_3d_m"] == 22222.2
    assert saved[1]["points"][1]["x"] == 14
    assert json.loads((root / experiment_id / "run_summary.json").read_text(encoding="utf-8"))["evaluation_path"] == "fast_save"


def test_missing_review_payload_evaluates_only_that_route(routing_workspace, monkeypatch):
    _client, root, scene, source, task = routing_workspace
    first = complete_route("route-1", 1)
    moved = complete_route("route-2", 2)
    moved["points"][1]["x"] = 14
    install_trusted(scene, source, task, [first, complete_route("route-2", 2)])
    version = json.loads((source / "routes.json").read_text(encoding="utf-8"))["data_version"]
    seen = []

    def evaluate(_problem, routes):
        seen.append([route["id"] for route in routes])
        assert set(routes[0]) == {"id", "number", "points"}
        evaluated = [{**complete_route(item["id"], item["number"]), "points": item["points"]} for item in routes]
        evaluated[0]["objectives"]["length_3d_m"] = 1.0
        return evaluated, 0.0

    monkeypatch.setattr("experiments.save_routing_workspace.evaluation_metadata", lambda *_args, **_kwargs: {})
    monkeypatch.setattr("experiments.save_routing_workspace.problem_from_snapshot", lambda *_args, **_kwargs: object())
    monkeypatch.setattr("experiments.save_routing_workspace.evaluate_submitted_routes", evaluate)
    from experiments.save_routing_workspace import save_submitted_routes
    config = RoutingRunConfig.model_validate(task)
    experiment_id, _count = save_submitted_routes(root, "缺一份评价", config, source / "routes.json", [first, moved],
        [_review_payload(task, version, first)])
    saved = json.loads((root / experiment_id / "routes.json").read_text(encoding="utf-8"))["routes"]
    assert seen == [["route-2"]]
    assert saved[0]["objectives"]["length_3d_m"] == 12345.6
    assert saved[1]["objectives"]["length_3d_m"] == 1.0
    assert json.loads((root / experiment_id / "run_summary.json").read_text(encoding="utf-8"))["evaluation_path"] == "reevaluation"


@pytest.mark.parametrize("legacy_review", [False, True])
def test_independent_case_checks_the_source_routes_own_favorite(routing_workspace, legacy_review):
    from experiments.save_routing_workspace import save_submitted_routes

    _, root, scene, source, task = routing_workspace
    favorite_id = "favorite-route:source"
    task["existing_power_lines"] = [{"id": favorite_id, "points": [[10, 2], [10, 20]]}]
    report = complete_route("route-1", 1)
    if not legacy_review:
        report["excluded_favorite_line_id"] = favorite_id
    report["objectives"]["existing_line_crossing_count"] = 0
    original = {**report, "points": [report["points"][0], {**report["points"][1], "x": 8}, report["points"][2]]}
    version = install_trusted(scene, source, task, [original])
    experiment_id, _ = save_submitted_routes(root, "独立案例", RoutingRunConfig.model_validate(task), source / "routes.json",
                                              [report], [_review_payload(task, version, report)])
    saved, = json.loads((root / experiment_id / "routes.json").read_text())["routes"]
    assert not saved["is_feasible"] and saved["existing_line_crossing_count"] == 1
    assert "excluded_favorite_line_id" not in saved


def test_icing_prices_persist_on_save_edit_and_favorite(routing_workspace):
    from config.routing_engineering import ICING_TOWER_TYPES
    from experiments.scene_store import SCENE_ARRAYS
    from experiments.routing_edited_store import check_engineering_version
    from experiments.save_routing_workspace import _complete_route, _same_evaluation

    client, root, scene, source, historical = routing_workspace
    version = install_trusted(scene, source, historical, [complete_route("r", 1)])
    v1 = {**historical, "voltage_kv": 110, "icing_return_period_years": 50}
    table = {kind: [1.25] * 8 for kind in ICING_TOWER_TYPES}
    table["steel_pipe"] = [2.5] * 8

    def published(source_name, config, routes=None):
        request = {"name": "覆冰计价", "source_experiment_id": source_name, "task": config}
        if routes is not None:
            request["routes"] = routes
        response = client.post("/api/v1/routing-experiments", json=request)
        assert response.status_code == 201, response.text
        directory = root / response.json()["id"]
        record, = json.loads((directory / "routes.json").read_text())["routes"]
        return directory, record

    old, original = published(source.name, v1)
    assert original["tower_costs"][0]["investment_wan"] == v1["flat_straight_wan"]
    old_bytes = (old / "routes.json").read_bytes()
    priced, report = published(old.name, {**v1, "icing_cost_multipliers": table})
    assert report["tower_costs"][0]["investment_wan"] == 1.25 * v1["flat_straight_wan"]
    assert report["tower_costs"][0]["icing_cost_multiplier"] == 1.25
    priced_task = RoutingRunConfig.model_validate({**v1, "icing_cost_multipliers": table})
    for field, bad_value in [("icing_cost_multiplier", 99), ("base_wan", 0), ("icing_cost_provisional", None)]:
        corrupted = {**report, "tower_costs": [{**report["tower_costs"][0], field: bad_value}]}
        assert not _complete_route(corrupted, report["objectives"], None, priced_task)
    assert (old / "routes.json").read_bytes() == old_bytes
    old_copy, _ = published(old.name, v1)
    assert "icing_cost_multipliers" not in json.loads((old_copy / "resolved_config.json").read_text())

    # An older client can omit the new table when saving a priced case.
    copy, same = published(priced.name, v1)
    saved_task = json.loads((copy / "resolved_config.json").read_text())
    assert saved_task["icing_cost_multipliers"] == table and same["tower_costs"] == report["tower_costs"]
    assert json.loads((copy / "run_summary.json").read_text())["evaluation_path"] == "fast_save"
    filtered = client.post("/api/v1/filter-cases", json={"name": "已筛选线路", "snapshot": {
        "schema_version": 1, "problem_type": "routing", "scene_name": scene.name, "scene_version": version,
        "captured_at": "2026-12-17T00:00:00Z", "source_experiment_id": copy.name, "scope": {},
        "context": {"frame": json.loads((copy / "routes.json").read_text())["frame"], "task": v1},
        "candidates": [{"id": same["id"], "original_number": same["number"], "metrics": {},
                        "geometry": {"points": same["points"]}, "data": same}],
        "retained_ids": [same["id"]], "stages": [], "display_sort": None,
    }})
    assert filtered.status_code == 201, filtered.text
    filter_case = root / filtered.json()["id"]
    assert json.loads((filter_case / "filter_snapshot.json").read_text())["context"]["task"]["icing_cost_multipliers"] == table
    assert json.loads((filter_case / "resolved_config.json").read_text())["icing_cost_multipliers"] == table
    old_client_copy, old_client_report = published(priced.name, historical)
    assert json.loads((old_client_copy / "resolved_config.json").read_text())["icing_cost_multipliers"] == table
    assert old_client_report["tower_costs"] == same["tower_costs"]
    changed = {**table, "steel_pipe": [2.5 + 1e-10] * 8}
    assert not _same_evaluation(saved_task, RoutingRunConfig.model_validate({**v1, "icing_cost_multipliers": changed}))
    with pytest.raises(ValueError, match="系数"):
        check_engineering_version(priced, {**saved_task, "icing_cost_multipliers": changed})

    # Retain the source schedule when the user overrides a tower type.
    same["points"][1]["tower_type_override"] = "steel_pipe"
    edited, steel = published(copy.name, v1, [same])
    assert steel["tower_costs"][0]["investment_wan"] == 2.5 * v1["steel_pipe_wan"]
    for filename in SCENE_ARRAYS:
        (scene / filename).touch(exist_ok=True)
    snapshot = {"report": steel, "parameters": {"voltage_kv": 110, "icing_cost_multipliers": table}, "data_version": version}
    url = f"/api/v1/scenes/{scene.name}/route-favorites"
    points = [{"lng": pt["longitude_deg"], "lat": pt["latitude_deg"]} for pt in steel["points"]]
    response = client.post(url, json={"points": points, "snapshot": snapshot})
    assert response.status_code == 201, response.text
    favored = client.get(url + "/" + response.json()["id"]).json()["snapshot"]
    assert favored["parameters"]["icing_cost_multipliers"] == table
    assert favored["report"]["tower_costs"][0] == steel["tower_costs"][0]
    snapshot["parameters"]["icing_cost_multipliers"] = {**table, "steel_pipe": [1] * 7}
    assert client.post(url, json={"points": points, "snapshot": snapshot}).status_code == 422

    reply = client.post("/api/v1/jobs", json={"plugin_id": "routing.reevaluate_routes", "config": {
        **historical, "source_experiment_id": edited.name, "expected_edit_revision": 0,
        "expected_revision": version["scene_revision"], "expected_frame_id": version["frame_id"],
        "routes": [{"id": steel["id"], "number": steel["number"], "points": steel["points"]}],
    }})
    assert reply.status_code == 202, reply.text
    assert reply.json()["config"]["icing_cost_multipliers"] == table
    assert reply.json()["config"]["voltage_kv"] == 110
