"""Downhill support and valley walls on the coarse, valid DEM grid."""

import math

import numpy as np
from numba import njit


_AXES = ((0, 1), (1, 0), (1, 1), (1, -1))


def profile_limits(scales, step, factor, slope_deg):
    """Axial and diagonal runs use the same physical radii and slope angle."""
    radii, thresholds = np.array(sorted(scales), dtype=float).T
    thresholds[1:] *= factor
    spacing = np.array([step, step * math.sqrt(2)])
    count = np.floor(radii[-1] / spacing).astype(np.int64)
    limits = np.empty((2, count[0]))
    for axis, length in enumerate(count):
        distance = np.arange(1, length + 1) * spacing[axis]
        levels = np.searchsorted(radii, distance).clip(max=len(radii) - 1)
        limits[axis, :length] = thresholds[levels]
    return count, limits, spacing * math.tan(math.radians(slope_deg))


@njit(cache=True, nogil=True)
def support_rows(start, stop, heights, ratio, count, limits, grade, max_rebound, out):
    h, w = heights.shape
    for y in range(start, stop):
        for x in range(w):
            z = heights[y, x]
            cap = ratio[y, x]
            best = 0.
            if np.isfinite(z) and cap > 0:
                for dy, dx in _AXES:
                    axis = int(dy != 0 and dx != 0)
                    for sign in (-1, 1):
                        if best >= cap:
                            break
                        prev = low = z
                        drop = 0.
                        for k in range(count[axis]):
                            i = y + (k + 1) * sign * dy
                            j = x + (k + 1) * sign * dx
                            if i < 0 or j < 0 or i >= h or j >= w:
                                break
                            level = heights[i, j]
                            if not np.isfinite(level) or level - low > max_rebound:
                                break
                            low = min(low, level)
                            # Discard the gentle downhill trend. A rise offsets previous descent.
                            fall = prev - level
                            prev = level
                            if fall < 0. or fall >= grade[axis]:
                                drop += fall
                            best = max(best, drop / limits[axis, k])
                            if best >= cap:
                                break
            out[y, x] = min(best, cap)


@njit(cache=True, nogil=True)
def valley_rows(start, stop, heights, candidates, count, rise, max_drop, out):
    h, w = heights.shape
    for y in range(start, stop):
        for x in range(w):
            if not candidates[y, x]:
                continue
            z = heights[y, x]
            for dy, dx in _AXES:
                axis = int(dy != 0 and dx != 0)
                # The two walls can be at different distances, but must share an axis.
                found = False
                for sign in (-1, 1):
                    found = False
                    for k in range(1, count[axis] + 1):
                        i, j = y + k * sign * dy, x + k * sign * dx
                        if i < 0 or j < 0 or i >= h or j >= w:
                            break
                        delta = heights[i, j] - z
                        if not np.isfinite(delta) or delta < -max_drop:
                            break
                        if delta >= rise:
                            found = True
                            break
                    if not found:
                        break
                if found:
                    out[y, x] = 1
                    break
