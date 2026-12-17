"""Batch terrain scores for tower control disks on the routing DEM."""

import math
from functools import lru_cache

import numpy as np

from .building_clearance import capped_gaps
from .compiled_geometry import terrain_extrema
from .context import needs_exact_tower
from .geometry import DISTANCE_TOL_M, sample_dem, slope_degrees


def terrain_scorer(evaluator, cache_sites):
    problem = evaluator.problem
    dem, radius = problem.dem, problem.constraints.tower_radius_m
    height, width = dem.shape
    tile_size = 128
    padding = math.ceil(radius) + 2  # Closed disk, plus one cell for central differences.
    tile_bytes = 2 * (tile_size + 2 * padding) ** 2 * np.dtype(float).itemsize

    @lru_cache(maxsize=min(cache_sites, 16 * 1024**2 // tile_bytes))
    def tile(tx, ty):
        left, top = max(0, tx * tile_size - padding), max(0, ty * tile_size - padding)
        right = min(width, (tx + 1) * tile_size + padding)
        bottom = min(height, (ty + 1) * tile_size + padding)
        elevations = np.asarray(dem[top:bottom, left:right], dtype=float)
        return elevations, slope_degrees(elevations), top, left

    def score(sites):
        scores = np.full((len(sites), 2), np.inf)
        valid = np.flatnonzero(((sites >= radius) & (sites <= [width - radius, height - radius])).all(axis=1))
        valid = valid[np.isfinite(sample_dem(dem, sites[valid]))]
        if problem.water_query is not None:
            words, occupied, tiles, setback = problem.water_query
            gaps = capped_gaps(sites[valid], words, occupied, tiles, radius, setback)
            valid = valid[gaps >= setback]
        tiles, inverse = np.unique((sites[valid] // tile_size).astype(int), axis=0, return_inverse=True)
        for index, (tx, ty) in enumerate(tiles):
            group = valid[inverse.ravel() == index]
            heights, slopes, top, left = tile(tx, ty)
            scores[group] = terrain_extrema(sites[group], radius, heights, problem.tower_blocked, slopes, top, left)
        if needs_exact_tower(problem):
            valid = np.flatnonzero(np.isfinite(scores[:, 1]))
            blocked = problem.zone_index.tower_hits(sites[valid], radius + DISTANCE_TOL_M)
            scores[valid[blocked]] = np.inf
        return scores

    return score
