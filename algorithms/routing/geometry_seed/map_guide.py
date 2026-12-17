"""Multi-preference geometric guides with lazy checks and route reuse penalties."""

import heapq
import math
from time import perf_counter

import numpy as np
from numba import njit
from scipy.spatial import cKDTree

from modeling.routing.geometry import sample_dem

from .sampling import landings, sample_nodes
from .tube_decoder import _check, _pairs, _prices


def map_samples(decoder, *, checkpoint=None, deadline=math.inf):
    p = decoder.fast.problem
    step = decoder.settings.steps_m[0]
    budget = decoder.limits.max_grid_cells
    centre = (p.start + p.end) / 2
    scale = max(np.linalg.norm(p.end - p.start), 2 * p.constraints.max_span_m)
    extent = np.array([p.frame.width, p.frame.height])
    half = scale * math.sqrt(2)
    first, last = np.maximum(0, centre - half), np.minimum(extent, centre + half)
    step = max(step, math.ceil(math.sqrt(np.prod(last - first) / budget)))
    while True:
        origin = np.floor(first / step).astype(int)
        nx, ny = np.ceil(last / step).astype(int) - origin
        if nx * ny <= budget:
            break
        step += 1
    parts = []
    for first_index in range(0, nx * ny, 32768):
        if checkpoint is not None:
            checkpoint()
        if perf_counter() >= deadline:
            break
        idx = np.arange(first_index, min(nx * ny, first_index + 32768))
        sites = (np.column_stack([idx % nx, idx // nx]) + origin + .5) * step
        parts.append(landings(decoder.fast, sites))
    return np.vstack(parts) if parts else np.empty((0, 2))


def scales(p):
    length = max(np.linalg.norm(p.end - p.start), p.constraints.max_span_m)
    return np.array([max(1., p.tower_pricing.flat_turn_wan) * length / p.constraints.max_span_m,
                     length, length, max(1., length / p.constraints.max_span_m)])


@njit(cache=True)
def _astar(offsets, dst, ids, cost, allowed, lower):
    n = len(lower)
    best = np.full(n, np.inf)
    parent = np.full(n, -1, np.int64)
    edge = np.full(n, -1, np.int64)
    best[0] = 0.
    heap = [(0., 0., 0)]
    while heap:
        _, g, v = heapq.heappop(heap)
        if g > best[v]:
            continue
        if v == n - 1:
            break
        for j in range(offsets[v], offsets[v+1]):
            k, u = ids[j], dst[j]
            if allowed[k] and g + cost[k] < best[u]:
                best[u] = g + cost[k]
                parent[u], edge[u] = v, k
                heapq.heappush(heap, (best[u] + lower[u], best[u], u))
    return parent, edge


@njit(cache=True)
def _crossing_fraction(xy, a, b, mask, probes):
    out = np.zeros(len(a))
    for k in range(len(a)):
        x, y = xy[a[k]]
        u, v = xy[b[k]]
        for j in range(probes):
            t = (j + .5) / probes
            ix = min(mask.shape[1]-1, int(x + t*(u-x)))
            iy = min(mask.shape[0]-1, int(y + t*(v-y)))
            out[k] += mask[iy, ix] / probes
    return out


class GeometryGuides:
    """An optimistic range graph with lazy span checks shared by replans."""

    def __init__(self, decoder, seed, *, samples=None, deadline=None):
        self.rng = np.random.default_rng(seed)
        self.cfg = decoder.geometry
        self.spacing = decoder.limits.distinct_distance_m
        self.fast = decoder.fast
        p = self.fast.problem
        samples = map_samples(decoder) if samples is None else samples
        sites = sample_nodes(decoder, samples, self.rng, decoder.scale, self.cfg.graph_nodes-2,
                             check=lambda: _check(deadline))
        _check(deadline)
        self.xy = np.vstack([p.start, sites, p.end])
        i, j, length = _pairs(p, self.xy, decoder.core, decoder.scale)
        self.i, self.j, self.length = i, j, length
        src = np.r_[i, j]
        order = np.argsort(src)
        self.dst = np.r_[j, i][order]
        self.ids = np.r_[np.arange(len(i)), np.arange(len(i))][order]
        self.offsets = np.searchsorted(src[order], np.arange(len(self.xy)+1))
        self.allowed = np.ones(len(i), bool)
        self.checked = np.zeros(len(i), bool)
        self.distance = np.linalg.norm(self.xy-p.end, axis=1)
        self.terrain = decoder.terrain
        self.penalty = np.zeros(len(self.xy))
        self.objectives = None

    def _costs(self, deadline):
        p, xy, a, b = self.fast.problem, self.xy, self.i, self.j
        h = sample_dem(p.dem, xy)
        prices = _prices(p, xy, h, self.terrain).mean(axis=1)
        length = np.hypot(self.length, h[a]-h[b])
        crossing = length * _crossing_fraction(xy, a, b, p.crossing_mask, self.cfg.edge_probes)
        counts = np.zeros(len(a))
        if p.existing_lines and len(a):
            for lo in range(0, len(a), 8192):
                if perf_counter() >= deadline:
                    return None
                part = slice(lo, lo + 8192)
                spans = np.stack([xy[a[part]], xy[b[part]]], axis=1)
                counts[part] = p.line_crossings.counts(spans, np.zeros(len(spans), np.int64))
        self.allowed &= np.isfinite(prices[a]) & np.isfinite(prices[b])
        tower = np.nan_to_num((prices[a]+prices[b]) / 2, posinf=0.)
        return np.stack([tower, length, crossing, counts]) / scales(p)[:, None]

    def propose(self, weights, *, mode="weighted", penalize=True, deadline=math.inf):
        if not len(self.i):
            return None
        p = self.fast.problem
        if mode == "few":
            cost = self.length + len(self.xy) * p.constraints.max_span_m
            lower = self.distance
        elif mode == "short":
            cost, lower = self.length, self.distance
        elif mode == "weighted":
            if self.objectives is None:
                self.objectives = self._costs(deadline)
                if self.objectives is None:
                    return None
            cost = np.asarray(weights) @ self.objectives
            lower = self.distance * weights[1] / scales(p)[1]
        else:
            raise ValueError("unknown geometric proposal mode")
        if penalize:
            reuse = (self.penalty[self.i] + self.penalty[self.j]) / 2
            cost = cost * (1. + self.cfg.penalty*reuse + self.cfg.noise*self.rng.random(len(cost)))
        while perf_counter() < deadline:
            prev, edge = _astar(self.offsets, self.dst, self.ids, cost, self.allowed, lower)
            if prev[-1] < 0:
                return None
            route, arcs = [len(prev)-1], []
            while route[-1]:
                arcs.append(edge[route[-1]])
                route.append(prev[route[-1]])
            arcs = np.asarray(arcs)
            pending = arcs[~self.checked[arcs]]
            if len(pending):
                self.allowed[pending] = self.fast.spans_allowed(self.xy[self.i[pending]], self.xy[self.j[pending]])
                self.checked[pending] = True
            if self.allowed[arcs].all():
                path = self.xy[route[::-1]]
                spacing = self.spacing
                points = resample(path, max(2, math.ceil(self.length[arcs].sum()/spacing)*2))
                self.penalty += np.maximum(0., 1. - cKDTree(points).query(self.xy)[0] / spacing)
                return path
        return None


def resample(path, count):
    path = np.asarray(path)
    arc = np.r_[0., np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    return np.stack([np.interp(np.linspace(0., arc[-1], count), arc, x) for x in path.T], axis=1)
