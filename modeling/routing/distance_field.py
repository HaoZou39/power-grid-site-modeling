"""Exact distance to the nearest True cell center.

The squared transform is Felzenszwalb's separable algorithm. Distances are
float64 square roots stored as float32, the same rounding `center_distance`
already published. fastmath stays off so ties do not move.
"""

import numpy as np
from numba import njit, prange


@njit(cache=True, nogil=True)
def _squared_edt_1d(values, out):
    width = values.shape[0]
    locations = np.empty(width, np.int32)
    bounds = np.empty(width + 1, np.float64)
    count = -1
    for index in range(width):
        if not np.isfinite(values[index]):
            continue
        if count < 0:
            count = 0
            locations[0] = index
            bounds[0] = -np.inf
            bounds[1] = np.inf
            continue
        position = index * 1.0
        intersection = ((values[index] + position * position) - (values[locations[count]] + locations[count] * locations[count])) / (2.0 * position - 2.0 * locations[count])
        while intersection <= bounds[count]:
            count -= 1
            if count < 0:
                break
            intersection = ((values[index] + position * position) - (values[locations[count]] + locations[count] * locations[count])) / (2.0 * position - 2.0 * locations[count])
        if count < 0:
            count = 0
            locations[0] = index
            bounds[0] = -np.inf
        else:
            count += 1
            locations[count] = index
            bounds[count] = intersection
        bounds[count + 1] = np.inf
    if count < 0:
        for index in range(width):
            out[index] = np.inf
        return
    count = 0
    for index in range(width):
        while bounds[count + 1] < index:
            count += 1
        delta = index - locations[count]
        out[index] = delta * delta + values[locations[count]]


@njit(cache=True, nogil=True, parallel=True)
def _center_distance(mask, distance):
    height, width = mask.shape
    horizontal = np.empty((height, width), np.float64)
    for row in prange(height):
        values = np.empty(width, np.float64)
        partial = np.empty(width, np.float64)
        for col in range(width):
            values[col] = 0.0 if mask[row, col] else np.inf
        _squared_edt_1d(values, partial)
        horizontal[row] = partial
    for col in prange(width):
        values = np.empty(height, np.float64)
        partial = np.empty(height, np.float64)
        for row in range(height):
            values[row] = horizontal[row, col]
        _squared_edt_1d(values, partial)
        for row in range(height):
            distance[row, col] = np.float32(np.sqrt(partial[row]))


def exact_center_distance(mask: np.ndarray) -> np.ndarray:
    """Distance in cells from each center to the nearest True center."""

    mask = np.ascontiguousarray(mask, dtype=np.bool_)
    distance = np.empty(mask.shape, np.float32)
    _center_distance(mask, distance)
    return distance
