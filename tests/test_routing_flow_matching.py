from dataclasses import asdict, replace
import hashlib
import json
import os

import numpy as np
import pytest
import rasterio
from pydantic import ValidationError

from algorithms.routing.flow_matching.policy import select_flow
from algorithms.routing.search import routing_search
from config.project_config import load_default_config
from config.routing_task import RoutingParameters
from experiments.launch_routing_run import snapshot_routing_scene
from experiments.validate_routing import _verify_snapshot_inputs
from modeling.routing.types import RoutingFrame
from test_pilot_tensor_driver import full_config, routed_problem
from test_routing_output import routing_task


@pytest.mark.parametrize("mode,device,at_threshold,selected,reason", [
    ("auto", "cuda:0", False, "existing", "below_length_threshold"),
    ("auto", "cuda:0", True, "fm_steer", "length_threshold_met"),
    ("auto", "cpu", True, "existing", "cuda_required_for_auto"),
    ("on", "cpu", False, "fm_steer", "manual"),
])
def test_flow_length_policy(mode, device, at_threshold, selected, reason):
    base = load_default_config().routing
    profile = replace(base.flow_matching, mode=mode)
    config = replace(base, flow_matching=profile, devices=[device])
    distance = profile.min_length_m - int(not at_threshold)
    choice = select_flow(config, [0.0, 0.0], [distance, 0.0])
    assert (choice.selected, choice.reason, choice.endpoint_distance_m) == (selected, reason, distance)


@pytest.mark.parametrize("device,pinned,reason", [
    ("cuda:0", True, "pending_cluster_conflict"),
    ("cuda:0", False, "below_length_threshold"),
    ("cpu", True, "cuda_required_for_auto"),
])
def test_short_auto_only_prepares_fm_for_cuda_and_bound_clusters(device, pinned, reason):
    base = load_default_config().routing
    config = replace(base, flow_matching=replace(base.flow_matching, mode="auto"), devices=[device])
    selection = select_flow(config, [0, 0], [100, 0], has_building_clusters=pinned)
    assert selection.reason == reason
    assert selection.enabled == (reason == "pending_cluster_conflict")


def test_historical_tasks_default_off_and_reject_incompatible_fm():
    base = load_default_config().routing
    saved = asdict(base)
    saved.pop("flow_matching")
    restored = RoutingParameters.model_validate(saved)
    with pytest.raises(ValidationError, match="unknown routing.flow_matching fields.*min_lenght_m"):
        RoutingParameters.model_validate({"flow_matching": {"min_lenght_m": 10}})
    assert restored.flow_matching == base.flow_matching
    assert restored.flow_matching.mode == "off"
    assert select_flow(base, [0.0, 0.0], [base.flow_matching.min_length_m, 0.0]) is None
    with pytest.raises(ValueError, match="FM-Steer.*PILOT"):
        replace(base, search_strategy="standard", flow_matching=replace(base.flow_matching, mode="on"))
    with pytest.raises(ValueError, match="FM-Steer.*tensor"):
        replace(base, evolution_backend="numpy", evaluation_backend="compiled_cpu",
                flow_matching=replace(base.flow_matching, mode="auto"))


def test_automatic_cpu_fallback_keeps_existing_search_and_archive():
    problem = routed_problem()
    config = full_config(["cpu"], generations=1)
    baseline = routing_search(problem, config)
    auto = replace(config, flow_matching=replace(config.flow_matching, mode="auto", min_length_m=1.0))
    result = routing_search(problem, auto)
    assert result.execution["flow_matching"]["reason"] == "cuda_required_for_auto"
    assert result.execution["flow_matching"]["selected"] == "existing"
    assert result.execution["phase_evaluations"] == baseline.execution["phase_evaluations"]
    assert result.pareto_indices == baseline.pareto_indices
    assert [route.towers.tobytes() for route in result.routes] == [route.towers.tobytes() for route in baseline.routes]


def _write_scene_rgb(scene, frame):
    from rasterio.transform import Affine

    rows, columns = np.indices((frame.height, frame.width), dtype=np.uint8)
    rgb = np.stack((rows, columns, rows + columns), axis=-1)
    reference = scene / "satellite.tif"
    with rasterio.open(reference, "w", driver="GTiff", height=frame.height, width=frame.width,
                       count=3, dtype="uint8", crs=frame.crs, transform=Affine(*frame.transform)) as dataset:
        dataset.write(np.moveaxis(rgb, -1, 0))
    (scene / "scene.json").write_text(json.dumps({"source_files": {"reference_geotiff_path": str(reference)}}))
    return rgb


def test_only_selected_flow_snapshots_aligned_rgb(tmp_path, monkeypatch):
    base = load_default_config().routing
    manual = replace(base, flow_matching=replace(base.flow_matching, mode="on"))
    task, scene = routing_task(tmp_path, monkeypatch, algorithm=asdict(manual))
    frame = RoutingFrame.from_metadata(json.loads((scene / "data_metadata.json").read_text()))
    rgb = _write_scene_rgb(scene, frame)
    destination = tmp_path / "manual"
    meta = snapshot_routing_scene(task.scene_name, destination, flow_task=task)
    snapshot = destination / "rgb_1m.npy"
    np.testing.assert_array_equal(np.load(snapshot), rgb)
    assert meta["input_hashes"][snapshot.name] == hashlib.sha256(snapshot.read_bytes()).hexdigest()

    from config.routing_task import BuildingClusterPin, BuildingClusterZone
    pin = BuildingClusterPin(digest="a" * 64, source={}, parameters={}, zones=[
        BuildingClusterZone(id="a" * 16, rings=[[(1, 1), (4, 1), (4, 4), (1, 4)]],
                            area_m2=9, patches=2, coverage=1.)])
    short_config = replace(manual, devices=["cuda:0"], flow_matching=replace(manual.flow_matching, mode="auto"))
    short_task = task.model_copy(update={"algorithm": RoutingParameters.model_validate(asdict(short_config)),
                                         "building_cluster_zones": pin})
    short_meta = snapshot_routing_scene(task.scene_name, tmp_path / "clusters", flow_task=short_task)
    assert short_meta["input_hashes"][snapshot.name] == meta["input_hashes"][snapshot.name]

    _verify_snapshot_inputs(scene, destination, meta["input_hashes"], task)
    with rasterio.open(scene / "satellite.tif", "r+") as image:
        image.write(255 - image.read(1), 1)
    with pytest.raises(AssertionError, match="routing input hash mismatch"):
        _verify_snapshot_inputs(scene, destination, meta["input_hashes"], task)

    (scene / "satellite.tif").unlink()
    auto = replace(base, flow_matching=replace(base.flow_matching, mode="auto"), devices=["cuda:0"])
    short = task.model_copy(update={"algorithm": RoutingParameters.model_validate(asdict(auto))})
    skipped = snapshot_routing_scene(task.scene_name, tmp_path / "short", flow_task=short)
    plain = snapshot_routing_scene(task.scene_name, tmp_path / "legacy")
    assert "rgb_1m.npy" not in skipped["input_hashes"] and "rgb_1m.npy" not in plain["input_hashes"]


def test_rgb_cache_checks_contents_and_keeps_snapshots_independent(tmp_path, monkeypatch):
    from experiments import routing_flow_input as flow

    base = load_default_config().routing
    task, scene = routing_task(tmp_path, monkeypatch, algorithm=asdict(
        replace(base, flow_matching=replace(base.flow_matching, mode="on"))))
    frame = RoutingFrame.from_metadata(json.loads((scene / "data_metadata.json").read_text()))
    original = _write_scene_rgb(scene, frame)
    aligned = flow._write_aligned_rgb
    builds = []

    def count(image, frame, target):
        builds.append(target)
        aligned(image, frame, target)

    reports = []

    def snapshot(name):
        directory = tmp_path / name
        report = {}
        snapshot_routing_scene(task.scene_name, directory, flow_task=task, rgb_cache_report=report)
        reports.append(report["hit"])
        return directory / flow.FLOW_RGB

    monkeypatch.setattr(flow, "_write_aligned_rgb", count)
    first, second = snapshot("first"), snapshot("second")
    assert builds == [first] and not first.samefile(second)
    cache = scene / ".routing_rgb_cache"
    cached, = cache.glob("*.npy")
    assert not cached.samefile(first)
    # Simulate silent corruption with the same inode, size and modification time.
    stat = cached.stat()
    with cached.open("r+b") as stream:
        stream.seek(-1, os.SEEK_END)
        value = stream.read(1)[0]
        stream.seek(-1, os.SEEK_END)
        stream.write(bytes([value ^ 255]))
    os.utime(cached, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    recovered = snapshot("recovered")
    assert reports == [False, True, False]
    assert builds == [first, recovered]
    assert recovered.read_bytes() == second.read_bytes() == first.read_bytes()
    with rasterio.open(scene / "satellite.tif", "r+") as dataset:
        dataset.write(255 - dataset.read(1), 1)
    changed = snapshot("changed")
    assert builds == [first, recovered, changed] and len(list(cache.glob("*.npy"))) == 1
    np.testing.assert_array_equal(np.load(changed)[:, :, 0], 255 - original[:, :, 0])
    np.testing.assert_array_equal(np.load(first), original)

    source = scene / "satellite.tif"
    with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=False), rasterio.open(source, "r+") as image:
        image.write_mask(np.full((frame.height, frame.width), 255, dtype=np.uint8))
    with_mask = snapshot("with-mask")
    tif_bytes = source.read_bytes()
    with rasterio.open(scene / "satellite.tif.msk", "r+") as mask:
        mask.write(np.zeros((frame.height, frame.width), dtype=np.uint8), 1)
    updated = snapshot("updated-mask")
    assert source.read_bytes() == tif_bytes and builds[-2:] == [with_mask, updated]
    metadata = json.loads((updated.parent / "data_metadata.json").read_text())
    _verify_snapshot_inputs(scene, updated.parent, metadata["input_hashes"], task)


def test_source_replacement_during_rgb_alignment_rejects_snapshot(tmp_path, monkeypatch):
    from experiments import routing_flow_input as flow

    base = load_default_config().routing
    task, scene = routing_task(tmp_path, monkeypatch, algorithm=asdict(
        replace(base, flow_matching=replace(base.flow_matching, mode="on"))))
    frame = RoutingFrame.from_metadata(json.loads((scene / "data_metadata.json").read_text()))
    _write_scene_rgb(scene, frame)
    align = flow._write_aligned_rgb

    def replace_after_alignment(image, frame, target):
        align(image, frame, target)
        source = scene / "satellite.tif"
        replacement = tmp_path / "replacement.tif"
        replacement.write_bytes(source.read_bytes())
        with rasterio.open(replacement, "r+") as dataset:
            dataset.write(255 - dataset.read(1), 1)
        replacement.replace(source)

    monkeypatch.setattr(flow, "_write_aligned_rgb", replace_after_alignment)
    with pytest.raises(RuntimeError, match="imagery changed"):
        snapshot_routing_scene(task.scene_name, tmp_path / "snapshot", flow_task=task)
    assert not (tmp_path / "snapshot" / "data_metadata.json").exists()
    assert not list((scene / ".routing_rgb_cache").glob("*.npy"))


@pytest.mark.parametrize("device", ["cpu", "cuda"])
def test_tiled_fm_matches_dense_sampler_interior_boundaries_and_gradients(device):
    import torch
    from types import SimpleNamespace
    from algorithms.routing.flow_matching.scene import FlowScene
    from algorithms.routing.flow_matching.tiles import TiledFlowScene

    if device == "cuda" and not torch.cuda.is_available():
        pytest.skip("CUDA is unavailable")
    rng = np.random.default_rng(17)
    shape = (1130, 1278)
    rgb = rng.integers(0, 256, (*shape, 3), dtype=np.uint8)
    problem = SimpleNamespace(dem=rng.uniform(120, 410, shape).astype(np.float32),
                              no_tower_zones=(), no_cross_zones=(),
                              blocked_distance=rng.uniform(0, 30, shape).astype(np.float32),
                              crossing_mask=rng.random(shape) < .23, tower_blocked=rng.random(shape) < .3,
                              road_control=rng.random(shape) < .2)
    dense = FlowScene(problem, rgb, torch.device(device), 2048)
    tiled = TiledFlowScene(problem, rgb, torch.device(device), 2048)
    xy = [[1019.9, 1080.345], [1020.567, 1020.125], [1041.736, 843.11],
          [220.119, 400.832], [27.7539, 0.642], [-1., 1131.], [1278., -3.]]
    points = [torch.tensor([xy], dtype=torch.float32, device=device, requires_grad=True) for _ in range(2)]
    fields = [scene.sample_world_points(pts) for scene, pts in zip((dense, tiled), points)]
    exact = device == "cuda"
    for expected, current in zip(*fields):
        torch.testing.assert_close(current, expected, atol=0 if exact else 5e-4, rtol=0)
    for values in fields:
        sum(component.sum() for component in values).backward()
    torch.testing.assert_close(points[1].grad, points[0].grad, atol=0 if exact else 8e-4, rtol=0)
    torch.testing.assert_close(tiled.sample_crossing_prob(points[0][0]), dense.sample_crossing_prob(points[0][0]),
                               atol=0 if exact else 2e-5, rtol=0)

    a = torch.tensor([[950., 942.], [3., 140.], [1150., 1060.]], device=device)
    b = torch.tensor([[1100., 1024.], [127., 20.], [1240., 1125.]], device=device)
    expected = dense.extract_patches(a, b, 200.)
    actual = tiled.extract_patches(a, b, 200.)
    torch.testing.assert_close(actual[:, [4, 6, 7]], expected[:, [4, 6, 7]], atol=0, rtol=0)
    torch.testing.assert_close(actual, expected, atol=0 if exact else 8e-5, rtol=0)


def test_frozen_fm_runs_via_registered_cpu_job_and_publishes(tmp_path, monkeypatch):
    import torch

    from backend.app.application.registry import build_registry
    from backend.app.application.service import JobService
    from backend.app.infrastructure.queue import InMemoryTaskQueue
    from backend.app.infrastructure.repository import SQLiteJobRepository

    base = load_default_config().routing
    profile = replace(base.flow_matching, mode="on", n_targets=2)
    pilot = replace(base.pilot, enabled_mechanisms=["astar", "population_dedup"])
    config = replace(base, pilot=pilot, flow_matching=profile, popsize=8, max_generations=1,
                     reference_count=2, navigation_step_m=40, evaluation_batch_size=8, devices=["cpu"])
    frame = RoutingFrame("EPSG:32651", (1, 0, 221000, 0, -1, 3046000), 448, 448)
    start, end = (dict(zip(("lng", "lat"), frame.to_wgs84(point))) for point in ([136, 224], [312, 224]))
    task, scene = routing_task(tmp_path, monkeypatch, algorithm=asdict(config), start=start, end=end, max_span_m=75.0)
    shape = (frame.height, frame.width)
    np.save(scene / "dem_1m.npy", np.zeros(shape))
    np.save(scene / "landuse_1m.npy", np.zeros(shape, dtype=np.int32))
    (scene / "data_metadata.json").write_text(json.dumps({"dem": {
        "reference_crs": frame.crs, "target_transform": frame.transform, "shape": shape,
    }}))
    _write_scene_rgb(scene, frame)
    output = tmp_path / "runs"
    monkeypatch.setenv("EXPERIMENT_OUTPUT_ROOT", str(output))
    service = JobService(SQLiteJobRepository(":memory:"), InMemoryTaskQueue(), build_registry())
    job = service.create_job("routing.nsga2", {**task.model_dump(), "voltage_kv": 110, "icing_return_period_years": 30})
    threads = torch.get_num_threads()
    try:
        torch.set_num_threads(1)
        executed = service.execute_job(job.id)
    finally:
        torch.set_num_threads(threads)
    assert executed.status.value == "succeeded", executed.error
    directory = output / task.experiment_name
    summary = json.loads((directory / "run_summary.json").read_text())
    execution = summary["execution_details"]
    assert execution["flow_matching"]["selected"] == "fm_steer"
    assert execution["flow_matching"]["reason"] == "manual"
    assert execution["phase_evaluations"]["fm_rewrite"] > 0
    assert summary["generation_count"] == config.max_generations
    routes = json.loads((directory / "routes_all_pareto.json").read_text())["routes"]
    assert routes and all(route["is_feasible"] and route["is_pareto"] for route in routes)


@pytest.mark.parametrize("simple", [True, False])
def test_short_auto_unreached_cluster_preserves_original_search(simple):
    import torch
    from shapely.geometry import box

    if not torch.cuda.is_available():
        pytest.skip("CUDA required for automatic Flow Matching")
    zone = box(23, 0, 23.2, .2)
    problem = replace(routed_problem(), no_tower_zones=(zone,), no_cross_zones=(zone,), building_cluster_zones=(zone,))
    config = full_config(["cuda:0"], generations=2)
    if simple:
        config = replace(config, pilot=replace(config.pilot, enabled_mechanisms=["astar", "rrt"]))
    legacy = routing_search(problem, config)
    auto = replace(config, flow_matching=replace(config.flow_matching, mode="auto"))
    current = routing_search(problem, auto, flow_rgb=np.zeros((*problem.dem.shape, 3), dtype=np.uint8))
    decision = current.execution["flow_matching"]
    assert decision["selected"] == "existing" and decision["reason"] == "no_cluster_conflict"
    assert not decision["model_loaded"]
    assert current.execution["phase_evaluations"] == legacy.execution["phase_evaluations"]
    assert current.pareto_indices == legacy.pareto_indices
    assert [r.towers.tobytes() for r in current.routes] == [r.towers.tobytes() for r in legacy.routes]
