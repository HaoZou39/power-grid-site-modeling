"""Assemble a routing run from an independent snapshot of a prepared scene."""

import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import time
from dataclasses import asdict

from experiments.compute_resources import install_default_thread_env

install_default_thread_env()

import numpy as np

from config.project_config import RoutingConfig
from experiments.output_writer import prepare_output_dir, staged_experiment
from experiments.protected_farmland import MASK_NAME as FARMLAND_MASK, META_NAME as FARMLAND_METADATA
from experiments.routing_output import write_routing_json, write_routing_outputs
from experiments.routing_constraints import bind_routing_sources
from experiments.routing_icing import task_icing_profile
from experiments.power_line_catalog import snapshot_for_task, snapshot_records
from experiments.scene_lock import scene_write_lock
from experiments.scene_store import ensure_scene_readable, scene_directory, scenes_root
from experiments.scene_version import scene_data_version
from modeling.routing.context import RoutingProblem, build_routing_problem, polygons, readonly
from modeling.routing.existing_lines import overlay_existing_lines
from modeling.routing.types import RoutingConstraints, RoutingFrame

INPUT_FILES = ("dem_1m.npy", "landuse_1m.npy", "road_segments_local.npy", "road_segment_kind.npy")


def snapshot_routing_scene(scene_name: str, destination: Path, *, flow_task=None, rgb_cache_report=None, power_task=None) -> dict:
    scene = scene_directory(scenes_root(), scene_name)
    destination.mkdir()
    with scene_write_lock(scene_name, scene.parent, blocking=True):
        ensure_scene_readable(scene)
        metadata = json.loads((scene / "data_metadata.json").read_text(encoding="utf-8"))
        farmland = scene / FARMLAND_MASK
        registered_farmland = metadata.get("protected_farmland") or (scene / FARMLAND_METADATA).exists()
        if registered_farmland and not farmland.exists():
            raise FileNotFoundError(farmland)
        names = [*INPUT_FILES, *([farmland.name] if farmland.exists() else []),
                 *([FARMLAND_METADATA] if (scene / FARMLAND_METADATA).exists() else [])]
        hashes = {}
        for name in names:
            source, target = scene / name, destination / name
            shutil.copyfile(source, target)
            with target.open("rb") as stream:
                hashes[name] = hashlib.file_digest(stream, "sha256").hexdigest()
        if flow_task is not None:
            from experiments.routing_flow_input import FLOW_RGB, snapshot_flow_imagery
            rgb_digest = snapshot_flow_imagery(scene, destination, metadata, flow_task,
                                               cache=scene / ".routing_rgb_cache", cache_report=rgb_cache_report)
            if rgb_digest is not None:
                hashes[FLOW_RGB] = rgb_digest
        metadata = {**metadata, "scene_id": scene_name, "data_version": scene_data_version(scene, metadata), "input_hashes": hashes}
        if power_task is not None:
            metadata.update(snapshot_for_task(scene, power_task, metadata))
        write_routing_json(destination / "data_metadata.json", metadata)
        ensure_scene_readable(scene)
    return metadata


def evaluation_metadata(directory: Path, metadata: dict, task) -> dict:
    """Attach file hashes so a live scene can reuse the raster cache. The scene files are not copied."""
    metadata = dict(metadata)
    metadata.setdefault("scene_id", directory.name)
    farmland = directory / FARMLAND_MASK
    registered = metadata.get("protected_farmland") or (directory / FARMLAND_METADATA).exists()
    if registered and not farmland.is_file():
        raise FileNotFoundError(farmland)
    names = [*INPUT_FILES, *([farmland.name] if farmland.is_file() else []),
             *([FARMLAND_METADATA] if (directory / FARMLAND_METADATA).is_file() else [])]
    hashes = {}
    for name in names:
        with (directory / name).open("rb") as stream:
            hashes[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    metadata.update(snapshot_for_task(directory, task, metadata))
    metadata["input_hashes"] = hashes
    metadata["data_version"] = scene_data_version(directory, metadata)
    return metadata


def resolve_checkpoint(frame: RoutingFrame, start: np.ndarray, end: np.ndarray, checkpoint) -> tuple[np.ndarray, np.ndarray] | None:
    if checkpoint is None:
        return None
    from config.project_config import load_default_config
    minimum = load_default_config().routing_constraints.checkpoint_min_line_distance_m
    distance = float(np.linalg.norm(end - start))
    if distance < minimum:
        raise ValueError(f"起终点直线距离为 {distance:.1f} m，未达到长线路卡口门槛 {minimum:g} m。")
    entry = frame.to_local(checkpoint.entry.lng, checkpoint.entry.lat)
    exit_ = frame.to_local(checkpoint.exit.lng, checkpoint.exit.lat)
    if np.array_equal(entry, exit_):
        raise ValueError("卡口两基固定塔不能重合。")
    if any(np.array_equal(p, q) for p in (entry, exit_) for q in (start, end)):
        raise ValueError("卡口两基固定塔不能与起终点重合。")
    return readonly(entry), readonly(exit_)


def problem_from_snapshot(directory: Path, task, metadata: dict, *, cache_report: dict | None = None, line_records=None):
    from experiments.routing_context_cache import RASTER_CACHE
    from experiments.routing_disk_cache import ALGORITHM, FORMAT, build_lock, cache_scene, discard_derived, load_derived, save_derived
    frame = RoutingFrame.from_metadata(metadata)
    farmland = directory / "protected_farmland_mask_1m.npy"
    constraints = RoutingConstraints(task.max_span_m, task.tower_radius_m, task.max_turn_deg, task.road_setback_m, task.highway_setback_m, task.water_setback_m,
                                     task.parallel_line_clearance_m, task.parallel_line_angle_deg)
    start, end = frame.to_local(task.start.lng, task.start.lat), frame.to_local(task.end.lng, task.end.lat)
    if np.array_equal(start, end):
        raise ValueError("start and end connection points must be different")
    checkpoint = resolve_checkpoint(frame, start, end, task.checkpoint)
    for name in set(INPUT_FILES) | set(metadata.get("input_hashes", {})):
        if not (directory / name).is_file():
            raise FileNotFoundError(directory / name)
    hashes = {name: digest for name, digest in metadata.get("input_hashes", {}).items() if name != "rgb_1m.npy"}
    key = json.dumps({"hashes": hashes, "frame": asdict(frame), "road_setback": task.road_setback_m,
                      "highway_setback": task.highway_setback_m, "context_algorithm": ALGORITHM,
                      "cache_format": FORMAT}, sort_keys=True) if hashes else None
    max_bytes = task.algorithm.context_cache_mib * 1024**2
    scene = cache_scene(metadata) if key is not None and max_bytes > 0 else None

    def resolve(disk_ok):
        found = RASTER_CACHE.peek(key, max_bytes)
        if found is not None:
            return found[0], True, found[1], "memory"
        if disk_ok:
            derived = load_derived(scene, key)
            if derived is not None:
                # DEM and landuse stay with this task's snapshot; only derived rasters come from disk.
                dem = readonly(np.load(directory / "dem_1m.npy", allow_pickle=False))
                landuse = readonly(np.load(directory / "landuse_1m.npy", allow_pickle=False))
                if dem.shape != landuse.shape or any(array is not None and array.shape != dem.shape for array in derived.values()):
                    discard_derived(scene, key)
                else:
                    rasters = {"dem": dem, "landuse": landuse, **derived}
                    size = RASTER_CACHE.remember(key, max_bytes, rasters)
                    return rasters, True, size, "disk"
        def build():
            # Cached rasters must not keep snapshot files mapped across rename/delete on Windows.
            return build_routing_problem(
                np.load(directory / "dem_1m.npy"),
                np.load(directory / "landuse_1m.npy"),
                np.load(directory / "road_segments_local.npy"),
                np.load(directory / "road_segment_kind.npy"),
                np.load(farmland) if farmland.exists() else None,
                start, end, frame, constraints,
            )
        rasters, hit, size = RASTER_CACHE.get(key, max_bytes, build)
        if disk_ok and not hit:
            save_derived(scene, key, rasters)
        return rasters, hit, size, "memory" if hit else "build"

    with build_lock(scene, key) as disk_ok:
        rasters, hit, size, level = resolve(disk_ok)
    buildings = RASTER_CACHE.building_index(rasters["landuse"], max_bytes) if task.building_clearance_target_m or task.building_clearance_filter_m else None
    if cache_report is not None:
        cache_report.update(hit=hit, raster_bytes=size, level=level)
    clusters = task.building_cluster_zones
    if clusters and clusters.source != (metadata.get("data_version") or scene_data_version(directory, metadata)):
        raise ValueError("楼群禁跨区与评价场景的网格或数据版本不一致。")
    zones = tuple(zone.polygon() for zone in clusters.zones) if clusters else ()
    problem = RoutingProblem(**rasters, start=readonly(start), end=readonly(end), frame=frame, constraints=constraints,
                             no_tower_zones=polygons(task.no_tower_zones) + zones, no_cross_zones=polygons(task.no_cross_zones) + zones,
                             building_cluster_zones=zones, building_cluster_ids=tuple(z.id for z in clusters.zones) if clusters else (),
                             engineering_rules_version=task.engineering_rules_version, highrise_clearance_m=task.highrise_clearance_m,
                             terrain_classification_mode=task.terrain_classification_mode, terrain_options=task.terrain_options,
                             tower_pricing=task.tower_pricing, icing_profile=task_icing_profile(task),
                             building_clearance_target_m=task.building_clearance_target_m,
                             building_clearance_filter_m=task.building_clearance_filter_m, cached_buildings=buildings,
                             checkpoint=checkpoint)
    records = task.existing_power_lines if line_records is None else line_records
    return overlay_existing_lines(problem, records, task.existing_line_crossing_buffer_m,
                                  imported=snapshot_records(metadata, task))


def _relax(task, snapshot: Path, metadata: dict, reporter):
    """Return the task at the largest passing cap (unchanged when none passes) and the search record."""
    from algorithms.routing.relaxation import capped, find_cap, probe
    from config.project_config import load_default_config
    settings = load_default_config().routing_relaxation
    originals = task.relaxation_originals
    config = RoutingConfig(**task.algorithm.model_dump())
    # 0 m first, then bisection over ceil(max / step) levels.
    most = 1 + (math.ceil(max(originals) / settings.step_m) - 1).bit_length()
    tested = []

    def at(cap):
        highrise, road = capped(originals, cap)
        return task.model_copy(update={"highrise_clearance_m": highrise, "road_setback_m": road})

    def test(cap):
        progress = .1 + .1 * len(tested) / most
        tested.append(cap)
        label = f"第 {len(tested)} 档（至多 {most} 档）：正在试探楼群与道路退距都不超过 {cap:g} 米时能否接通"
        reporter(progress, "relaxation", label)
        return probe(problem_from_snapshot(snapshot, at(cap), metadata), config, settings.probe_seconds,
                     lambda message: reporter(progress, "relaxation", f"{label}：{message}"))

    cap, levels = find_cap(originals, test, settings.step_m)
    stricter = None
    if cap is not None:
        # Every tested level above the cap failed; the nearest one is the next step.
        stricter = min((level for level in levels if level["cap_m"] > cap), key=lambda level: level["cap_m"], default=None) or {
            "cap_m": max(originals), "highrise_clearance_m": originals[0], "road_setback_m": originals[1], "outcome": "source_task"}
    record = {"original_highrise_clearance_m": originals[0], "original_road_setback_m": originals[1],
              "cap_m": cap, "step_m": settings.step_m, "probe_seconds": settings.probe_seconds,
              "stricter": stricter, "levels": levels, "conservative": True}
    if cap is not None:
        record["highrise_clearance_m"], record["road_setback_m"] = capped(originals, cap)
    recorded = task.relaxation.model_copy(update={"original_highrise_clearance_m": originals[0],
                                                  "original_road_setback_m": originals[1]})
    relaxed = (at(cap) if cap is not None else task).model_copy(update={"relaxation": recorded})
    return relaxed, record


def annotate_original_issues(directory: Path, original) -> None:
    """Attach `original_issues` to every saved geometry under the source task's setbacks.

    Terrain refinement moves towers after the search, so each record is judged by its own points.
    """
    from experiments.routing_output import json_safe
    from experiments.routing_three_mode_output import ALL_PARETO_NAME
    from modeling.routing.evaluator import RouteEvaluator
    from modeling.routing.reference_issues import violation_profile
    from modeling.routing.types import Route
    evaluator, seen = RouteEvaluator(original), {}

    def annotate(record):
        towers = np.array([[p["x"], p["y"]] for p in record["points"][1:-1]], dtype=float).reshape(-1, 2)
        key = towers.tobytes()
        if key not in seen:
            route = Route(towers)
            report = evaluator.evaluate(route, report=True)
            profile = None if report.is_feasible else violation_profile(evaluator, route, report)
            seen[key] = {"feasible": report.is_feasible, "locations": profile.locations if profile else 0,
                         "severe_count": profile.severe_count if profile else 0, "details": profile.details if profile else []}
        record["original_issues"] = seen[key]

    for name in ("routes.json", ALL_PARETO_NAME):
        path = directory / name
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for group in ("routes", "screened_routes"):
            for record in data.get(group, []):
                annotate(record)
                if "terrain_variant" in record:
                    annotate(record["terrain_variant"])
        if name == "routes.json":
            path.write_text(json.dumps(json_safe(data), ensure_ascii=False, allow_nan=False), encoding="utf-8")
        else:
            write_routing_json(path, data)


def relaxation_message(record: dict) -> str:
    original = f"原楼群退距 {record['original_highrise_clearance_m']:g} 米、道路退距 {record['original_road_setback_m']:g} 米"
    if record["cap_m"] is None:
        return f"{original}。两项都放到 0 米仍未找到可行线。"
    return (f"{original}。两项都不超过 {record['cap_m']:g} 米时找到可行线，楼群 {record['highrise_clearance_m']:g} 米、"
            f"道路 {record['road_setback_m']:g} 米。这是快速试探得到的偏保守上界，可在结果中查看各方案在原标准下的差额。")


def launch_routing_run(task, reporter, *, output_root: str | Path | None = None) -> Path:
    from algorithms.routing.search import routing_search
    from experiments.compute_resources import cpu_thread_scope, require_routing_resources, thread_report
    require_routing_resources(list(task.algorithm.devices), task.algorithm.cpu_threads)
    with cpu_thread_scope(task.algorithm.cpu_threads):
        return _launch_routing_run(task, reporter, output_root, routing_search, thread_report)


def _launch_routing_run(task, reporter, output_root, routing_search, thread_report) -> Path:
    root = Path(output_root or os.getenv("EXPERIMENT_OUTPUT_ROOT", "outputs"))
    output_dir = prepare_output_dir(root, task.experiment_name, task.overwrite_existing)
    started = time.perf_counter()
    with staged_experiment(output_dir, overwrite=task.overwrite_existing) as staged:
        reporter(.02, "snapshot", "正在独立保存选线输入快照")
        snapshot = staged / "scene_snapshot"
        rgb_cache_report = {}
        flow_options = {"flow_task": task, "rgb_cache_report": rgb_cache_report} if task.algorithm.flow_matching.mode != "off" else {}
        task = bind_routing_sources(scene_directory(scenes_root(), task.scene_name), task, replay=True, validate_endpoints=True)
        if task.shared_power_lines is not None:
            flow_options["power_task"] = task
        metadata = snapshot_routing_scene(task.scene_name, snapshot, **flow_options)
        snapshot_s = time.perf_counter() - started
        reporter(.1, "context", "正在构建道路控制范围与选线上下文（CPU）")
        cache_report = {}
        problem = problem_from_snapshot(staged / "scene_snapshot", task, metadata, cache_report=cache_report)
        context_s = time.perf_counter() - started - snapshot_s
        relaxation = None
        if task.relaxation is not None:
            original = problem
            task, relaxation = _relax(task, staged / "scene_snapshot", metadata, reporter)
            if relaxation["cap_m"] is not None:
                problem = problem_from_snapshot(staged / "scene_snapshot", task, metadata)
        form = {**task.model_dump(), "experiment_name": output_dir.name}
        if "shared_power_snapshot" in metadata:
            form["shared_power_layer"] = metadata["shared_power_snapshot"]["layer"]
        threads = thread_report()
        write_routing_json(staged / "resolved_config.json", {**form, "output_dir": str(output_dir),
            "start_local": problem.start, "end_local": problem.end,
            **({"checkpoint_local": list(problem.checkpoint)} if problem.checkpoint is not None else {}),
            "compute": {"requested_devices": list(task.algorithm.devices), "devices": list(task.algorithm.devices),
                        "requested_cpu_threads": task.algorithm.cpu_threads, **threads}})
        write_routing_json(staged / "data_metadata.json", metadata)
        search_started = time.perf_counter()
        flow_inputs = {}
        if "rgb_1m.npy" in metadata.get("input_hashes", {}):
            flow_inputs["flow_rgb"] = np.load(snapshot / "rgb_1m.npy", allow_pickle=False)
        if relaxation is not None and relaxation["cap_m"] is None:
            from algorithms.routing.ranges import minimum_towers
            from algorithms.routing.types import RoutingResult
            lower = minimum_towers(problem)
            result = RoutingResult([], [], [], 0, lower, lower, lower, [], "relaxation_exhausted", 0, 0,
                                   execution={"devices": ["cpu"], "requested_devices": list(task.algorithm.devices)})
        else:
            result = routing_search(problem, RoutingConfig(**task.algorithm.model_dump()),
                lambda progress, stage, message: reporter(.2 + .7 * progress, stage, message), **flow_inputs)
        result.execution.update(requested_cpu_threads=task.algorithm.cpu_threads, **thread_report())
        search_s = time.perf_counter() - search_started
        search_evaluations = result.evaluation_count
        if relaxation is None:
            from algorithms.routing.reference_search import search_references
            from config.project_config import load_default_config
            defaults = load_default_config()
            search_references(problem, result, defaults.routing_references, seed=task.algorithm.seed,
                              checkpoint_min_distance=defaults.routing_constraints.checkpoint_min_line_distance_m,
                              reporter=lambda msg: reporter(.9, "validation", msg), search_elapsed=search_s)
        if rgb_cache_report:
            result.execution["flow_rgb_cache"] = rgb_cache_report
        result.execution["context_cache"] = cache_report
        outcome = write_routing_outputs(staged, problem, result, form, metadata, time.perf_counter() - started,
            timings={"snapshot_s": snapshot_s, "context_s": context_s, "search_and_validation_s": search_s,
                     "reference_search_s": result.execution.get("reference_search", {}).get("elapsed_s", 0.),
                     "relaxation_s": sum(level["elapsed_s"] for level in relaxation["levels"]) if relaxation else 0.,
                     "evaluations_per_search_second": search_evaluations / search_s}, reporter=reporter,
            relaxation=relaxation)
        if relaxation is not None:
            reporter(.98, "report", "正在按原退距复核每条线路")
            annotate_original_issues(staged, original)
        reporter(.98, "publishing", "正在发布选线实验")
    from experiments.auto_result_retention import retain_published_auto_result
    from experiments.routing_three_mode_output import display_completion_message
    retain_published_auto_result(output_dir, "routing")
    from algorithms.routing.types import ENGINEERING_DISCONNECTED
    if result.stop_reason == ENGINEERING_DISCONNECTED:
        segment = result.execution.get("checkpoint", {}).get("disconnected_segment")
        span = {"prefix": "起点到卡口入口塔", "suffix": "卡口出口塔到终点"}.get(segment)
        message = (f"当前卡口与工程约束下，{span}无法连通。" if span else "当前工程约束下起终点无法连通。")
        message += "全场景放宽检查仍不连通，已提前结束选线。"
    elif result.unreachable_endpoints:
        labels = {
            "start": "起点",
            "checkpoint_entry": "卡口入口塔",
            "checkpoint_exit": "卡口出口塔",
            "end": "终点",
        }
        endpoints = "和".join(labels.get(name, name) for name in result.unreachable_endpoints)
        message = f"{endpoints}在最大档距内无可落塔位置。"
        if outcome and outcome.get("status") == "failed":
            message += outcome["message"]
    else:
        message = result.execution.get("checkpoint", {}).get("no_route_message") or display_completion_message(outcome)
    if result.references:
        if result.stop_reason != ENGINEERING_DISCONNECTED and not result.unreachable_endpoints:
            message = result.execution.get("checkpoint", {}).get("no_route_message") or "本次未找到工程可行线。"
        message += "可在选线结果中查看冲突与条件调整参考。"
    if relaxation is not None:
        message = relaxation_message(relaxation)
    reporter(1., "completed", message)
    return output_dir


def main() -> None:
    import argparse
    from config.routing_task import RoutingRunConfig, new_routing_task, resolve_new_engineering
    from backend.app.infrastructure.routing_engineering import RoutingEngineeringRepository
    from backend.app.infrastructure.user_state_database import favorites_db_path
    from config.project_config import load_default_config
    from experiments.compute_resources import compute_inventory
    parser = argparse.ArgumentParser(description="Run routing from a prepared scene and explicit connection points")
    parser.add_argument("--config", required=True, type=Path, help="Routing task JSON")
    parser.add_argument("--output-root", type=Path)
    args = parser.parse_args()
    raw = json.loads(args.config.read_text(encoding="utf-8"))
    raw.pop("shared_power_lines", None)  # A new CLI search uses the current published lines.
    if raw.get("building_cluster_zones") is None:
        raw.pop("building_cluster_zones", None)
    settings = RoutingEngineeringRepository(favorites_db_path()).for_submission(raw.get("scene_name", load_default_config().default_scene))
    task = RoutingRunConfig.model_validate(new_routing_task(resolve_new_engineering(raw, settings), compute_inventory()))
    directory = launch_routing_run(task, lambda p, stage, message: print(f"{p:.0%} {stage}: {message}", flush=True), output_root=args.output_root)
    print(directory)


if __name__ == "__main__":
    main()
