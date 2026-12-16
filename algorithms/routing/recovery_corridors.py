"""Search progressively finer, optimistic tower cells for corridors to try with exact towers."""

import math

import numpy as np
import shapely
from numba import njit
from scipy.ndimage import distance_transform_edt
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from .recovery_guidance import diversify, trace


_TOL = 1e-5


def _grid_window(problem, length_cap, step):
    """Global grid indices covering the length ellipse, including cells straddling its boundary."""
    size = np.array([problem.frame.width, problem.frame.height])
    delta = problem.end - problem.start
    direct = np.linalg.norm(delta)
    direction = delta / direct
    # The two independent distances to a square may use different points of the square.
    # Its center can still be at most half a diagonal farther from each focus.
    diagonal = math.sqrt(2) * step
    major = min(length_cap + diagonal + 1e-4, 2 * np.linalg.norm(size) + diagonal)
    minor = np.sqrt(max(0., major * major - direct * direct))
    extent = .5 * np.hypot(major * direction, minor * direction[::-1])
    mid = (problem.start + problem.end) * .5
    first = np.maximum(0, np.floor((mid - extent) / step).astype(int))
    stop = np.minimum(np.ceil(size / step).astype(int), np.floor((mid + extent) / step).astype(int) + 1)
    return first, stop


def _lower_distances(xy, focus, half):
    return np.linalg.norm(np.maximum(np.abs(xy - focus) - half, 0.), axis=1)


class _CorridorRaster:
    def __init__(self, problem, origin, stop):
        self.origin = origin
        self.stop = stop
        x, y = origin
        right, bottom = stop
        blocked = np.asarray(problem.tower_blocked[y:bottom, x:right], dtype=bool)
        self.tower_distance = distance_transform_edt(~blocked) if blocked.any() else None
        self.tower_zones = shapely.union_all(problem.no_tower_zones)
        self.cross_zones = shapely.union_all(getattr(problem, "span_guidance_zones", problem.no_cross_zones))
        shapely.prepare(self.cross_zones)
        self.core = np.zeros(blocked.shape, dtype=bool)
        self._masks = {}

    def possible(self, problem, xy, step):
        x, y = xy.T
        radius = problem.constraints.tower_radius_m
        reach = step / math.sqrt(2) + _TOL
        border = np.minimum.reduce([x, y, problem.frame.width - x, problem.frame.height - y])
        keep = border >= radius - reach
        if self.tower_distance is not None:
            ix, iy = np.clip(xy.astype(int), self.origin, self.stop - 1).T
            pixel_distance = self.tower_distance[iy - self.origin[1], ix - self.origin[0]]
            upper = pixel_distance + np.hypot(x - ix - .5, y - iy - .5)
            keep &= upper >= radius - reach
        if not self.tower_zones.is_empty:
            indices = np.flatnonzero(keep)
            zone_distance = shapely.distance(shapely.points(xy[indices]), self.tower_zones)
            keep[indices] &= zone_distance >= radius - reach
        return keep

    def forbidden_core(self, step, check):
        """Only cells fully inside a forbidden span polygon for all endpoint offsets can block an edge."""
        if step in self._masks:
            self.core[:] = np.unpackbits(self._masks[step], count=self.core.size).reshape(self.core.shape)
        elif not self.cross_zones.is_empty:
            # Another guide may revisit a coarser scale. Finer masks cannot certify a coarse edge.
            self.core.fill(False)
            coarser = [s for s in self._masks if s > step]
            if coarser:
                self.core[:] = np.unpackbits(self._masks[min(coarser)], count=self.core.size).reshape(self.core.shape)
            x0, y0, x1, y1 = self.cross_zones.bounds
            x0, y0 = np.maximum(self.origin, np.floor([x0, y0]).astype(int))
            x1, y1 = np.minimum(self.stop, np.ceil([x1, y1]).astype(int))
            ox, oy = self.origin
            radius = (1 + step) * .5 + _TOL
            for row in range(y0, y1, 16):
                rows = min(y1 - row, 16)
                for col in range(x0, x1, 1024):
                    check()
                    cols = min(x1 - col, 1024)
                    top, left = row - oy, col - ox
                    block = self.core[top : top + rows, left : left + cols]
                    # A pixel covered at a coarser scale stays covered at every finer scale.
                    yy, xx = np.nonzero(~block)
                    x, y = xx + col + .5, yy + row + .5
                    inside = shapely.contains_xy(self.cross_zones, x, y)
                    x, y = x[inside], y[inside]
                    boxes = shapely.box(x - radius, y - radius, x + radius, y + radius)
                    block[yy[inside], xx[inside]] = shapely.covers(self.cross_zones, boxes)
            self._masks[step] = np.packbits(self.core)
        if not self.core.any():
            empty = np.empty((0, 0), dtype=bool)
            return empty, np.empty((0, 0))
        check()
        return self.core, distance_transform_edt(~self.core)


@njit(cache=True)
def _edge_weights(xy, sources, targets, half, radius, span, core, distance, ox, oy, forward, reverse, cap):
    out = np.zeros(len(targets))
    height, width = core.shape
    for i in range(len(targets)):
        a, b = sources[i], targets[i]
        dx, dy = xy[b, 0] - xy[a, 0], xy[b, 1] - xy[a, 1]
        # Indices 0 and 1 are fixed endpoints rather than cells of possible tower centers.
        offset = half * (int(a >= 2) + int(b >= 2))
        lower = np.hypot(max(0., abs(dx) - offset), max(0., abs(dy) - offset))
        if lower > span + 1e-4:
            continue
        if a >= 2 and b >= 2:
            if np.hypot(abs(dx) + offset, abs(dy) + offset) < 2 * radius - 1e-4:
                continue
            lower = max(2 * radius - 1e-4, lower)
        if min(forward[a] + reverse[b], forward[b] + reverse[a]) + lower > cap + 1e-4:
            continue
        length = np.hypot(dx, dy)
        traveled = 0.
        allowed = True
        while width and traveled <= length:
            t = traveled / length if length else 0.
            x = int(np.floor(xy[a, 0] + t * dx)) - ox
            y = int(np.floor(xy[a, 1] + t * dy)) - oy
            if 0 <= x < width and 0 <= y < height:
                if core[y, x]:
                    allowed = False
                    break
                traveled += max(.85, distance[y, x] - 1.5)
            else:
                traveled += 1.
        if allowed:
            # Sparse shortest paths need a positive weight even for adjacent or overlapping cells.
            out[i] = max(1e-12, lower - 1e-7)
    return out


def _cell_graph(problem, nodes, step, forward, reverse, cap, raster, pair_limit, row, check):
    tree = cKDTree(nodes)
    reach = problem.constraints.max_span_m + math.sqrt(2) * step + _TOL
    directed_count = 0
    for start in range(0, len(nodes), 2048):
        check()
        block = tree if len(nodes) <= 2048 else cKDTree(nodes[start : start + 2048])
        directed_count += int(block.count_neighbors(tree, reach))
    pairs = (directed_count - len(nodes)) // 2
    row['pairs'] = pairs
    if pairs > pair_limit:
        return None
    core, distance = raster.forbidden_core(step, check)
    check()
    # Each undirected edge is stored once. Query batches keep the transient neighbour lists bounded.
    columns = np.empty(pairs, dtype=np.int32)
    weights = np.empty(pairs, dtype=np.float64)
    counts = np.zeros(len(nodes) + 1, dtype=np.int32)
    written = 0
    batch = min(48, max(1, 500_000 // len(nodes)))
    for start in range(0, len(nodes), batch):
        check()
        neighbours = tree.query_ball_point(nodes[start : start + batch], reach, return_sorted=True)
        stop = start + len(neighbours)
        target_rows = [np.asarray(v, dtype=np.int32) for v in neighbours]
        target_rows = [v[v > i] for i, v in enumerate(target_rows, start)]
        sources = np.repeat(np.arange(start, stop), [len(v) for v in target_rows])
        targets = np.concatenate(target_rows)
        edge = _edge_weights(
            nodes, sources, targets, step * .5, problem.constraints.tower_radius_m,
            problem.constraints.max_span_m, core, distance, *raster.origin, forward, reverse, cap,
        )
        keep = edge > 0.
        size = int(keep.sum())
        counts[start + 1 : stop + 1] = np.bincount(sources[keep] - start, minlength=len(neighbours))
        columns[written : written + size] = targets[keep]
        weights[written : written + size] = edge[keep]
        written += size
    row['edges'] = written
    indptr = counts.cumsum(dtype=np.int32)
    return csr_matrix((weights[:written], columns[:written], indptr), shape=(len(nodes), len(nodes)))


def find_recovery_corridors(problem, max_tortuosity, limits, check, options=None, guide=None):
    """Return optimistic centerlines (finest first). Every constructed route still needs strict evaluation."""
    levels = []
    info = {'levels': levels, 'budget': None}
    check()
    start, end = problem.start, problem.end
    direct = float(np.linalg.norm(end - start))
    if not direct or (max_tortuosity is not None and max_tortuosity < 1):
        return [], info
    cap = math.inf if max_tortuosity is None else direct * max_tortuosity
    coarsest = limits.grid_steps_m[0]
    if max_tortuosity is None:
        first = np.zeros(2, dtype=int)
        stop = np.ceil(np.array([problem.frame.width, problem.frame.height]) / coarsest).astype(int)
    else:
        first, stop = _grid_window(problem, cap, coarsest)
    width, height = stop - first
    if int(width) * int(height) > limits.max_grid_cells:
        info['budget'] = 'grid_cells'
        return [], info
    # Keep every pixel that can affect the blocked-tower test or a sample step on a candidate span.
    span_reach = problem.constraints.max_span_m + 2 * coarsest
    halo = math.ceil(max(span_reach, problem.constraints.tower_radius_m) + 3)
    size = np.array([problem.frame.width, problem.frame.height])
    origin = np.maximum(0, np.floor(first * coarsest).astype(int) - halo)
    stop_px = np.minimum(size, np.ceil(stop * coarsest).astype(int) + halo)
    width, height = stop_px - origin
    if int(width) * int(height) > limits.max_raster_cells:
        info['budget'] = 'raster_cells'
        return [], info
    check()
    raster = options.get("raster") if options is not None else None
    if raster is None:
        raster = _CorridorRaster(problem, origin, stop_px)
        if options is not None:
            options["raster"] = raster
    xx, yy = np.meshgrid(np.arange(first[0], stop[0]), np.arange(first[1], stop[1]))
    xy = (np.column_stack([xx.ravel(), yy.ravel()]) + .5) * coarsest
    forward = np.zeros(len(xy))
    reverse = np.zeros(len(xy))
    quadrants = np.array([[-1, -1], [-1, 1], [1, -1], [1, 1]])
    corridors = []
    banded = guide is not None
    if banded:
        info["budget"] = "corridor_band"
        corridors.append(guide)
    if options is not None:
        options["screen"] = (raster.origin, raster.core)

    def in_band(points):
        line = shapely.LineString(corridors[-1])
        return shapely.distance(shapely.points(points), line) <= limits.corridor_band_m

    for index, step in enumerate(limits.grid_steps_m):
        check()
        forward = np.maximum(forward, _lower_distances(xy, start, step * .5))
        reverse = np.maximum(reverse, _lower_distances(xy, end, step * .5))
        keep = forward + reverse <= cap + 1e-4
        eligible = np.flatnonzero(keep)
        for offset in range(0, len(eligible), 4096):
            check()
            indices = eligible[offset : offset + 4096]
            keep[indices] = raster.possible(problem, xy[indices], step)
        if guide is not None and index == 0:
            # Subdivide the alternative's coarse band without rebuilding the coarse graph.
            kept = np.flatnonzero(keep)
            parent = kept[in_band(xy[kept])]
            if len(parent) * 4 > limits.max_grid_cells:
                info['budget'] = 'grid_cells'
                break
            xy = (xy[parent, None, :] + quadrants * (step / 4)).reshape(-1, 2)
            forward = np.repeat(forward[parent], 4)
            reverse = np.repeat(reverse[parent], 4)
            continue
        row = {'step_m': step}
        levels.append(row)
        while True:
            if banded:
                row['banded'] = True
                kept = np.flatnonzero(keep)
                keep[kept] = in_band(xy[kept])
            nodes = np.vstack([start, end, xy[keep]])
            from_start = np.r_[0., direct, forward[keep]]
            to_end = np.r_[direct, 0., reverse[keep]]
            row['nodes'] = len(nodes)
            graph = _cell_graph(
                problem, nodes, step, from_start, to_end, cap, raster, limits.max_graph_pairs, row, check,
            )
            if graph is not None or banded or not corridors:
                break
            row['full_pairs'] = row['pairs']
            # A banded cover no longer proves infeasibility, so a failed seed search reports a budget stop.
            banded, info['budget'] = True, 'corridor_band'
        if graph is None:
            row['status'] = info['budget'] = 'graph_pairs'
            break
        check()
        dist, parents = dijkstra(graph, directed=False, indices=[0, 1], return_predecessors=True)
        check()
        lower = dist[0, 1]
        row['lower_bound_m'] = float(lower) if np.isfinite(lower) else None
        if not np.isfinite(lower) or lower > cap + 1e-4:
            row['status'] = 'no_corridor_in_band' if banded else 'no_corridor'
            break
        corridors.append(trace(nodes, parents[0]))
        if index == 0 and options is not None:
            options["alternatives"] = diversify(graph, nodes, corridors[0], raster, limits, check)
        del graph
        row['status'] = 'corridor'
        # Only tower cells subdivide. Graph nodes 0 and 1 are the fixed endpoints at every scale.
        tower_cells = nodes[2:]
        tower_forward = np.maximum(from_start[2:], dist[0, 2:])
        tower_reverse = np.maximum(to_end[2:], dist[1, 2:])
        retained = tower_forward + tower_reverse <= cap + 1e-4
        retained_count = int(retained.sum())
        row['retained'] = retained_count
        if index + 1 == len(limits.grid_steps_m):
            break
        if 4 * retained_count > limits.max_grid_cells and not banded:
            banded, info['budget'] = True, 'corridor_band'
            row['full_retained'] = retained_count
            kept = np.flatnonzero(retained)
            retained[kept] = in_band(tower_cells[kept])
            retained_count = int(retained.sum())
            row['retained'] = retained_count
        if 4 * retained_count > limits.max_grid_cells:
            info['budget'] = 'grid_cells'
            break
        parent_centers = tower_cells[retained]
        child_offsets = quadrants * step * .25
        xy = (parent_centers[:, None, :] + child_offsets).reshape(-1, 2)
        forward = np.repeat(tower_forward[retained], 4)
        reverse = np.repeat(tower_reverse[retained], 4)
    if options is not None and not raster.core.any():
        options["screen"] = None
    return corridors[::-1], info
