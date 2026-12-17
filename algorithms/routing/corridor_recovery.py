"""Additional full-domain search after the length-prioritized planners fail."""

from dataclasses import replace
from itertools import chain
from time import perf_counter

from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import Route
from modeling.routing.geometry import DISTANCE_TOL_M
from .strict_seed import SearchBudgetExhausted, eligible, recover_strict_seed
from .tower_connectivity import landing_nodes, ranked_chains, visibility_graph


def _evaluate_chain(fast, settings, stats, check, deadline, name, step, xy):
    p = fast.problem
    reference = RouteEvaluator(p)
    extra = settings.routing_safe_corridor
    continuous = extra.mode == "continuous"
    if continuous:
        from .continuous_siting import optimize_chain
    record = {"guide": name, "towers": len(xy) - 2, "step_m": step}
    stats["chains"].append(record)
    raw = Route(xy[1:-1])
    valid = eligible(p, raw, reference.evaluate(raw))
    record["sample_feasible"] = valid
    if continuous and len(xy) > 2:
        try:
            improved = optimize_chain(p, xy, extra, deadline, check, record)
        except SearchBudgetExhausted:
            if not valid:
                raise
            improved = None
        if improved is not None:
            record["solver_feasible"] = eligible(p, improved, reference.evaluate(improved))
            if record["solver_feasible"]:
                stats["method"] = "continuous"
                return improved
    if valid:
        stats["method"] = "discrete"
        return raw
    return None


def _try_chains(fast, settings, guides, stats, check, deadline):
    p = fast.problem
    extra, limits = settings.routing_safe_corridor, settings.routing_global_recovery
    continuous = extra.mode == "continuous"
    seen = set()
    for step in extra.landing_steps_m:
        check()
        nodes = landing_nodes(fast, step, settings, check)
        row = {"step_m": step, "nodes": len(nodes)}
        stats["levels"].append(row)
        graph = visibility_graph(fast, nodes, limits, stats, check, extra.neighborhood_m if continuous else 0.)
        row["edges"] = graph.nnz // 2
        # Preserve all discrete connections even when the continuous solver also explores longer spans.
        exact_graph = graph
        if continuous:
            exact_graph = graph.copy()
            exact_graph.data[exact_graph.data > p.constraints.max_span_m + DISTANCE_TOL_M] = 0.
            exact_graph.eliminate_zeros()
        proposals = ranked_chains(p, nodes, exact_graph, guides, limits, check)
        if continuous and graph.nnz > exact_graph.nnz:
            proposals = chain(proposals, ranked_chains(p, nodes, graph, guides, limits, check))
        for name, xy in proposals:
            check()
            key = xy.tobytes()
            if key in seen:
                continue
            if len(seen) >= extra.max_chains:
                raise SearchBudgetExhausted("chains")
            seen.add(key)
            route = _evaluate_chain(fast, settings, stats, check, deadline, name, step, xy)
            if route is not None:
                return route
    return None


def additional_search(evaluator, settings, guides, remaining, notify, *, grid=None, seed=None, outlet_only=False):
    """When a detour is already safe, only try its bounded alternative at the endpoint."""
    started = perf_counter()
    extra = settings.routing_safe_corridor
    limits = replace(settings.routing_recovery, max_seconds=min(remaining, settings.routing_recovery.max_seconds))
    deadline = started + (limits.max_seconds if outlet_only else remaining)
    if outlet_only:
        route = None
        stats = dict(mode=extra.mode, outlet_only=True, max_seconds=limits.max_seconds, status="no_candidate")
    else:
        route, expanded = recover_strict_seed(evaluator, max_tortuosity=None, limits=limits, checkpoint=notify)
        stats = dict(mode=extra.mode, expanded_recovery=expanded, status=expanded["status"])
    if route is not None:
        stats["method"] = "expanded"
    elif extra.mode in ("discrete", "continuous"):
        stats.update(chains=[], levels=[], span_checks=0)
        next_report = started

        def check():
            nonlocal next_report
            if perf_counter() >= next_report:
                notify()
                next_report = perf_counter() + .25
            if perf_counter() >= deadline:
                raise SearchBudgetExhausted("time")

        try:
            fast = evaluator if isinstance(evaluator, CompiledRouteEvaluator) else CompiledRouteEvaluator(evaluator.problem)
            if fast.problem.building_cluster_zones and fast.problem.highrise_clearance_m:
                from .landing_grid import LandingGrid
                from .outlet_search import outlet_chain

                grid = grid or LandingGrid(fast, settings.routing_global_recovery)
                if seed is None:
                    seed = settings.routing_global_recovery.sampling_seed
                xy = outlet_chain(grid, settings, seed, stats, check)
                if xy is not None:
                    route = _evaluate_chain(fast, settings, stats, check, deadline, "outlet",
                                            stats["outlet"]["step_m"], xy)
            if route is None and not outlet_only:
                route = _try_chains(fast, settings, guides, stats, check, deadline)
            if outlet_only:
                check()
                if stats.get("outlet", {}).get("status") == "budget_exhausted":
                    stats["status"] = "budget_exhausted"
            if route is not None:
                stats["status"] = "found"
        except SearchBudgetExhausted as exc:
            route = None
            stats.update(status="budget_exhausted", budget=str(exc))
    stats["elapsed_s"] = perf_counter() - started
    return route, stats
