"""Locate repairable polygon conflicts in the existing evaluation ledger."""

from heapq import nsmallest

import numpy as np

from config.project_config import load_default_config
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.geometry import DISTANCE_TOL_M
from .model import TOWER_COUNTS


def anchor_key(window):
    a, b = window["a"], window["b"]
    return tuple(round(v / 25.) for v in (*a, *b)) + (window["m"],)


def conflict_window(points, tower_hits, span_hits, max_span, geometry_valid, *, turns=(), max_length=np.inf):
    """Only movable towers and the spans incident to them can be repaired."""
    count = len(points) - 2
    accumulated = np.r_[0., np.linalg.norm(np.diff(points, axis=0), axis=1).cumsum()]
    best = best_key = None
    for m in TOWER_COUNTS:
        if m > count:
            break
        lower = max(0, tower_hits[-1] - m + 1 if len(tower_hits) else 0,
                    span_hits[-1] - m if len(span_hits) else 0, turns[-1] - m if len(turns) else 0)
        upper = min(count - m, tower_hits[0] if len(tower_hits) else count,
                    span_hits[0] if len(span_hits) else count, turns[0] + 1 if len(turns) else count)
        for start in range(lower, upper + 1):
            sub = points[start:start + m + 2]
            chord = float(np.linalg.norm(sub[-1] - sub[0]))
            fixed_length = accumulated[start] + (accumulated[-1] - accumulated[start + m + 1])
            if fixed_length + chord > max_length + DISTANCE_TOL_M:
                continue
            ok, stretch, score, uv = geometry_valid(sub, m, max_span, zone=True)
            if not ok:
                continue
            # A crossing is harder to clear if a movable endpoint has been frozen as an anchor.
            pinned = 0
            if len(span_hits):
                pinned += int(start > 0 and start == span_hits[0])
                pinned += int(start + m < count and start + m == span_hits[-1])
            key = (pinned, m, -score)
            if best_key is None or key < best_key:
                best_key = key
                best = dict(start_i=start, m=m, a=sub[0], b=sub[-1], stretch=stretch,
                            chord_len=chord, geom_score=score, parent_uv=uv)
        if best_key is not None and best_key[0] == 0:
            break
    return best


class ZoneWindowPool:
    """Read new records once and bound exact polygon queries before every inference."""

    def __init__(self):
        self.cursor = 0

    def select(self, state, profile, stats, geometry_valid, conflicts_only):
        problem = state.problem
        if conflicts_only:
            if not problem.building_cluster_zones:
                return []
            index = problem.building_cluster_index
            look_at_towers = look_at_spans = True
        else:
            look_at_towers, look_at_spans = bool(problem.no_tower_zones), bool(problem.no_cross_zones)
            if not (look_at_towers or look_at_spans):
                return []
            index = problem.zone_index

        records = state.budget.records
        max_length = load_default_config().routing_result.max_tortuosity * np.linalg.norm(problem.end - problem.start)
        def candidates():
            for idx in range(self.cursor, len(records)):
                route, ev = records[idx]
                if ev.is_feasible:
                    continue
                blocked = ev.violations["blocked_tower_count"] if look_at_towers else 0
                crossing = ev.violations["forbidden_crossing_count"] if look_at_spans else 0
                if not (blocked or crossing):
                    continue
                saved = state.host.candidates.get(route.towers.tobytes())
                if saved is None or saved.evaluation_index == idx:
                    yield (int(crossing + blocked), ev.violation, idx, bool(crossing))

        # Bound exact checks to the original 96. Reserve up to half the slots for each failure type.
        bins = [[], []]
        for defects, violation, idx, is_crossing in candidates():
            bins[is_crossing].append((defects, violation, idx))
        lists = [nsmallest(96, bucket) for bucket in bins]
        shortlist = lists[0][:48] + lists[1][:48]
        left = 96 - len(shortlist)
        if left:
            shortlist.extend(nsmallest(left, lists[0][48:] + lists[1][48:]))
        shortlist.sort()
        self.cursor = len(records)
        selected, seen = [], set()
        evaluator = CompiledRouteEvaluator(problem)
        for _, _, idx in shortlist:
            route, ev = records[idx]
            points = route.points(problem.start, problem.end)
            tower_hits = np.empty(0, dtype=int)
            span_hits = np.empty(0, dtype=int)
            if look_at_towers and ev.violations["blocked_tower_count"]:
                tower_hits = np.flatnonzero(index.tower_hits(route.towers, problem.constraints.tower_radius_m + DISTANCE_TOL_M))
            if look_at_spans and ev.violations["forbidden_crossing_count"]:
                span_hits = np.flatnonzero(index.span_hits(points[:-1], points[1:]))
            if not (len(tower_hits) or len(span_hits)):
                continue
            stats["fm_zone_conflict_routes"] += 1
            if any(ev.violations[k] for k in ("blocked_tower_count", "outside_tower_count", "invalid_dem_count")):
                tower_hits = np.flatnonzero(~evaluator.towers_allowed(route.towers))
            if conflicts_only and ev.violations["forbidden_crossing_count"] > len(span_hits):
                span_hits = np.flatnonzero(problem.zone_index.span_hits(points[:-1], points[1:]))
            delta = np.diff(points, axis=0)
            lengths = np.linalg.norm(delta, axis=1)
            span_hits = np.union1d(span_hits, np.flatnonzero((lengths == 0) |
                                  (lengths > problem.constraints.max_span_m + DISTANCE_TOL_M)))
            turns = np.empty(0, dtype=int)
            if ev.violations["turn_excess_rad"] > 0:
                cross = delta[:-1, 0] * delta[1:, 1] - delta[:-1, 1] * delta[1:, 0]
                angles = np.arctan2(np.abs(cross), np.sum(delta[:-1] * delta[1:], axis=1))
                turns = np.flatnonzero(angles > np.deg2rad(problem.constraints.max_turn_deg) + 1e-12)
            window = conflict_window(points, tower_hits, span_hits, problem.constraints.max_span_m,
                                     geometry_valid, turns=turns, max_length=max_length)
            if window is None or anchor_key(window) in seen:
                continue
            seen.add(anchor_key(window))
            window["zone_parent_id"] = idx
            selected.append(window)
            if len(selected) >= profile.n_targets:
                break
        return selected
