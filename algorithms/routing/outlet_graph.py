"""Locate rare spans out of a small landing patch, then connect their far ends."""

import math
from dataclasses import replace

import numpy as np
from scipy.ndimage import label
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from modeling.routing.geometry import heading_deflections
from .landing_grid import candidates, representatives, screen
from .strict_seed import SearchBudgetExhausted


def _groups(points, step):
    cells, ids = np.unique((points // step).astype(int), axis=0, return_inverse=True)
    ids = ids.ravel()
    return (cells + .5) * step, np.split(ids.argsort(), np.cumsum(np.bincount(ids))[:-1])


class OutletGraph:
    def __init__(self, grid, settings, stats, check):
        self.grid = grid
        self.p = grid.p
        self.extra = settings.routing_safe_corridor
        self.stats = stats
        self.check = check

    def clear(self, a, b):
        ok = np.empty(len(a), bool)
        for i in range(0, len(a), 4096):
            self.check()
            part = slice(i, i + 4096)
            self.stats["span_checks"] += len(a[part])
            if self.stats["span_checks"] > self.grid.limits.max_span_checks:
                raise SearchBudgetExhausted("span_checks")
            ok[part] = self.grid.fast.spans_allowed(a[part], b[part])
        return ok

    def approach_allowed(self, anchor, sites):
        p = self.p
        if np.array_equal(anchor, p.start):
            heading = p.start_heading
        else:
            heading = None if p.end_heading is None else -p.end_heading
        if heading is None:
            return np.ones(len(sites), dtype=bool)
        angles = heading_deflections(sites - anchor, heading)
        return angles <= math.radians(p.constraints.max_turn_deg) + 1e-12

    def patches(self):
        pts = self.grid.points(self.check)
        gap = self.p.building_clearance_filter_m
        if gap is not None and len(pts):
            radius = self.p.constraints.tower_radius_m
            chunks = []
            for i in range(0, len(pts), 4096):
                self.check()
                part = pts[i:i + 4096]
                chunks.append(part[self.p.building_index.gaps(part, radius, gap) >= gap])
            pts = np.vstack(chunks)
        rc = tuple(pts.astype(int)[:, ::-1].T)
        mask = np.zeros(self.p.dem.shape, bool)
        mask[rc] = True
        zones = label(mask, np.ones((3, 3)))[0][rc]
        patches = []
        for reverse, anchor in enumerate((self.p.start, self.p.end)):
            if reverse and not self.grid.limits.bidirectional:
                break
            near = np.flatnonzero(np.linalg.norm(pts - anchor, axis=1) <= self.p.constraints.max_span_m)
            near = near[self.approach_allowed(anchor, pts[near])]
            visible = self.clear(np.broadcast_to(anchor, (len(near), 2)), pts[near])
            inside = np.isin(zones, np.unique(zones[near[visible]]))
            size = int(inside.sum())
            if 0 < size <= self.extra.max_nodes and size < len(pts):
                patches.append((size, reverse, inside))
        for size, reverse, inside in sorted(patches):
            yield reverse, pts[inside], pts[~inside]

    def bridges(self, inside, outside):
        step = self.extra.outlet_step_m
        r = (step - 1) / math.sqrt(2) + 1e-5
        if r >= self.p.highrise_clearance_m:
            return np.empty((0, 4))
        c = self.p.constraints
        u, left = _groups(inside, step)
        v, right = _groups(outside, step)
        relaxed = replace(self.p, highrise_clearance_m=self.p.highrise_clearance_m - r)
        wall = self.grid.interior(self.check, r)
        narrow = self.grid.interior(self.check)
        result = []
        tested = count = 0
        for i, j in candidates(u, v, c.max_span_m + 2 * r, self.grid.limits, self.check):
            ok = screen(u[i], v[j], wall)
            i, j = i[ok], j[ok]
            for start in range(0, len(i), 1024):
                self.check()
                x, y = i[start:start + 1024], j[start:start + 1024]
                ok = ~relaxed.building_cluster_index.span_hits(u[x], v[y])
                if not ok.any():
                    continue
                pairs = list(zip(x[ok], y[ok]))
                n = sum(len(left[l]) * len(right[k]) for l, k in pairs)
                tested += n
                if n > self.grid.limits.max_grid_cells or tested > self.grid.limits.max_graph_pairs:
                    raise SearchBudgetExhausted("outlet_pairs")
                a = inside[np.concatenate([np.repeat(left[l], len(right[k])) for l, k in pairs])]
                b = outside[np.concatenate([np.tile(right[k], len(left[l])) for l, k in pairs])]
                keep = screen(a, b, narrow) & (np.linalg.norm(a - b, axis=1) >= 2 * c.tower_radius_m)
                a, b = a[keep], b[keep]
                valid = self.clear(a, b)
                count += int(valid.sum())
                if count > self.extra.max_nodes:
                    raise SearchBudgetExhausted("outlet_links")
                if valid.any():
                    result.append(np.column_stack((a[valid], b[valid])))
        return np.vstack(result) if result else np.empty((0, 4))

    def tails(self, outside, bridges, end, step, seed):
        # Retain both ends of every bridge. Only the rest of the map is subsampled.
        sample = representatives(outside, step, np.random.default_rng(seed))
        nodes = np.unique(np.vstack((sample, bridges[:, 2:])), axis=0)
        if len(nodes) > self.extra.max_nodes:
            return []
        xy = np.vstack((end, nodes))
        starts = cKDTree(xy).query(bridges[:, 2:])[1]
        wall = self.grid.interior(self.check)
        c = self.p.constraints
        pieces = []
        for i, j in candidates(xy, xy, c.max_span_m, self.grid.limits, self.check, unique=True):
            lengths = np.linalg.norm(xy[i] - xy[j], axis=1)
            ok = ((i == 0) | (lengths >= 2 * c.tower_radius_m)) & screen(xy[i], xy[j], wall)
            # An illegal shortest edge would otherwise hide every valid alternative to that node.
            if self.p.start_heading is not None or self.p.end_heading is not None:
                terminal = i == 0
                ok[terminal] &= self.approach_allowed(end, xy[j[terminal]])
            if ok.any():
                pieces.append((i[ok], j[ok], lengths[ok]))
        if not pieces:
            return []
        i, j, lengths = (np.concatenate(parts) for parts in zip(*pieces))
        graph = csr_matrix((lengths, (i, j)), shape=(len(xy),) * 2)
        # Validate only the proposed shortest paths, removing all failed edges in each pass.
        while True:
            self.check()
            dist, parent = dijkstra(graph, directed=False, indices=0, return_predecessors=True)
            routes = {}
            for first in np.unique(starts):
                if not np.isfinite(dist[first]):
                    continue
                path = [first]
                while path[-1] and len(path) < self.grid.limits.max_route_towers:
                    path.append(parent[path[-1]])
                if not path[-1]:
                    routes[first] = np.asarray(path)
            if not routes:
                return []
            edges = np.unique(np.vstack([np.column_stack((ids[:-1], ids[1:])) for ids in routes.values()]), axis=0)
            ok = self.clear(xy[edges[:, 0]], xy[edges[:, 1]])
            if ok.all():
                break
            bad = np.sort(edges[~ok], axis=1)
            graph[bad[:, 0], bad[:, 1]] = np.inf
        tails = []
        for link, first in zip(bridges, starts):
            if first not in routes:
                continue
            line = np.vstack((link[:2], xy[routes[first]]))
            delta = np.diff(line, axis=0)
            unit = delta / np.linalg.norm(delta, axis=1)[:, None]
            if np.all((unit[:-1] * unit[1:]).sum(1) >= math.cos(math.radians(c.max_turn_deg)) - 1e-12):
                tails.append(line)
        return sorted(tails, key=lambda path: (len(path), np.linalg.norm(np.diff(path, axis=0), axis=1).sum()))
