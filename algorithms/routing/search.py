"""Evaluation-budgeted NSGA-II on variable-length tower sequences."""

from __future__ import annotations

from dataclasses import asdict, replace
from functools import partial
from typing import Callable
import time

import numpy as np

from config.project_config import RoutingConfig
from modeling.routing.context import RoutingProblem
from modeling.routing.endpoint_preflight import unreachable_endpoints
from modeling.routing.evaluator import RouteEvaluator
from .evaluation_budget import EvaluationBudget
from .ranges import minimum_towers
from .types import EARLY_STOPS, ENDPOINT_UNREACHABLE, ENGINEERING_DISCONNECTED, RoutingResult
from .archive import archive_result


def routing_search(problem: RoutingProblem, config: RoutingConfig,
                   reporter: Callable[[float, str, str], None] | None = None, *,
                   flow_rgb: np.ndarray | None = None) -> RoutingResult:
    if problem.checkpoint is not None:
        from .checkpoint_search import checkpoint_routing_search
        return checkpoint_routing_search(problem, config, _routing_search_single, reporter, flow_rgb=flow_rgb)
    return _routing_search_single(problem, config, reporter, flow_rgb=flow_rgb)


def _routing_search_single(problem: RoutingProblem, config: RoutingConfig,
                           reporter: Callable[[float, str, str], None] | None = None, *,
                           flow_rgb: np.ndarray | None = None) -> RoutingResult:
    from .components import builtin_components
    from .flow_matching.policy import select_flow

    components = builtin_components(config)
    selection = select_flow(config, problem.start, problem.end, has_building_clusters=bool(problem.building_cluster_zones))
    if selection is None:
        return run_with_components(problem, config, components, reporter, recover_initialization=True)

    rewriter = None
    if selection.enabled and flow_rgb is None:
        if selection.mode == "on":
            raise ValueError("始终启用 FM-Steer 需要可对齐的三通道参考卫星影像")
        selection = selection.skipped("imagery_unavailable")
    if selection.enabled:
        from .flow_matching.rewrite import FlowRewriter
        rewriter = FlowRewriter(config.flow_matching, config.seed, flow_rgb,
                                conflicts_only=selection.reason == "pending_cluster_conflict")
        components = replace(components, driver=partial(components.driver, local_rewrite=rewriter))
    result = run_with_components(problem, config, components, reporter, recover_initialization=True)
    if result.stop_reason in EARLY_STOPS:
        selection = selection.skipped(result.stop_reason)
    if rewriter is not None and selection.reason == "pending_cluster_conflict":
        if rewriter.model is not None:
            selection = replace(selection, reason="cluster_conflict")
        else:
            reason = "no_supported_cluster_window" if rewriter.stats["fm_zone_conflict_routes"] else "no_cluster_conflict"
            selection = selection.skipped(reason)
    details = asdict(selection)
    if rewriter is not None and result.stop_reason not in EARLY_STOPS:
        from .flow_matching.model import MODEL_SHA256, MODEL_VERSION
        details.update(model_version=MODEL_VERSION, model_sha256=MODEL_SHA256,
                       tower_scheduler="configured" if rewriter.conflicts_only else "ctx_onpolicy",
                       model_loaded=rewriter.model is not None, stats=rewriter.stats)
    result.execution["flow_matching"] = details
    return result


def run_with_components(problem, config, components, reporter=None, *, recover_initialization=False):
    """Python research composition; the Jobs/config/public search contract stays unchanged."""
    from modeling.routing.evaluation_session import evaluation_session
    search_started = time.perf_counter()
    if reporter:
        reporter(0., "preflight", "正在检查两端是否可在最大档距内接出")
    blocked = unreachable_endpoints(problem)
    preflight_s = time.perf_counter() - search_started
    if blocked:
        RouteEvaluator(problem)  # Preserve the fixed-endpoint DEM validation.
        lower = minimum_towers(problem)
        return RoutingResult([], [], [], 0, lower, lower, lower, [],
                             ENDPOINT_UNREACHABLE, 0, 0,
                             execution={"devices": ["cpu"], "requested_devices": config.devices,
                                        "timings": {"endpoint_preflight_s": preflight_s}},
                             unreachable_endpoints=blocked)
    with evaluation_session(problem, config) as evaluator:
        return _routing_search(problem, config, reporter, evaluator, search_started, preflight_s, components,
                               recover_initialization)


def _routing_search(problem, config, reporter, evaluator, search_started, preflight_s, components, recover_initialization):
    rng = np.random.default_rng(config.seed)
    budget = EvaluationBudget(evaluator, None, search_started)
    records = budget.records
    stage_times = {"evaluator_setup_s": time.perf_counter() - search_started - preflight_s,
                   "endpoint_preflight_s": preflight_s, "evaluation_s": 0.,
                   "initialization_s": 0., "ranking_s": 0., "variation_and_repair_s": 0.}

    def report(stage: str, message: str):
        if reporter:
            reporter(budget.completed_generations / config.max_generations, stage, message)

    started = time.perf_counter()
    initial = components.initializer(evaluator, config, rng, budget, report)
    recovery = None
    if recover_initialization:
        from .initial_recovery import recover_initial_population
        recovery = recover_initial_population(initial, evaluator, budget, report, seed=config.seed)
    population, bounds, pilot_initialization = initial.population, initial.bounds, initial.diagnostics
    stage_times["initialization_s"] = time.perf_counter() - started
    initialization_evaluations = len(records)
    expansions, generation = [], 0
    active_devices = config.devices if config.evaluation_backend == "tensor" else (config.devices[:1] if config.evolution_backend == "tensor" else ["cpu"])
    execution = {"search_strategy": config.search_strategy, "enabled_mechanisms": list(config.pilot.enabled_mechanisms),
                 "evolution_backend": config.evolution_backend, "evaluation_backend": config.evaluation_backend,
                 "devices": active_devices, "requested_devices": config.devices, "dtype": "float64"}
    if recovery is not None:
        execution["initialization_recovery"] = recovery
    if config.search_strategy == "pilot_reference":
        from .pilot_reference.adapter import source_identity
        execution["pilot_source"] = source_identity()
        if pilot_initialization is not None:
            execution["pilot_initialization"] = pilot_initialization
        if config.evolution_backend == "tensor":
            execution.update(evolution_device=config.devices[0], geometry_device=config.devices[0],
                             planner_device="cpu", initialization_evaluation_backend="compiled_cpu",
                             global_seed_evaluation_backend="compiled_cpu", final_validation_device="cpu")
    if population and budget.stop_reason != ENGINEERING_DISCONNECTED:
        expansions, driver_times, generation = components.driver(evaluator, config, initial, budget, rng, report)
        stage_times.update({name: value for name, value in driver_times.items() if name != "evaluation_s"})
        if (config.search_strategy == "pilot_reference" and "straighten" in config.pilot.enabled_mechanisms
                and config.pilot.core.straighten_probability > 0 and config.pilot.core.straighten_cost_search):
            from .pilot_reference.cost_search import search_lower_costs
            started = time.perf_counter()
            execution["straighten_cost"] = search_lower_costs(problem, config, budget, report)
            stage_times["straighten_cost_s"] = time.perf_counter() - started
    stage_times["evaluation_s"] = budget.evaluation_s
    execution["phase_evaluations"] = budget.counts
    execution["evaluation_cache_hits"] = budget.cache_hits
    execution["timings"] = stage_times
    execution["boundary_rechecks"] = getattr(evaluator, "boundary_rechecks", 0)
    if any(name.startswith("cuda:") for name in active_devices):
        import torch
        execution["gpu_memory"] = {name: {"peak_allocated_mib": torch.cuda.max_memory_allocated(name) / 1024**2,
            "peak_reserved_mib": torch.cuda.max_memory_reserved(name) / 1024**2} for name in active_devices}
    return archive_result(problem, config, budget, bounds, expansions, generation,
                          initialization_evaluations, execution, report, reporter)
