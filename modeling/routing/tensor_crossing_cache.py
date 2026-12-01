"""Bounded CPU cache of directed spans evaluated with the same event widths."""

from collections import OrderedDict

import numpy as np
import torch

from .tensor_geometry import crossing_lengths


class CrossingSpanCache:
    def __init__(self, capacity):
        self.capacity = capacity
        self.entries = OrderedDict()

    def lengths(self, starts, ends, mask, workspace_bytes):
        if not len(starts):
            return starts.new_zeros(0)
        a, b = starts.numpy(), ends.numpy()
        counts = np.maximum(np.ceil(np.maximum(a, b)) - np.floor(np.minimum(a, b)) - 1, 0)
        counts[a == b] = 0
        widest = counts.argmax(axis=0)
        widths = counts[widest, np.arange(2)].astype(np.int64).tobytes()
        pairs = np.column_stack((a, b)).view("V32").ravel()
        keys = [widths + pair.tobytes() for pair in pairs]
        indices = {}
        for i, key in enumerate(keys):
            indices.setdefault(key, i)
        values = {}
        misses = []
        for key, i in indices.items():
            if key in self.entries:
                values[key] = self.entries[key]
            else:
                misses.append(i)

        if misses:
            # Preserve the reduction width even when the widest spans were cached.
            new = set(misses)
            work = misses + [int(i) for i in dict.fromkeys(widest) if i not in new]
            lengths = crossing_lengths(starts[work], ends[work], mask, workspace_bytes).numpy()
            for i, length in zip(misses, lengths):
                key = keys[i]
                self.entries[key] = values[key] = length
                if len(self.entries) > self.capacity:
                    self.entries.popitem(last=False)
        return torch.from_numpy(np.asarray([values[key] for key in keys], dtype=np.float64))
