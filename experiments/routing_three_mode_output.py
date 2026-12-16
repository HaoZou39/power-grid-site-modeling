"""Additive three-mode files. routes.json stays the published front."""

from __future__ import annotations

import logging
import os
import platform
import subprocess
import time
from pathlib import Path

import numpy as np

from algorithms.routing.pareto import routing_front_indices
from algorithms.routing.clearance_screen import clearance_front
from algorithms.routing.terrain_refinement import TowerTerrainRefiner
from algorithms.routing.three_mode import (
    horizontal_tortuosity,
    SCHEMA_VERSION,
    build_filtered_portfolio,
    legacy_portfolio_message,
)
from config.project_config import load_default_config
from algorithms.routing.types import RoutingResult
from experiments.case_artifacts import number_routing_routes
from experiments.routing_output import (
    build_route_report, checkpoint_report_fields, engineering_clearance_fields, evaluated_route_report, write_routing_json,
)
from modeling.routing.building_clearance import reference_gaps
from modeling.routing.context import RoutingProblem
from modeling.routing.evaluator import RouteEvaluator, tower_cache_budget
from modeling.routing.geometry import checkpoint_tower_indices
from modeling.routing.types import EXISTING_LINE_CROSSINGS, Route

logger = logging.getLogger("site-modeling.routing-three-mode")
ALL_PARETO_NAME = "routes_all_pareto.json"
GROUPS_NAME = "routing_a5_groups.json"
RECOMMENDATIONS_NAME = "routing_recommendations.json"
MANIFEST_NAME = "routing_portfolio_manifest.json"


def _revision(repository: Path) -> str | None:
    commit = os.getenv("SOURCE_REVISION")
    if commit is None and (repository / ".git").exists():
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repository, capture_output=True, text=True, check=True,
        ).stdout.strip()
    return commit


def write_three_mode_documents(directory: Path, header: dict, geometries: list[dict], portfolio: dict,
                               provenance: dict, *, experiment_id: str, screened: list[dict] | None = None) -> None:
    geometries = number_routing_routes(geometries)
    identities = [item["id"] for item in geometries]
    if len(identities) != len(set(identities)):
        raise RuntimeError("full Pareto route ids are not unique")
    catalog = geometries if screened is None else screened
    by_id = {item["id"]: item for item in catalog}
    if len(by_id) != len(catalog):
        raise RuntimeError("duplicate route in filtered catalog")
    for group in portfolio["groups"]:
        for route_id in group["member_route_ids"]:
            if route_id not in by_id:
                raise RuntimeError(f"group member {route_id} has no saved geometry")
    for item in portfolio["recommendations"]:
        if item["route_id"] not in by_id:
            raise RuntimeError(f"recommendation {item['route_id']} has no saved geometry")
    filtered = list(portfolio["filtered_route_ids"])
    representatives = {group["representative_route_id"] for group in portfolio["groups"]}
    if set(filtered) != representatives or any(route_id not in by_id for route_id in filtered):
        raise RuntimeError("filtered routes are not saved A5 representatives")
    for geometry, value in zip(catalog, portfolio["tortuosity_k"], strict=True):
        if "terrain_variant" in geometry:
            geometry["terrain_variant"]["number"] = geometry["number"]
        if screened is not None:
            geometry = geometry["terrain_variant"]
        geometry["tortuosity_k"] = value
        geometry["tortuosity_status"] = "invalid" if value is None else "ok"
    write_routing_json(directory / ALL_PARETO_NAME, {**header, "routes": geometries, "pareto_complete": True,
        **({"screened_routes": screened} if screened is not None else {})})
    write_routing_json(directory / GROUPS_NAME, {
        "schema_version": SCHEMA_VERSION,
        "engineering_equivalence": False,
        "groups": portfolio["groups"],
    })
    write_routing_json(directory / RECOMMENDATIONS_NAME, {
        "schema_version": SCHEMA_VERSION,
        "method": "unused",
        "recommended_route_ids": [],
        "recommendations": [],
        "note": "展示不再使用推荐算法。文件保留，避免旧目录缺这个名字。",
    })
    counts = portfolio["counts"]
    limit = portfolio["max_tortuosity"]
    rule = "manual-k" if limit is None else f"tortuosity<={limit:g}-before-a5"
    legacy_bend = "bend3-" if geometries and "bend_sum_rad" in geometries[0]["objectives"] else ""
    building_rule = ""
    if portfolio.get("building_clearance_merge_tolerance_m") is not None:
        building_rule = f'-building-status-and-gap{portfolio["building_clearance_merge_tolerance_m"]:g}'
    count_rule = "-equal-line-count" if EXISTING_LINE_CROSSINGS in header.get("objective_names", ()) else ""
    write_routing_json(directory / MANIFEST_NAME, {
        "schema_version": SCHEMA_VERSION,
        "status": "complete",
        "scene_id": header.get("scene_name"),
        "experiment_id": experiment_id,
        "data_version": header.get("data_version"),
        "algorithm_version": f"A5-hausdorff20-tower0-length30-{legacy_bend}crossing10{building_rule}{count_rule}+{rule}",
        "source_revision": provenance.get("source_revision"),
        "all_pareto_count": len(geometries),
        **({"clearance_screen": portfolio["clearance_screen"]} if screened is not None else {}),
        "filtered_count": counts["filtered"],
        "filtered_route_ids": filtered,
        **({"terrain_refinement": portfolio["terrain_refinement"]} if "terrain_refinement" in portfolio else {}),
        "max_tortuosity": limit,
        "search_preferred_k": portfolio.get("search_preferred_k"),
        "min_display_k": portfolio.get("min_display_k"),
        "tortuosity_eligible_count": counts["tortuosity_eligible"],
        "tortuosity_rejected_count": counts["tortuosity_rejected"],
        "tortuosity_invalid_count": counts["tortuosity_invalid"],
        "a5_group_count": counts["a5_groups"],
        "recommended_count": None,
        "files": {
            "all_pareto": {"name": ALL_PARETO_NAME, "source": "result.pareto_indices"},
            "groups": {"name": GROUPS_NAME, "source": "A5 after geometry validation, trace only"},
            "recommendations": {"name": RECOMMENDATIONS_NAME, "source": "unused by the two-mode display"},
            "published": {"name": "routes.json", "source": "result.published_indices"},
        },
        "subset": ("FILTERED ⊆ REFINED_CLEARANCE_FRONT" if screened is not None else "FILTERED ⊆ TORTUOSITY_ELIGIBLE ⊆ ALL_PARETO"),
        "retention": provenance.get("retention"),
        "python_version": platform.python_version(),
    })


def write_legacy_manifest(directory: Path, scene_name: str, published_count: int, recorded_pareto_count: int | None) -> None:
    write_routing_json(directory / MANIFEST_NAME, {
        "schema_version": SCHEMA_VERSION,
        "status": "legacy_published_only",
        "scene_id": scene_name,
        "experiment_id": directory.name,
        "all_pareto_count": None,
        "a5_group_count": None,
        "recommended_count": None,
        "published_count": published_count,
        "recorded_pareto_count": recorded_pareto_count,
        "message": legacy_portfolio_message(published_count, recorded_pareto_count),
        "files": {"published": {"name": "routes.json", "source": "historical published routes"}},
    })


def display_completion_message(outcome: dict | None) -> str:
    if outcome and outcome.get("status") == "failed":
        detail = outcome.get("message") or "筛选方案没有生成。"
        return f"优化已完成，已发布线路已保存。{detail}"
    return "优化已完成。已发布线路、完整帕累托前沿和筛选方案已保存。"


def _record_display_stages(directory: Path, *, all_pareto_saved: bool, filtered_saved: bool,
                           seconds: float, output_evaluations: int,
                           message: str | None = None, counts: dict | None = None, terrain: dict | None = None,
                           display_k: dict | None = None) -> None:
    summary_path = directory / "run_summary.json"
    if not summary_path.is_file():
        return
    import json
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["optimization_completed"] = True
    summary["published_routes_saved"] = (directory / "routes.json").is_file()
    summary["all_pareto_saved"] = all_pareto_saved
    summary["filtered_saved"] = filtered_saved
    summary["three_mode"] = all_pareto_saved and filtered_saved
    summary["three_mode_status"] = "complete" if summary["three_mode"] else "failed"
    summary["three_mode_seconds"] = seconds
    summary["output_evaluations"] = output_evaluations
    if "elapsed_s" in summary:
        summary["elapsed_s"] += seconds
    summary.setdefault("timings", {})["three_mode_s"] = seconds
    if terrain is not None:
        summary["timings"]["terrain_refinement_s"] = terrain["seconds"]
        summary["output_evaluations"] += terrain["reevaluated_routes"]
    if counts is not None:
        summary["three_mode_counts"] = counts
    if display_k:
        summary.update(display_k)
    if message:
        summary["three_mode_message"] = message
    write_routing_json(summary_path, summary)


def write_three_mode_outputs(directory: Path, problem: RoutingProblem, result: RoutingResult,
                             form: dict, metadata: dict, reporter=None, *, reports: dict | None = None,
                             evaluator: RouteEvaluator | None = None) -> dict:
    """Write the full front after routes.json. A failure here does not remove that file."""
    started = time.perf_counter()
    repository = Path(__file__).resolve().parents[1]
    reports = {} if reports is None else reports
    try:
        geometries, portfolio, screened = build_from_result(problem, result, form, reporter, reports, evaluator)
        header = {
            **engineering_clearance_fields(problem), **checkpoint_report_fields(problem),
            "schema_version": 1, "problem_type": "routing", "scene_name": form["scene_name"],
            "objective_names": problem.objective_names, "building_clearance_target_m": problem.building_clearance_target_m,
              "building_clearance_filter_m": problem.building_clearance_filter_m,
            "frame": header_frame(problem), "data_version": metadata["data_version"],
        }
        write_three_mode_documents(directory, header, geometries, portfolio, {
            "source_revision": _revision(repository),
            "retention": (
                "自动选线结果仍只保留每个场景最近 2 次已完成任务。"
                "完整帕累托前沿和筛选方案随该任务目录保存，不表示更早的自动任务会被永久留下。"
            ),
        }, experiment_id=form["experiment_name"], screened=screened)
    except Exception as exc:
        logger.exception("filtered portfolio output failed after routes.json was written")
        seconds = time.perf_counter() - started
        message = f"筛选方案没有生成：{exc}"
        write_routing_json(directory / MANIFEST_NAME, {
            "schema_version": SCHEMA_VERSION,
            "status": "failed",
            "scene_id": form["scene_name"],
            "experiment_id": form["experiment_name"],
            "message": message,
            "optimization_completed": True,
            "published_routes_saved": (directory / "routes.json").is_file(),
            "all_pareto_saved": False,
            "filtered_saved": False,
            "published_file": "routes.json",
        })
        _record_display_stages(directory, all_pareto_saved=False, filtered_saved=False, seconds=seconds,
                               output_evaluations=len(reports), message=message)
        return {"status": "failed", "seconds": seconds, "message": message}
    seconds = time.perf_counter() - started
    _record_display_stages(
        directory, all_pareto_saved=True, filtered_saved=True, seconds=seconds, output_evaluations=len(reports),
        counts=portfolio["counts"], terrain=portfolio.get("terrain_refinement"),
        display_k={key: portfolio[key] for key in ("search_preferred_k", "min_display_k")},
    )
    return {"status": "complete", "seconds": seconds, "counts": portfolio["counts"]}


def header_frame(problem: RoutingProblem) -> dict:
    from dataclasses import asdict
    return asdict(problem.frame)


def build_from_result(problem: RoutingProblem, result: RoutingResult, form: dict, reporter,
                      reports: dict, evaluator: RouteEvaluator | None):
    pareto = list(result.pareto_indices)
    if evaluator is None:
        evaluator = RouteEvaluator(problem).cache_geometry_checks(
            tower_cache_budget(problem, form["algorithm"]["context_cache_mib"]),
        )
    geometries = []
    batch = max(int(form["algorithm"]["evaluation_batch_size"]), 1)
    for position, index in enumerate(pareto):
        if reporter is not None and position % batch == 0:
            reporter(0.98, "report", f"正在写出完整帕累托线路 {position}/{len(pareto)}")
        if index not in reports:
            reports[index] = build_route_report(problem, result, index, evaluator)
        geometries.append(reports[index])

    config = load_default_config().routing_result
    threshold = problem.building_clearance_filter_m
    candidates = geometries
    if threshold is not None:
        if reporter:
            reporter(0.98, "report", "正在按塔基建筑净距筛选全部可行候选")
        front, evaluations, qualified = clearance_front(result, evaluator, batch)
        candidates = [evaluated_route_report(problem, result.routes[i], evaluations[i], f"route-{i + 1:06d}", is_pareto=True)
                      for i in front]
    tolerance = config.building_clearance_merge_tolerance_m if problem.building_clearance_target_m is not None else None
    portfolio = _portfolio(candidates, problem.objective_names, None, tolerance)
    if tolerance is not None:
        portfolio["building_clearance_merge_tolerance_m"] = tolerance
    started = time.perf_counter()
    representatives = portfolio["filtered_route_ids"]
    reevaluated = refine_display_routes(candidates, representatives, evaluator, config, reporter)
    elapsed = time.perf_counter() - started
    screened = None
    if threshold is not None:
        screened = _screened_refined_front(problem, candidates, geometries)
        portfolio = _portfolio([row["terrain_variant"] for row in screened], problem.objective_names, None)
        counts = {"qualified": qualified, "qualified_front": len(candidates), "refined": len(representatives), "refined_front": len(screened)}
        portfolio["clearance_screen"] = {"threshold_m": threshold, **counts}
        portfolio["counts"].update(all_pareto=len(geometries), **counts)
    ids = set(portfolio["filtered_route_ids"])
    portfolio["min_display_k"] = min((row["terrain_variant"]["tortuosity_k"]
                                      for row in candidates if row["id"] in ids), default=None)
    portfolio["search_preferred_k"] = config.max_tortuosity
    portfolio["terrain_refinement"] = {"seconds": elapsed, "reevaluated_routes": reevaluated,
        "criterion": "tower_footprint_range_m", "range_tolerance_m": config.terrain_range_tolerance_m,
        "step_m": config.terrain_step_m, "directions": config.terrain_directions, "passes": config.terrain_passes,
        "expansion_stages_m": config.terrain_expansion_stages_m, "expansion_directions": config.terrain_expansion_directions}
    return geometries, portfolio, screened


def _screened_refined_front(problem, candidates, originals):
    refined = [row for row in candidates if "terrain_variant" in row]
    variants = [row["terrain_variant"] for row in refined]
    threshold = problem.building_clearance_filter_m
    for variant in variants:
        towers = np.array([[p["x"], p["y"]] for p in variant["points"][1:-1]], dtype=float).reshape(-1, 2)
        if problem.checkpoint is not None and len(towers) >= 2:
            indices = checkpoint_tower_indices(towers, problem.checkpoint)
            if indices is not None:
                keep = np.ones(len(towers), dtype=bool)
                keep[list(indices)] = False
                towers = towers[keep]
        if len(towers):
            gaps = reference_gaps(problem.landuse, towers, problem.constraints.tower_radius_m, threshold)
            if np.any(gaps < threshold):
                raise RuntimeError(f"精修后的路线未达到建筑净距门槛：{variant['id']}")
    indices = routing_front_indices(_values(variants, problem.objective_names), np.ones(len(variants), dtype=bool))
    screened = [refined[i] for i in indices]
    # Shared IDs keep their original display numbers. Additional IDs continue the sequence.
    numbers = {row["id"]: number for number, row in enumerate(originals, 1)}
    for row in screened:
        number = numbers.setdefault(row["id"], len(numbers) + 1)
        row["number"] = row["terrain_variant"]["number"] = number
        row["terrain_variant"]["is_pareto"] = True
    return screened


def _values(rows, names):
    return np.asarray([[row["objectives"][key] for key in names] for row in rows], dtype=float).reshape(-1, len(names))


def _portfolio(rows, names, limit, tolerance=None):
    lines = [np.array([[p["x"], p["y"]] for p in row["points"]]) for row in rows]
    return build_filtered_portfolio([row["id"] for row in rows], _values(rows, names), lines,
                                    max_tortuosity=limit, building_tolerance=tolerance, objective_names=names)


def _refine_representatives(by_id, filtered_ids, evaluator, config, reporter):
    refiner = TowerTerrainRefiner(evaluator, config)
    problem = evaluator.problem

    def ratio(route):
        k = horizontal_tortuosity(route.points(problem.start, problem.end))
        if k is None:
            raise RuntimeError("塔位微调的线路曲折系数无效")
        return k

    prepared = []
    shortest = None
    for pos, route_id in enumerate(filtered_ids):
        if reporter is not None:
            reporter(0.98, "report", f"正在优化塔基地形 {pos + 1}/{len(filtered_ids)}")
        points = by_id[route_id]["points"]
        route = Route(np.asarray([[p["x"], p["y"]] for p in points[1:-1]], dtype=float).reshape(-1, 2))
        k = ratio(route)
        if k <= config.max_tortuosity and (shortest is None or k < shortest[0]):
            shortest = k, pos, route
        improved, metrics = refiner.refine(route)
        prepared.append((improved, metrics, ratio(improved)))

    # Only one original representative is reconsidered if all short options would disappear.
    if shortest is not None and all(k > config.max_tortuosity for _, _, k in prepared):
        _, pos, route = shortest
        improved, metrics = refiner.refine(route, max_tortuosity=config.max_tortuosity)
        prepared[pos] = improved, metrics, ratio(improved)
    return prepared


def refine_display_routes(geometries, filtered_ids, evaluator, config, reporter=None):
    """Attach the refined geometry only to representatives. Parent records are the original search front."""
    by_id = {r["id"]: r for r in geometries}
    prepared = _refine_representatives(by_id, filtered_ids, evaluator, config, reporter)
    variants = []
    reevaluated = 0
    for route_id, (improved, metrics, k) in zip(filtered_ids, prepared, strict=True):
        source = by_id[route_id]
        if metrics["moved_towers"]:
            reevaluated += 1
            checked = evaluator.evaluate(improved, report=True)
            if not checked.is_feasible:
                raise RuntimeError(f"塔位微调未通过整线复核：{route_id}")
            variant = evaluated_route_report(evaluator.problem, improved, checked, route_id, is_pareto=False)
        else:
            variant = dict(source)
        if variant["objectives"]["tower_investment_wan"] > source["objectives"]["tower_investment_wan"]:
            raise RuntimeError(f"塔位微调增加了整线投资预算：{route_id}")
        if evaluator.problem.existing_lines and variant["existing_line_crossing_count"] > source["existing_line_crossing_count"]:
            raise RuntimeError(f"塔位微调增加了既有线路交叉次数：{route_id}")
        for key in ("length_3d_m", "crossing_3d_m"):
            metrics[key + "_delta"] = variant["objectives"][key] - source["objectives"][key]
        variant.update(terrain_refinement=metrics, tortuosity_k=k, tortuosity_status="ok")
        variants.append(variant)
        source["terrain_variant"] = variant

    pool = geometries + variants
    if variants:
        objectives = np.array([[r["objectives"][key] for key in evaluator.problem.objective_names] for r in pool])
        front = set(routing_front_indices(objectives, np.ones(len(pool), dtype=bool)))
        for i, variant in enumerate(variants, len(geometries)):
            variant["is_pareto"] = i in front
    return reevaluated
