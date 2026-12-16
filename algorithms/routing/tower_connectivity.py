"""Bounded visibility graphs over legal tower centers. A disconnected sample proves nothing."""

import heapq
import math

import numpy as np
import shapely
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from modeling.routing.geometry import DISTANCE_TOL_M
from .recovery_guidance import trace, similar
from .strict_seed import SearchBudgetExhausted, _turn_allowed


def landing_nodes(fast, step, settings, check):
    p = fast.problem
    extra, limits = settings.routing_safe_corridor, settings.routing_global_recovery
    width = math.ceil(p.frame.width / step)
    cells = width * math.ceil(p.frame.height / step)
    if cells > limits.max_raster_cells:
        raise SearchBudgetExhausted("raster_cells")
    # A random priority per sample permits uniform subsampling without allocating the full grid.
    rng = np.random.default_rng(limits.sampling_seed)
    xy, keys = np.empty((0, 2)), np.empty(0)
    for start in range(0, cells, 8192):
        check()
        i = np.arange(start, min(start + 8192, cells))
        pts = (np.column_stack((i % width, i // width)) + .5) * step
        pts = pts[fast.towers_allowed(pts)]
        gap = p.building_clearance_filter_m
        if gap is not None and len(pts):
            pts = pts[p.building_index.gaps(pts, p.constraints.tower_radius_m, gap) >= gap]
        if not len(pts):
            continue
        xy = np.vstack((xy, pts))
        keys = np.r_[keys, rng.random(len(pts))]
        if len(keys) > extra.max_nodes:
            keep = np.argpartition(keys, extra.max_nodes)[:extra.max_nodes]
            xy, keys = xy[keep], keys[keep]
    return np.vstack((p.start, p.end, xy))


def visibility_graph(fast, nodes, limits, stats, check, slack=0.):
    p = fast.problem
    tree = cKDTree(nodes)
    reach = p.constraints.max_span_m + 2 * slack + DISTANCE_TOL_M
    if (tree.count_neighbors(tree, reach) - len(nodes)) // 2 > limits.max_graph_pairs:
        raise SearchBudgetExhausted("graph_pairs")
    i, j = tree.query_pairs(reach, output_type="ndarray").T
    length = np.linalg.norm(nodes[i] - nodes[j], axis=1)
    keep = (length > 0.) & ((i < 2) | (length >= 2 * p.constraints.tower_radius_m - DISTANCE_TOL_M))
    keep &= length <= p.constraints.max_span_m + slack * ((i >= 2).astype(int) + (j >= 2)) + DISTANCE_TOL_M
    candidates = np.flatnonzero(keep)
    for start in range(0, len(candidates), 4096):
        check()
        batch = candidates[start:start + 4096]
        if stats["span_checks"] + len(batch) > limits.max_span_checks:
            raise SearchBudgetExhausted("span_checks")
        stats["span_checks"] += len(batch)
        a, b = nodes[i[batch]], nodes[j[batch]]
        # Continuous seeds may exceed the span by the movement allowance; still test obstacles.
        keep[batch] = ~p.span_hits(a, b) if slack else fast.spans_allowed(a, b)
    g = csr_matrix((length[keep], (i[keep], j[keep])), shape=(len(nodes), len(nodes)))
    return g + g.T


def shortest_guides(p, nodes, graph, guides, limits, check):
    """Bias Dijkstra without changing any engineering distance or blocking shared entrances."""
    weight = limits.distinct_distance_m
    xy = shapely.points(nodes)
    x, y = nodes.astype(int).T
    retained = []

    def preferences():
        for guide in guides:
            yield "prior", np.minimum(1., shapely.distance(xy, shapely.LineString(guide)) / weight)
        yield "shortest", np.zeros(len(nodes))
        if p.no_cross_zones:
            gap = shapely.distance(xy, shapely.union_all(p.no_cross_zones))
            yield "wide", weight / (weight + gap)
        if p.blocked_distance is not None:
            free = p.blocked_distance[np.minimum(y, p.frame.height - 1), np.minimum(x, p.frame.width - 1)]
            yield "landing", weight / (weight + free)

    rows = np.repeat(np.arange(len(nodes)), np.diff(graph.indptr))
    for name, bias in preferences():
        check()
        bias[:2] = 0.
        weighted = graph.copy()
        weighted.data *= 1 + limits.guidance_strength * (bias[rows] + bias[graph.indices]) / 2
        _, parents = dijkstra(weighted, indices=0, return_predecessors=True)
        if parents[1] < 0:
            return
        points = trace(nodes, parents)
        if len(points) - 2 <= limits.max_route_towers and not similar(points, retained, limits):
            retained.append(points)
            yield name, points
        if len(retained) >= limits.corridor_limit:
            return


def directional_chains(p, nodes, graph, limits, check):
    """A* with a lower bound on remaining hops and length and multiple incoming directions."""
    hops = dijkstra(graph, indices=1, unweighted=True)
    if not np.isfinite(hops[0]):
        return
    distances = dijkstra(graph, indices=1)
    queue = [(hops[0], distances[0], 0., (0,))]
    seen = set()
    turn = math.radians(p.constraints.max_turn_deg) + 1e-12
    while queue:
        check()
        _, _, length, path = heapq.heappop(queue)
        last = path[-1]
        if last == 1:
            yield "heading", nodes[list(path)]
            continue
        if len(path) > 1:
            vector = nodes[last] - nodes[path[-2]]
            heading = math.atan2(vector[1], vector[0]) % math.tau
            key = last, int(heading * limits.heading_bins / math.tau)
            if key in seen:
                continue
            seen.add(key)
        block = slice(graph.indptr[last], graph.indptr[last + 1])
        dst, arc = graph.indices[block], graph.data[block]
        ok = (dst != 0) & (len(path) + hops[dst] <= limits.max_route_towers + 1)
        if len(path) > 1:
            ok &= _turn_allowed(vector, nodes[dst] - nodes[last], turn)
        for j, cost in zip(dst[ok], arc[ok]):
            if j in path:
                continue
            new_length = length + cost
            heapq.heappush(queue, (len(path) + hops[j], new_length + distances[j], new_length, path + (int(j),)))
            if len(queue) > limits.max_grid_cells:
                raise SearchBudgetExhausted("direction_states")


def ranked_chains(p, nodes, graph, guides, limits, check):
    """Include the lowest-hop heading candidate before spending time on continuous repair."""
    initial = list(shortest_guides(p, nodes, graph, guides, limits, check))
    directed = directional_chains(p, nodes, graph, limits, check)
    first = next(directed, None)
    if first is not None:
        initial.append(first)
    yield from sorted(initial, key=lambda item: (len(item[1]), np.linalg.norm(np.diff(item[1], axis=0), axis=1).sum()))
    yield from directed
