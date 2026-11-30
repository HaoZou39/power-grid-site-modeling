from dataclasses import asdict, replace
import hashlib
import json

import numpy as np
import pytest

from algorithms.routing.flow_matching.policy import select_flow
from algorithms.routing.search import routing_search
from config.project_config import load_default_config
from config.routing_task import RoutingParameters
from experiments.launch_routing_run import snapshot_routing_scene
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


def test_historical_tasks_default_off_and_reject_incompatible_fm():
    base = load_default_config().routing
    saved = asdict(base)
    saved.pop("flow_matching")
    restored = RoutingParameters.model_validate(saved)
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
    import rasterio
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

    (scene / "satellite.tif").unlink()
    auto = replace(base, flow_matching=replace(base.flow_matching, mode="auto"), devices=["cuda:0"])
    short = task.model_copy(update={"algorithm": RoutingParameters.model_validate(asdict(auto))})
    skipped = snapshot_routing_scene(task.scene_name, tmp_path / "short", flow_task=short)
    plain = snapshot_routing_scene(task.scene_name, tmp_path / "legacy")
    assert "rgb_1m.npy" not in skipped["input_hashes"] and "rgb_1m.npy" not in plain["input_hashes"]


def test_rgb_alignment_cache_reuses_and_invalidates_independent_snapshots(tmp_path, monkeypatch):
    import rasterio
    from experiments import routing_flow_input

    base = load_default_config().routing
    cfg = replace(base, flow_matching=replace(base.flow_matching, mode="on"))
    task, scene = routing_task(tmp_path, monkeypatch, algorithm=asdict(cfg))
    frame = RoutingFrame.from_metadata(json.loads((scene / "data_metadata.json").read_text()))
    rgb = _write_scene_rgb(scene, frame)
    align = routing_flow_input._aligned_rgb
    calls = []

    def record(*args):
        calls.append(args[2])
        return align(*args)

    monkeypatch.setattr(routing_flow_input, "_aligned_rgb", record)
    first, second, third = (tmp_path / name for name in ("first", "second", "third"))
    reports = [{}, {}, {}]
    start = snapshot_routing_scene(task.scene_name, first, flow_task=task, rgb_cache_report=reports[0])
    cached = snapshot_routing_scene(task.scene_name, second, flow_task=task, rgb_cache_report=reports[1])
    assert start["input_hashes"] == cached["input_hashes"]
    name = routing_flow_input.FLOW_RGB
    assert (first / name).stat().st_ino != (second / name).stat().st_ino

    changed = 255 - rgb[..., 0]
    with rasterio.open(scene / "satellite.tif", "r+") as image:
        image.write(changed, 1)
    updated = snapshot_routing_scene(task.scene_name, third, flow_task=task, rgb_cache_report=reports[2])
    assert reports == [{"hit": False}, {"hit": True}, {"hit": False}]
    assert len(calls) == 2
    assert updated["input_hashes"][name] != start["input_hashes"][name]
    np.testing.assert_array_equal(np.load(first / name), rgb)
    np.testing.assert_array_equal(np.load(third / name)[..., 0], changed)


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
    job = service.create_job("routing.nsga2", task.model_dump())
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
