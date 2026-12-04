"""Explicit real-scene acceptance; never chooses connection points or changes scene data."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from experiments.launch_routing_run import launch_routing_run, problem_from_snapshot
from experiments.routing_flow_input import FLOW_RGB, snapshot_flow_imagery
from experiments.routing_output import write_routing_json
from experiments.scene_store import scene_directory, scenes_root
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import Route
from config.routing_task import RoutingRunConfig


def _verify_snapshot_inputs(source, snapshot, hashes, task):
    with TemporaryDirectory(dir=snapshot.parent) as temporary:
        regenerated = Path(temporary)
        if FLOW_RGB in hashes:
            metadata = json.loads((source / "data_metadata.json").read_text(encoding="utf-8"))
            if not snapshot_flow_imagery(source, regenerated, metadata, task):
                raise AssertionError("source imagery no longer available for FM-Steer")
        for name, expected in hashes.items():
            original = (regenerated if name == FLOW_RGB else source) / name
            saved = snapshot / name
            if saved.samefile(original):
                raise AssertionError(f"mutable scene hardlink: {name}")
            for file in (original, saved):
                with file.open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                        raise AssertionError(f"routing input hash mismatch: {file}")


def validate_routing(task: RoutingRunConfig, output_root: Path, *, repeat: bool) -> dict:
    import resource

    from experiments.building_cluster_zones import bind_building_clusters
    from experiments.power_line_catalog import bind_task
    if "shared_power_lines" not in task.model_fields_set:
        task = bind_task(scene_directory(scenes_root(), task.scene_name), task)
    if "building_cluster_zones" not in task.model_fields_set:
        task = bind_building_clusters(scene_directory(scenes_root(), task.scene_name), task)
    output_root.mkdir(parents=True, exist_ok=True)
    report = lambda progress, stage, message: print(f"{progress:.0%} {stage}: {message}", flush=True)
    directory = launch_routing_run(task, report, output_root=output_root / "runs")
    metadata = json.loads((directory / "data_metadata.json").read_text())
    saved = json.loads((directory / "routes.json").read_text())
    summary = json.loads((directory / "run_summary.json").read_text())
    problem = problem_from_snapshot(directory / "scene_snapshot", task, metadata)
    evaluator = RouteEvaluator(problem)
    checked = 0
    for record in saved["routes"]:
        if not record["is_feasible"]:
            continue
        towers = np.array([[point["x"], point["y"]] for point in record["points"] if point["role"] == "tower"]).reshape(-1, 2)
        result = evaluator.evaluate(Route(towers))
        if not result.is_feasible:
            raise AssertionError(f"published route fails hard checks: {record['id']}")
        np.testing.assert_allclose(result.objectives, [record["objectives"][name] for name in problem.objective_names], rtol=0, atol=1e-9)
        checked += 1
    source = scene_directory(scenes_root(), task.scene_name)
    _verify_snapshot_inputs(source, directory / "scene_snapshot", metadata["input_hashes"], task)
    reproduced = None
    if repeat:
        replay = launch_routing_run(task.model_copy(update={"experiment_name": task.experiment_name + "-repeat"}), report,
                                    output_root=output_root / "runs")
        reproduced = (replay / "routes.json").read_bytes() == (directory / "routes.json").read_bytes()
        if not reproduced:
            raise AssertionError("same-seed routing artifacts did not reproduce")
    result = {"passed": checked > 0, "scene_name": task.scene_name, "output_dir": str(directory), "shape": problem.dem.shape,
        "checked_feasible": checked, "hard_violation_count": 0, "source_hashes_unchanged": True,
        "independent_snapshot": True, "same_seed_reproduced": reproduced,
        "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, "summary": summary}
    write_routing_json(output_root / "verified.json", result)
    if not checked:
        raise AssertionError("no feasible route found in this acceptance task; diagnostics retained")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--repeat", action="store_true")
    args = parser.parse_args()
    task = RoutingRunConfig.model_validate(json.loads(args.config.read_text()))
    result = validate_routing(task, args.output_root, repeat=args.repeat)
    print(json.dumps({name: result[name] for name in ("scene_name", "checked_feasible", "peak_rss_mib", "same_seed_reproduced")}))


if __name__ == "__main__":
    main()
