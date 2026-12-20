"""Versioned routing records, without site-only fields or invented normalization."""

from dataclasses import asdict
import json
import hashlib
import math
import os
from pathlib import Path
import platform
import subprocess
import time

import numpy as np
import torch

from algorithms.routing.types import RoutingResult
from experiments.auto_result_retention import auto_marker_fields
from experiments.output_writer import write_csv
from experiments.routing_geometry_report import route_geometry_fields
from modeling.routing.types import EXISTING_LINE_CROSSINGS
from modeling.routing.context import RoutingProblem
from modeling.routing.evaluator import RouteEvaluator, tower_cache_budget
from modeling.routing.existing_lines import existing_line_report
from modeling.routing.geometry import checkpoint_tower_indices, turn_report
from modeling.routing.building_clearance import clearance_report


def json_safe(value):
    if isinstance(value, np.ndarray):
        return json_safe(value.tolist())
    if isinstance(value, np.generic):
        return json_safe(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    return value


def write_routing_json(path: Path, value) -> None:
    path.write_text(json.dumps(json_safe(value), ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def build_route_report(problem: RoutingProblem, result: RoutingResult, index: int, evaluator: RouteEvaluator) -> dict:
    route, saved = result.routes[index], result.evaluations[index]
    evaluation = evaluator.evaluate(route, report=True)
    if evaluation.is_feasible != saved.is_feasible or not np.allclose(evaluation.objectives, saved.objectives, rtol=1e-10, atol=1e-8):
        raise RuntimeError("routing output disagrees with search validation")
    return evaluated_route_report(problem, route, evaluation, f"route-{index + 1:06d}", is_pareto=True, saved=saved)


def engineering_clearance_fields(problem):
    if problem.engineering_rules_version != 1:
        return {}
    return {"engineering_rules_version": 1, "highrise_clearance_m": problem.highrise_clearance_m,
            "parallel_line_clearance_m": problem.constraints.parallel_line_clearance_m,
            "edge_conductor_clearance_status": "pending_verification"}


def checkpoint_report_fields(problem) -> dict:
    if problem.checkpoint is None:
        return {}
    ta, tb = problem.checkpoint
    ta_lng, ta_lat = problem.frame.to_wgs84((float(ta[0]), float(ta[1])))
    tb_lng, tb_lat = problem.frame.to_wgs84((float(tb[0]), float(tb[1])))
    return {
        "checkpoint": {
            "entry": {"x": float(ta[0]), "y": float(ta[1]), "longitude_deg": ta_lng, "latitude_deg": ta_lat},
            "exit": {"x": float(tb[0]), "y": float(tb[1]), "longitude_deg": tb_lng, "latitude_deg": tb_lat},
        }
    }


def evaluated_route_report(problem, route, evaluation, route_id, *, is_pareto, saved=None):
    saved = evaluation if saved is None else saved
    points = route.points(problem.start, problem.end)
    objectives = dict(zip(problem.objective_names, saved.objectives, strict=True))
    objectives["tower_investment_wan"] = evaluation.objectives[0]
    lines = existing_line_report(problem, points, evaluation.elevations)
    if EXISTING_LINE_CROSSINGS in objectives:
        if objectives[EXISTING_LINE_CROSSINGS] != lines[EXISTING_LINE_CROSSINGS]:
            raise RuntimeError("existing-line objective disagrees with reported geometry")
        objectives[EXISTING_LINE_CROSSINGS] = lines[EXISTING_LINE_CROSSINGS]
    geometry = route_geometry_fields(asdict(problem.frame), [
        {"x": x, "y": y, "z": z} for (x, y), z in zip(points, evaluation.elevations, strict=True)])
    if problem.checkpoint is not None:
        cp_indices = checkpoint_tower_indices(route.towers, problem.checkpoint)
        if cp_indices is not None:
            for idx in cp_indices:
                geometry["points"][idx + 1]["fixed_checkpoint"] = True
    costs = evaluation.tower_costs
    if problem.icing_profile is not None:
        costs = [{**cost, **problem.icing_profile.tower_record((point["longitude_deg"], point["latitude_deg"]), point["z"])}
                 for cost, point in zip(costs, geometry["points"][1:-1], strict=True)]
    return json_safe({"id": route_id, "objectives": objectives,
        "is_feasible": saved.is_feasible, "is_pareto": is_pareto, "violations": saved.violations,
        "violation_details": evaluation.violation_details,
        **clearance_report(problem, route.towers), **engineering_clearance_fields(problem),
        **lines,
        **geometry, "tower_costs": costs,
        "spans": evaluation.spans, **turn_report(points),
        "tower_slopes_deg": evaluation.tower_slopes_deg, "tower_ranges_m": evaluation.tower_ranges_m})


def _reference_record(problem, item, index):
    line = evaluated_route_report(item.problem, item.route, item.evaluation, f"reference-{index:02d}", is_pareto=False)
    if item.profile is not None:
        line["violation_details"] = item.profile.details
        return {"kind": "near", "locations": item.profile.locations,
                "severe_count": item.profile.severe_count, "route": line}
    old = getattr(problem, item.endpoint)
    lng, lat = problem.frame.to_wgs84(tuple(old))
    return {"kind": "relocated", "endpoint": item.endpoint, "locations": 0, "severe_count": 0,
            "distance_m": np.linalg.norm(getattr(item.problem, item.endpoint) - old),
            "original": {"x": old[0], "y": old[1], "longitude_deg": lng, "latitude_deg": lat},
            "route": line}


def write_routing_outputs(directory: Path, problem: RoutingProblem, result: RoutingResult,
                          form: dict, metadata: dict, elapsed_s: float, *, timings: dict | None = None, reporter=None,
                          relaxation: dict | None = None) -> dict:
    write_started = time.perf_counter()
    published = result.published_indices
    numbers = {index: number for number, index in enumerate(result.pareto_indices, 1)}

    def solution_record(index):
        evaluation = result.evaluations[index]
        return json_safe({"route_id": f"route-{index + 1:06d}", **engineering_clearance_fields(problem), **reports[index]["objectives"],
            "tortuosity_k": reports[index]["tortuosity_k"], "min_building_clearance_m": reports[index]["min_building_clearance_m"],
            "is_feasible": evaluation.is_feasible, "is_pareto": True, **evaluation.violations})

    header = {**engineering_clearance_fields(problem), **checkpoint_report_fields(problem),
              "schema_version": 1, "problem_type": "routing", "scene_name": form["scene_name"],
              "objective_names": problem.objective_names, "building_clearance_target_m": problem.building_clearance_target_m,
              "building_clearance_filter_m": problem.building_clearance_filter_m,
              "frame": asdict(problem.frame), "data_version": metadata["data_version"]}
    if result.references:
        header["references"] = [_reference_record(problem, ref, i) for i, ref in enumerate(result.references, 1)]
    if relaxation is not None:
        header["relaxation"] = relaxation
    evaluator = RouteEvaluator(problem).cache_geometry_checks(tower_cache_budget(problem, form["algorithm"]["context_cache_mib"]))
    reports = {}
    with (directory / "routes.json").open("w", encoding="utf-8") as stream:
        stream.write(json.dumps(json_safe(header), ensure_ascii=False, allow_nan=False)[:-1] + ', "routes": [\n')
        for written, index in enumerate(published):
            if reporter is not None and written % form["algorithm"]["evaluation_batch_size"] == 0:
                reporter(.9 + .08 * written / len(published), "report", f"正在逐批写出完整线路报告 {written}/{len(published)}")
            reports[index] = build_route_report(problem, result, index, evaluator)
            reports[index]["number"] = numbers[index]
            if written:
                stream.write(',\n')
            json.dump(reports[index], stream, ensure_ascii=False, allow_nan=False)
        stream.write('\n]}\n')
    records = [solution_record(i) for i in published]
    fields = list(records[0]) if records else ["route_id", *engineering_clearance_fields(problem), *problem.objective_names, "tortuosity_k", "min_building_clearance_m", "is_feasible", "is_pareto"]
    write_csv(directory / "solutions.csv", records, fields)
    write_csv(directory / "pareto_solutions.csv", records, fields)
    repository = Path(__file__).resolve().parents[1]
    commit = os.getenv("SOURCE_REVISION")
    if commit is None and (repository / ".git").exists():
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repository, capture_output=True, text=True, check=True).stdout.strip()
    sources = [*repository.joinpath("algorithms/routing").rglob("*.py"), *repository.glob("modeling/routing/*.py")]
    sources.append(repository / "algorithms/routing/pilot_reference/provenance.json")
    sources.extend(repository / name for name in ("algorithms/common/nsga2.py", "algorithms/common/tensor_nsga2.py", "algorithms/common/pareto.py",
        "modeling/context.py", "config/project_config.py", "config/routing_task.py", "config/default_config.json",
        "experiments/launch_routing_run.py", "experiments/routing_output.py", "experiments/routing_three_mode_output.py",
        "experiments/routing_geometry_report.py", "data_tools/scene_coordinates.py", "experiments/compute_resources.py",
        "plugins/routing_plugin.py"))
    if problem.icing_profile is not None:
        sources.extend([repository / "experiments/routing_icing.py", repository / "config/routing_engineering.py",
                        repository / "data/reference" / f"{problem.icing_profile.version}.geojson"])
    source_hashes = {str(path.relative_to(repository)): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(sources)}
    output_s = time.perf_counter() - write_started
    write_routing_json(directory / "run_summary.json", {**engineering_clearance_fields(problem),
        **checkpoint_report_fields(problem), "schema_version": 1, "problem_type": "routing",
        "algorithm": "routing_nsga2", "scene_name": form["scene_name"], "experiment_name": form["experiment_name"],
        **auto_marker_fields(form["scene_name"], "routing"),
        "building_clearance_target_m": problem.building_clearance_target_m,
              "building_clearance_filter_m": problem.building_clearance_filter_m, "objective_names": problem.objective_names, "n_candidates": len(result.routes),
        "n_feasible": sum(value.is_feasible for value in result.evaluations), "n_pareto": len(result.pareto_indices),
        "n_solutions": len(published), "no_feasible_solution": not published, "tower_count_lower": result.lower,
        "initial_tower_upper": result.initial_upper, "final_tower_upper": result.final_upper,
        "expansions": result.expansions, "evaluation_count": result.evaluation_count,
        "generation_count": result.generation_count, "initialization_evaluations": result.initialization_evaluations,
        "validation_evaluations": result.execution.get("validated_routes", 0),
        "output_evaluations": len(published),
        "stop_reason": result.stop_reason, "elapsed_s": elapsed_s + output_s, "clearance_status": "净空未校核",
        **({"unreachable_endpoints": result.unreachable_endpoints} if result.unreachable_endpoints else {}),
        **({"relaxation": {k: v for k, v in relaxation.items() if k != "route_issues"}} if relaxation is not None else {}),
        "execution": "CPU" if result.execution.get("devices", ["cpu"]) == ["cpu"] else "CUDA + CPU exact checks",
        "requested_devices": result.execution.get("requested_devices"), "devices": result.execution.get("devices"),
        "requested_cpu_threads": result.execution.get("requested_cpu_threads"),
        "cpu_threads": result.execution.get("cpu_threads"),
        "torch_interop_threads": result.execution.get("torch_interop_threads"),
        "numba_threads": result.execution.get("numba_threads"),
        "omp_threads": result.execution.get("omp_threads"),
        "mkl_threads": result.execution.get("mkl_threads"),
        "openblas_threads": result.execution.get("openblas_threads"),
        "execution_details": result.execution, "git_commit": commit, "python_version": platform.python_version(),
        "numpy_version": np.__version__, "torch_version": torch.__version__, "source_hashes": source_hashes,
        "timings": {**(timings or {}), "output_s": output_s}})
    from experiments.routing_three_mode_output import write_three_mode_outputs
    return write_three_mode_outputs(directory, problem, result, form, metadata, reporter, reports=reports, evaluator=evaluator)
