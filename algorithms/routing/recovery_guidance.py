"""Diverse optimistic guides. Original graph lower bounds never include these preferences."""

import numpy as np
from numba import njit
import shapely
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from modeling.routing.geometry import DISTANCE_TOL_M


def trace(nodes, parents):
    path = [1]
    while path[-1] != 0:
        path.append(parents[path[-1]])
    return nodes[path[::-1]]


def similar(path, existing, limits):
    line = shapely.LineString(path)
    spacing = max(limits.distinct_distance_m, DISTANCE_TOL_M)
    count = min(limits.max_grid_cells, max(2, int(np.ceil(line.length / spacing))))
    probes = shapely.line_interpolate_point(line, (np.arange(count) + .5) / count, normalized=True)
    return any(np.mean(shapely.distance(probes, shapely.LineString(other))
                       <= spacing) >= limits.duplicate_fraction for other in existing)


@njit(cache=True)
def _bias(weights, columns, offsets, penalty, output, first, last):
    for i in range(first, last):
        for j in range(offsets[i], offsets[i + 1]):
            output[j] = weights[j] * (1 + (penalty[i] + penalty[columns[j]]) / 2)


def diversify(graph, nodes, primary, raster, limits, check):
    """Reuse the coarse graph. Never close off compulsory shared entrances."""
    if limits.corridor_limit == 1 or len(primary) <= 2:
        return []
    start, end = nodes[:2]
    delta = end - start
    lateral = (nodes - start) @ np.array([delta[1], -delta[0]]) / np.linalg.norm(delta)
    scale = max(limits.distinct_distance_m, DISTANCE_TOL_M)
    side = np.tanh(lateral / scale)
    free = np.ones(len(nodes))
    if raster.tower_distance is not None:
        ix, iy = np.clip(nodes.astype(int), raster.origin, raster.stop - 1).T - raster.origin[:, None]
        free = raster.tower_distance[iy, ix]
    points = shapely.points(nodes)
    width = (shapely.distance(points, raster.cross_zones) if not raster.cross_zones.is_empty
             else np.full(len(nodes), np.inf))
    preferences = (("left", (1 - side) / 2), ("right", (1 + side) / 2),
                   ("wide", scale / (scale + width)), ("landing", scale / (scale + free)))
    accepted = [primary]
    result = []
    repeat = np.zeros(len(nodes))
    weighted = csr_matrix((np.empty_like(graph.data), graph.indices, graph.indptr), shape=graph.shape)
    for name, preference in preferences:
        check()
        gap = shapely.distance(points, shapely.LineString(accepted[-1]))
        repeat = np.maximum(repeat, np.maximum(0, 1 - gap / scale))
        penalty = limits.guidance_strength * (preference + repeat)
        penalty[:2] = 0
        for i in range(0, len(nodes), 512):
            check()
            _bias(graph.data, graph.indices, graph.indptr, penalty, weighted.data, i, min(i + 512, len(nodes)))
        check()
        _, parents = dijkstra(weighted, directed=False, indices=0, return_predecessors=True)
        check()
        if parents[1] < 0:
            continue
        path = trace(nodes, parents)
        if not similar(path, accepted, limits):
            accepted.append(path)
            result.append((name, path))
            if len(accepted) >= limits.corridor_limit:
                break
    return result


@njit(cache=True)
def crosses_core(starts, ends, origin, core):
    """A sampled point in a certified interior cell proves a collision. Uncertain spans need exact checks."""
    blocked = np.zeros(len(ends), dtype=np.bool_)
    for idx in range(len(ends)):
        x, y = starts[idx]
        dx, dy = ends[idx, 0] - x, ends[idx, 1] - y
        n = int(max(abs(dx), abs(dy))) + 1
        for j in range(1, n):
            ix = int(np.floor(x + dx * (j / n))) - origin[0]
            iy = int(np.floor(y + dy * (j / n))) - origin[1]
            if 0 <= ix < core.shape[1] and 0 <= iy < core.shape[0] and core[iy, ix]:
                blocked[idx] = True
                break
    return blocked
