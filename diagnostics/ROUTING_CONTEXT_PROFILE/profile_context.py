"""Time routing context construction only. Does not run a search."""

import json
import os
import threading
import time
from pathlib import Path

os.environ["OMP_NUM_THREADS"] = "16"
os.environ["MKL_NUM_THREADS"] = "16"
os.environ["OPENBLAS_NUM_THREADS"] = "16"
os.environ["NUMEXPR_NUM_THREADS"] = "16"
os.environ["NUMBA_NUM_THREADS"] = "16"

import numpy as np
from scipy.ndimage import distance_transform_edt

import modeling.road_control as road_control
import modeling.routing.clearance as clearance
from experiments.compute_resources import apply_cpu_threads
from modeling.road_control import (
    _road_cells, _setback_mask, highway_building_buffer, rasterize_osm_centerlines, road_building_buffer,
    road_setback_source,
)
from modeling.routing.clearance import center_distance

apply_cpu_threads(16)

_EDT = distance_transform_edt
_EDT_SECONDS = 0.0
_EDT_CALLS = 0


def _timed_edt(*args, **kwargs):
    global _EDT_SECONDS, _EDT_CALLS
    started = time.perf_counter()
    result = _EDT(*args, **kwargs)
    _EDT_SECONDS += time.perf_counter() - started
    _EDT_CALLS += 1
    return result


road_control.distance_transform_edt = _timed_edt
clearance.distance_transform_edt = _timed_edt


def _proc(path):
    return Path(path).read_text(encoding="utf-8")


def _status():
    values = {}
    for line in _proc("/proc/self/status").splitlines():
        key, _, value = line.partition(":")
        values[key] = value.strip()
    return values


def _kb(status, key):
    text = status.get(key, "0 kB").split()[0]
    return int(text)


def _io():
    values = {}
    for line in _proc("/proc/self/io").splitlines():
        key, _, value = line.partition(":")
        values[key.strip()] = int(value.strip())
    return values


def _stat():
    fields = _proc("/proc/self/stat").rsplit(")", 1)[1].split()
    # After the comm field: minflt is 7, majflt is 9, utime 12, stime 13 (0-based in this slice).
    return {"minflt": int(fields[7]), "majflt": int(fields[9]), "cpu_ticks": int(fields[11]) + int(fields[12])}


def _meminfo():
    values = {}
    for line in _proc("/proc/meminfo").splitlines():
        key, _, value = line.partition(":")
        values[key] = int(value.strip().split()[0])
    return values


class Sampler:
    def __init__(self):
        self.peak_rss = 0
        self.peak_swap = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self._stop.wait(0.2):
            status = _status()
            self.peak_rss = max(self.peak_rss, _kb(status, "VmRSS"))
            self.peak_swap = max(self.peak_swap, _kb(status, "VmSwap"))

    def __enter__(self):
        status = _status()
        self.peak_rss = _kb(status, "VmRSS")
        self.peak_swap = _kb(status, "VmSwap")
        self._thread.start()
        return self

    def __exit__(self, *_args):
        self._stop.set()
        self._thread.join()


def stage(name, records, host, function):
    global _EDT_SECONDS, _EDT_CALLS
    _EDT_SECONDS = 0.0
    _EDT_CALLS = 0
    before_status, before_io, before_stat = _status(), _io(), _stat()
    started = time.perf_counter()
    with Sampler() as sampler:
        value = function()
    wall = time.perf_counter() - started
    after_status, after_io, after_stat = _status(), _io(), _stat()
    ticks = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
    cpu = (after_stat["cpu_ticks"] - before_stat["cpu_ticks"]) / ticks
    record = {
        "stage": name,
        "wall_s": round(wall, 3),
        "cpu_s": round(cpu, 3),
        "cpu_util": round(cpu / wall, 3) if wall else 0,
        "rss_before_mib": round(_kb(before_status, "VmRSS") / 1024, 1),
        "rss_after_mib": round(_kb(after_status, "VmRSS") / 1024, 1),
        "peak_rss_mib": round(max(sampler.peak_rss, _kb(after_status, "VmHWM")) / 1024, 1),
        "swap_after_mib": round(_kb(after_status, "VmSwap") / 1024, 1),
        "peak_swap_mib": round(sampler.peak_swap / 1024, 1),
        "minflt": after_stat["minflt"] - before_stat["minflt"],
        "majflt": after_stat["majflt"] - before_stat["majflt"],
        "read_mib": round((after_io["read_bytes"] - before_io["read_bytes"]) / 1024**2, 1),
        "write_mib": round((after_io["write_bytes"] - before_io["write_bytes"]) / 1024**2, 1),
        "edt_s": round(_EDT_SECONDS, 3),
        "edt_calls": _EDT_CALLS,
    }
    records.append(record)
    print(json.dumps(record, ensure_ascii=False), flush=True)
    return value


def describe(name, array):
    if array is None:
        return {"name": name, "none": True}
    return {"name": name, "shape": list(array.shape), "dtype": str(array.dtype), "nbytes": int(array.nbytes)}


def profile(scene, road_setback, highway_setback):
    directory = Path("scenes") / scene
    records = []
    info = _meminfo()
    host = {
        "scene": scene,
        "threads": 16,
        "mem_available_mib": round(info["MemAvailable"] / 1024, 1),
        "swap_free_mib": round(info["SwapFree"] / 1024, 1),
        "cgroup_memory": "none",
    }
    print(json.dumps({"host": host}, ensure_ascii=False), flush=True)

    def load(filename):
        return np.load(directory / filename)

    dem = stage("load_dem", records, host, lambda: load("dem_1m.npy"))
    landuse = stage("load_landuse", records, host, lambda: load("landuse_1m.npy"))
    segments = stage("load_segments", records, host, lambda: load("road_segments_local.npy"))
    kinds = stage("load_kinds", records, host, lambda: load("road_segment_kind.npy"))
    farmland_path = directory / "protected_farmland_mask_1m.npy"
    farmland = stage("load_farmland", records, host, lambda: np.load(farmland_path) if farmland_path.is_file() else None)

    def validate():
        shape = dem.shape
        if landuse.shape != shape:
            raise ValueError("shape")
        if landuse.min() < 0 or landuse.max() > 5:
            raise ValueError("landuse")
        if not np.isfinite(segments).all():
            raise ValueError("segments")
        return shape

    shape = stage("validate_inputs", records, host, validate)
    ordinary = segments[kinds == 0]
    highway = segments[np.isin(kinds, [1, 2])]
    ordinary_length = np.hypot(ordinary[:, 2] - ordinary[:, 0], ordinary[:, 3] - ordinary[:, 1])
    highway_length = np.hypot(highway[:, 2] - highway[:, 0], highway[:, 3] - highway[:, 1]) if len(highway) else np.empty(0)
    roads = {
        "segments": int(len(segments)),
        "kind_counts": {str(int(key)): int(value) for key, value in zip(*np.unique(kinds, return_counts=True))},
        "ordinary_segments": int(len(ordinary)),
        "ordinary_length_m": round(float(ordinary_length.sum()), 1),
        "ordinary_samples": int(np.maximum(1, np.ceil(ordinary_length / 0.25)).sum() + len(ordinary)),
        "highway_segments": int(len(highway)),
        "highway_length_m": round(float(highway_length.sum()), 1) if len(highway) else 0,
        "highway_samples": int(np.maximum(1, np.ceil(highway_length / 0.25)).sum() + len(highway)) if len(highway) else 0,
    }
    print(json.dumps({"roads": roads}, ensure_ascii=False), flush=True)

    ordinary_cells = stage("ordinary_centerline_cells", records, host, lambda: _road_cells(ordinary, shape, require_crossing=False))

    def paint(cells):
        mask = np.zeros(shape, dtype=bool)
        for row, col in cells:
            mask[row, col] = True
        return mask

    ordinary_mask = stage("ordinary_centerline_paint", records, host, lambda: paint(ordinary_cells))
    road = stage("ordinary_control", records, host, lambda: road_building_buffer(landuse, ordinary_mask, road_setback))
    highway_mask = stage("highway_control", records, host, lambda: highway_building_buffer(segments, kinds, shape, highway_setback))

    def crossing():
        return (landuse == 2) | (landuse == 5) | road | highway_mask

    crossing_mask = stage("crossing_mask", records, host, crossing)

    def blocked():
        base = crossing_mask | (farmland if farmland is not None else np.zeros(shape, dtype=bool))
        return base

    tower_blocked = stage("tower_blocked", records, host, blocked)
    blocked_distance = stage("blocked_distance", records, host, lambda: center_distance(tower_blocked) if tower_blocked.any() else None)
    missing = stage("missing_mask", records, host, lambda: ~np.isfinite(dem))
    missing_distance = stage("missing_distance", records, host, lambda: center_distance(missing) if missing.any() else None)

    def copies():
        for array in (dem, landuse, road, tower_blocked, crossing_mask, blocked_distance, missing_distance):
            if array is not None:
                view = array.view()
                view.flags.writeable = False
        return True

    stage("readonly_views", records, host, copies)
    arrays = [describe(name, array) for name, array in (
        ("dem", dem), ("landuse", landuse), ("road_control", road | highway_mask), ("tower_blocked", tower_blocked),
        ("crossing_mask", crossing_mask), ("blocked_distance", blocked_distance), ("missing_distance", missing_distance),
    )]
    budget = 1536 * 1024**2
    total = sum(item["nbytes"] for item in arrays if "nbytes" in item)
    cache = {"budget_bytes": budget, "raster_bytes": total, "would_store": total <= budget, "query_s": 0.0}
    started = time.perf_counter()
    cache["would_store"] = total <= budget
    cache["query_s"] = round(time.perf_counter() - started, 6)
    info = _meminfo()
    return {"host": host, "roads": roads, "arrays": arrays, "cache": cache, "stages": records,
            "mem_available_end_mib": round(info["MemAvailable"] / 1024, 1),
            "swap_free_end_mib": round(info["SwapFree"] / 1024, 1),
            "hwm_mib": round(_kb(_status(), "VmHWM") / 1024, 1)}


def main():
    scenes = [
        ("lat27.583775_lon120.426113_r5.000km_z18_g10000x10000_rb500m_utm_v2", 5.0, 30.0),
        ("lat27.524000_lon120.149000_r9.000km_z18_g18000x18000_rb500m_utm_v2", 10.0, 50.0),
    ]
    if os.environ.get("PROFILE_SCENE"):
        scenes = [item for item in scenes if item[0] == os.environ["PROFILE_SCENE"]]
    output = Path(__file__).with_name("profile.json")
    results = []
    for scene, road, highway in scenes:
        results.append(profile(scene, road, highway))
        output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", output, flush=True)


if __name__ == "__main__":
    main()
