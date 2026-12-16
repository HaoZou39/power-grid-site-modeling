"""One bounded local retry at a blocked guide, keeping already committed towers outside it."""

from dataclasses import replace
from time import perf_counter

import numpy as np

from modeling.routing.geometry import DISTANCE_TOL_M
from .recovery_links import _compact, _connect_landings


class _LocalDeadline(Exception):
    pass


def _legal_near(center, evaluator, limits, check):
    """Sample around a real prefix or proposed bend, including perpendicular offsets."""
    radius, step = limits.sampling_windows[0]
    axis = np.arange(-radius, radius + step / 2, step)
    points = (np.stack(np.meshgrid(axis, axis), axis=-1).reshape(-1, 2) + center)
    check()
    points = points[evaluator.towers_allowed(points)]
    p = evaluator.problem
    if len(points) and p.building_clearance_filter_m is not None:
        gap = p.building_clearance_filter_m
        points = points[p.building_index.gaps(points, p.constraints.tower_radius_m, gap) >= gap]
    if len(points) <= limits.join_width:
        return points
    order = np.argsort(np.linalg.norm(points - center, axis=1), kind="stable")
    return _compact(points[order], limits.join_width)


def _local_choices(prefix, target, evaluator, limits, check):
    """Only the last two intermediate towers may be replaced. The start is fixed."""
    options = [point[None] for point in prefix]
    for moved in range(1, min(len(prefix) - 1, 2) + 1):
        original = prefix[-moved]
        candidates = _legal_near(original, evaluator, limits, check)
        options[-moved] = np.vstack([original, candidates])
        yield f"move_{moved}", list(options)
    if len(prefix) <= limits.max_route_towers:
        # Both a bend before the last tower and one after it can change its entry angle.
        for slot in range(len(options), max(0, len(options) - 2), -1):
            end = target if slot == len(options) else prefix[slot]
            near = _legal_near((prefix[slot - 1] + end) * .5, evaluator, limits, check)
            if len(near):
                yield "insert", options[:slot] + [near] + options[slot:]


def repair_connection(pools, evaluator, limits, cap, stats, attempt, check):
    prefix = attempt.pop("_prefix", None)
    if not limits.local_repair or prefix is None:
        return
    layer = attempt["blocked_after_layer"]
    future = [xy for xy in pools[layer + 1:] if len(xy)]
    if not future:
        return
    target = future[0][0]
    spacing = max(limits.distinct_distance_m, DISTANCE_TOL_M)
    key = tuple(np.rint(np.r_[prefix[-1], target] / spacing).astype(int))
    seen = stats.setdefault("_repaired", set())
    if key in seen:
        attempt["repair_status"] = "repeated_break"
        return
    seen.add(key)
    start = perf_counter()

    def checkpoint():
        check()
        if perf_counter() - start >= limits.local_repair_seconds:
            raise _LocalDeadline

    local_limits = replace(limits, lookahead_layers=0)
    tail = [_compact(xy, limits.join_width) for xy in future]
    attempt["repairs"] = []
    attempt["repair_status"] = "no_link"
    try:
        for method, head in _local_choices(prefix, target, evaluator, limits, checkpoint):
            checkpoint()
            row = dict(method=method, span_checks=0, allowed_spans=0, over_tower_limit=0)
            attempt["repairs"].append(row)
            # The fixed prefix is a singleton per layer. The tail has not yet been built.
            for route in _connect_landings(head + tail, evaluator, local_limits, cap, stats, row, checkpoint,
                                            fixed=len(head) - 1):
                checkpoint()
                attempt["repair_method"] = method
                yield route
    except _LocalDeadline:
        attempt["repair_status"] = "local_time"
    finally:
        attempt["repair_s"] = perf_counter() - start
        for row in attempt["repairs"]:
            attempt["span_checks"] += row["span_checks"]
            attempt["allowed_spans"] += row["allowed_spans"]
            attempt["over_tower_limit"] += row["over_tower_limit"]
