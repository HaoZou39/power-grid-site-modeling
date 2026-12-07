"""Spend an unproductive global planner's remaining attempts on localized conflicts."""

from heapq import nsmallest
from time import perf_counter

import numpy as np

from ..strict_seed import eligible


class DetourPool:
    """Bounded shortlists of evaluated conflicts and feasible guides for one run."""

    def __init__(self):
        self.next_record = 0
        self.pending = {}
        self.guides = {}
        self.unsuitable = {}
        self.windows = {}
        self.tried = set()

    def update(self, state, fallback, bounds, limits):
        cap = limits.candidate_scan_limit
        maximum_k = state.detour_settings.routing_result.max_tortuosity
        records = state.budget.records
        # Each newly recorded evaluation is visited once. Use the existing key
        # index to keep just the last scoring of identical tower coordinates.
        def new_inputs():
            for i in range(self.next_record, len(records)):
                route, ev = records[i]
                if ev.is_feasible:
                    if len(self.guides) < cap and eligible(state.problem, route, ev, maximum_k):
                        self.guides.setdefault(route.towers.tobytes(), route)
                    continue
                hit = ev.violations["forbidden_crossing_count"]
                if not 0 < hit <= limits.max_window_spans or len(route.towers) > bounds.upper + limits.max_window_spans:
                    continue
                key = route.towers.tobytes()
                if key in self.tried or self.unsuitable.get(key, -1) >= bounds.upper:
                    continue
                candidate = state.candidates.get(key)
                if candidate is not None and candidate.evaluation_index == i:
                    yield candidate
        new = nsmallest(cap, new_inputs(), key=lambda c: (c.evaluation.violation, c.evaluation_index))
        self.next_record = len(records)
        self.pending.update((c.key, c) for c in new)
        ranked = nsmallest(cap, self.pending.values(),
                           key=lambda c: (c.key not in self.windows, c.evaluation.violation, c.evaluation_index))
        self.pending = {c.key: c for c in ranked}
        # Give the earliest eligible guides and currently selected corridors both
        # an opportunity. Duplicates in the population are common.
        guides = dict(self.guides)
        stride = max(1, len(fallback) // cap)
        for i in range(0, len(fallback), stride):
            candidate = fallback[i]
            if candidate.evaluation.is_feasible:
                guides.setdefault(candidate.key, candidate.route)
        return ranked, list(guides.values())


def detour_trials(state, fallback, bounds, window):
    """Yield one result per attempted local repair. Exhaustion preserves other RRT slots."""
    from ..local_detour import local_conflict_windows, repair_local_detour

    limits = state.detour_settings.routing_detour
    if state.detour_pool is None:
        state.detour_pool = DetourPool()
    pool = state.detour_pool
    generation = state.budget.completed_generations + 1
    generations = state.config.max_generations
    released = min(limits.max_attempts_per_run,
                   (generation * limits.max_attempts_per_run + generations - 1) // generations)
    remaining = min(limits.max_attempts_per_generation, released - len(pool.tried))
    if remaining <= 0:
        return
    maximum_k = state.detour_settings.routing_result.max_tortuosity
    started = perf_counter()
    inputs, guides = pool.update(state, fallback, bounds, limits)
    next_checkpoint = 0.
    ranked = []
    guide_xy = [g.towers for g in guides if len(g.towers)]
    guide_xy = np.concatenate(guide_xy) if guide_xy else np.empty((0, 2))
    for source in inputs:
        if perf_counter() >= next_checkpoint:
            state.checkpoint("正在检查局部禁跨档段")
            next_checkpoint = perf_counter() + .25
        points = source.route.points(state.problem.start, state.problem.end)
        sections = pool.windows.get(source.key)
        if sections is None:
            state.count("local_detour_screened")
            sections = local_conflict_windows(state.evaluator, points, limits.max_window_spans,
                                             max_tortuosity=maximum_k, max_towers=bounds.upper)
        if not sections:
            pool.pending.pop(source.key)
            pool.unsuitable[source.key] = bounds.upper
            if len(pool.unsuitable) > limits.candidate_scan_limit:
                del pool.unsuitable[next(iter(pool.unsuitable))]
            continue
        pool.windows[source.key] = sections
        # Nearby guide towers at the internal junctions give a splice a better
        # chance of matching both incident turns. Prefer fixing one local gap.
        anchors = {i for section in sections for i in section if 0 < i < len(points) - 1}
        gap = max((np.linalg.norm(guide_xy - points[i], axis=1).min() for i in anchors),
                  default=0.) if len(guide_xy) else 0.
        priority = (len(sections), sum(r-l for l, r in sections), gap, source.evaluation.violation,
                    source.evaluation_index)
        ranked.append((priority, source, sections))
    if inputs:
        state.count("local_detour_screen_seconds", perf_counter() - started)
    for _, source, sections in sorted(ranked, key=lambda row: row[0])[:remaining]:
        if not window.remaining:
            return
        pool.pending.pop(source.key)
        pool.windows.pop(source.key)
        state.checkpoint("正在对禁跨档段进行局部绕行修复")
        pool.tried.add(source.key)
        state.count("local_detour_attempts")
        route, stats = repair_local_detour(state.evaluator, source.route, limits=limits,
            max_tortuosity=maximum_k, max_towers=bounds.upper, checkpoint=state.checkpoint, guides=guides, window=sections)
        state.count("local_detour_seconds", stats["elapsed_s"])
        status = stats["status"]
        candidate = None
        if route is not None:
            if not bounds.lower <= len(route.towers) <= bounds.upper:
                status = "tower_bounds"
            elif route.towers.tobytes() in state.candidates:
                status = "duplicate"
            else:
                scored = state.score(route, window)
                if scored is not None and eligible(state.problem, route, scored.evaluation, maximum_k):
                    candidate = scored
                    state.mark(candidate, "global_local_detour")
                    state.count("local_detour_accepted")
                else:
                    status = "evaluation_rejected"
        outcomes = state.diagnostics.setdefault("local_detour_outcomes", {})
        outcomes[status] = outcomes.get(status, 0) + 1
        yield candidate
