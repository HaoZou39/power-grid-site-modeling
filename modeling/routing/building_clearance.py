"""Exact tower-edge clearance to closed cells of a mapped land-use class."""

import math

import numpy as np
from numba import njit
from scipy.ndimage import distance_transform_edt

# In units of metres. For any two 16 m tiles, point-to-cell distance
# differs from their centre distance by at most the sum of their half diagonals.
TILE_SLACK = math.ceil(16 * math.sqrt(2))
_BIT_LENGTH = np.array([i.bit_length() for i in range(65536)], dtype=np.int8)


@njit(cache=True)
def _pack(land, land_class):
    height, width = land.shape
    words = np.zeros((height, (width + 15) // 16), np.int32)
    occupied = np.zeros(((height + 15) // 16, words.shape[1]), np.bool_)
    for row in range(height):
        for block in range(words.shape[1]):
            bits = 0
            for col in range(block * 16, min(width, block * 16 + 16)):
                if land[row, col] == land_class:
                    bits |= 1 << (col % 16)
            words[row, block] = bits
            if bits:
                occupied[row // 16, block] = True
    return words, occupied


@njit(cache=True)
def point_gap(x, y, words, occupied, tile_distance, radius, target):
    limit = radius + target
    reach = limit
    if 0 <= x < 16 * occupied.shape[1] and 0 <= y < len(words):
        center = tile_distance[int(y) // 16, int(x) // 16]
        if center - TILE_SLACK >= limit:
            return target
        reach = min(limit, center + TILE_SLACK + 1)
    best = limit * limit
    left = int(max(0., min(words.shape[1], math.floor((x - reach - 1) / 16))))
    right = int(max(0., min(words.shape[1], math.floor((x + reach) / 16) + 1)))
    top = int(max(0., min(len(words), math.floor(y - reach) - 1)))
    bottom = int(max(0., min(len(words), math.floor(y + reach) + 1)))
    for by in range(top // 16, (bottom + 15) // 16):
        for bx in range(left, right):
            if not occupied[by, bx]:
                continue
            for row in range(max(top, 16 * by), min(bottom, 16 * by + 16)):
                dy = max(row - y, y - row - 1, 0.)
                bits = words[row, bx]
                if not bits or dy * dy >= best:
                    continue
                col = 16 * bx
                split = min(16, max(0, math.floor(x) - col))
                mask = (1 << split) - 1
                lo, hi = bits & mask, bits & ~mask
                dx = math.inf
                if lo:
                    dx = x - (col + _BIT_LENGTH[lo])
                if hi:
                    dx = min(dx, col + _BIT_LENGTH[hi & -hi] - 1 - x)
                dx = max(dx, 0.)
                best = min(best, dx * dx + dy * dy)
    if best < limit * limit:
        return min(target, max(0., math.sqrt(best) - radius))
    return target


@njit(cache=True)
def capped_gaps(xy, words, occupied, tile_distance, radius, target):
    result = np.empty(len(xy), dtype=np.float64)
    for i, (x, y) in enumerate(xy):
        result[i] = point_gap(x, y, words, occupied, tile_distance, radius, target)
    return result


def reference_gaps(land, xy, radius, target, land_class=2):
    """Independent float64 oracle used for final CPU validation."""
    result = np.full(len(xy), target, dtype=float)
    reach = radius + target
    for i, (x, y) in enumerate(xy):
        left, top = max(0, math.floor(x-reach)-1), max(0, math.floor(y-reach)-1)
        right, bottom = min(land.shape[1], math.ceil(x+reach)+1), min(len(land), math.ceil(y+reach)+1)
        if top >= bottom or left >= right:
            continue
        rows, cols = np.where(land[top:bottom, left:right] == land_class)
        if len(rows):
            rows += top
            cols += left
            dx = np.maximum(np.maximum(cols-x, x-cols-1), 0.)
            dy = np.maximum(np.maximum(rows-y, y-rows-1), 0.)
            squared = (dx * dx + dy * dy).min()
            if squared < reach * reach:
                result[i] = min(target, max(0., math.sqrt(squared) - radius))
    return result


class LanduseCellIndex:
    def __init__(self, landuse, land_class):
        self.landuse = landuse
        self.words, self.occupied = _pack(landuse, land_class)
        self.empty = not self.occupied.any()
        self.tile_distance = (None if self.empty else
                              np.floor(16 * distance_transform_edt(~self.occupied)).astype(np.int32))

    @property
    def nbytes(self):
        return self.words.nbytes + self.occupied.nbytes + (0 if self.empty else self.tile_distance.nbytes)

    def gaps(self, xy, radius, target):
        if self.empty:
            return np.full(len(xy), target, dtype=float)
        return capped_gaps(xy, self.words, self.occupied, self.tile_distance, radius, target)


    def minimum_gap(self, xy, radius):
        if not len(xy) or self.empty:
            return None
        # The farthest possible map corner bounds every tower-to-cell distance.
        height, width = self.landuse.shape
        max_x, max_y = np.max(np.abs(xy), axis=0)
        reach = math.hypot(width + max_x, height + max_y) + 1.0
        return float(self.gaps(xy, radius, reach).min())


class BuildingIndex(LanduseCellIndex):
    def __init__(self, landuse):
        super().__init__(landuse, 2)


def clearance_report(problem, towers):
    from .geometry import checkpoint_tower_indices
    target = problem.clearance_distance
    radius = problem.constraints.tower_radius_m
    cp_pair = checkpoint_tower_indices(towers, problem.checkpoint)
    free_mask = np.ones(len(towers), dtype=bool)
    if cp_pair is not None:
        free_mask[list(cp_pair)] = False
    free_towers = towers[free_mask]
    index = problem.report_building_index if len(free_towers) else None
    report = {}
    if target is not None:
        if index is not None:
            gaps = np.full(len(towers), target, dtype=float)
            gaps[free_mask] = index.gaps(free_towers, radius, target)
            free_gaps = gaps[free_mask]
        else:
            gaps = np.full(len(towers), target, dtype=float) if len(towers) else np.empty(0)
            free_gaps = np.empty(0)
        minimum = float(free_gaps.min(initial=target))
        below_target = minimum < target
        nearest_idx = int(np.flatnonzero(free_mask)[int(free_gaps.argmin())]) + 1 if below_target else None
        report["building_clearance"] = {
            "target_m": target, "capped_tower_gaps_m": gaps.tolist(),
            "nearest_tower_gap_m": minimum if below_target else None,
            "status": ("no_towers" if index is None else "no_buildings" if index.empty
                       else "below_target" if below_target else "met"),
            "nearest_tower": nearest_idx,
        }
        if below_target:
            return {**report, "min_building_clearance_m": minimum}
    report["min_building_clearance_m"] = index.minimum_gap(free_towers, radius) if index is not None else None
    return report
