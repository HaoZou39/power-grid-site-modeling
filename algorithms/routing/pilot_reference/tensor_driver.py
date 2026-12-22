"""Complete PILOT tensor evolution with explicit CPU planner boundaries."""

from collections import Counter
from contextlib import contextmanager
from dataclasses import replace
from functools import partial
import math
import time

import torch

from algorithms.routing.evaluation_budget import UNBOUNDED
from config.project_config import PILOT_CORRIDOR_SCHEDULERS
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.tensor_queries import TensorRouteGeometry
from .driver import initialize as cpu_initialize
from .hybrid import TENSOR_INITIAL_SEED_CAP, build_population
from .local_search import local_due
from .tensor_geometry import PilotTensorGeometry
from .tensor_runtime import TensorRunState
from .tensor_population import (TensorPopulation, ranked, parent_pairs, select_population,
                                inherited_survival, updated_survival)
from .tensor_variation import offspring
from .tensor_local_search import refine_population


@contextmanager
def _cpu_scoring(budget, evaluator):
    original = budget.evaluator
    budget.evaluator = evaluator
    try:
        yield
    finally:
        budget.evaluator = original


def initialize(evaluator, config, rng, budget, report, *, corridor=True):
    cpu = CompiledRouteEvaluator(evaluator.problem)
    schedulers = PILOT_CORRIDOR_SCHEDULERS.intersection(config.pilot.enabled_mechanisms)
    cpu_config = replace(config, pilot=config.pilot.without_tensor_schedulers(), evolution_backend="numpy", evaluation_backend="compiled_cpu",
                         devices=["cpu"], flow_matching=None)
    full_tensor_path = not (set(config.pilot.enabled_mechanisms) <= {"cpu_driver", "rrt", "astar"})
    seed_target = min(config.popsize, TENSOR_INITIAL_SEED_CAP) if full_tensor_path else None
    with _cpu_scoring(budget, cpu):
        initial = cpu_initialize(cpu, cpu_config, rng, budget, report, corridor=corridor,
                                 seed_target=seed_target)
    initial.run_state.config = config
    quota_schedule = {"cd_rl": "corridor_lookahead", "cd_ql": "corridor_q_learning"}
    initial.diagnostics.update(implementation="pilot_tensor", initialization_device="cpu",
        planner_device="cpu", initialization_evaluation_backend="compiled_cpu",
        elite_quota_schedule=quota_schedule.get(next(iter(schedulers), None), "equal_batched"),
        logical_batch_order="trial_then_route")
    initial.diagnostics.setdefault("initial_seed_population_size", len(initial.population))
    initial.diagnostics.setdefault("initial_seed_unique_population",
                                   len({p.genes.tobytes() for p in initial.population}))
    initial.diagnostics.setdefault("initial_gpu_expansion_requested", 0)
    initial.diagnostics.setdefault("initial_gpu_expansion_submitted", 0)
    initial.diagnostics.setdefault("initial_gpu_expansion_evaluations", 0)
    initial.diagnostics.setdefault("initial_gpu_expansion_reuses", 0)
    return initial


def _host_candidates(population, state):
    return [state.host.candidates[state.budget.records[index][0].towers.tobytes()]
            for index in population.ids.cpu().tolist()]


def _route_keys(ids, state):
    # Repeated evaluations of the same tower sequence can have different IDs.
    return dict.fromkeys(state.budget.records[index][0].towers.tobytes() for index in ids.cpu().tolist())


def _expand_initial_population(population, bounds, state, window, select, generate):
    target = state.config.popsize
    if len(population) >= target:
        return population
    requested = target - len(population)
    before = len(state.budget.records)
    before_reuses = int(state.diagnostics.get("evaluated_offspring_reuses", 0))
    rank, crowd = ranked(population, state.config, state.geometry.geometry.workspace_bytes)
    pairs, retries = parent_pairs(population, requested, rank, crowd, state.config, state.generator,
                                  distinct="distinct_parents" in state.config.pilot.enabled_mechanisms)
    state.count("initial_gpu_expansion_parent_pairs", len(pairs))
    state.count("initial_gpu_expansion_parent_retries", retries.sum())
    first, second = population.take(pairs[:, 0]), population.take(pairs[:, 1])
    hint = second.routes.counts.where(state.better(first, second), first.routes.counts)
    children = generate(first, second, bounds, state, window, target_count=hint)
    state.count("initial_gpu_expansion_submitted", len(children))
    expanded = select(TensorPopulation.concatenate([population, children]))
    evaluations = len(state.budget.records) - before
    state.count("initial_gpu_expansion_evaluations", evaluations)
    unique = len(_route_keys(expanded.ids, state))
    state.diagnostics.update(
        initial_gpu_expansion_requested=requested,
        initial_gpu_expansion_reuses=int(state.diagnostics.get("evaluated_offspring_reuses", 0)) - before_reuses,
        initial_population_size=len(expanded),
        initial_unique_population=unique,
        initial_reused_slots=len(expanded) - unique,
    )
    return expanded


def _inject(population, bounds, state, select, old_routes, old_survival, fresh_builder, generate):
    if not state.budget.remaining_for("global_search"):
        return population
    rank, _ = ranked(population, state.config, state.geometry.geometry.workspace_bytes)
    front = ((population.values.violation <= 0) & (rank == 0)).nonzero().flatten()
    dominated = torch.ones(len(population), dtype=torch.bool, device=state.device)
    dominated[front] = False
    if not bool(dominated.any()):
        return population
    state.count("global_calls")
    target = max(state.core.global_min_new, math.ceil(state.config.popsize * state.core.global_fraction))
    survival = inherited_survival(old_routes, old_survival, population.routes, state.config.gpu_memory_budget_mib)
    stagnant = (dominated & (survival >= state.core.stagnation_limit)).nonzero().flatten()
    window = state.budget.window("global_search", state.config.pilot.global_budget_factor * state.config.popsize)
    count = max(1, target//2)
    profile = state.host.adapter.rrt_profile
    before = {key: profile[key] for key in profile}
    started = time.perf_counter()
    if fresh_builder is None:
        with _cpu_scoring(state.budget, state.host.evaluator):
            fresh = build_population(state.host, bounds, window, count, include_astar=False, include_rrt=True,
                                     fallback=_host_candidates(population, state), anchor_for_fill=True, category="global")
        state.remember()
        fresh = state.from_candidates(fresh)
    else:
        fresh = fresh_builder(state, bounds, window, count, population)
    for key, value in before.items():
        state.host.adapter.global_rrt[key] += profile[key] - value
    additions = [fresh]
    state.count("global_random_submitted", len(fresh))
    pool = front
    if len(pool) < 2:
        feasible = (population.values.violation <= 0).nonzero().flatten()
        pool = feasible if len(feasible) > 1 else torch.arange(len(population), device=state.device)
    state.host.adapter.global_rrt["seed_s"] = state.host.adapter.global_rrt.get("seed_s", 0.0) + time.perf_counter() - started
    if target > count and window.remaining:
        # Uniform without replacement within each pair; no tournament in this phase.
        pairs = torch.rand((target-count, len(pool)), device=state.device, dtype=torch.float64,
                           generator=state.generator).argsort(dim=1, stable=True)[:, :min(2, len(pool))]
        first, second = pool[pairs[:, 0]], pool[pairs[:, -1]]
        started = time.perf_counter()
        added = generate(population.take(first), population.take(second), bounds, state, window)
        state.host.adapter.global_rrt["offspring_s"] += time.perf_counter() - started
        additions.append(added)
        state.count("global_offspring_submitted", len(added))
    added = TensorPopulation.concatenate(additions)
    remove = stagnant[:min(len(stagnant), len(added))]
    keep = torch.ones(len(population), device=state.device, dtype=torch.bool)
    keep[remove] = False
    state.count("global_stagnant_removed", len(remove))
    started = time.perf_counter()
    result = select(TensorPopulation.concatenate([population.take(keep), added]))
    state.host.adapter.global_rrt["select_s"] += time.perf_counter() - started
    known = inherited_survival(population.routes, torch.ones(len(population), device=state.device, dtype=torch.long),
                               result.routes, state.config.gpu_memory_budget_mib)
    state.count("global_new_survivors", len(_route_keys(result.ids[known == 0], state)))
    state.count("global_evaluations", window.used)
    return result


@torch.no_grad()
def evolve(evaluator, config, initial, budget, rng, report, *, fresh_builder=None, max_generations=None,
           local_rewrite=None):
    if max_generations is not None and (type(max_generations) is not int or max_generations < 1):
        raise ValueError("max_generations must be a positive integer")
    if config.evolution_backend != "tensor" or config.evaluation_backend != "tensor":
        raise ValueError("PILOT tensor driver requires tensor evolution and evaluation")
    if max_generations is not None:
        config = replace(config, max_generations=max_generations)
    mechanisms = set(config.pilot.enabled_mechanisms)
    simple_driver = mechanisms <= {"cpu_driver", "rrt", "astar"}
    if local_rewrite is None and simple_driver:
        from ..components import tensor_driver
        return tensor_driver(evaluator, config, initial, budget, rng, report)
    shape_samples = config.pilot.core.bispace_samples if "corridor_bispace" in mechanisms else 0
    fm_scheduler = local_rewrite is not None and not getattr(local_rewrite, "conflicts_only", False)
    contextual = fm_scheduler or "ctx_ql" in mechanisms
    controller = None
    if contextual:
        from .cd_contextual_q_learning import ContextualDimensionQLearner
        controller = ContextualDimensionQLearner(config.pilot.contextual_q_learning,
                                                 credit_requested_action=fm_scheduler)
    elif "cd_rl" in mechanisms:
        from .cd_lookahead import CorridorDimensionLookahead
        controller = CorridorDimensionLookahead(config.pilot.lookahead)
    elif "cd_ql" in mechanisms:
        from .cd_q_learning import CorridorDimensionQLearner
        controller = CorridorDimensionQLearner(config.pilot.q_learning)
    generate = partial(offspring, preserve_shortens="preserve_shortens" in mechanisms)
    refine = refine_population
    if controller is not None:
        generate = partial(generate, controller=controller)
    if controller is not None and not contextual:
        refine = partial(refine, controller=controller)
    engine = evaluator.engines[0] if hasattr(evaluator, "engines") else evaluator
    geometry = PilotTensorGeometry(TensorRouteGeometry(engine), config)
    state = TensorRunState(initial.run_state, geometry, torch.Generator(device=engine.device).manual_seed(config.seed))
    expansions, generation = [], 0
    elapsed = {"ranking_s": 0., "variation_and_repair_s": 0., "local_search_s": 0., "global_search_s": 0.}
    def select(population):
        started = time.perf_counter()
        result = select_population(population, config.popsize, config, geometry.geometry.workspace_bytes,
                                   state.diagnostics, deduplicate="population_dedup" in mechanisms,
                                   shape_samples=shape_samples, problem=state.problem)
        # Crossover/repair scratch capacity is not an inherited chromosome length.
        width = int(result.routes.counts.max()) if len(result) else 0
        result.routes = type(result.routes)(result.routes.xy[:, :width].contiguous(), result.routes.counts)
        elapsed["ranking_s"] += time.perf_counter()-started
        return result
    try:
        if simple_driver and not fm_scheduler:
            from ..components import tensor_driver

            def refine_selected(routes, selection_indices):
                state.remember()
                retained = None

                def select_rewrites(pool):
                    nonlocal retained
                    order, rank, crowd = selection_indices(pool.values.objectives, pool.values.violation)
                    chosen = pool.take(order)
                    batch = chosen.routes.active_view().padded(routes.xy.shape[1])
                    retained = batch, chosen.values.objectives, chosen.values.violation, rank, crowd
                    return chosen

                local_rewrite(state.reuse(routes, 0), initial.bounds, state, select_rewrites)
                return retained

            return tensor_driver(evaluator, config, initial, budget, rng, report, refine_selected=refine_selected)
        from modeling.routing.types import Route
        population = state.from_candidates([state.host.lookup(Route(p.genes)) for p in initial.population])
        bounds = initial.bounds
        global_enabled = "global_injection" in config.pilot.enabled_mechanisms
        window = budget.window("offspring", UNBOUNDED)
        if config.pilot.initialization_mode == "hybrid":
            started = time.perf_counter()
            population = _expand_initial_population(population, bounds, state, window, select, generate)
            elapsed["initial_expansion_s"] = time.perf_counter() - started
        survival = updated_survival(None, None, population.routes, config.gpu_memory_budget_mib)
        while len(population) and generation < config.max_generations:
            state.checkpoint()
            generation += 1
            old_routes, old_survival = population.routes, survival
            expanded = bounds.expand(generation, config)
            if expanded:
                expansions.append({"generation": generation, "upper": bounds.upper, "evaluations": len(budget.records)})
                if bounds.probe_upper is not None:
                    expansions[-1]["probe_upper"] = bounds.probe_upper
            started = time.perf_counter()
            rank, crowd = ranked(population, config, geometry.geometry.workspace_bytes)
            if controller is not None:
                controller.observe_population(population, rank, state, bounds)
            pairs, retries = parent_pairs(population, config.popsize, rank, crowd, config, state.generator,
                                          distinct="distinct_parents" in config.pilot.enabled_mechanisms)
            state.count("parent_pairs", len(pairs))
            state.count("parent_retries", retries.sum())
            state.count("same_parent_pairs", (pairs[:, 0] == pairs[:, 1]).sum())
            elapsed["ranking_s"] += time.perf_counter()-started
            first, second = population.take(pairs[:, 0]), population.take(pairs[:, 1])
            hint = second.routes.counts.where(state.better(first, second), first.routes.counts)
            if expanded:
                hint[0] = bounds.probe_upper if bounds.probe_upper is not None else bounds.upper
            started, before_evaluation = time.perf_counter(), budget.evaluation_s
            children = generate(first, second, bounds, state, window, target_count=hint,
                                forced_target_index=0 if expanded else None)
            elapsed["variation_and_repair_s"] += time.perf_counter()-started-(budget.evaluation_s-before_evaluation)
            state.count("offspring_submitted", len(children))
            population = select(TensorPopulation.concatenate([population, children]))
            if contextual:
                controller.record_selection_feedback(population, bounds, state)
            if local_rewrite is not None:
                population = local_rewrite(population, bounds, state, select)
            if "elite_local_search" in config.pilot.enabled_mechanisms and local_due(generation, state.core):
                state.diagnostics.setdefault("local_generations", []).append(generation)
                started = time.perf_counter()
                population = refine(population, bounds, state, select,
                                             preserve_improvements="preserve_vns" in mechanisms,
                                             bispace_samples=shape_samples)
                elapsed["local_search_s"] += time.perf_counter()-started
            if global_enabled:
                started = time.perf_counter()
                population = _inject(population, bounds, state, select, old_routes, old_survival, fresh_builder, generate)
                if contextual:
                    controller.clear_pending()
                elapsed["global_search_s"] += time.perf_counter()-started
            inherited = inherited_survival(old_routes, old_survival, population.routes, config.gpu_memory_budget_mib)
            survival = inherited + 1
            totals = state.diagnostics.setdefault("new_survivor_sources", {})
            for key in _route_keys(population.ids[inherited == 0], state):
                origin = state.host.origins[key]
                totals[origin] = totals.get(origin, 0)+1
            budget.completed_generations = generation
            report("evolution", f"PILOT 张量 {engine.device} 第 {generation}/{config.max_generations} 代，已评价 {len(budget.records)} 次")
        budget.stop_reason = "generation_limit"
        state.diagnostics["final_population_sources"] = dict(Counter(state.host.origins[c.key] for c in _host_candidates(population, state)))
        state.diagnostics["survival_max"] = int(survival.max()) if len(survival) else 0
        state.diagnostics.update(geometry_queries={name: getattr(geometry.geometry, name) for name in
            ("tower_queries", "span_queries", "path_queries", "cpu_rechecks")},
            node_checks=state.host.adapter.node_checks, edge_checks=state.host.adapter.edge_checks)
        elapsed.update({f"global_{key}": value for key, value in state.host.adapter.global_rrt.items()})
        return expansions, elapsed, generation
    finally:
        geometry.close()
