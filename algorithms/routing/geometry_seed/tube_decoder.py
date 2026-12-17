"""Constrained decoding of variable-count tower chains in a sampled corridor."""

from dataclasses import dataclass
import math
from time import perf_counter

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
import shapely

from algorithms.routing.landing_grid import screen
from algorithms.routing.strict_seed import eligible
from config.project_config import load_default_config
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.geometry import DISTANCE_TOL_M, heading_deflections, sample_dem
from modeling.routing.pricing import TURN_TOL_RAD, tower_costs
from modeling.routing.terrain import terrain_scorer
from modeling.routing.terrain_classification import point_terrain_classes
from modeling.routing.types import Route, RouteEvaluation
from .edge_search import crossing_distances, search
from .sampling import blocked_core, sample_nodes, stratified, tube_sites


@dataclass(frozen=True)
class Decoded:
    route: Route
    evaluation: RouteEvaluation
    width_m: float
    step_m: int
    node_count: int
    graph_score: float


def _prices(p, xy, heights, terrain):
    sites = xy[1:-1]
    result = np.zeros((len(xy), 2))
    if len(sites):
        classes = None
        if p.terrain_classification_mode == "dem_semantic_fusion":
            classes = point_terrain_classes(p.pricing_terrain, sites)
        slopes = terrain(sites)[:, 0]
        for kind, angle in enumerate((0., math.pi)):
            result[1:-1, kind] = tower_costs(
                p.tower_pricing, np.full(len(sites), angle), slopes, heights[1:-1],
                icing_limit_m=p.icing_price_limit_m, icing_costs=p.icing_costs,
                xy=sites, terrain_classes=classes)[0]
    return result


def _directions_allowed(vectors, heading, limit):
    return heading_deflections(vectors, heading) - limit <= TURN_TOL_RAD


def _pairs(p, xy, core, scale):
    c = p.constraints
    left, right = cKDTree(xy).query_pairs(c.max_span_m + DISTANCE_TOL_M, output_type="ndarray").T
    delta = xy[right] - xy[left]
    length = np.linalg.norm(delta, axis=1)
    keep = (length > 0) & ((left == 0) | (right == len(xy)-1)
                           | (length >= 2*c.tower_radius_m - DISTANCE_TOL_M))
    limit = math.radians(c.max_turn_deg)
    if p.start_heading is not None:
        keep[left == 0] &= _directions_allowed(delta[left == 0], p.start_heading, limit)
    if p.end_heading is not None:
        keep[right == len(xy)-1] &= _directions_allowed(delta[right == len(xy)-1], p.end_heading, limit)
    if core is not None:
        keep[keep] = screen(xy[left[keep]] / scale, xy[right[keep]] / scale, core)
    return left[keep], right[keep], length[keep]


class GuideTimeout(TimeoutError):
    """The caller can continue with another proposal or stop at its wall-clock budget."""


def _check(deadline):
    if deadline is not None and perf_counter() >= deadline:
        raise GuideTimeout


def _chain(decoder, xy, pairs, weights, guide, width, deadline):
    fast = decoder.fast
    p, c = fast.problem, fast.problem.constraints
    i, j, distances = pairs
    if not len(i):
        return None
    # Both orientations are needed for local switchbacks near a fixed endpoint.
    rev = (i != 0) & (j != len(xy)-1)
    ids = np.r_[np.arange(len(i)), np.flatnonzero(rev)]
    src, dst = np.r_[i, j[rev]], np.r_[j, i[rev]]
    progress = shapely.line_locate_point(shapely.LineString(guide), shapely.points(xy))
    forward = progress[src] <= progress[dst] + width
    order = np.flatnonzero(forward)[src[forward].argsort()]
    src, dst, ids = src[order], dst[order], ids[order]
    offsets = np.searchsorted(src, np.arange(len(xy)+1))
    length = distances[ids]
    unit = (xy[dst] - xy[src]) / length[:, None]
    height = sample_dem(p.dem, xy)
    spatial = np.hypot(length, height[src] - height[dst])
    prices = _prices(p, xy, height, decoder.terrain)
    available = np.isfinite(prices).all(axis=1)
    prices[~available] = 0.
    prices *= weights[0]
    cost = spatial * weights[1]
    if weights[0] and (p.start_tower_prices is not None or p.end_tower_prices is not None):
        limit = math.radians(p.tower_pricing.straight_turn_limit_deg)
        for mask, heading, rates in ((src == 0, p.start_heading, p.start_tower_prices),
                                     (dst == len(xy) - 1, p.end_heading, p.end_tower_prices)):
            if rates is not None:
                straight = _directions_allowed(unit[mask], heading, limit)
                cost[mask] += weights[0] * np.where(straight, rates[0], rates[1])
    if weights[2]:
        for lo in range(0, len(src), 1024):
            _check(deadline)
            part = slice(lo, lo + 1024)
            cost[part] += weights[2] * crossing_distances(
                xy, src[part], dst[part], spatial[part], length[part], p.crossing_mask)
    if weights[3] and p.existing_lines:
        counts = np.empty(len(i))
        for lo in range(0, len(i), 1024):
            _check(deadline)
            part = slice(lo, lo + 1024)
            spans = np.stack([xy[i[part]], xy[j[part]]], axis=1)
            counts[part] = p.line_crossings.counts(spans, np.zeros(len(spans), np.int64))
        cost += weights[3] * counts[ids]
    low = cost + prices.min(axis=1)[src]
    allowed = available[i] & available[j]
    checked = np.zeros(len(i), dtype=bool)
    while True:
        _check(deadline)
        valid = allowed[ids]
        graph = csr_matrix((low[valid], (dst[valid], src[valid])), shape=(len(xy), len(xy)))
        bound = dijkstra(graph, indices=len(xy)-1)
        if not np.isfinite(bound[0]):
            return None
        path, total = search(xy, src, dst, offsets, unit, spatial, cost, prices, valid, bound,
                             math.radians(c.max_turn_deg), math.radians(p.tower_pricing.straight_turn_limit_deg),
                             max(0., 2*c.tower_radius_m - DISTANCE_TOL_M)**2)
        if not len(path):
            return None
        # Exact obstacle queries are shared by both directions and all incoming states.
        edges = ids[path]
        pending = edges[~checked[edges]]
        if len(pending):
            allowed[pending] = fast.spans_allowed(xy[i[pending]], xy[j[pending]])
            checked[pending] = True
        if allowed[edges].all():
            nodes = dst[path[:-1]]
            route = Route(xy[nodes])
            ev, conflicts = decoder._review(route)
            if ev is not None:
                return route, ev, total
            # A single map-rounding conflict need not discard an entire narrow outlet.
            for issue in conflicts:
                if "span" in issue:
                    allowed[edges[issue["span"] - 1]] = False
                elif "tower" in issue and issue["kind"] != "turn_excess":
                    node = nodes[issue["tower"] - 1]
                    allowed[(i == node) | (j == node)] = False
            if allowed[edges].all():
                return None
            continue
        bad = np.unique(np.r_[i[edges[~allowed[edges]]], j[edges[~allowed[edges]]]])
        pending = np.flatnonzero(~checked & (np.isin(i, bad) | np.isin(j, bad)))
        allowed[pending] = fast.spans_allowed(xy[i[pending]], xy[j[pending]])
        checked[pending] = True


class TubeDecoder:
    """Reuse the scene mask and terrain tiles across guides on the same fixed task."""

    def __init__(self, problem, settings=None, *, defaults=None):
        if problem.checkpoint is not None:
            raise ValueError("tube decoding does not support fixed checkpoint spans")
        defaults = defaults or load_default_config()
        self.geometry = defaults.routing_geometry_seed
        self.limits = defaults.routing_global_recovery
        self.settings = settings or defaults.routing_tube_decoder
        self.fast = CompiledRouteEvaluator(problem)
        self.reference = RouteEvaluator(problem)
        self.terrain = terrain_scorer(self.fast, self.settings.max_nodes)
        self.scale = self.settings.steps_m[0]
        self.core = blocked_core(problem, self.scale, self.limits.max_raster_cells)

    def decode(self, guide, *, weights=None, scales=None, seed=None, deadline=None):
        """Optional weights/scales in tower investment, 3D length, crossing metres, line contacts order."""
        _check(deadline)
        p, cfg = self.fast.problem, self.settings
        guide = np.asarray(guide, dtype=float)
        if (guide.ndim != 2 or guide.shape[1] != 2 or len(guide) < 2 or not np.isfinite(guide).all()
                or not np.allclose(guide[[0, -1]], [p.start, p.end], rtol=0, atol=DISTANCE_TOL_M)):
            raise ValueError("guide must be finite [N,2] with the task endpoints")
        if weights is None and scales is None:
            unit_cost = np.array([1., 0., 0., 0.])
        else:
            w, s = np.asarray(weights, dtype=float), np.asarray(scales, dtype=float)
            if (w.shape != (4,) or s.shape != (4,) or not np.isfinite([w, s]).all()
                    or np.any(w < 0) or not np.isclose(w.sum(), 1) or np.any(s <= 0)):
                raise ValueError("supply four nonnegative unit-sum weights and four positive scales")
            unit_cost = w / s
        rng = np.random.default_rng(cfg.seed if seed is None else seed)
        for step in cfg.steps_m:
            for width in cfg.half_widths_m:
                _check(deadline)
                cells = tube_sites(self.fast, guide, width, step)
                sites = stratified(cells, cfg.max_nodes - 2, step, rng)
                result = self._solve(sites, unit_cost, guide, width, step, deadline)
                if result is not None:
                    return result
                if step == cfg.steps_m[0]:
                    refined = sample_nodes(self, cells, rng, step, cfg.max_nodes - 2, guide, width,
                                           check=lambda: _check(deadline))
                    if refined is not None:
                        result = self._solve(refined, unit_cost, guide, width, step, deadline)
                        if result is not None:
                            return result
        return None

    def checked(self, route):
        """Keep only candidates whose tower feasibility and prices survive a map round trip."""
        return self._review(route)[0]

    def _review(self, route):
        p = self.fast.problem
        if not shapely.is_simple(shapely.LineString(route.points(p.start, p.end))):
            return None, ()
        ev = self.reference.evaluate(route, report=True)
        if not eligible(p, route, ev) or not np.isfinite(ev.objectives).all():
            return None, ev.violation_details
        if len(route.towers):
            restored = Route(np.array([p.frame.to_local(*p.frame.to_wgs84(q)) for q in route.towers]))
            if not shapely.is_simple(shapely.LineString(restored.points(p.start, p.end))):
                return None, ()
            replay = self.reference.evaluate(restored, report=True)
            if (not eligible(p, restored, replay) or not np.isfinite(replay.objectives).all()
                    or [c["investment_wan"] for c in ev.tower_costs] != [c["investment_wan"] for c in replay.tower_costs]):
                return None, replay.violation_details
        return ev, ()

    def _solve(self, sites, unit_cost, guide, width, step, deadline):
        _check(deadline)
        p = self.fast.problem
        xy = np.vstack([p.start, sites, p.end])
        pairs = _pairs(p, xy, self.core, self.scale)
        candidate = _chain(self, xy, pairs, unit_cost, guide, width, deadline)
        _check(deadline)
        if candidate is not None:
            route, ev, score = candidate
            return Decoded(route, ev, width, step, len(xy), score)
        return None
