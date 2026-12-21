import json
import shutil
import threading

import numpy as np
import pytest
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import Route
from experiments.launch_routing_run import problem_from_snapshot, snapshot_routing_scene
from experiments.routing_context_cache import RoutingRasterCache
from experiments.scene_lock import file_lock
from test_routing_context import make_problem
from test_routing_output import routing_task


def test_cache_has_one_entry_honors_budget_and_readonly_data():
    cache = RoutingRasterCache(); calls = []
    def build():
        calls.append(1)
        return make_problem()
    first, hit, _ = cache.get("a", 1024**2, build);assert not hit
    second, hit, _ = cache.get("a", 1024**2, build);assert hit and first is second
    assert not second["tower_blocked"].flags.writeable
    cache.get("b", 1024**2, build);cache.get("a", 1024**2, build)
    assert len(calls) == 3
    cache.get("a", 0, build);_, hit, _ = cache.get("a", 1024**2, build)
    assert not hit


def test_cache_reuses_rasters_but_not_endpoints_or_polygons(tmp_path, monkeypatch):
    task, _ = routing_task(tmp_path, monkeypatch)
    snapshot = tmp_path / "snapshot"
    metadata = snapshot_routing_scene(task.scene_name, snapshot)
    first_info, second_info = {}, {}
    first = problem_from_snapshot(snapshot, task, metadata, cache_report=first_info)
    end = first.frame.to_wgs84([25, 20])
    changed = task.model_copy(update={"end": task.end.model_copy(update={"lng": end[0], "lat": end[1]}),
        "no_cross_zones": [[(10., 10.), (15., 10.), (15., 15.)]]})
    second = problem_from_snapshot(snapshot, changed, metadata, cache_report=second_info)
    assert second_info["hit"] and second.tower_blocked is first.tower_blocked
    assert not np.array_equal(second.end, first.end)
    assert second.no_cross_zones and not first.no_cross_zones
    third_info = {}
    problem_from_snapshot(snapshot, task.model_copy(update={"road_setback_m": 2.}), metadata, cache_report=third_info)
    assert not third_info["hit"]
    fourth_info = {}
    modified = {**metadata, "input_hashes": {**metadata["input_hashes"], "landuse_1m.npy": "new-content"}}
    problem_from_snapshot(snapshot, task, modified, cache_report=fourth_info)
    assert not fourth_info["hit"]
    disabled = task.model_copy(update={"algorithm": task.algorithm.model_copy(update={"context_cache_mib": 0})})
    info = {}
    problem_from_snapshot(snapshot, disabled, metadata, cache_report=info)
    assert not info["hit"]


@pytest.mark.parametrize("cache_enabled", [False, True])
def test_snapshot_can_be_published_and_deleted_with_live_contexts(tmp_path, monkeypatch, cache_enabled):
    import experiments.routing_context_cache as context_cache

    monkeypatch.setattr(context_cache, "RASTER_CACHE", RoutingRasterCache())
    task, _ = routing_task(tmp_path, monkeypatch)
    if not cache_enabled:
        task = task.model_copy(update={"algorithm": task.algorithm.model_copy(update={"context_cache_mib": 0})})
    snapshot = tmp_path / "snapshot"
    metadata = snapshot_routing_scene(task.scene_name, snapshot)
    problem = problem_from_snapshot(snapshot, task, metadata)
    second_snapshot = tmp_path / "second-snapshot"
    snapshot_routing_scene(task.scene_name, second_snapshot)
    info = {}
    second = problem_from_snapshot(second_snapshot, task, metadata, cache_report=info)
    assert info["hit"] is cache_enabled
    if cache_enabled:
        assert second.dem is problem.dem
    # Keep contexts and the cache alive during both publication and cleanup.
    published = tmp_path / "published"
    snapshot.rename(published)
    shutil.rmtree(published)
    shutil.rmtree(second_snapshot)
    assert not published.exists() and not second_snapshot.exists()
    for context in (problem, second):
        np.testing.assert_array_equal(context.dem, np.zeros((32, 32)))
        assert not context.dem.flags.writeable and not context.landuse.flags.writeable
        for name in context_cache.RASTER_FIELDS:
            array = getattr(context, name)
            while isinstance(array, np.ndarray):
                assert not isinstance(array, np.memmap), f"{name} still pins a snapshot file"
                array = array.base


def _fresh(monkeypatch):
    import experiments.routing_context_cache as context_cache
    monkeypatch.setattr(context_cache, "RASTER_CACHE", RoutingRasterCache())


def _same_route(left, right):
    route = Route(np.array([[15.0, 8.0]]))
    for problem in (left, right):
        assert not problem.dem.flags.writeable
    first, second = (RouteEvaluator(problem).evaluate(route) for problem in (left, right))
    assert first.is_feasible == second.is_feasible
    np.testing.assert_array_equal(first.objectives, second.objectives)
    assert first.violations == second.violations


def test_disk_cache_survives_restart_and_ignores_task_geometry(tmp_path, monkeypatch):
    _fresh(monkeypatch)
    task, scene = routing_task(tmp_path, monkeypatch)
    landuse = np.zeros((32, 32), dtype=np.int32)
    landuse[8, 10] = 2
    np.save(scene / "landuse_1m.npy", landuse)
    snapshot = tmp_path / "snapshot"
    metadata = snapshot_routing_scene(task.scene_name, snapshot)
    first_info = {}
    first = problem_from_snapshot(snapshot, task, metadata, cache_report=first_info)
    assert first_info["level"] == "build"
    assert (scene / ".routing_cache").is_dir() and not (snapshot / ".routing_cache").exists()
    _fresh(monkeypatch)
    span = task.model_copy(update={"max_span_m": task.max_span_m + 5, "tower_radius_m": task.tower_radius_m + 0.2,
        "max_turn_deg": 45})
    end = first.frame.to_wgs84([20, 12])
    moved = span.model_copy(update={"end": task.end.model_copy(update={"lng": end[0], "lat": end[1]})})
    info = {}
    second = problem_from_snapshot(snapshot, moved, metadata, cache_report=info)
    assert info["level"] == "disk" and info["hit"]
    assert second.tower_blocked is not first.tower_blocked
    np.testing.assert_array_equal(second.tower_blocked, first.tower_blocked)
    np.testing.assert_array_equal(second.blocked_distance, first.blocked_distance)
    np.testing.assert_array_equal(second.crossing_mask, first.crossing_mask)
    _fresh(monkeypatch)
    reloaded = problem_from_snapshot(snapshot, task, metadata, cache_report={})
    _same_route(first, reloaded)
    lines = task.model_copy(update={"existing_power_lines": [{"id": "line-1", "points": [[15, 0], [15, 32]]}],
        "no_tower_zones": [[(4., 4.), (8., 4.), (8., 8.)]], "no_cross_zones": [[(20., 4.), (24., 4.), (24., 8.)]]})
    overlaid = problem_from_snapshot(snapshot, lines, metadata, cache_report={})
    assert overlaid.tower_blocked is reloaded.tower_blocked
    assert overlaid.existing_lines and overlaid.no_tower_zones and overlaid.no_cross_zones
    shutil.rmtree(scene)
    assert not (scene / ".routing_cache").exists()


def test_corrupt_disk_cache_is_rebuilt(tmp_path, monkeypatch):
    _fresh(monkeypatch)
    task, scene = routing_task(tmp_path, monkeypatch)
    snapshot = tmp_path / "snapshot"
    metadata = snapshot_routing_scene(task.scene_name, snapshot)
    first = problem_from_snapshot(snapshot, task, metadata)
    stored = next((scene / ".routing_cache").glob("*/road_control.npy"))
    blob = stored.read_bytes()
    stored.write_bytes(blob[:80] + bytes([blob[80] ^ 1]) + blob[81:])
    _fresh(monkeypatch)
    info = {}
    second = problem_from_snapshot(snapshot, task, metadata, cache_report=info)
    assert info["level"] == "build"
    np.testing.assert_array_equal(second.road_control, first.road_control)
    _fresh(monkeypatch)
    again = {}
    problem_from_snapshot(snapshot, task, metadata, cache_report=again)
    assert again["level"] == "disk"


def test_small_memory_budget_still_reads_disk_and_tight_disk_budget_still_builds(tmp_path, monkeypatch):
    import experiments.routing_disk_cache as disk_cache
    _fresh(monkeypatch)
    task, scene = routing_task(tmp_path, monkeypatch)
    shape = (400, 400)
    landuse = np.zeros(shape, dtype=np.int32)
    landuse[10, 10] = 2
    np.save(scene / "dem_1m.npy", np.zeros(shape))
    np.save(scene / "landuse_1m.npy", landuse)
    metadata_path = scene / "data_metadata.json"
    import json
    record = json.loads(metadata_path.read_text(encoding="utf-8"))
    record["dem"]["shape"] = [400, 400]
    metadata_path.write_text(json.dumps(record), encoding="utf-8")
    small = task.model_copy(update={"algorithm": task.algorithm.model_copy(update={"context_cache_mib": 1})})
    snapshot = tmp_path / "snapshot"
    metadata = snapshot_routing_scene(small.scene_name, snapshot)
    first_info = {}
    first = problem_from_snapshot(snapshot, small, metadata, cache_report=first_info)
    assert first_info["level"] == "build" and first_info["raster_bytes"] > 1024**2
    _fresh(monkeypatch)
    info = {}
    second = problem_from_snapshot(snapshot, small, metadata, cache_report=info)
    assert info["level"] == "disk" and info["hit"]
    assert second.blocked_distance is not first.blocked_distance
    np.testing.assert_array_equal(second.blocked_distance, first.blocked_distance)
    monkeypatch.setattr(disk_cache, "DISK_BUDGET_BYTES", 1)
    _fresh(monkeypatch)
    changed = small.model_copy(update={"road_setback_m": 1.0})
    tight = {}
    problem_from_snapshot(snapshot, changed, metadata, cache_report=tight)
    assert tight["level"] == "build"
    assert list((scene / ".routing_cache").glob("*/manifest.json"))
    _fresh(monkeypatch)
    repeated = {}
    problem_from_snapshot(snapshot, changed, metadata, cache_report=repeated)
    assert repeated["level"] == "build"


def test_low_free_space_skips_disk_without_failing_the_build(tmp_path, monkeypatch):
    import experiments.routing_disk_cache as disk_cache
    _fresh(monkeypatch)
    task, scene = routing_task(tmp_path, monkeypatch)
    snapshot = tmp_path / "snapshot"
    metadata = snapshot_routing_scene(task.scene_name, snapshot)
    usage = shutil.disk_usage(scene)
    monkeypatch.setattr(disk_cache.shutil, "disk_usage", lambda path: usage._replace(free=0))
    info = {}
    problem_from_snapshot(snapshot, task, metadata, cache_report=info)
    assert info["level"] == "build"
    assert not list((scene / ".routing_cache").glob("*/manifest.json"))


def test_locked_disk_entry_is_not_evicted(tmp_path, monkeypatch):
    import experiments.routing_disk_cache as disk_cache
    _fresh(monkeypatch)
    task, scene = routing_task(tmp_path, monkeypatch)
    snapshot = tmp_path / "snapshot"
    metadata = snapshot_routing_scene(task.scene_name, snapshot)
    problem_from_snapshot(snapshot, task, metadata)
    entry = next(path for path in (scene / ".routing_cache").iterdir() if (path / "manifest.json").is_file())
    monkeypatch.setattr(disk_cache, "DISK_BUDGET_BYTES", sum(path.stat().st_size for path in entry.rglob("*") if path.is_file()))
    started, release = threading.Event(), threading.Event()

    def hold():
        with file_lock(scene / ".routing_cache" / ".locks" / f"{entry.name}.lock", blocking=True, timeout=None):
            started.set()
            release.wait()

    holder = threading.Thread(target=hold)
    holder.start()
    started.wait()
    try:
        info = {}
        problem_from_snapshot(snapshot, task.model_copy(update={"highway_setback_m": 3.0}), metadata, cache_report=info)
        assert info["level"] == "build"
        assert (entry / "manifest.json").is_file()
    finally:
        release.set()
        holder.join()


def test_concurrent_builds_share_one_disk_entry(tmp_path, monkeypatch):
    import experiments.launch_routing_run as launch
    _fresh(monkeypatch)
    task, _ = routing_task(tmp_path, monkeypatch)
    snapshot = tmp_path / "snapshot"
    metadata = snapshot_routing_scene(task.scene_name, snapshot)
    calls, results, errors = [], [], []
    real = launch.build_routing_problem
    def count(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)
    monkeypatch.setattr(launch, "build_routing_problem", count)
    barrier = threading.Barrier(2)

    def run():
        try:
            barrier.wait()
            results.append(problem_from_snapshot(snapshot, task, metadata, cache_report={}))
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=run), threading.Thread(target=run)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors
    assert len(calls) == 1 and len(results) == 2
    np.testing.assert_array_equal(results[0].blocked_distance, results[1].blocked_distance)


def test_disabled_cache_does_not_write_or_read_disk(tmp_path, monkeypatch):
    _fresh(monkeypatch)
    task, scene = routing_task(tmp_path, monkeypatch)
    task = task.model_copy(update={"algorithm": task.algorithm.model_copy(update={"context_cache_mib": 0})})
    snapshot = tmp_path / "snapshot"
    metadata = snapshot_routing_scene(task.scene_name, snapshot)
    info = {}
    problem_from_snapshot(snapshot, task, metadata, cache_report=info)
    assert info["level"] == "build" and not info["hit"]
    assert not (scene / ".routing_cache").exists()


def test_disk_reload_binds_building_index_to_current_landuse(tmp_path, monkeypatch):
    _fresh(monkeypatch)
    task, scene = routing_task(tmp_path, monkeypatch, building_clearance_target_m=5.0)
    land = np.zeros((32, 32), dtype=np.int32)
    first_snapshot, second_snapshot = tmp_path / "first", tmp_path / "second"
    np.save(scene / "landuse_1m.npy", land)
    first_metadata = snapshot_routing_scene(task.scene_name, first_snapshot)
    empty = problem_from_snapshot(first_snapshot, task, first_metadata)
    land[8, 10] = 2
    np.save(scene / "landuse_1m.npy", land)
    second_metadata = snapshot_routing_scene(task.scene_name, second_snapshot)
    occupied = problem_from_snapshot(second_snapshot, task, second_metadata)
    assert empty.building_index.empty and not occupied.building_index.empty

    report = {}
    screen = task.model_copy(update={"building_clearance_target_m": None, "building_clearance_filter_m": 10.0})
    restored = problem_from_snapshot(first_snapshot, screen, first_metadata, cache_report=report)
    assert report["level"] == "disk"
    assert restored.cached_buildings.landuse is restored.landuse
    assert restored.building_index.empty and len(restored.objective_names) == 3
    indexed = problem_from_snapshot(first_snapshot, task, first_metadata)
    assert len(indexed.objective_names) == 4 and indexed.building_index is restored.building_index


@pytest.mark.parametrize("damage", ["non-object", "missing-mask", "invalid-array-record"])
def test_malformed_cache_manifest_rebuilds_from_snapshot(tmp_path, monkeypatch, damage):
    _fresh(monkeypatch)
    task, scene = routing_task(tmp_path, monkeypatch)
    snapshot = tmp_path / "input"
    meta = snapshot_routing_scene(task.scene_name, snapshot)
    expected = problem_from_snapshot(snapshot, task, meta)
    manifest = next((scene / ".routing_cache").glob("*/manifest.json"))
    record = json.loads(manifest.read_text())
    if damage == "non-object":
        record = []
    else:
        record["arrays"]["tower_blocked"] = None if damage == "missing-mask" else []
    manifest.write_text(json.dumps(record))
    _fresh(monkeypatch)
    report = {}
    recovered = problem_from_snapshot(snapshot, task, meta, cache_report=report)
    assert report["level"] == "build"
    np.testing.assert_array_equal(expected.tower_blocked, recovered.tower_blocked)


def test_unavailable_disk_cache_keeps_snapshot_usable(tmp_path, monkeypatch):
    _fresh(monkeypatch)
    task, scene = routing_task(tmp_path, monkeypatch)
    snapshot = tmp_path / "input"
    meta = snapshot_routing_scene(task.scene_name, snapshot)
    (scene / ".routing_cache").write_text("unavailable cache directory")
    report = {}
    restored = problem_from_snapshot(snapshot, task, meta, cache_report=report)
    assert report["level"] == "build" and not restored.tower_blocked.any()


def test_disk_budget_counts_complete_entries_across_concurrent_keys(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import experiments.routing_disk_cache as disk

    mask = np.zeros((128, 256), dtype=bool)
    rasters = {"road_control": mask, "tower_blocked": mask, "crossing_mask": mask,
               "blocked_distance": None, "missing_distance": None}
    payload = 3 * mask.nbytes
    root = tmp_path / ".routing_cache"
    monkeypatch.setattr(disk, "DISK_BUDGET_BYTES", payload + 1)
    disk.save_derived(tmp_path, "too-large-with-headers", rasters)
    assert not list(root.glob("*/manifest.json"))

    budget = payload + 8192
    monkeypatch.setattr(disk, "DISK_BUDGET_BYTES", budget)
    start = threading.Barrier(4)
    def write(index):
        start.wait()
        disk.save_derived(tmp_path, str(index), rasters)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(write, range(4)))
    entries = list(root.glob("*/manifest.json"))
    assert len(entries) == 1
    assert sum(p.stat().st_size for p in entries[0].parent.iterdir()) <= budget


def test_disk_cache_is_written_when_fsync_needs_a_writable_handle(tmp_path, monkeypatch):
    import errno
    import os
    import experiments.routing_disk_cache as disk

    if os.name != "nt":
        import fcntl
        fsync = os.fsync

        # Windows 的 fsync 只接受可写句柄，只读句柄报 EBADF；其他平台按同样规则模拟。
        def windows_fsync(fd):
            if fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY:
                raise OSError(errno.EBADF, os.strerror(errno.EBADF))
            fsync(fd)
        monkeypatch.setattr(os, "fsync", windows_fsync)
    mask = np.zeros((4, 4), dtype=bool)
    disk.save_derived(tmp_path, "key", {name: mask for name in ("road_control", "tower_blocked", "crossing_mask")})
    assert disk.load_derived(tmp_path, "key") is not None


def test_cache_eviction_only_removes_published_entries(tmp_path, monkeypatch):
    import os
    import experiments.routing_disk_cache as disk

    mask = np.zeros((128, 256), dtype=bool)
    rasters = {key: mask for key in ("road_control", "tower_blocked", "crossing_mask")}
    monkeypatch.setattr(disk, "DISK_BUDGET_BYTES", 3 * mask.nbytes + 8192)
    disk.save_derived(tmp_path, "first", rasters)
    sync = disk._fsync_dir

    def oldest_partial(directory):
        sync(directory)
        if directory.name.startswith(".partial-"):
            os.utime(directory, (1, 1))

    monkeypatch.setattr(disk, "_fsync_dir", oldest_partial)
    disk.save_derived(tmp_path, "second", rasters)
    assert disk.load_derived(tmp_path, "second") is not None
    assert disk.load_derived(tmp_path, "first") is None
