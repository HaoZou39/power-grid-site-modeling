"""Two-segment coupled search and whole-route exact verification for a fixed checkpoint pair."""

from __future__ import annotations

from dataclasses import replace
from itertools import chain, islice, product, zip_longest
import time
from typing import Callable

import numpy as np
from shapely.geometry import Point

from config.project_config import RoutingConfig, load_default_config
from modeling.routing.context import RoutingProblem
from modeling.routing.endpoint_preflight import unreachable_endpoints
from modeling.routing.evaluator import RouteEvaluator, tower_cache_budget
from modeling.routing.pricing import checkpoint_prices
from modeling.routing.types import Route
from .archive import merge_similar_front
from .clearance_screen import clearance_front, meets_clearance
from .pareto import routing_front_indices
from .ranges import minimum_towers
from .types import ENDPOINT_UNREACHABLE, ENGINEERING_DISCONNECTED, RoutingResult


def _select_segment_routes(result, problem, config, max_keep, summary):
    checked = {}
    indices = list(result.published_indices or result.pareto_indices)
    summary["feasible_count"] = sum(int(e.is_feasible) for e in result.evaluations)
    if problem.building_clearance_filter_m is not None and result.routes:
        front, checked, count = clearance_front(result, RouteEvaluator(problem), config.evaluation_batch_size)
        indices = front.tolist()
        summary.update(clearance_qualified=count, clearance_front=len(indices))
    return _representatives(result, indices, max_keep, checked)


def _representatives(result, indices, max_keep, checked):
    if not indices:
        return []
    if len(indices) <= max_keep:
        return [result.routes[i] for i in indices]
    values = np.array([checked.get(i, result.evaluations[i]).objectives for i in indices], dtype=float)
    span = np.ptp(values, axis=0)
    minimum = values.min(axis=0)
    score = ((values - minimum) / np.where(span > 0, span, 1.0)).sum(axis=1)
    order = np.argsort(score, kind="stable")
    chosen: list[int] = []
    seen: set[int] = set()
    for col in np.flatnonzero(span > 0):
        if len(chosen) >= max_keep:
            break
        idx = indices[int(order[np.flatnonzero(values[order, col] == minimum[col])[0]])]
        if idx not in seen:
            seen.add(idx)
            chosen.append(idx)
    for pos in order:
        if len(chosen) >= max_keep:
            break
        idx = indices[int(pos)]
        if idx not in seen:
            seen.add(idx)
            chosen.append(idx)
    return [result.routes[i] for i in chosen]


def _alternatives(result, problem, selected, config, limit):
    seen = {route.towers.tobytes() for route in selected}
    ids = []
    for i, (route, ev) in enumerate(zip(result.routes, result.evaluations, strict=True)):
        if not ev.is_feasible:
            continue
        key = route.towers.tobytes()
        if key not in seen:
            ids.append(i)
            seen.add(key)
    if problem.building_clearance_filter_m is not None:
        kept = []
        for offset in range(0, len(ids), config.evaluation_batch_size):
            batch = ids[offset:offset + config.evaluation_batch_size]
            passed = meets_clearance(problem, [result.routes[i] for i in batch])
            kept.extend(i for i, ok in zip(batch, passed) if ok)
        ids = kept
    return _representatives(result, ids, limit, {})


def _retry_pairs(prefix, suffix, more_prefix, more_suffix, capacity):
    groups = zip_longest(product(more_prefix, suffix), product(prefix, more_suffix),
                         product(more_prefix, more_suffix))
    return islice((pair for pair in chain.from_iterable(groups) if pair is not None), capacity)


def _scaled_reporter(reporter: Callable[[float, str, str], None] | None,
                     low: float, high: float, prefix: str) -> Callable[[float, str, str], None] | None:
    if reporter is None:
        return None

    def wrapped(progress: float, stage: str, message: str) -> None:
        clamped = min(max(float(progress), 0.0), 1.0)
        reporter(low + (high - low) * clamped, stage, f"{prefix}{message}")

    return wrapped


def _segment_summary(result: RoutingResult, generations: int) -> dict:
    return {
        "max_generations": generations,
        "generation_count": result.generation_count,
        "evaluation_count": result.evaluation_count,
        "pareto_count": len(result.pareto_indices),
        "published_count": len(result.published_indices),
        "stop_reason": result.stop_reason,
    }


def _empty_result_message(info, problem, evaluations):
    reasons = []
    for key, label in (("prefix", "前段（起点到卡口入口塔）"), ("suffix", "后段（卡口出口塔到终点）")):
        if info[key + "_candidates"]:
            continue
        summary = info[key]
        if summary["feasible_count"] and summary.get("clearance_qualified") == 0:
            reasons.append(f"{label}没有线路达到 {problem.building_clearance_filter_m:g} m 建筑净距。")
        else:
            reasons.append(f"{label}在本次搜索预算内未找到合规线路。")
    if not reasons:
        conflicts = []
        if any(e.violations["tower_overlap_m"] > 0 for e in evaluations):
            conflicts.append("塔基重叠")
        if any(e.violations["invalid_geometry"] > 0 for e in evaluations):
            conflicts.append("线路自交或几何无效")
        why = "，发现" + "、".join(conflicts) if conflicts else ""
        reasons.append(f"前后段都有候选，但拼合后未通过整线复核{why}。请检查卡口顺序和塔位。")
    return "".join(reasons) + "目前不能据此判定无解。"


def _allocate_generations(total: int, prefix_dist: float, suffix_dist: float) -> tuple[int, int]:
    if total <= 1:
        return 1, 1
    d1, d2 = max(prefix_dist, 1.0), max(suffix_dist, 1.0)
    prefix = int(round(total * d1 / (d1 + d2)))
    prefix = max(1, min(total - 1, prefix))
    return prefix, max(1, total - prefix)


def checkpoint_routing_search(problem: RoutingProblem, config: RoutingConfig,
                              run_single: Callable[..., RoutingResult],
                              reporter: Callable[[float, str, str], None] | None = None, *,
                              flow_rgb: np.ndarray | None = None) -> RoutingResult:
    if problem.checkpoint is None:
        raise ValueError("checkpoint_routing_search requires problem.checkpoint")
    reference = RouteEvaluator(problem)
    ta, tb = problem.checkpoint
    delta = tb - ta
    heading = delta / np.linalg.norm(delta)
    radius = float(problem.constraints.tower_radius_m)
    # 防止前后段新增塔与两基卡口塔发生 2 * tower_radius_m 重叠；端点本身不受 no_tower_zones 约束。
    guard_zones = (
        (Point(float(ta[0]), float(ta[1])).buffer(radius, quad_segs=32),
         Point(float(tb[0]), float(tb[1])).buffer(radius, quad_segs=32))
        if radius > 0 else ()
    )
    zones = (*problem.no_tower_zones, *guard_zones)
    entry_prices, exit_prices = checkpoint_prices(problem)
    prefix_problem = replace(
        problem,
        start=problem.start,
        end=ta,
        checkpoint=None,
        start_heading=None,
        end_heading=heading,
        end_tower_prices=entry_prices,
        no_tower_zones=zones,
    )
    suffix_problem = replace(
        problem,
        start=tb,
        end=problem.end,
        checkpoint=None,
        start_heading=heading,
        start_tower_prices=exit_prices,
        end_heading=None,
        no_tower_zones=zones,
    )

    search_started = time.perf_counter()
    if reporter:
        reporter(0.0, "preflight", "正在检查起点、卡口两端和终点是否可在最大档距内接出")
    reference.cache_geometry_checks(
        tower_cache_budget(problem, config.context_cache_mib)
    )
    blocked_names: list[str] = []
    for name in unreachable_endpoints(prefix_problem):
        blocked_names.append("start" if name == "start" else "checkpoint_entry")
    for name in unreachable_endpoints(suffix_problem):
        blocked_names.append("checkpoint_exit" if name == "start" else "end")
    preflight_s = time.perf_counter() - search_started
    checkpoint = {"mode": "two_segment_coupled", "entry_local": ta.tolist(), "exit_local": tb.tolist()}
    lower = minimum_towers(prefix_problem) + 2 + minimum_towers(suffix_problem)
    if blocked_names:
        return RoutingResult(
            [], [], [], 0, lower, lower, lower, [],
            ENDPOINT_UNREACHABLE, 0, 0,
            execution={
                "devices": ["cpu"],
                "requested_devices": config.devices,
                "timings": {"endpoint_preflight_s": preflight_s},
                "phase_evaluations": {"checkpoint_search": 0},
                "checkpoint": {**checkpoint, "unreachable_endpoints": blocked_names},
            },
            unreachable_endpoints=tuple(blocked_names),
        )

    prefix_dist = float(np.linalg.norm(ta - problem.start))
    suffix_dist = float(np.linalg.norm(problem.end - tb))
    gen1, gen2 = _allocate_generations(config.max_generations, prefix_dist, suffix_dist)
    cfg1 = replace(config, max_generations=gen1)
    cfg2 = replace(config, max_generations=gen2, seed=config.seed + 1)

    segments: list[RoutingResult] = []
    timings = {"endpoint_preflight_s": preflight_s}
    for name, part, cfg, low, high, label in (
        ("prefix", prefix_problem, cfg1, 0.02, 0.48, "前段（起点→卡口）："),
        ("suffix", suffix_problem, cfg2, 0.48, 0.92, "后段（卡口→终点）："),
    ):
        started = time.perf_counter()
        result = run_single(part, cfg, _scaled_reporter(reporter, low, high, label), flow_rgb=flow_rgb)
        timings[f"{name}_search_s"] = time.perf_counter() - started
        segments.append(result)
        checkpoint[name] = _segment_summary(result, cfg.max_generations)
        if result.stop_reason == ENGINEERING_DISCONNECTED:
            checkpoint["disconnected_segment"] = name
            timings["total_s"] = time.perf_counter() - search_started
            remaining = minimum_towers(suffix_problem) if name == "prefix" else 0
            total_evals = sum(s.evaluation_count for s in segments)
            return RoutingResult(
                routes=[], evaluations=[], pareto_indices=[], expansions=[],
                lower=lower, initial_upper=2 + remaining + sum(s.initial_upper for s in segments),
                final_upper=2 + remaining + sum(s.final_upper for s in segments),
                evaluation_count=total_evals,
                generation_count=sum(s.generation_count for s in segments),
                initialization_evaluations=sum(s.initialization_evaluations for s in segments),
                stop_reason=ENGINEERING_DISCONNECTED,
                execution={
                    **result.execution, "checkpoint": checkpoint, "timings": timings,
                    "phase_evaluations": {"checkpoint_search": total_evals},
                },
            )
    prefix_result, suffix_result = segments
    if reporter:
        reporter(0.93, "validation", "正在拼合前后段并做整线卡口精确复核")
    combine_started = time.perf_counter()
    settings = load_default_config().routing_result
    limit = settings.checkpoint_segment_candidates
    prefix_candidates = _select_segment_routes(prefix_result, prefix_problem, cfg1, limit, checkpoint["prefix"])
    suffix_candidates = _select_segment_routes(suffix_result, suffix_problem, cfg2, limit, checkpoint["suffix"])
    checkpoint_pair = np.vstack([ta, tb])

    routes: list[Route] = []
    evaluations = []
    seen: set[bytes] = set()

    def combine(pairs):
        for pre, suf in pairs:
            towers = np.vstack((pre.towers, checkpoint_pair, suf.towers))
            key = towers.tobytes()
            if key in seen:
                continue
            seen.add(key)
            route = Route(towers)
            routes.append(route)
            evaluations.append(reference.evaluate(route).compact())

    combine(product(prefix_candidates, suffix_candidates))
    first_count = len(routes)
    if evaluations and all(e.violations["invalid_geometry"] or e.violations["tower_overlap_m"] for e in evaluations):
        if reporter:
            reporter(0.94, "validation", "首批拼合有几何冲突，正在用其他已搜索线路补试")
        more_prefix = _alternatives(prefix_result, prefix_problem, prefix_candidates, cfg1, limit)
        more_suffix = _alternatives(suffix_result, suffix_problem, suffix_candidates, cfg2, limit)
        combine(_retry_pairs(prefix_candidates, suffix_candidates, more_prefix, more_suffix, first_count))

    objectives = np.array([e.objectives for e in evaluations], dtype=float).reshape(-1, len(problem.objective_names))
    feasible = np.array([e.is_feasible for e in evaluations], dtype=bool)
    pareto = routing_front_indices(objectives, feasible).tolist() if len(routes) else []
    tolerance = (
        settings.building_clearance_merge_tolerance_m
        if problem.building_clearance_target_m is not None else None
    )
    published = merge_similar_front(
        routes, evaluations, pareto, config.front_merge_distance_m, tolerance, problem.objective_names
    )
    combine_s = time.perf_counter() - combine_started
    total_s = time.perf_counter() - search_started

    total_evals = prefix_result.evaluation_count + suffix_result.evaluation_count + len(routes)
    base_index = prefix_result.evaluation_count + suffix_result.evaluation_count
    eval_indices = np.arange(base_index + 1, base_index + len(routes) + 1, dtype=np.int64)
    eval_times = np.full(len(routes), total_s, dtype=float)

    lower = prefix_result.lower + 2 + suffix_result.lower
    initial_upper = prefix_result.initial_upper + 2 + suffix_result.initial_upper
    final_upper = prefix_result.final_upper + 2 + suffix_result.final_upper
    stop_reason = (
        "completed"
        if prefix_result.stop_reason == "completed" and suffix_result.stop_reason == "completed"
        else f"{prefix_result.stop_reason}/{suffix_result.stop_reason}"
    )

    execution = {
        key: prefix_result.execution[key]
        for key in (
            "search_strategy", "enabled_mechanisms", "evolution_backend",
            "evaluation_backend", "devices", "requested_devices", "dtype",
        )
        if key in prefix_result.execution
    }
    execution.setdefault("devices", ["cpu"])
    execution.setdefault("requested_devices", config.devices)
    execution["validation_s"] = combine_s
    execution["validated_routes"] = len(routes)
    execution["phase_evaluations"] = {"checkpoint_search": total_evals}
    execution["timings"] = {
        **timings,
        "combine_and_validation_s": combine_s,
        "total_s": total_s,
    }
    execution["checkpoint"] = {
        **checkpoint,
        "prefix_candidates": len(prefix_candidates),
        "suffix_candidates": len(suffix_candidates),
        "first_candidates": first_count,
        "retry_candidates": len(routes) - first_count,
        "combined_candidates": len(routes),
        "feasible_combined": int(feasible.sum()),
    }
    if not published:
        execution["checkpoint"]["no_route_message"] = _empty_result_message(execution["checkpoint"], problem, evaluations)
    if "flow_matching" in prefix_result.execution or "flow_matching" in suffix_result.execution:
        execution["checkpoint"]["flow_matching"] = {
            "prefix": prefix_result.execution.get("flow_matching"),
            "suffix": suffix_result.execution.get("flow_matching"),
        }

    return RoutingResult(
        routes=routes,
        evaluations=evaluations,
        pareto_indices=pareto,
        evaluation_count=total_evals,
        lower=lower,
        initial_upper=initial_upper,
        final_upper=final_upper,
        expansions=[],
        stop_reason=stop_reason,
        generation_count=prefix_result.generation_count + suffix_result.generation_count,
        initialization_evaluations=prefix_result.initialization_evaluations + suffix_result.initialization_evaluations,
        execution=execution,
        evaluation_indices=eval_indices,
        evaluation_times_s=eval_times,
        published_indices=published,
    )
