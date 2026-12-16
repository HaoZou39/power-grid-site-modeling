"""Sufficient certificates only. No length ellipse, sampled landings or presentation filters."""

from dataclasses import replace
from time import perf_counter

import shapely

from .recovery_corridors import find_recovery_corridors
from .strict_seed import SearchBudgetExhausted


def _separated_by_zones(problem):
    # The buffered high-rise rule accepts equality. Keep an open strip around that boundary.
    zones = problem.span_guidance_zones
    if not zones:
        return False
    domain = shapely.box(0, 0, problem.frame.width, problem.frame.height)
    free = domain.difference(shapely.union_all(zones))
    parts = list(shapely.get_parts(free))
    if len(parts) < 2:
        return False
    # A shared vertex could admit a zero-width passage. Treat it as connected.
    start, end = map(shapely.Point, (problem.start, problem.end))
    left = [part for part in parts if part.covers(start)]
    right = [part for part in parts if part.covers(end)]
    if not left or not right:
        return False
    return not any(part.intersects(end) for part in left) and all(
        not part.intersects(other) for part in left for other in parts if part is not other)


def check_connectivity(problem, settings, checkpoint, grid=None):
    extra = settings.routing_safe_corridor
    limits = settings.routing_global_recovery
    started = perf_counter()
    deadline = started + min(extra.precheck_seconds, extra.max_seconds)
    info = dict(scope="full_map", status="unknown", mode=extra.precheck)
    next_report = started

    def check():
        nonlocal next_report
        if perf_counter() >= next_report:
            checkpoint()
            next_report = perf_counter() + .25
        if perf_counter() >= deadline:
            raise SearchBudgetExhausted("time")

    # Ignore uncertain exclusions. No turn constraint, user clearance filter, or parallel-line buffer here.
    relaxed = replace(problem, highrise_clearance_m=max(0., problem.highrise_clearance_m - 1e-5))
    try:
        check()
        if _separated_by_zones(relaxed):
            check()
            info.update(status="disconnected", reason="span_barrier")
        elif problem.building_cluster_zones and problem.highrise_clearance_m:
            from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
            from .landing_grid import LandingGrid
            from .tower_cut import certify_cut
            grid = grid or LandingGrid(CompiledRouteEvaluator(problem), limits)
            reason = certify_cut(grid, extra, info, check)
            check()
            if reason:
                info.update(status="disconnected", reason=reason)
            else:
                info["reason"] = "not_proven"
        else:
            check()
            # One complete level; refinement inside a guide band can never serve as a certificate.
            grid = replace(limits, grid_steps_m=limits.grid_steps_m[:1])
            _, cover = find_recovery_corridors(relaxed, None, grid, check)
            check()
            info["cover"] = cover
            levels = cover["levels"]
            if not cover["budget"] and len(levels) == 1 and levels[0]["status"] == "no_corridor":
                info.update(status="disconnected", reason="tower_cells")
            else:
                info["reason"] = cover["budget"] or "relaxed_connection"
    except SearchBudgetExhausted as exc:
        info["reason"] = str(exc)
    except shapely.errors.GEOSException:
        info["reason"] = "uncertain_geometry"
    info["elapsed_s"] = perf_counter() - started
    return info
