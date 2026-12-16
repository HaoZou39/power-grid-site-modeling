from dataclasses import replace
from io import BytesIO
import json
from zipfile import ZipFile

import numpy as np
import pytest
import shapefile
import torch
from fastapi.testclient import TestClient
from pyproj import CRS

from backend.app.main import create_app
from config.project_config import load_default_config
from config.routing_task import PowerLinePin, RoutingRunConfig
from data_tools.power_lines import voltage_label
from data_tools.scene_coordinates import local_to_projected
from experiments import power_line_catalog as catalog
from experiments.launch_routing_run import problem_from_snapshot
from experiments.save_routing_workspace import save_routing_workspace
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.existing_lines import existing_line_report, overlay_existing_lines, tower_hits_existing_line
from modeling.routing.tensor_evaluator import TensorRouteEvaluator
from modeling.routing.tensor_types import TowerBatch
from modeling.routing.types import EXISTING_LINE_CROSSINGS, Route
from test_routing_context import make_problem
from test_routing_output import routing_task


def archive(frame, features, *, field="power", omit=None):
    blobs = {suffix: BytesIO() for suffix in ("shp", "shx", "dbf")}
    with shapefile.Writer(**blobs, shapeType=shapefile.POLYLINE, encoding="utf-8") as writer:
        writer.field(field, "C", 10)
        writer.field("voltage", "C", 30)
        writer.field("note", "C", 40)
        for power, voltage, parts in features:
            writer.line([[local_to_projected(frame, *point) for point in part] for part in parts])
            writer.record(power, voltage, "原始属性")
    files = {ext: stream.getvalue() for ext, stream in blobs.items()}
    files.update(prj=CRS.from_user_input(frame["crs"]).to_wkt().encode(), cpg=b"UTF-8")
    result = BytesIO()
    with ZipFile(result, "w") as output:
        for ext, data in files.items():
            if ext != omit:
                output.writestr("目录/浙江示例." + ext, data)
    return result.getvalue()


LINE = ("line", "", [[(14, -3), (14, 17)], [(26, 22), (27, 24)]])
CABLE = ("cable", "220000;110000", [[(5, 12), (25, 12)]])
EDGE = ("line", "0", [[(-2, 3), (-2, 28)]])
FAR = ("line", "", [[(300, 300), (320, 310)]])


@pytest.fixture
def source_scene(tmp_path, monkeypatch):
    task, scene = routing_task(tmp_path, monkeypatch, existing_line_crossing_buffer_m=3.)
    metadata_file = scene / "data_metadata.json"
    metadata = json.loads(metadata_file.read_text())
    metadata_file.write_text(json.dumps({**metadata, "scene_revision": "r1"}))
    monkeypatch.setenv("EXPERIMENT_OUTPUT_ROOT", str(tmp_path / "runs"))
    app = create_app("sqlite://:memory:", "", experiment_root=tmp_path / "runs", favorite_db_path=tmp_path / "favorites.sqlite3")
    return TestClient(app), scene, catalog.scene_grid(scene), task


def preview(client, scene, payload, name="浙江测试", dataset_id=None):
    form = {"scene_id": scene.name, "name": name, "reach_m": "3"}
    if dataset_id:
        form["dataset_id"] = dataset_id
    return client.post("/api/v1/power-line-datasets/preview", data=form, files={"file": ("浙江.zip", payload)})


def confirm(client, result):
    assert result.status_code == 200, result.text
    return client.post("/api/v1/power-line-datasets/confirm", json={"token": result.json()["token"]})


def test_openapi_describes_power_line_responses_and_scene_images(source_scene):
    client, *_ = source_scene
    schema = client.get("/openapi.json").json()
    paths = schema["paths"]
    scene = "/api/v1/scenes/{scene_id}"
    catalog = "/api/v1/power-line-datasets"
    shapes = [
        (catalog, "get", {"items"}),
        (catalog + "/preview", "post", {"token", "dataset", "base", "created_at", "counts", "features"}),
        (catalog + "/confirm", "post", {"id", "name", "version", "records", "parts", "types", "source_crs", "unknown_voltage", "filename"}),
        (scene + "/power-lines", "get", {"status", "sources", "selected", "pin", "exclusion_revision",
                                         "active_exclusions", "stale_exclusions", "features"}),
        (scene + "/power-line-exclusions/preview", "post", {"features"}),
        (scene + "/power-line-exclusions", "post", {"changed"}),
    ]
    for path, method, required in shapes:
        response = paths[path][method]["responses"]["200"]["content"]["application/json"]["schema"]
        model = schema["components"]["schemas"][response["$ref"].split("/")[-1]]
        assert set(model["required"]) == required
    for path, method in [
        ("/landuse-overlay/{layer}", "get"), ("/obstacle-overlay", "get"),
        ("/cad-files/preview/{token}.png", "get"), ("/data-import/preview/{token}/farmland.png", "get"),
        ("/construction-feasibility-overlay", "post"),
    ]:
        content = paths[scene + path][method]["responses"]["200"]["content"]
        assert content == {"image/png": {"schema": {"type": "string", "format": "binary"}}}


def test_parallel_clearance_loads_an_overhead_line_outside_the_map(source_scene):
    client, scene, frame, task = source_scene
    outside = ("line", "", [[(-6, 3), (-6, 28)]])
    assert confirm(client, preview(client, scene, archive(frame, [outside]))).status_code == 200
    metadata = json.loads((scene / "data_metadata.json").read_text())
    for gap, active in [(4., False), (10., True)]:
        bound = catalog.bind_task(scene, task.model_copy(update={"parallel_line_clearance_m": gap}))
        snapshot = {**metadata, **catalog.snapshot_for_task(scene, bound, metadata)}
        p = problem_from_snapshot(scene, bound, snapshot)
        assert bool(p.existing_lines) == active
        assert p.span_hit(np.array([2., 4.]), np.array([2., 27.])) == active


def test_import_preview_types_versions_and_invalid_inputs(source_scene):
    client, scene, frame, task = source_scene
    url = f"/api/v1/scenes/{scene.name}/power-lines"
    def layer(reach=3):
        return client.get(url, params={"reach_m": reach}).json()
    assert layer()["status"] == "empty_catalog"
    data = archive(frame, [LINE, EDGE, FAR, CABLE, ("other", "", [[(0, 0), (2, 2)]])])
    result = preview(client, scene, data)
    report = result.json()
    assert report["dataset"]["records"] == 5 and report["dataset"]["parts"] == 6
    assert report["counts"] == {"line_count": 2, "inside_count": 1, "cable_count": 1}
    assert report["dataset"]["unknown_voltage"] == 4
    assert layer()["status"] == "empty_catalog"
    assert confirm(client, result).status_code == confirm(client, result).status_code == 200
    source = report["dataset"]
    assert sum(s["line_count"] for s in layer(0)["sources"]) == 1
    features = layer()["features"]["features"]
    assert any(f["properties"]["kind"] == "edge" for f in features)
    assert any(f["properties"]["voltage_label"] == "220 / 110 kV" and
               f["properties"]["attributes"]["note"] == "原始属性" for f in features)
    for bad in [archive(frame, [LINE], omit="shx"), archive(frame, [LINE], field="wrong"), b"not a zip"]:
        assert preview(client, scene, bad, dataset_id=source["id"]).status_code in (400, 422)
    assert layer()["selected"] == source["id"]
    first = preview(client, scene, archive(frame, [CABLE]), dataset_id=source["id"])
    stale = preview(client, scene, archive(frame, [FAR]), dataset_id=source["id"])
    assert confirm(client, first).status_code == 200 and layer()["status"] == "cable_only"
    conflict = confirm(client, stale)
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "power_line_source_changed"
    assert layer()["pin"]["line_source"] is None
    assert confirm(client, preview(client, scene, archive(frame, [FAR]), dataset_id=source["id"])).status_code == 200
    assert layer()["status"] == "no_hits"


def test_latest_published_overhead_source_applies_to_maps_and_jobs(source_scene):
    client, scene, frame, task = source_scene
    url = f"/api/v1/scenes/{scene.name}/power-lines"
    def layer():
        response = client.get(url, params={"reach_m": 3})
        assert response.status_code == 200, response.text
        return response.json()

    first_preview = preview(client, scene, archive(frame, [LINE]), name="省")
    province = confirm(client, first_preview).json()
    revision = preview(client, scene, archive(frame, [LINE, EDGE]), dataset_id=province["id"])
    city = confirm(client, preview(client, scene, archive(frame, [EDGE]), name="市")).json()
    cable = confirm(client, preview(client, scene, archive(frame, [CABLE]), name="电缆")).json()
    confirm(client, preview(client, scene, archive(frame, [FAR]), name="外地")).raise_for_status()

    # Existing scenes may still have a manual preference saved by an older release.
    (scene / "power_line_source.json").write_text(json.dumps({"id": province["id"]}))
    next_scene = scene.parent / "新场景"
    next_scene.mkdir()
    (next_scene / "data_metadata.json").write_bytes((scene / "data_metadata.json").read_bytes())
    confirm(client, first_preview).raise_for_status()
    active = layer()
    assert active["status"] == "ready" and active["selected"] == city["id"]
    assert {f["properties"]["id"] for f in active["features"]["features"]} == {city["id"], cable["id"]}
    assert catalog.scene_sources(next_scene, frame, 3)["pin"] == active["pin"]

    updated = confirm(client, revision).json()
    latest = layer()
    assert latest["selected"] == province["id"]
    assert latest["pin"]["versions"] == {province["id"]: updated["version"], cable["id"]: cable["version"]}
    assert {f["properties"]["version"] for f in latest["features"]["features"]} == {updated["version"], cable["version"]}
    assert catalog.scene_sources(next_scene, frame, 3)["pin"] == latest["pin"]
    raw_task = {**task.model_dump(exclude_unset=True), "voltage_kv": 110, "icing_return_period_years": 30, "shared_power_lines": active["pin"]}
    wrong_grid = {**raw_task, "shared_power_lines": {**active["pin"], "frame_id": "0" * 64}}
    rejected = client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2", "config": wrong_grid})
    assert rejected.status_code == 409 and "网格" in rejected.text
    assert rejected.json()["detail"]["code"] == "power_line_source_changed"
    job = client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2", "config": raw_task})
    assert job.status_code == 202, job.text
    assert job.json()["config"]["shared_power_lines"] == latest["pin"]
    confirm(client, preview(client, scene, archive(frame, [FAR]), dataset_id=province["id"])).raise_for_status()
    assert layer()["pin"] == active["pin"]


def test_legacy_catalog_without_publication_order(source_scene):
    client, scene, frame, _ = source_scene
    province = confirm(client, preview(client, scene, archive(frame, [LINE]), name="省")).json()
    city = confirm(client, preview(client, scene, archive(frame, [EDGE]), name="市")).json()
    path = scene.parent / catalog.LIBRARY / "catalog.json"
    entries = json.loads(path.read_text())
    for item in entries.values():
        item.pop("publication_order", None)
    path.write_text(json.dumps(entries))
    assert catalog.current_pin(scene, 3)["line_source"] == city["id"]
    updated = confirm(client, preview(client, scene, archive(frame, [LINE, EDGE]), dataset_id=province["id"])).json()
    assert catalog.current_pin(scene, 3)["versions"] == {province["id"]: updated["version"]}


def test_queued_task_replays_old_snapshot_and_ordinary_save_uses_current_version(source_scene, tmp_path):
    client, scene, frame, task = source_scene
    old = confirm(client, preview(client, scene, archive(frame, [LINE]))).json()
    created = client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2", "config": {**task.model_dump(exclude_unset=True), "voltage_kv": 110, "icing_return_period_years": 30}}).json()
    task = RoutingRunConfig.model_validate(created["config"]).model_copy(update={"shared_power_lines": None})
    pin = PowerLinePin.model_validate(created["config"]["shared_power_lines"])
    assert pin.versions[old["id"]] == old["version"]
    newer = confirm(client, preview(client, scene, archive(frame, [CABLE]), dataset_id=old["id"])).json()
    job = client.app.state.job_service.execute_job(created["job_id"])
    assert job.status.value == "succeeded", job.error
    runs = tmp_path / "runs"
    out = runs / task.experiment_name
    def read(where, name):
        return json.loads((where / name).read_text(encoding="utf-8"))
    metadata = read(out, "data_metadata.json")
    problem = problem_from_snapshot(out / "scene_snapshot", task.model_copy(update={"shared_power_lines": pin}), metadata)
    assert len(problem.existing_lines) == 1
    old_routes = read(out, "routes.json")
    assert EXISTING_LINE_CROSSINGS in old_routes["objective_names"]
    assert read(out, "resolved_config.json")["shared_power_layer"]["selected"] == old["id"]
    markers = [m for row in old_routes["routes"] for m in row["existing_line_crossings"]]
    assert markers and all(m["dataset_id"] == old["id"] and m["record_id"] == 1 for m in markers)
    historical_task = task.model_copy(update={"shared_power_lines": pin})
    submitted = [{**r, "number": i} for i, r in enumerate(old_routes["routes"], start=1)]
    wrong_grid = {**historical_task.model_dump(exclude_unset=True), "shared_power_lines": {**pin.model_dump(), "frame_id": "0" * 64}}
    conflict = client.post("/api/v1/routing-experiments", json={"name": "过期网格", "source_experiment_id": out.name,
                           "task": wrong_grid, "routes": submitted})
    assert conflict.status_code == 409 and conflict.json()["detail"]["code"] == "power_line_source_changed"
    copied = client.post("/api/v1/routing-experiments", json={"name": "从旧页面另存", "source_experiment_id": out.name,
                         "task": historical_task.model_dump(exclude_unset=True), "routes": submitted})
    assert copied.status_code == 201, copied.text
    latest_copy = runs / copied.json()["id"]
    assert read(latest_copy, "resolved_config.json")["shared_power_lines"]["versions"] == {old["id"]: newer["version"]}
    assert EXISTING_LINE_CROSSINGS not in read(latest_copy, "routes.json")["objective_names"]
    key, _ = save_routing_workspace(runs, "另存复核", historical_task, out / "routes.json")
    saved = read(runs / key, "resolved_config.json")
    assert saved["shared_power_layer"]["status"] == "cable_only"
    assert saved["shared_power_lines"]["versions"][old["id"]] == newer["version"]
    assert EXISTING_LINE_CROSSINGS not in read(runs / key, "run_summary.json")["objective_names"]
    assert read(runs / key, "run_summary.json")["evaluation_path"] == "reevaluation"
    copy, _ = save_routing_workspace(runs, "复用", task, runs / key / "routes.json")
    assert read(runs / copy, "run_summary.json")["evaluation_path"] == "fast_save"
    assert read(runs / copy, "resolved_config.json")["shared_power_layer"] == saved["shared_power_layer"]
    assert metadata["shared_power_sha256"] == read(out / "scene_snapshot", "data_metadata.json")["shared_power_sha256"]


def test_review_job_pins_imported_lines_and_reports_all_five_objectives(source_scene):
    from experiments.scene_version import scene_data_version
    from modeling.routing.types import BUILDING_DEFICIT, routing_objective_names

    client, scene, frame, task = source_scene
    dataset = confirm(client, preview(client, scene, archive(frame, [LINE]))).json()
    version = scene_data_version(scene)
    geometry = {"id": "edited", "number": 7, "points": [
        {"x": x, "y": 8, "role": role} for x, role in [(2, "start"), (10, "tower"), (28, "end")]]}
    config = {**task.model_dump(exclude_unset=True), "building_clearance_target_m": 12.,
              "routes": [geometry], "expected_revision": version["scene_revision"], "expected_frame_id": version["frame_id"]}
    def submit(settings):
        return client.post("/api/v1/jobs", json={"plugin_id": "routing.reevaluate_routes", "config": settings})
    queued = submit({**config, "shared_power_lines": None})
    assert queued.status_code == 202, queued.text
    job = queued.json()
    assert job["config"]["shared_power_lines"]["versions"][dataset["id"]] == dataset["version"]
    client.app.state.job_service.execute_job(job["job_id"])
    result = client.get("/api/v1/jobs/" + job["job_id"]).json()
    assert result["status"] == "succeeded", result["error"]
    data = result["result"]["data"]
    assert data["objective_names"] == list(routing_objective_names(12., True))
    report, = data["routes"]
    assert data["shared_power_layer"]["selected"] == dataset["id"]
    assert report["objectives"][BUILDING_DEFICIT] == 0
    assert report["existing_line_crossing_count"] == report["objectives"][EXISTING_LINE_CROSSINGS] == 1
    assert report["existing_line_crossings"][0]["dataset_id"] == dataset["id"]
    assert [(p["x"], p["y"]) for p in report["points"]] == [(2, 8), (10, 8), (28, 8)]


def geometry_record(parts):
    return {"record_id": 11, "dataset_id": "province", "version": "original", "name": "验证源",
            "parts": [{"points": part, "number": i + 1} for i, part in enumerate(parts)]}


@pytest.mark.parametrize("half_width", [0, 3.])
@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_multipart_edges_and_evaluation_backends(half_width, device):
    if device != "cpu" and not torch.cuda.is_available():
        pytest.skip("CUDA unavailable")
    base = make_problem(start=(2, 8), end=(28, 8))
    # Both parts meet the same route at the same endpoint.
    parts = [[(14, 0), (14, 8)], [(14, 8), (14, 32)]]
    record = geometry_record(parts)
    model = overlay_existing_lines(base, [], half_width, imported=[record])
    manual = overlay_existing_lines(base, [{"id": "hand", "points": [(14, 0), (14, 8), (14, 32)]}], half_width)
    routes = [Route(np.empty((0, 2))), Route(np.array([[14., 8.]]))]
    reference = RouteEvaluator(model)
    cpu = CompiledRouteEvaluator(model)
    oracle = RouteEvaluator(manual)
    for route in routes:
        a = reference.evaluate(route)
        b = oracle.evaluate(route)
        assert a.violations == b.violations and a.objectives[-1] == 1
        np.testing.assert_allclose(a.objectives, b.objectives)
        np.testing.assert_allclose(cpu.evaluate(route).objectives, b.objectives)
    tensor = TensorRouteEvaluator(model, replace(load_default_config().routing, devices=[device]))
    try:
        batch = TowerBatch.from_routes(routes, device=torch.device(device))
        result = tensor.evaluate_tensors(batch)
        np.testing.assert_allclose(result.objectives.cpu().numpy(), [oracle.evaluate(r).objectives for r in routes])
    finally:
        tensor.close()
    report = existing_line_report(model, routes[0].points(base.start, base.end), [0., 0.])
    assert report["existing_line_crossings"][0]["record_id"] == 11
    edge = overlay_existing_lines(base, [], half_width, imported=[geometry_record([[(-.2, 0), (-.2, 32)]])])
    assert tower_hits_existing_line((.1, 10), edge)
    assert not tower_hits_existing_line((5, 10), edge)
    path = np.array([[1., 2.], [1., 24.]])
    metrics = existing_line_report(edge, path, [0., 0.])
    assert metrics["existing_line_crossing_count"] == 0
    assert metrics["existing_line_crossing_length_m"] == (22. if half_width else 0.)
    assert not base.crossing_mask.any()


def test_disconnected_parts_and_coincident_source_records():
    base = make_problem(start=(2, 8), end=(28, 8))
    record = geometry_record([[(8, 1), (8, 4)], [(16, 15), (16, 25)]])
    gap = overlay_existing_lines(base, [], 0, imported=[record])
    points = [base.start, base.end]
    assert existing_line_report(gap, points, [0., 0.])["existing_line_crossings"] == []
    record["parts"] = [{"number": i, "points": [(x, 1), (x, 25)]} for i, x in enumerate([8, 16], 1)]
    model = overlay_existing_lines(base, [], 0, imported=[record, {**record, "record_id": 12}])
    locations = existing_line_report(model, points, [0., 0.])["existing_line_crossings"]
    assert sorted((m["record_id"], m["x"]) for m in locations) == [(11, 8.), (11, 16.), (12, 8.), (12, 16.)]
    assert CompiledRouteEvaluator(model).evaluate(Route(np.empty((0, 2)))).objectives[-1] == 4


def test_rejects_changed_grid_and_damaged_run_snapshot(source_scene):
    client, scene, frame, task = source_scene
    confirm(client, preview(client, scene, archive(frame, [LINE])))
    bound = catalog.bind_task(scene, task)
    metadata = json.loads((scene / "data_metadata.json").read_text())
    new_grid = {**frame, "width": frame["width"] + 1}
    with pytest.raises(ValueError, match="网格"):
        catalog.extract_snapshot(scene.parent, new_grid, bound.shared_power_lines, 3)
    metadata.update(catalog.snapshot_for_task(scene, bound, metadata))
    metadata["shared_power_snapshot"]["records"].clear()
    with pytest.raises(ValueError, match="快照"):
        catalog.snapshot_records(metadata, bound)


def test_display_keeps_multivalue_voltage():
    assert voltage_label("500000;220000") == "500 / 220 kV"
    assert voltage_label("") == voltage_label("0") == "未知"
