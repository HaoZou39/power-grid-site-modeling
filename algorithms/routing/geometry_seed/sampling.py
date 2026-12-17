"""Spatially stratified sampling near a polyline on the task's local metre grid."""

import math

import numpy as np
from numba import njit
import shapely
from scipy.spatial import ConvexHull

from algorithms.routing.landing_grid import screen


@njit(cache=True)
def _tube_cells(guide, width, step, cols, rows):
    # Visit segment windows only, including the circular caps on bends.
    cells = set()
    for i in range(len(guide) - 1):
        x, y = guide[i]
        u, v = guide[i + 1]
        dx, dy = u - x, v - y
        norm = dx * dx + dy * dy
        if not norm:
            continue
        x0 = max(0, math.floor((min(x, u) - width) / step))
        x1 = min(cols, math.ceil((max(x, u) + width) / step))
        y0 = max(0, math.floor((min(y, v) - width) / step))
        y1 = min(rows, math.ceil((max(y, v) + width) / step))
        for r in range(y0, y1):
            b = (r + .5) * step - y
            for c in range(x0, x1):
                a = (c + .5) * step - x
                t = min(1., max(0., (a * dx + b * dy) / norm))
                if (a - t * dx)**2 + (b - t * dy)**2 <= width**2:
                    cells.add(r * cols + c)
    return np.array(list(cells), dtype=np.int64)


def landings(fast, xy):
    p = fast.problem
    xy = xy[fast.towers_allowed(xy)]
    gap = p.building_clearance_filter_m
    if gap is not None and len(xy):
        gaps = p.building_index.gaps(xy, p.constraints.tower_radius_m, gap)
        xy = xy[gaps >= gap]
    return xy


def stratified(xy, limit, step, rng):
    """Reserve a sample in small isolated pockets before filling dense patches."""
    if len(xy) <= limit:
        return xy
    xy = xy[rng.permutation(len(xy))]
    size = step * math.sqrt(len(xy) / limit)
    while True:
        x, y = (xy // size).astype(np.int64).T
        _, first = np.unique(x * (y.max() + 1) + y, return_index=True)
        if len(first) <= limit:
            break
        size *= max(1.1, math.sqrt(len(first) / limit))
    spare = np.ones(len(xy), dtype=bool)
    spare[first] = False
    return xy[np.r_[first, np.flatnonzero(spare)[:limit - len(first)]]]


def tube_sites(fast, guide, width, step):
    frame = fast.problem.frame
    cols, rows = math.ceil(frame.width / step), math.ceil(frame.height / step)
    ids = _tube_cells(guide, float(width), step, cols, rows)
    xy = (np.column_stack((ids % cols, ids // cols)) + .5) * step
    return landings(fast, xy)


def _pocket(fast, anchor, xy, cfg, guide, width, core, scale, rng, check):
    """Keep the rare edges out of a confined endpoint before reducing the graph."""
    span = fast.problem.constraints.max_span_m
    radius = cfg.pocket_radius_m
    if span <= radius:
        return None
    d = np.linalg.norm(xy - anchor, axis=1)
    far = xy[(d > radius) & (d <= span)]
    if core is not None:
        far = far[screen(np.broadcast_to(anchor, far.shape) / scale, far / scale, core)]
    if len(far) and fast.spans_allowed(np.broadcast_to(anchor, far.shape), far).any():
        return None
    outside = xy[(d > radius) & (d <= span + radius)]
    if not len(outside):
        return None
    x, y = np.floor(anchor).astype(int)
    delta = math.ceil(radius)
    a, b = np.mgrid[x-delta:x+delta+1, y-delta:y+delta+1]
    patch = np.column_stack((a.ravel(), b.ravel())) + .5
    patch = patch[np.linalg.norm(patch - anchor, axis=1) <= radius]
    if guide is not None:
        patch = patch[shapely.dwithin(shapely.points(patch), shapely.LineString(guide), width)]
    if not len(patch):
        return None
    patch = landings(fast, patch)
    patch = patch[fast.spans_allowed(np.broadcast_to(anchor, patch.shape), patch)]
    if not len(patch):
        return None
    hull = patch
    if np.linalg.matrix_rank(patch - patch[0]) == 2:
        hull = patch[ConvexHull(patch).vertices]
    # Keep endpoint membership only, even when the Cartesian product is large.
    near_ok = np.zeros(len(hull), bool)
    far_ok = np.zeros(len(outside), bool)
    for lo in range(0, len(hull) * len(outside), 32768):
        check()
        indices = np.arange(lo, min(lo + 32768, len(hull) * len(outside)))
        a, b = divmod(indices, len(outside))
        if core is not None:
            keep = screen(hull[a] / scale, outside[b] / scale, core)
            a, b = a[keep], b[keep]
        if len(a):
            ok = fast.spans_allowed(hull[a], outside[b])
            near_ok[a[ok]] = True
            far_ok[b[ok]] = True
    if not near_ok.any():
        return None
    bridges = np.unique(np.vstack([hull[near_ok], outside[far_ok]]), axis=0)
    reserved = stratified(bridges, cfg.pocket_nodes, 1, rng)
    extra = stratified(patch, cfg.pocket_nodes, 1, rng)
    return np.vstack([reserved, hull, extra])[:cfg.pocket_nodes]


def sample_nodes(decoder, xy, rng, step, limit, guide=None, width=None, *, check):
    fast, cfg = decoder.fast, decoder.settings
    reserved = []
    for anchor in (fast.problem.start, fast.problem.end):
        check()
        sites = _pocket(fast, anchor, xy, cfg, guide, width, decoder.core, decoder.scale, rng, check)
        if sites is not None:
            reserved.append(sites)
    if not reserved:
        return stratified(xy, limit, step, rng) if guide is None else None
    must = np.unique(np.vstack(reserved), axis=0)
    if len(must) >= limit:
        return stratified(must, limit, step, rng)
    sites = stratified(xy, limit - len(must), step, rng)
    return np.unique(np.vstack([must, sites]), axis=0)


def blocked_core(p, step, max_cells):
    """Only reject spans crossing a cell fully inside a forbidden area."""
    h, w = math.ceil(p.frame.height / step), math.ceil(p.frame.width / step)
    if w * h > max_cells or not p.no_cross_zones:
        return None
    radius = step * math.sqrt(.5) + 1e-5
    zones = [zone.buffer(-radius) for zone in p.manual_span_zones]
    if p.highrise_clearance_m >= radius:
        zones.extend(zone.buffer(p.highrise_clearance_m - radius) for zone in p.building_cluster_zones)
    core = shapely.union_all(zones)
    if core.is_empty:
        return None
    shapely.prepare(core)
    return shapely.contains_xy(core, (np.arange(w) + .5) * step, (np.arange(h)[:, None] + .5) * step)
