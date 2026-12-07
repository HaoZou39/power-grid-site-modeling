"""Seed the normal evolution and archive from a bounded strict search when needed."""

from dataclasses import asdict
from time import perf_counter

from algorithms.common.nsga2 import Individual
from config.project_config import load_default_config
from .strict_seed import eligible, recover_strict_seed


def recover_initial_population(initial, evaluator, budget, report):
    settings = load_default_config()
    limit = settings.routing_result.max_tortuosity
    problem = evaluator.problem
    state = getattr(initial, "run_state", None)
    if (state is not None and settings.routing_detour.enabled and problem.no_cross_zones
            and "global_injection" in state.config.pilot.enabled_mechanisms):
        state.detour_settings = settings
        state.diagnostics["local_detour_limits"] = asdict(settings.routing_detour)
    if any(eligible(problem, route, checked, limit) for route, checked in budget.records):
        return {"status": "skipped", "reason": "eligible_seed", "max_tortuosity": limit}

    def checkpoint():
        report("initialization", progress_message)

    started = perf_counter()
    progress_message = "初始线路均未达标，正在常规补搜可落塔且可跨越的绕行路线"
    checkpoint()
    search_evaluator = state.evaluator if state is not None else evaluator
    route, stats = recover_strict_seed(search_evaluator,
                                      max_tortuosity=limit, limits=settings.routing_recovery,
                                      checkpoint=checkpoint)
    stats.update(limits=asdict(settings.routing_recovery))
    selected_stage = "default" if route is not None else None
    if route is None and settings.routing_global_recovery.enabled:
        from .global_recovery import recover_global_seed

        progress_message = "常规补搜未找到合格线路，正在全图搜索其他走廊和可落塔位置"
        checkpoint()
        route, global_stats = recover_global_seed(search_evaluator, max_tortuosity=limit,
                                                 limits=settings.routing_global_recovery, checkpoint=checkpoint)
        global_stats["limits"] = asdict(settings.routing_global_recovery)
        stats = {"status": global_stats["status"], "default_recovery": stats, "global_recovery": global_stats}
        if route is not None:
            selected_stage = "global"
    stats.update(max_tortuosity=limit, selected_stage=selected_stage, elapsed_s=perf_counter() - started)
    if route is None:
        message = "补充搜索已达到预算上限" if stats["status"] == "budget_exhausted" else "补充搜索未找到合格的初始线路"
        report("initialization", message + "，继续使用原种群优化")
        return stats

    window = budget.window("initialization_recovery", 1)
    if state is None:
        checked = window.evaluate(route)
    else:
        candidate = state.score(route, window)
        checked = candidate.evaluation if candidate is not None else None
    if checked is None or not eligible(problem, route, checked, limit):
        stats["status"] = "evaluation_rejected"
        report("initialization", "补充路线未通过搜索评价，继续使用原种群优化")
        return stats

    # PILOT evolves selected individuals; the standard tensor driver selects from
    # all ordered candidate entries. Preserve the existing inputs to both paths.
    individual = Individual(route.towers, checked.objectives, checked.violation)
    if initial.population:
        slot = max(range(len(initial.population)), key=lambda i: initial.population[i].violation)
        initial.population[slot] = individual
    else:
        initial.population.append(individual)
    initial.candidates.append((route, checked))
    count = len(route.towers)
    initial.bounds.upper = max(initial.bounds.upper, count)
    initial.bounds.initial_upper = max(initial.bounds.initial_upper, count)
    stats["tower_count"] = count
    report("initialization", f"补充搜索找到一条含 {count} 基塔的合格线路，已纳入后续优化")
    return stats
