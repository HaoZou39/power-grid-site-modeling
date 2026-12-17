"""Price a tower when the outgoing span determines its type."""

import heapq
import math

from numba import njit
import numpy as np

from modeling.routing.compiled_geometry import crossing_length
from modeling.routing.pricing import TURN_TOL_RAD


@njit(cache=True)
def crossing_distances(xy, src, dst, spatial, horizontal, mask):
    costs = np.empty(len(src))
    for i in range(len(src)):
        length = crossing_length(xy[src[i]], xy[dst[i]], mask)
        costs[i] = spatial[i] * length / horizontal[i]
    return costs


@njit(cache=True)
def _overlaps(xy, src, parent, edge, target, minimum_sq):
    # The adjacent pair was already checked. Fixed endpoints have no tower footprint.
    while edge >= 0 and src[edge] != 0:
        u = src[edge]
        dx, dy = xy[u, 0] - xy[target, 0], xy[u, 1] - xy[target, 1]
        if dx * dx + dy * dy < minimum_sq:
            return True
        edge = parent[edge]
    return False


@njit(cache=True)
def search(xy, src, dst, offsets, unit, spatial, edge_cost, prices, valid, bound,
           turn_limit, straight_limit, minimum_sq):
    """One label per incoming edge. A relaxed node graph supplies a lower bound."""
    last = len(xy) - 1
    parent = np.full(len(dst), -1, dtype=np.int64)
    best = np.full(len(dst), np.inf)
    lengths = np.full(len(dst), np.inf)
    turn_cos = math.cos(turn_limit)
    straight_cos = math.cos(straight_limit)
    heap = [(bound[0], 0., 0., -1)]
    while heap:
        _, cost, length, incoming = heapq.heappop(heap)
        v = 0 if incoming == -1 else dst[incoming]
        if incoming >= 0 and (cost, length) != (best[incoming], lengths[incoming]):
            continue
        if v == last:
            path = [incoming]
            while parent[path[-1]] >= 0:
                path.append(parent[path[-1]])
            return np.asarray(path[::-1]), cost
        cheapest = cost + min(prices[v, 0], prices[v, 1])
        for e in range(offsets[v], offsets[v + 1]):
            w = dst[e]
            if not valid[e] or not math.isfinite(bound[w]) or cheapest + edge_cost[e] > best[e]:
                continue
            amount = 0.
            if incoming >= 0:
                ax, ay = unit[incoming]
                bx, by = unit[e]
                dot = ax * bx + ay * by
                if dot < turn_cos - 2 * TURN_TOL_RAD:
                    continue
                # Preserve the angular tolerance even near 0 and pi.
                turn = dot < straight_cos
                if abs(dot - turn_cos) <= 2 * TURN_TOL_RAD or abs(dot - straight_cos) <= 2 * TURN_TOL_RAD:
                    angle = math.atan2(abs(ax * by - ay * bx), dot)
                    if angle - turn_limit > TURN_TOL_RAD:
                        continue
                    turn = angle - straight_limit > TURN_TOL_RAD
                amount = prices[v, int(turn)]
            new_cost = cost + amount + edge_cost[e]
            new_length = length + spatial[e]
            if (new_cost, new_length) >= (best[e], lengths[e]):
                continue
            if w != last and _overlaps(xy, src, parent, incoming, w, minimum_sq):
                continue
            best[e], lengths[e], parent[e] = new_cost, new_length, incoming
            heapq.heappush(heap, (new_cost + bound[w], new_cost, new_length, e))
    return np.empty(0, np.int64), np.inf
