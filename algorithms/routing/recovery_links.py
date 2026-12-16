"""Heading-aware tower connections shared by forward, reverse and local searches."""

import numpy as np

from modeling.routing.geometry import DISTANCE_TOL_M
from modeling.routing.types import Route
from .recovery_guidance import crosses_core
from .strict_seed import SearchBudgetExhausted


class _HeadingLayer:
    def __init__(self, index, xy, bins):
        self.index = index
        self.order = None
        self.xy = xy
        self.costs = np.full((len(xy), bins), np.inf)
        self.directions = np.zeros((len(xy), bins, 2))
        self.parents = np.full((len(xy), bins, 3), -1, dtype=np.int32)


def _count(attempt, key, n):
    attempt[key] = attempt.get(key, 0) + int(n)


def _allowed(evaluator, starts, ends, limits, stats, attempt):
    screen = stats.get("_screen")
    blocked = crosses_core(starts, ends, *screen) if screen is not None else None
    if blocked is not None and blocked.any():
        _count(attempt, "interior_rejected", blocked.sum())
        result = ~blocked
        if not result.any():
            return result
        starts, ends = starts[result], ends[result]
    else:
        result = None
    if stats["span_checks"] + len(ends) > limits.max_span_checks:
        raise SearchBudgetExhausted("span_checks")
    stats["span_checks"] += len(ends)
    attempt["span_checks"] += len(ends)
    allowed = evaluator.spans_allowed(starts, ends)
    attempt["allowed_spans"] += int(allowed.sum())
    if result is not None:
        result[result] = allowed
        return result
    return allowed


def _prioritize(layer, pools, evaluator, limits, cap, stats, attempt, check):
    """Probe real exits through the next layers. Order work without dropping unpromising arrivals."""
    live = np.isfinite(layer.costs)
    ids = np.flatnonzero(live.any(axis=1))
    layer.order = ids
    if not limits.lookahead_layers or len(ids) < 2:
        return
    c = evaluator.problem.constraints
    min_cos = np.cos(np.deg2rad(c.max_turn_deg)) - 1e-12
    quality = np.zeros(len(ids))
    exits = np.zeros(len(ids), dtype=int)
    last = min(len(pools) - 1, layer.index + min(limits.lookahead_layers, limits.max_layer_jump))
    start = layer.xy[ids]
    for j in range(layer.index + 1, last + 1):
        xy = pools[j]
        if not len(xy):
            continue
        # Probe the near centre and separated representatives, not three near-identical neighbours.
        order = np.argsort(xy[:, 0] + xy[:, 1], kind="stable")
        samples = np.linspace(0, len(order) - 1, min(limits.probe_width, len(order)), dtype=int)
        for end in xy[order[samples]]:
            check()
            delta = end - start
            dist = np.linalg.norm(delta, axis=1)
            valid = (dist > 0) & (dist <= c.max_span_m + DISTANCE_TOL_M)
            if j < len(pools) - 1:
                valid &= dist >= 2 * c.tower_radius_m - DISTANCE_TOL_M
            direction = delta / np.maximum(dist[:, None], 1e-12)
            cosine = np.einsum('ij,ikj->ik', direction, layer.directions[ids])
            enough = layer.costs[ids] + (dist + np.linalg.norm(pools[-1][0] - end))[:, None] <= cap + DISTANCE_TOL_M
            alignment = np.max(np.where(enough, cosine, -np.inf), axis=1)
            rows = np.flatnonzero(valid & (alignment >= min_cos))
            if not len(rows) or stats["span_checks"] + len(rows) >= limits.max_span_checks:
                continue
            starts = start[rows]
            rows = rows[_allowed(evaluator, starts, np.broadcast_to(end, starts.shape), limits, stats, attempt)]
            exits[rows] += 1
            quality[rows] += (alignment[rows] - min_cos) / (j - layer.index)
    _count(attempt, "preview_exits", exits.sum())
    length = layer.costs[ids].min(axis=1)
    layer.order = ids[np.lexsort((length, -(exits + limits.guidance_strength * quality)))]


def _extend_heading_paths(previous, current, last_span, evaluator, limits, cap, stats, attempt, check,
                          destination=None):
    p = evaluator.problem
    c = p.constraints
    goal = p.end if destination is None else destination
    distance_to_end = np.linalg.norm(current.xy - goal, axis=1)
    min_cos = np.cos(np.deg2rad(c.max_turn_deg)) - 1e-12
    order = previous.order if previous.order is not None else np.flatnonzero(np.isfinite(previous.costs).any(axis=1))
    for index in order:
        check()
        start = previous.xy[index]
        delta = current.xy - start
        length = np.linalg.norm(delta, axis=1)
        usable = (length > 0) & (length <= c.max_span_m + DISTANCE_TOL_M)
        if previous.index and not last_span:
            usable &= length >= 2 * c.tower_radius_m - DISTANCE_TOL_M
        neighbors = np.flatnonzero(usable)
        _count(attempt, "distance_rejected", len(length) - len(neighbors))
        if not len(neighbors):
            continue
        unit = delta[neighbors] / length[neighbors, None]
        # The shortest arrival may not be able to turn. Test every live direction first.
        live = np.flatnonzero(np.isfinite(previous.costs[index]))
        turns = unit @ previous.directions[index, live].T >= min_cos
        if not previous.index and not np.any(previous.directions[index, live]):
            turns[:] = True
        if last_span and p.end_heading is not None:
            turns &= (unit @ p.end_heading >= min_cos)[:, None]
        cost = np.where(turns, previous.costs[index, live], np.inf)
        choice = cost.argmin(axis=1)
        incoming = live[choice]
        path = cost[np.arange(len(choice)), choice] + length[neighbors]
        can_turn = np.isfinite(path)
        keep = path + distance_to_end[neighbors] <= cap + DISTANCE_TOL_M
        _count(attempt, "turn_rejected", (~can_turn).sum())
        _count(attempt, "length_rejected", (can_turn & ~keep).sum())
        if not keep.any():
            continue
        direction = unit[keep]
        bins = np.floor((np.arctan2(direction[:, 1], direction[:, 0]) + np.pi)
                        * limits.heading_bins / (2 * np.pi)).astype(int) % limits.heading_bins
        ids = neighbors[keep]
        # A longer prefix in the same bin could never overwrite this state in the original DP.
        improve = path[keep] < current.costs[ids, bins]
        _count(attempt, "dominated", (~improve).sum())
        if not improve.any():
            continue
        selected = ids[improve]
        valid = _allowed(evaluator, np.broadcast_to(start, (len(selected), 2)), current.xy[selected],
                         limits, stats, attempt)
        if not valid.any():
            continue
        ids, heads = selected[valid], bins[improve][valid]
        current.costs[ids, heads] = path[keep][improve][valid]
        current.directions[ids, heads] = direction[improve][valid]
        current.parents[ids, heads, 0] = previous.index
        current.parents[ids, heads, 1] = index
        current.parents[ids, heads, 2] = incoming[keep][improve][valid]


def _connect_landings(pools, evaluator, limits, cap, stats, attempt, check, *, fixed=None):
    """Yield candidates by ascending final length, retaining a shortest prefix per arrival heading."""
    start = _HeadingLayer(0, pools[0], limits.heading_bins)
    start.costs[0, 0] = 0.
    if evaluator.problem.start_heading is not None:
        start.directions[0, 0] = evaluator.problem.start_heading
    recent = {0: start}
    predecessors = [None]
    for layer, target in enumerate(pools[1:], 1):
        check()
        if layer > limits.max_layer_jump:
            del recent[layer - limits.max_layer_jump - 1]
        current = _HeadingLayer(layer, target, limits.heading_bins)
        for previous in recent.values():
            if fixed is not None and previous.index < min(layer - 1, fixed):
                continue
            _extend_heading_paths(previous, current, layer == len(pools) - 1,
                                  evaluator, limits, cap, stats, attempt, check)
        if np.isfinite(current.costs).any():
            attempt["furthest_layer"] = layer
            _prioritize(current, pools, evaluator, limits, cap, stats, attempt, check)
        elif layer == len(pools) - 1 or not any(
                np.isfinite(item.costs).any() for key, item in recent.items()
                if layer - key < limits.max_layer_jump):
            blocked = attempt["blocked_after_layer"] = attempt.get("furthest_layer", 0)
            if fixed is None and limits.local_repair and len(pools) > 2:
                frontier = recent[blocked]
                index, heading = np.unravel_index(frontier.costs.argmin(), frontier.costs.shape)
                prefix = []
                while blocked > 0:
                    prefix.append(pools[blocked][index])
                    blocked, index, heading = predecessors[blocked][index, heading]
                attempt["_prefix"] = [pools[0][0], *prefix[::-1]]
            return
        recent[layer] = current
        predecessors.append(current.parents)
    for last in np.argsort(current.costs[0]):
        if not np.isfinite(current.costs[0, last]):
            break
        layer, index, heading = len(pools) - 1, 0, last
        points = []
        while layer > 0:
            layer, index, heading = predecessors[layer][index, heading]
            if layer > 0:
                points.append(pools[layer][index])
        if len(points) <= limits.max_route_towers:
            yield Route(np.asarray(points[::-1], dtype=float).reshape(-1, 2))
        else:
            attempt["over_tower_limit"] += 1


def _best_arrival(layer, ids, direction, min_cos):
    if not layer.index:
        if np.any(layer.directions[0, 0]):
            ok = direction @ layer.directions[0, 0] >= min_cos
            return np.where(ok, 0., np.inf), np.zeros(len(ids), dtype=int)
        return np.zeros(len(ids)), np.zeros(len(ids), dtype=int)
    cosine = np.einsum("ij,ikj->ik", direction, layer.directions[ids])
    costs = np.where(cosine >= min_cos, layer.costs[ids], np.inf)
    heads = costs.argmin(axis=1)
    return costs[np.arange(len(heads)), heads], heads


def _chain(layers, point, heading):
    index = len(layers) - 1
    path = []
    while index > 0:
        layer = layers[index]
        path.append(layer.xy[point])
        index, point, heading = layer.parents[point, heading]
    return path


def _join(left, right, evaluator, limits, cap, stats, attempt, check):
    """Match both incoming headings, including the sign change on the reversed half."""
    a, b = left[-1], right[-1]
    c = evaluator.problem.constraints
    min_cos = np.cos(np.deg2rad(c.max_turn_deg)) - 1e-12
    i = np.flatnonzero(np.isfinite(a.costs).any(axis=1))
    j = np.flatnonzero(np.isfinite(b.costs).any(axis=1))
    if not len(i) or not len(j):
        return
    rows, cols = np.repeat(i, len(j)), np.tile(j, len(i))
    delta = b.xy[cols] - a.xy[rows]
    length = np.linalg.norm(delta, axis=1)
    keep = (length > 0) & (length <= c.max_span_m + DISTANCE_TOL_M)
    if a.index and b.index:
        keep &= length >= 2 * c.tower_radius_m - DISTANCE_TOL_M
    if not keep.any():
        return
    rows, cols, length = rows[keep], cols[keep], length[keep]
    direction = delta[keep] / length[:, None]
    prefix, lhead = _best_arrival(a, rows, direction, min_cos)
    suffix, rhead = _best_arrival(b, cols, -direction, min_cos)
    cost = prefix + length + suffix
    possible = np.flatnonzero(cost <= cap + DISTANCE_TOL_M)
    _count(attempt, "join_rejected", len(cost) - len(possible))
    if not len(possible):
        return
    order = possible[np.argsort(cost[possible], kind="stable")]
    for offset in range(0, len(order), limits.join_width):
        check()
        batch = order[offset:offset + limits.join_width]
        ok = _allowed(evaluator, a.xy[rows[batch]], b.xy[cols[batch]], limits, stats, attempt)
        for k in batch[ok]:
            path = _chain(left, rows[k], lhead[k])[::-1] + _chain(right, cols[k], rhead[k])
            if len(path) <= limits.max_route_towers:
                _count(attempt, "joined", 1)
                yield Route(np.asarray(path, dtype=float).reshape(-1, 2))
            else:
                _count(attempt, "over_tower_limit", 1)


def _compact(pool, width):
    # The sampler puts the nearest points first. Retain those and a spread of alternatives.
    if len(pool) <= width:
        return pool
    nearest = width // 2
    extra = np.linspace(nearest, len(pool) - 1, width - nearest, dtype=int)
    return pool[np.r_[:nearest, extra]]


def _start(xy, limits, heading=None):
    start = _HeadingLayer(0, xy, limits.heading_bins)
    start.costs[0, 0] = 0.
    if heading is not None:
        start.directions[0, 0] = heading
    return start


def meet_in_middle(pools, evaluator, limits, cap, stats, attempt, check):
    """Retry a failed one-way connection with independently ranked prefixes and suffixes."""
    p = evaluator.problem
    compact = [_compact(x, limits.join_width) for x in pools]
    sides = [compact, compact[::-1]]
    headings = [p.start_heading, None if p.end_heading is None else -p.end_heading]
    branches = [[_start(side[0], limits, heading)] for side, heading in zip(sides, headings)]
    sizes = [len(side[1]) for side in sides]
    last = len(pools) - 1
    while sum(len(b) - 1 for b in branches) < last - 1:
        check()
        # Start at the more constrained end. Give both ends a chance to advance.
        which = min(range(2), key=lambda q: (len(branches[q]) > 1, sizes[q], len(branches[q])))
        chain, opposite = branches[which], branches[1 - which]
        side = sides[which]
        index = len(chain)
        current = _HeadingLayer(index, side[index], limits.heading_bins)
        for prev in chain[-limits.max_layer_jump:]:
            _extend_heading_paths(prev, current, False, evaluator, limits, cap, stats, attempt, check,
                                  destination=side[-1][0])
        chain.append(current)
        _prioritize(current, side, evaluator, limits, cap, stats, attempt, check)
        sizes[which] = len(current.order)
        attempt["fronts"] = [len(b) - 1 for b in branches]
        if not sizes[which]:
            if not any(np.isfinite(b.costs).any() for b in chain[-limits.max_layer_jump:]):
                return
            continue
        # A physical span can bridge several closely spaced guide vertices.
        for skipped in range(min(len(opposite), limits.max_layer_jump)):
            near = opposite[:len(opposite)-skipped]
            if last - index - (len(near) - 1) > limits.max_layer_jump:
                continue
            left, right = (near, chain) if which else (chain, near)
            yield from _join(left, right, evaluator, limits, cap, stats, attempt, check)
