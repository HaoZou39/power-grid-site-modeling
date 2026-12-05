"""Task-local reuse of completed float64 tower projections."""

import numpy as np
import torch
from numba import njit, types
from numba.typed import Dict

_KEY_TYPE = types.UniTuple(types.int64, 4)


@njit(inline="always")
def _key(bits, i, preference):
    return bits[i, 0], bits[i, 1], bits[i, 2], preference


@njit(cache=True, nogil=True)
def _lookup(entries, bits, preference):
    result = np.empty((len(bits), 2), np.float64)
    first = np.empty(len(bits), np.int64)
    inverse = np.full(len(bits), -1, np.int64)
    missing = Dict.empty(_KEY_TYPE, types.int64)
    for i in range(len(bits)):
        key = _key(bits, i, preference)
        if key in entries:
            result[i, 0], result[i, 1] = entries[key]
        else:
            if key not in missing:
                first[len(missing)] = i
                missing[key] = len(missing)
            inverse[i] = missing[key]
    return result, first[:len(missing)], inverse


@njit(cache=True, nogil=True)
def _fill(entries, capacity, bits, preference, first, inverse, values, result):
    for j, i in enumerate(first):
        if capacity:
            if len(entries) >= capacity:
                entries.clear()
            entries[_key(bits, i, preference)] = (values[j, 0], values[j, 1])
    for i, j in enumerate(inverse):
        if j >= 0:
            result[i, 0], result[i, 1] = values[j, 0], values[j, 1]


class ProjectionCache:
    def __init__(self, budget_bytes):
        # Include the hash table, spare slots and the stored coordinate pair.
        self.capacity = budget_bytes // 256
        self.entries = Dict.empty(_KEY_TYPE, types.UniTuple(types.float64, 2))

    def project(self, xy, radii, prefer, solve):
        bits = torch.cat((xy, radii[:, None]), dim=1).detach().cpu().numpy().view(np.int64)
        preference = np.float64(prefer).view(np.int64)
        result, first, inverse = _lookup(self.entries, bits, preference)
        if len(first):
            if len(first) == len(xy):
                values = solve(xy, radii, prefer)
            else:
                rows = torch.as_tensor(first, device=xy.device)
                values = solve(xy[rows], radii[rows], prefer)
            _fill(self.entries, self.capacity, bits, preference, first, inverse,
                  values.detach().cpu().numpy(), result)
        return torch.from_numpy(result).to(xy.device)
