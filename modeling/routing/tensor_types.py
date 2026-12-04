"""Packed tower coordinates shared by modeling and evolution."""

from dataclasses import dataclass

import numpy as np
import torch

from .types import OBJECTIVE_NAMES, Route


@dataclass
class TowerBatch:
    xy: torch.Tensor
    counts: torch.Tensor

    def __len__(self):
        return len(self.xy)

    @property
    def valid(self):
        return torch.arange(self.xy.shape[1], device=self.xy.device)[None, :] < self.counts[:, None]

    def clone(self):
        return TowerBatch(self.xy.clone(), self.counts.clone())

    def active_view(self):
        """Drop storage-only padding without changing any active tower."""
        if not len(self) or not self.xy.shape[1]:
            return self
        width = max(0, min(self.xy.shape[1], int(self.counts.max().item())))
        return self if width == self.xy.shape[1] else TowerBatch(self.xy[:, :width], self.counts)

    def padded(self, width):
        if width < self.xy.shape[1]:
            raise ValueError("cannot shrink chromosome capacity")
        return TowerBatch(torch.nn.functional.pad(self.xy, (0, 0, 0, width - self.xy.shape[1])),
                          self.counts.clone())

    def where(self, selected, other):
        width = max(self.xy.shape[1], other.xy.shape[1])
        first, second = self.padded(width), other.padded(width)
        return TowerBatch(torch.where(selected[:, None, None], first.xy, second.xy),
                          torch.where(selected, first.counts, second.counts))

    @classmethod
    def concatenate(cls, batches):
        width = max(batch.xy.shape[1] for batch in batches)
        padded = [batch.padded(width) for batch in batches]
        return cls(torch.cat([batch.xy for batch in padded]), torch.cat([batch.counts for batch in padded]))

    @classmethod
    def from_routes(cls, routes, device, capacity=None):
        capacity = max((len(r.towers) for r in routes), default=0) if capacity is None else capacity
        packed = np.zeros((len(routes), capacity, 2), dtype=np.float64)
        counts = np.array([len(r.towers) for r in routes], dtype=np.int64)
        if counts.size and counts.max() > capacity:
            raise ValueError("tower batch capacity is smaller than route count")
        for i, route in enumerate(routes):
            packed[i, :len(route.towers)] = route.towers
        return cls(torch.tensor(packed, device=device), torch.tensor(counts, device=device))

    def routes(self):
        xy, counts = self.xy.detach().cpu().numpy(), self.counts.cpu().numpy()
        return [Route(row[:n]) for row, n in zip(xy, counts)]

    def unique(self):
        """Return first-occurrence unique routes without leaving the tensor device."""
        if self.xy.dtype != torch.float64 or self.counts.dtype != torch.int64:
            raise ValueError("tensor route identity requires float64 coordinates and int64 counts")
        if not len(self):
            return self, torch.empty(0, dtype=torch.int64, device=self.xy.device)
        valid = self.valid
        safe = torch.where(valid[..., None], self.xy, 0).contiguous()
        # Use coordinate bit patterns so identity remains exact (-0.0 and NaN do
        # not get folded by floating-point equality). Counts distinguish a route
        # ending in a zero-valued tower from the shorter route with the same data.
        keys = torch.cat((safe.view(len(self), -1).view(torch.int64), self.counts[:, None]), dim=1)
        unique_keys, inverse = torch.unique(keys, dim=0, return_inverse=True)
        first = torch.full((len(unique_keys),), len(self), dtype=torch.int64, device=self.xy.device)
        positions = torch.arange(len(self), device=self.xy.device, dtype=torch.int64)
        first.scatter_reduce_(0, inverse, positions, reduce="amin", include_self=True)
        order = first.argsort(stable=True)
        remap = torch.empty_like(order)
        remap[order] = torch.arange(len(order), device=self.xy.device)
        return self.take(first[order]), remap[inverse]

    def take(self, indices):
        return TowerBatch(self.xy[indices], self.counts[indices])

    def capacity(self, width):
        if width < self.xy.shape[1]:
            raise ValueError("cannot shrink chromosome capacity")
        self.xy = torch.nn.functional.pad(self.xy, (0, 0, 0, width - self.xy.shape[1]))


def connected_points(xy, counts, start, end):
    start, end = start.to(xy), end.to(xy)
    points = torch.cat((start.expand(len(xy), 1, 2), xy, end.expand(len(xy), 1, 2)), dim=1)
    points[torch.arange(len(xy), device=xy.device), counts + 1] = end
    return points


@dataclass
class TensorEvaluationBatch:
    objectives: torch.Tensor
    violations: torch.Tensor
    violation: torch.Tensor

    def __len__(self):
        return len(self.objectives)

    def take(self, indices):
        return TensorEvaluationBatch(self.objectives[indices], self.violations[indices], self.violation[indices])

    def where(self, selected, other):
        return TensorEvaluationBatch(torch.where(selected[:, None], self.objectives, other.objectives),
                                     torch.where(selected[:, None], self.violations, other.violations),
                                     torch.where(selected, self.violation, other.violation))

    @classmethod
    def concatenate(cls, batches):
        return cls(*(torch.cat([getattr(batch, name) for batch in batches])
                     for name in ("objectives", "violations", "violation")))

    @classmethod
    def from_records(cls, records, device, objective_count=None):
        from .compiled_evaluator import VIOLATION_NAMES
        width = objective_count
        if width is None:
            width = len(records[0].objectives) if records else len(OBJECTIVE_NAMES)
        objectives = np.array([item.objectives for item in records], dtype=np.float64).reshape(-1, width)
        violations = np.array([[item.violations[name] for name in VIOLATION_NAMES] for item in records],
                              dtype=np.float64).reshape(-1, len(VIOLATION_NAMES))
        return cls(torch.tensor(objectives, device=device), torch.tensor(violations, device=device),
                   torch.tensor([item.violation for item in records], device=device, dtype=torch.float64))

    def records(self):
        from .compiled_evaluator import VIOLATION_NAMES
        from .types import RouteEvaluation
        # Transfer one compact matrix instead of synchronizing three device
        # tensors separately for every evaluation micro-batch.
        packed = torch.cat((self.objectives, self.violations, self.violation[:, None]), dim=1)
        values = packed.detach().cpu().numpy()
        width = self.objectives.shape[1]
        violation_offset = width + self.violations.shape[1]
        return [RouteEvaluation(row[:width], dict(zip(VIOLATION_NAMES, row[width:violation_offset])),
                                float(row[violation_offset]), np.empty(0), [], [])
                for row in values]
