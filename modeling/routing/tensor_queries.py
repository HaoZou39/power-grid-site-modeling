"""Batch geometry predicates, separate from budgeted objective evaluation."""

import math

import torch

from .device_memory import require_workspace
from .evaluator import RouteEvaluator
from .geometry import DISTANCE_TOL_M
from .tensor_geometry import boxes_meet_zones, clearance_miss
from .tensor_types import TowerBatch, connected_points
from .zone_index import zone_query_rows


class TensorRouteGeometry:
    def __init__(self, evaluator, workspace_bytes=None):
        self.evaluator = evaluator
        self.problem = evaluator.problem
        self.reference = RouteEvaluator(self.problem)
        self.workspace_bytes = evaluator.workspace_bytes if workspace_bytes is None else workspace_bytes
        if self.workspace_bytes < 1:
            raise ValueError("geometry workspace must be positive")
        self.tower_queries = self.span_queries = self.path_queries = self.cpu_rechecks = 0

    def _check_points(self, points):
        if (points.ndim != 2 or points.shape[1] != 2 or points.dtype != torch.float64
                or points.device != self.evaluator.device):
            raise ValueError("geometry query requires float64 points [N,2] on its device")

    def _exact(self, result, selected, check, *points):
        indices = selected.nonzero().flatten()
        if len(indices):
            arrays = [item[indices].detach().cpu().numpy() for item in points]
            result[indices] = torch.as_tensor(check(*arrays), device=result.device, dtype=torch.bool)
            self.cpu_rechecks += len(indices)
        return result

    @torch.no_grad()
    def towers(self, points):
        self._check_points(points)
        require_workspace(points.device, len(points) * 4, self.evaluator.config.gpu_memory_budget_mib)
        self.tower_queries += len(points)
        radius = self.problem.constraints.tower_radius_m
        zones = len(self.problem.no_tower_zones) + len(self.problem.existing_lines)
        tile = zone_query_rows(self.workspace_bytes, zones, 256)
        result = torch.zeros(len(points), device=points.device, dtype=torch.bool)
        for begin in range(0, len(points), tile):
            xy = points[begin:begin + tile]
            finite = torch.isfinite(xy).all(-1)
            safe = torch.where(finite[:, None], xy, 0)
            outside, hit, missing, near = self.evaluator.tower_flags(safe, self.workspace_bytes)
            allowed = finite & ~(outside | hit | missing)
            if self.problem.existing_lines:
                near |= self.evaluator.possible_existing_line(safe)
            if self.problem.no_tower_zones:
                missed = clearance_miss(self.evaluator.tower_zone_distance, safe, radius + DISTANCE_TOL_M)
                near = near | ~missed
            allowed = self._exact(allowed, near & finite, self.evaluator.towers_allowed, safe)
            result[begin:begin + len(xy)] = allowed
        return result

    @torch.no_grad()
    def spans(self, starts, ends):
        self._check_points(starts)
        self._check_points(ends)
        if starts.shape != ends.shape:
            raise ValueError("span query requires matching endpoints [N,2]")
        self.span_queries += len(starts)
        require_workspace(starts.device, len(starts) * 4, self.evaluator.config.gpu_memory_budget_mib)
        result = torch.zeros(len(starts), device=starts.device, dtype=torch.bool)
        tile = zone_query_rows(self.workspace_bytes, len(self.problem.no_cross_zones), 128)
        for begin in range(0, len(starts), tile):
            result[begin:begin + tile] = self._spans(starts[begin:begin + tile], ends[begin:begin + tile])
        return result

    def _spans(self, starts, ends):
        limit = starts.new_tensor([self.problem.frame.width, self.problem.frame.height])
        finite = torch.isfinite(starts).all(-1) & torch.isfinite(ends).all(-1)
        within = (starts >= 0).all(-1) & (ends >= 0).all(-1)
        within &= (starts <= limit).all(-1) & (ends <= limit).all(-1)
        length = torch.linalg.vector_norm(ends - starts, dim=-1)
        maximum = self.problem.constraints.max_span_m
        result = finite & within & (length > 0) & (length <= maximum + DISTANCE_TOL_M)
        near = (length - maximum - DISTANCE_TOL_M).abs() <= 128 * torch.finfo(starts.dtype).eps * length.clamp_min(maximum)
        if len(self.problem.span_exclusion_bounds):
            bounds = self.evaluator.no_cross_bounds
            lo, hi = starts.minimum(ends), starts.maximum(ends)
            # A zero raster length does not prove the span misses the polygon.
            near |= boxes_meet_zones(lo, hi, bounds, self.workspace_bytes)
        return self._exact(result, near & finite, self.evaluator.spans_allowed, starts, ends)

    def _reference_path(self, route):
        points = route.points(self.problem.start, self.problem.end)
        return all(self.reference.extension_allowed(points[:i], points[i], fixed_endpoint=i == len(points) - 1)
                   for i in range(1, len(points)))

    @torch.no_grad()
    def paths(self, batch, selected=None):
        return self._batch_paths(batch, selected, stable_only=False)

    @torch.no_grad()
    def stable_paths(self, batch, active):
        """Certify active base paths whose unchanged predicates can be reused."""
        return self._batch_paths(batch, active, stable_only=True)

    def _batch_paths(self, batch, selected, *, stable_only):
        if selected is None:
            selected = torch.ones(len(batch.xy), device=batch.xy.device, dtype=torch.bool)
        elif selected.shape != (len(batch.xy),) or selected.device != batch.xy.device:
            raise ValueError("path selection must match the route batch")
        indices = selected.nonzero().flatten()
        self.path_queries += len(indices)
        result = torch.zeros(len(batch.xy), device=batch.xy.device, dtype=torch.bool)
        if not len(indices):
            return result
        active = batch.take(indices).active_view()
        require_workspace(active.xy.device, len(active.xy) * 4, self.evaluator.config.gpu_memory_budget_mib)
        tile = max(1, self.workspace_bytes // max(1, active.xy.shape[1]) // 128)
        checked = torch.zeros(len(active.xy), device=active.xy.device, dtype=torch.bool)
        for begin in range(0, len(active.xy), tile):
            piece = TowerBatch(active.xy[begin:begin + tile], active.counts[begin:begin + tile])
            checked[begin:begin + tile] = self._paths(piece, stable_only=True) if stable_only else self._paths(piece)
        result[indices] = checked
        return result

    def _turn_excess(self, points):
        delta = points[:, 1:] - points[:, :-1]
        unit = delta / torch.linalg.vector_norm(delta, dim=-1).clamp_min(torch.finfo(points.dtype).tiny)[..., None]
        cross = unit[:, :-1, 0] * unit[:, 1:, 1] - unit[:, :-1, 1] * unit[:, 1:, 0]
        turns = torch.atan2(cross.abs(), (unit[:, :-1] * unit[:, 1:]).sum(-1))
        return turns - math.radians(self.problem.constraints.max_turn_deg)

    def _heading_turn_excess(self, delta, heading):
        unit = delta / torch.linalg.vector_norm(delta, dim=-1).clamp_min(torch.finfo(delta.dtype).tiny)[..., None]
        h = delta.new_tensor(heading.copy())
        cross = unit[:, 0] * h[1] - unit[:, 1] * h[0]
        return torch.atan2(cross.abs(), (unit * h).sum(-1)) - math.radians(self.problem.constraints.max_turn_deg)

    @torch.no_grad()
    def paths_after_move(self, batch, indices, active, reusable):
        """Check single-tower edits. Reusable rows must keep all other towers in place."""
        fast = active & reusable & (indices >= 0) & (indices < batch.counts)
        result = torch.zeros_like(active)
        fallback = active & ~fast
        rows = fast.nonzero().flatten()
        tile = max(1, self.workspace_bytes // (max(1, batch.xy.shape[1]) * 128))
        for part in rows.split(tile):
            if not len(part):
                continue
            accepted, near = self._moved_paths(batch.take(part), indices[part])
            result[part] = accepted
            fallback[part] = near
        result[fallback] = self.paths(batch.take(fallback))
        return result

    def _moved_paths(self, batch, indices):
        xy = batch.xy
        rows = torch.arange(len(xy), device=xy.device)
        width = xy.shape[1]
        index = indices[:, None]
        moved = xy[rows, indices]
        points = connected_points(xy, batch.counts, xy.new_tensor(self.problem.start.copy()),
                                  xy.new_tensor(self.problem.end.copy()))
        positions = (index + torch.arange(-1, 4, device=xy.device)).clamp(0, width + 1)
        local = points[rows[:, None], positions]
        valid_turns = index + torch.arange(-1, 2, device=xy.device)
        valid_turns = (valid_turns >= 0) & (valid_turns < batch.counts[:, None])
        allowed = self.towers(moved)
        allowed &= self.spans(local[:, 1], moved) & self.spans(moved, local[:, 3])
        excess = self._turn_excess(local)
        allowed &= ~(valid_turns & (excess > 1e-12)).any(1)
        eps = 128 * torch.finfo(xy.dtype).eps
        near = (valid_turns & ((excess - 1e-12).abs() <= eps)).any(1)
        if self.problem.start_heading is not None:
            first_row = indices == 0
            ex0 = self._heading_turn_excess(moved - local[:, 1], self.problem.start_heading)
            allowed &= ~(first_row & (ex0 > 1e-12))
            near |= first_row & ((ex0 - 1e-12).abs() <= eps)
        if self.problem.end_heading is not None:
            last_row = indices == batch.counts - 1
            exn = self._heading_turn_excess(local[:, 3] - moved, self.problem.end_heading)
            allowed &= ~(last_row & (exn > 1e-12))
            near |= last_row & ((exn - 1e-12).abs() <= eps)
        towers = torch.arange(width, device=xy.device)
        other_towers = (towers < batch.counts[:, None]) & (towers != index)
        distance = torch.linalg.vector_norm(xy - moved[:, None], dim=-1)
        overlap = 2 * self.problem.constraints.tower_radius_m - distance
        allowed &= ~(other_towers & (overlap > DISTANCE_TOL_M)).any(1)
        near |= (other_towers & ((overlap - DISTANCE_TOL_M).abs() <= eps * distance.clamp_min(1))).any(1)
        return allowed, near

    def _paths(self, batch, *, stable_only=False):
        xy, counts = batch.xy, batch.counts
        size, width = xy.shape[:2]
        valid = torch.arange(width, device=xy.device)[None, :] < counts[:, None]
        safe = torch.where(valid[..., None], xy, 0)
        towers = torch.ones_like(valid)
        towers[valid] = self.towers(safe[valid])
        result = towers.all(1)
        points = connected_points(safe, counts, xy.new_tensor(self.problem.start.copy()),
                                  xy.new_tensor(self.problem.end.copy()))
        span_valid = torch.arange(width + 1, device=xy.device)[None, :] <= counts[:, None]
        spans = torch.ones_like(span_valid)
        spans[span_valid] = self.spans(points[:, :-1][span_valid], points[:, 1:][span_valid])
        result &= spans.all(1)
        excess = self._turn_excess(points)
        result &= ~(valid & (excess > 1e-12)).any(1)
        near = (valid & ((excess - 1e-12).abs() <= 128 * torch.finfo(xy.dtype).eps)).any(1)
        if self.problem.start_heading is not None:
            ex0 = self._heading_turn_excess(points[:, 1] - points[:, 0], self.problem.start_heading)
            result &= ~(ex0 > 1e-12)
            near |= (ex0 - 1e-12).abs() <= 128 * torch.finfo(xy.dtype).eps
        if self.problem.end_heading is not None:
            rows = torch.arange(size, device=xy.device)
            exn = self._heading_turn_excess(points[rows, counts + 1] - points[rows, counts], self.problem.end_heading)
            result &= ~(exn > 1e-12)
            near |= (exn - 1e-12).abs() <= 128 * torch.finfo(xy.dtype).eps
        step = max(1, self.workspace_bytes // max(1, size * max(1, width)) // 64)
        for begin in range(0, width, step):
            require_workspace(xy.device, size * width * min(step, width - begin) * 64,
                              self.evaluator.config.gpu_memory_budget_mib)
            distance = torch.linalg.vector_norm(safe[:, :, None] - safe[:, None, begin:begin + step], dim=-1)
            columns = torch.arange(begin, min(begin + step, width), device=xy.device)
            pairs = valid[:, :, None] & (columns[None, None, :] < counts[:, None, None])
            pairs &= torch.arange(width, device=xy.device)[None, :, None] < columns[None, None, :]
            overlap = 2 * self.problem.constraints.tower_radius_m - distance
            result &= ~(pairs & (overlap > DISTANCE_TOL_M)).any((1, 2))
            near |= (pairs & ((overlap - DISTANCE_TOL_M).abs()
                              <= 128 * torch.finfo(xy.dtype).eps * distance.clamp_min(1))).any((1, 2))
        if stable_only:
            return result & ~near
        indices = near.nonzero().flatten()
        if len(indices):
            exact = [self._reference_path(route) for route in batch.take(indices).routes()]
            result[indices] = torch.tensor(exact, device=xy.device, dtype=torch.bool)
            self.cpu_rechecks += len(indices)
        return result
