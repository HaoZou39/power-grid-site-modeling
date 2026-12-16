"""Task-local tower samples. Absence of a grid sample never proves disconnection."""

import math

import numpy as np
import shapely
from scipy.spatial import cKDTree

from .recovery_guidance import crosses_core
from .strict_seed import SearchBudgetExhausted


class LandingGrid:
    def __init__(self, fast, limits):
        self.fast = fast
        self.p = fast.problem
        self.limits = limits
        self._points = None
        self._mask = None

    def points(self, check):
        if self._points is not None:
            return self._points
        w, h = self.p.frame.width, self.p.frame.height
        if w * h > self.limits.max_raster_cells:
            raise SearchBudgetExhausted("raster_cells")
        chunks = []
        size = 0
        for i in range(0, w * h, 16384):
            check()
            ids = np.arange(i, min(i + 16384, w * h))
            xy = np.column_stack((ids // h, ids % h)) + .5
            xy = xy[self.fast.towers_allowed(xy)]
            size += len(xy)
            if size > self.limits.max_grid_cells:
                raise SearchBudgetExhausted("landing_cells")
            chunks.append(xy)
        self._points = np.vstack(chunks)
        return self._points

    def interior(self, check, reach=0.):
        """Hits prove a collision even after either end moves by reach."""
        if not reach and self._mask is not None:
            return self._mask
        thickness = self.p.highrise_clearance_m - reach - math.sqrt(.5) - 1e-5
        if thickness <= 0:
            return np.empty((0, 0), bool)
        zone = shapely.union_all(self.p.building_cluster_zones)
        # The proof uses only the original polygon interior. The buffer accelerates sampled search.
        if not reach:
            zone = zone.buffer(thickness)
        shapely.prepare(zone)
        h, w = self.p.dem.shape
        mask = np.empty((h, w), bool)
        cols = np.arange(w) + .5
        for i in range(0, h, 128):
            check()
            rows = np.arange(i, min(i + 128, h)) + .5
            mask[i:i + len(rows)] = shapely.contains_xy(zone, cols, rows[:, None])
        if not reach:
            self._mask = mask
        return mask


def candidates(a, b, reach, limits, check, *, unique=False):
    """Tile the Cartesian product to avoid materializing a dense neighbor graph."""
    tree = cKDTree(b)
    count = 0
    batch = max(1, 131072 // max(1, len(b)))
    for start in range(0, len(a), batch):
        check()
        rows = cKDTree(a[start:start + batch]).sparse_distance_matrix(tree, reach, output_type="ndarray")
        i, j = rows["i"] + start, rows["j"]
        if unique:
            keep = i < j
            i, j = i[keep], j[keep]
        count += len(i)
        if count > limits.max_graph_pairs:
            raise SearchBudgetExhausted("graph_pairs")
        if len(i):
            yield i, j


def screen(a, b, mask):
    return ~crosses_core(a, b, np.zeros(2, dtype=np.int64), mask)


def representatives(points, step, rng=None):
    ids = np.arange(len(points)) if rng is None else rng.permutation(len(points))
    _, first = np.unique((points[ids] // step).astype(int), axis=0, return_index=True)
    return points[ids[first]]
