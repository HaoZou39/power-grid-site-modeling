"""Propose diagnostic paths on a bounded graph. Only the whole-route evaluator can qualify them."""

from itertools import product

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
import shapely

from modeling.routing.geometry import sample_dem, turn_angles

from .geometry_seed.edge_search import search as heading_search
from .geometry_seed.sampling import stratified


def _sites(fast, start, end, limits, rng, check):
    p = fast.problem
    r, span = p.constraints.tower_radius_m, p.constraints.max_span_m
    extent = np.array([p.frame.width, p.frame.height])
    margin = max(span, np.linalg.norm(end - start) / 2)
    lo = np.maximum(r, np.minimum(start, end) - margin)
    hi = np.minimum(extent - r, np.maximum(start, end) + margin)
    if (lo >= hi).any():
        return np.empty((0, 2)), np.zeros(0, bool)
    step = max(1., np.sqrt(np.prod(hi - lo) / limits.sample_cells))
    shape = np.maximum(1, np.floor((hi - lo) / step).astype(int))
    # Very elongated envelopes still need a bounded number of sites.
    longest = shape.argmax()
    shape[longest] = min(shape[longest], max(1, limits.sample_cells // shape[1-longest]))
    xy = lo + (np.indices(shape).reshape(2, -1).T + .5) * ((hi - lo) / shape)
    check()
    valid = fast.towers_allowed(xy)
    legal = stratified(xy[valid], limits.graph_nodes, step, rng)
    # Include non-landing points for identifying a blocked tower in a narrow passage.
    other = xy[~valid]
    other = other[np.isfinite(sample_dem(p.dem, other))]
    blocked = stratified(other, max(1, limits.graph_nodes // 4), step, rng)
    return np.vstack((legal, blocked)), np.arange(len(legal) + len(blocked)) >= len(legal)


def _hits(zones, lines):
    if not zones:
        return np.zeros(len(lines), bool)
    merged = shapely.union_all(zones)
    shapely.prepare(merged)
    return shapely.intersects(merged, lines)


def _path(parent, src, dst):
    path = [dst]
    while path[-1] != src:
        path.append(parent[path[-1]])
    return path[::-1]


def _directed_path(graph, xy, start, end, constraints):
    # Reuse the geometry seed solver's incoming-edge state, with diagnostic edge costs.
    ids = np.arange(len(xy))
    order = np.r_[start, ids[(ids != start) & (ids != end)], end]
    points = xy[order]
    g = graph[order][:, order].tocsr()
    offsets = g.indptr.astype(np.int64)
    src, dst = np.repeat(ids, np.diff(offsets)), g.indices.astype(np.int64)
    delta = points[dst] - points[src]
    lengths = np.linalg.norm(delta, axis=1)
    bound = dijkstra(g, indices=len(xy) - 1)
    edges, _ = heading_search(points, src, dst, offsets, delta / lengths[:, None], lengths,
                              g.data, np.zeros((len(xy), 2)), dst != 0, bound,
                              np.deg2rad(constraints.max_turn_deg), 0., (2 * constraints.tower_radius_m)**2)
    if len(edges):
        return order[np.r_[0, dst[edges]]].tolist()
    return None


def _segment(fast, start, end, limits, rng, check, movable):
    p = fast.problem
    sites, blocked = _sites(fast, start, end, limits, rng, check)
    xy = np.vstack((start, sites, end))
    blocked = np.r_[False, blocked, False]
    cap = p.constraints.max_span_m
    rows, cols = cKDTree(xy).query_pairs(limits.span_factor * cap, output_type="ndarray").T
    lengths = np.linalg.norm(xy[rows] - xy[cols], axis=1)
    ok = (lengths > 0) & ((rows == 0) | (cols == len(xy)-1) | (lengths >= 2 * p.constraints.tower_radius_m))
    rows, cols, lengths = rows[ok], cols[ok], lengths[ok]
    check()
    lines = shapely.linestrings(np.stack((xy[rows], xy[cols]), axis=1))
    contact = _hits(p.no_cross_zones, lines)
    check()
    setback = contact.copy()
    if p.highrise_clearance_m:
        setback[~contact] = _hits(p.span_guidance_zones, lines[~contact])
    if p.check_parallel_lines:
        for i in range(0, len(rows), 4096):
            check()
            part = slice(i, i + 4096)
            setback[part] |= p.line_crossings.parallel_hits(xy[rows[part]], xy[cols[part]], p.constraints)
    check()
    excess = np.maximum(0., lengths / cap - 1.)
    cost = 1 + lengths / cap
    # A single conflict must dominate the cost of a simple path with no conflicts.
    unit = (1 + limits.span_factor) * len(xy)
    penalty = (blocked[rows].astype(float) + blocked[cols]) / 2 + contact
    strict = (penalty == 0) & ~setback & (excess == 0)
    target = len(xy) - 1

    def tree(weights, mask, src):
        graph = csr_matrix((weights[mask], (rows[mask], cols[mask])), shape=(len(xy), len(xy)))
        graph = graph + graph.T
        distances, parent = dijkstra(graph, indices=src, return_predecessors=True)
        return graph, distances, parent

    def sharp(path):
        return np.any(turn_angles(xy[path]) > np.deg2rad(p.constraints.max_turn_deg))

    paths = []
    gaps = (~contact & setback).astype(float) + (excess > 0) + excess
    weights = cost + unit * (penalty * unit + gaps)
    for mask in (strict, ~setback, excess == 0, np.ones(len(rows), bool)):
        check()
        graph, distances, parent = tree(weights, mask, 0)
        if np.isfinite(distances[target]):
            ids = _path(parent, 0, target)
            if ids not in paths:
                paths.append(ids)
                if sharp(ids):
                    check()
                    guided = _directed_path(graph, xy, 0, target, p.constraints)
                    if guided and guided not in paths:
                        paths.append(guided)
    shifts = []
    for endpoint in movable:
        check()
        src, dst = (target, 0) if endpoint == "start" else (0, target)
        graph, distances, parent = tree(cost, strict & (rows != dst) & (cols != dst), src)
        move = np.linalg.norm(xy - xy[dst], axis=1)
        eligible = np.isfinite(distances) & (move <= cap) & (move > 0)
        eligible[src] = False
        ids = np.flatnonzero(eligible)
        for j in ids[np.argsort(move[ids])[:limits.archive_size]]:
            check()
            path = _path(parent, src, j)
            if sharp(path):
                path = _directed_path(graph, xy, src, j, p.constraints)
                if not path:
                    continue
            shifts.append((endpoint, xy[path[::-1] if endpoint == "start" else path]))
    return [xy[ids] for ids in paths], shifts


def proposals(fast, limits, seed, check):
    p = fast.problem
    rng = np.random.default_rng(seed)
    if p.checkpoint is None:
        paths, shifts = _segment(fast, p.start, p.end, limits, rng, check, ("start", "end"))
        return paths, shifts
    entry, exit_ = p.checkpoint
    left, starts = _segment(fast, p.start, entry, limits, rng, check, ("start",))
    right, ends = _segment(fast, exit_, p.end, limits, rng, check, ("end",))
    paths = [np.vstack((a, b)) for a, b in product(left, right)]
    shifts = [(side, np.vstack((a, b))) for (side, a), b in product(starts, right)]
    shifts += [(side, np.vstack((a, b))) for (side, b), a in product(ends, left)]
    return paths, shifts
