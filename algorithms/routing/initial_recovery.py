"""Seed the normal evolution and archive from a bounded strict search when needed."""

from dataclasses import asdict
from time import perf_counter

from algorithms.common.nsga2 import Individual
from config.project_config import load_default_config
from .strict_seed import eligible, recover_strict_seed
from .types import ENGINEERING_DISCONNECTED


def _add_seeds(initial, evaluator, budget, routes, source):
    """Commit new routes once and keep population, tensor inputs and PILOT identities in sync."""
    existing = {r.towers.tobytes() for r, _ in budget.records}
    fresh = []
    for route in routes:
        key = route.towers.tobytes()
        if key not in existing:
            fresh.append(route)
            existing.add(key)
    if not fresh:
        return []
    start = len(budget.records)
    values = budget.window(source, len(fresh)).evaluate_many(fresh)
    state = getattr(initial, "run_state", None)
    if state is not None:
        state.remember(start, source)
    accepted = [(r, ev) for r, ev in zip(fresh, values) if eligible(evaluator.problem, r, ev)]
    if not accepted:
        return []
    initial.candidates.extend(accepted)
    largest = max(len(r.towers) for r, _ in accepted)
    initial.bounds.upper = max(initial.bounds.upper, largest)
    initial.bounds.initial_upper = max(initial.bounds.initial_upper, largest)

    population = initial.population
    if not population:
        population.extend(Individual(r.towers, ev.objectives, ev.violation) for r, ev in accepted)
    elif source == "initialization_recovery":
        # Preserve the original tie-break for the single conventional recovery route.
        slot = max(range(len(population)), key=lambda i: population[i].violation)
        r, ev = accepted[0]
        population[slot] = Individual(r.towers, ev.objectives, ev.violation)
    else:
        seen, slots = set(), []
        for i, item in enumerate(population):
            key = item.genes.tobytes()
            slots.append((item.violation, key in seen, item.objectives[0], i))
            seen.add(key)
        replacements = sorted(accepted, key=lambda pair: tuple(pair[1].objectives[:2]))
        for (_, _, _, i), (r, ev) in zip(sorted(slots, reverse=True), replacements):
            population[i] = Individual(r.towers, ev.objectives, ev.violation)
    return accepted


def recover_initial_population(initial, evaluator, budget, report, *, seed=None):
    settings = load_default_config()
    limit = settings.routing_result.max_tortuosity
    problem = evaluator.problem
    state = getattr(initial, "run_state", None)
    if (state is not None and settings.routing_detour.enabled and problem.no_cross_zones
            and "global_injection" in state.config.pilot.enabled_mechanisms):
        state.detour_settings = settings
        state.diagnostics["local_detour_limits"] = asdict(settings.routing_detour)
    short = any(eligible(problem, route, checked, limit) for route, checked in budget.records)
    constrained = bool(problem.no_cross_zones or problem.building_cluster_zones)
    if short and not (settings.routing_geometry_seed.enabled and constrained):
        return {"status": "skipped", "reason": "eligible_seed", "search_preferred_k": limit}
    detour = not short and any(eligible(problem, route, checked) for route, checked in budget.records)

    def checkpoint():
        report("initialization", progress_message)

    started = perf_counter()
    geometry = None
    first_detour_from_geometry = False
    if settings.routing_geometry_seed.enabled:
        from .geometry_seed.search import geometry_seeds

        progress_message = "正在搜索不同绕障走廊，比较塔价、长度和跨越"
        checkpoint()
        seeds, geometry = geometry_seeds(problem, settings, seed, checkpoint)
        checkpoint()
        accepted = _add_seeds(initial, evaluator, budget, seeds, "geometry_seed")
        geometry.update(accepted=len(accepted), trigger="restricted_zones" if constrained else "no_short_route")
        if accepted:
            best = min(accepted, key=lambda pair: tuple(pair[1].objectives[:2]))
            geometry.update(best_cost_wan=float(best[1].objectives[0]), tower_count=len(best[0].towers))
            report("initialization", f"多走廊搜索新增 {len(accepted)} 条合规候选，已纳入后续优化")
        if short or any(eligible(problem, route, checked, limit) for route, checked in accepted):
            result = dict(status="found" if accepted else "skipped", search_preferred_k=limit,
                          selected_stage="geometry_seed" if accepted else None, geometry_seed=geometry,
                          elapsed_s=perf_counter() - started)
            if accepted:
                result["tower_count"] = geometry["tower_count"]
            else:
                result["reason"] = "eligible_seed"
            if detour:
                result["retained_detour"] = True
            return result
        first_detour_from_geometry = bool(accepted) and not detour
        detour = detour or first_detour_from_geometry

    progress_message = ("已保留合规绕行线，正在补搜更短的线路" if detour else
                        "初始线路均未达标，正在常规补搜可落塔且可跨越的绕行路线")
    checkpoint()
    search_evaluator = state.evaluator if state is not None else evaluator
    route, stats = recover_strict_seed(search_evaluator,
                                      max_tortuosity=limit, limits=settings.routing_recovery,
                                      checkpoint=checkpoint)
    stats.update(limits=asdict(settings.routing_recovery))
    selected_stage = "default" if route is not None else None
    if route is None and settings.routing_global_recovery.enabled:
        from .global_recovery import recover_global_seed

        extra = settings.routing_safe_corridor
        precheck = grid = None
        if extra.mode != "off" and problem.building_cluster_zones and problem.highrise_clearance_m:
            from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
            from .landing_grid import LandingGrid
            grid = LandingGrid(CompiledRouteEvaluator(problem), settings.routing_global_recovery)
        if extra.mode != "off" and extra.precheck != "off" and not any(ev.is_feasible for _, ev in budget.records):
            from .feasibility_precheck import check_connectivity
            progress_message = "正在检查整个场景在不限绕行长度时能否连通"
            precheck = check_connectivity(problem, settings, checkpoint, grid)
            if precheck["status"] == "disconnected" and extra.precheck == "stop":
                budget.stop_reason = ENGINEERING_DISCONNECTED
                report("initialization", "放宽条件后全场景仍无法连通，提前结束选线")
                return dict(status=ENGINEERING_DISCONNECTED, feasibility_check=precheck,
                            default_recovery=stats, geometry_seed=geometry, selected_stage=None,
                            elapsed_s=perf_counter() - started)
        guides = []
        progress_message = "常规补搜未找到合格短线，正在全图搜索其他走廊和可落塔位置"
        checkpoint()
        route, global_stats = recover_global_seed(search_evaluator, max_tortuosity=limit,
                                                 limits=settings.routing_global_recovery, checkpoint=checkpoint, guides=guides)
        global_stats["limits"] = asdict(settings.routing_global_recovery)
        stats = {"status": global_stats["status"], "default_recovery": stats, "global_recovery": global_stats}
        if precheck:
            stats["feasibility_check"] = precheck
        remaining = extra.max_seconds - (precheck["elapsed_s"] if precheck else 0.)
        outlet_only = first_detour_from_geometry and grid is not None and extra.mode in ("discrete", "continuous")
        if route is not None:
            selected_stage = "global"
        elif (not detour or outlet_only) and extra.mode != "off" and remaining > 0:
            progress_message = ("已保留几何绕行线，正在限时补搜楼群窄口路线参与比价" if outlet_only else
                                "短线未接通，正在取消曲折系数限制并扩大绕行搜索")
            checkpoint()
            from .corridor_recovery import additional_search
            route, additional = additional_search(search_evaluator, settings, guides, remaining, checkpoint,
                                                  grid=grid, seed=seed, outlet_only=outlet_only)
            if outlet_only and route is not None and any(
                    r.towers.tobytes() == route.towers.tobytes() for r, _ in budget.records):
                additional["status"] = "duplicate"
                route = None
            stats.update(safe_corridor=additional, status=additional["status"])
            stats["added_seconds"] = additional["elapsed_s"] + (precheck["elapsed_s"] if precheck else 0.)
            if route is not None:
                selected_stage = "expanded" if additional["method"] == "expanded" else "safe_corridor"
                if additional.get("outlet", {}).get("status") == "found":
                    selected_stage = "outlet"
    stats.update(search_preferred_k=limit, selected_stage=selected_stage, elapsed_s=perf_counter() - started)
    if geometry is not None:
        stats["geometry_seed"] = geometry
        if route is None and geometry["accepted"]:
            stats.update(selected_stage="geometry_seed", tower_count=geometry["tower_count"])
    if detour:
        stats["retained_detour"] = True
        if route is None:
            stats.update(short_search_status=stats["status"], status="retained_detour")
            report("initialization", "没有找到更短的合格线路，继续优化已有绕行线")
            return stats
    if route is None:
        message = "补充搜索已达到预算上限" if stats["status"] == "budget_exhausted" else "补充搜索未找到合格的初始线路"
        report("initialization", message + "，继续使用原种群优化")
        return stats

    if not _add_seeds(initial, evaluator, budget, [route], "initialization_recovery"):
        stats["status"] = "evaluation_rejected"
        report("initialization", "补充路线未通过搜索评价，继续使用原种群优化")
        return stats

    count = len(route.towers)
    stats["tower_count"] = count
    report("initialization", f"补充搜索找到一条含 {count} 基塔的合格线路，已纳入后续优化")
    return stats
