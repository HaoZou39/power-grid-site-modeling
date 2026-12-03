"""Time the optimized context build, memory cache and disk cache. No search."""

import gc
import json
import os
import time
from pathlib import Path

os.environ["OMP_NUM_THREADS"] = "16"
os.environ["MKL_NUM_THREADS"] = "16"
os.environ["OPENBLAS_NUM_THREADS"] = "16"
os.environ["NUMEXPR_NUM_THREADS"] = "16"
os.environ["NUMBA_NUM_THREADS"] = "16"

import numpy as np

from config.project_config import load_default_config
from config.routing_task import RoutingRunConfig
from dataclasses import asdict
from experiments.compute_resources import apply_cpu_threads
from experiments.launch_routing_run import problem_from_snapshot, snapshot_routing_scene
from experiments.routing_context_cache import RoutingRasterCache
from experiments.scene_files import scene_directory, scenes_root
from modeling.routing.distance_field import exact_center_distance
from modeling.routing.types import RoutingFrame

apply_cpu_threads(16)

ROOT = Path(__file__).resolve().parent
JU_XI = Path("/home/haozou/power-grid-site-modeling/outputs/莒溪镇_起点120.076372,27.551803_终点120.199933,27.490414_1796270464979/scene_snapshot")
SCENES = (
    ("cangnan", "cangnan-utm-v2", 5.0, 30.0, None),
    ("km10", "lat27.583775_lon120.426113_r5.000km_z18_g10000x10000_rb500m_utm_v2", 5.0, 30.0, None),
    ("km18", "lat27.524000_lon120.149000_r9.000km_z18_g18000x18000_rb500m_utm_v2", 10.0, 50.0, JU_XI),
)


def _rss_mib():
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024
    return 0.0


def _io_read():
    for line in Path("/proc/self/io").read_text().splitlines():
        if line.startswith("read_bytes:"):
            return int(line.split()[1])
    return 0


def _reset_memory_cache():
    import experiments.routing_context_cache as cache
    cache.RASTER_CACHE = RoutingRasterCache()


def _task(scene, road, highway):
    metadata = json.loads((scene_directory(scenes_root(), scene) / "data_metadata.json").read_text(encoding="utf-8"))
    frame = RoutingFrame.from_metadata(metadata)
    start, end = frame.to_wgs84((frame.width * 0.2, frame.height * 0.5)), frame.to_wgs84((frame.width * 0.8, frame.height * 0.5))
    algorithm = asdict(load_default_config().routing)
    return RoutingRunConfig.model_validate({
        "scene_name": scene, "experiment_name": f"context-bench-{scene}",
        "start": {"lng": start[0], "lat": start[1]}, "end": {"lng": end[0], "lat": end[1]},
        "max_span_m": 400.0, "tower_radius_m": 10.0, "max_turn_deg": 90.0,
        "road_setback_m": road, "highway_setback_m": highway, "algorithm": algorithm,
    })


def _drop_file_cache(scene):
    root = scene_directory(scenes_root(), scene) / ".routing_cache"
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        finally:
            os.close(fd)


def _cache_bytes(scene):
    root = scene_directory(scenes_root(), scene) / ".routing_cache"
    return sum(path.stat().st_size for path in root.rglob("*") if path.is_file() and path.suffix in {".npy", ".json"})


def _call(directory, task, metadata):
    report = {}
    read0, rss0 = _io_read(), _rss_mib()
    started = time.perf_counter()
    problem = problem_from_snapshot(directory, task, metadata, cache_report=report)
    return {
        "wall_s": time.perf_counter() - started,
        "read_mib": (_io_read() - read0) / 1024**2,
        "rss_before_mib": rss0,
        "rss_after_mib": _rss_mib(),
        "level": report.get("level"),
        "hit": report.get("hit"),
        "raster_bytes": report.get("raster_bytes"),
        "problem": problem,
    }


def _arrays(problem):
    rows = {}
    for name in ("dem", "landuse", "road_control", "tower_blocked", "crossing_mask", "blocked_distance", "missing_distance"):
        array = getattr(problem, name)
        rows[name] = None if array is None else {"shape": list(array.shape), "dtype": array.dtype.str, "nbytes": int(array.nbytes)}
    return rows


def main():
    warmup = time.perf_counter()
    exact_center_distance(np.ones((64, 64), dtype=bool))
    report = {"compile_or_cached_warmup_s": time.perf_counter() - warmup, "scenes": {}}
    save_times = []
    import experiments.routing_disk_cache as disk
    real_save = disk.save_derived

    def timed_save(*args, **kwargs):
        started = time.perf_counter()
        try:
            return real_save(*args, **kwargs)
        finally:
            save_times.append(time.perf_counter() - started)

    disk.save_derived = timed_save
    for name, scene, road, highway, existing in SCENES:
        _reset_memory_cache()
        gc.collect()
        task = _task(scene, road, highway)
        if existing is None:
            import shutil
            directory = ROOT / "snapshots" / scene
            if directory.exists():
                shutil.rmtree(directory)
            directory.parent.mkdir(parents=True, exist_ok=True)
            metadata = snapshot_routing_scene(scene, directory)
        else:
            directory = existing
            metadata = json.loads((directory / "data_metadata.json").read_text(encoding="utf-8"))
        save_times.clear()
        first = _call(directory, task, metadata)
        build = first["wall_s"] - (save_times[-1] if save_times else 0.0)
        _reset_memory_cache()
        gc.collect()
        _drop_file_cache(scene)
        cold = _call(directory, task, metadata)
        _reset_memory_cache()
        gc.collect()
        warm = _call(directory, task, metadata)
        memory = _call(directory, task, metadata)
        entry = {
            "road_setback_m": road, "highway_setback_m": highway,
            "first_total_s": first["wall_s"], "first_build_s": build, "disk_write_s": save_times[-1] if save_times else 0.0,
            "cold_disk_s": cold["wall_s"], "cold_read_mib": cold["read_mib"], "cold_level": cold["level"],
            "warm_disk_s": warm["wall_s"], "warm_read_mib": warm["read_mib"], "warm_level": warm["level"],
            "memory_s": memory["wall_s"], "memory_level": memory["level"],
            "rss_after_first_mib": first["rss_after_mib"], "cache_bytes": _cache_bytes(scene),
            "arrays": _arrays(first["problem"]),
        }
        report["scenes"][name] = entry
        kept = first["problem"] if name == "km18" else None
        del first, cold, warm, memory
        gc.collect()
        print(json.dumps({name: entry}, ensure_ascii=False), flush=True)
        if kept is not None:
            report["_km18_problem"] = kept
    problem = report.pop("_km18_problem")
    from scipy.ndimage import distance_transform_edt
    started = time.perf_counter()
    reference = distance_transform_edt(~np.asarray(problem.tower_blocked)).astype(np.float32)
    report["scipy_blocked_distance_s"] = time.perf_counter() - started
    report["blocked_distance_equal"] = bool(np.array_equal(problem.blocked_distance, reference))
    report["blocked_distance_max_abs"] = float(np.max(np.abs(problem.blocked_distance.astype(np.float64) - reference)))
    if problem.missing_distance is None:
        report["missing_distance"] = None
    del reference, problem
    path = ROOT / "benchmark.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {path}", flush=True)


if __name__ == "__main__":
    main()
