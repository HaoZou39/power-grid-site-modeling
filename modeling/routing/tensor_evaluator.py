"""Batched exact tensor evaluation; polygon and critical-boundary checks stay CPU."""

import math

import numpy as np
import torch

from .building_clearance import capped_gaps
from .tensor_types import TensorEvaluationBatch, TowerBatch, connected_points
from .compiled_evaluator import CompiledRouteEvaluator, VIOLATION_NAMES, total_violation
from .evaluator import RouteEvaluator, tower_cache_budget
from .geometry import DISTANCE_TOL_M
from .device_memory import require_workspace
from .existing_lines import CENTERLINE_RASTER_SLACK_M, tower_hits_existing_line
from .tensor_crossing_cache import CrossingSpanCache
from .tensor_geometry import (_distance_bounds, boxes_meet_zones, center_terrain_classes, clearance_miss, crossing_lengths,
                              crossing_lengths_reusing_spans, disk_terrain_classes, sample_dem, tower_flags)
from .pricing import TURN_TOL_RAD
from .icing import UNCLASSIFIED_BAND
from .types import RouteEvaluation
from .zone_index import zone_query_rows


def _counts_failure(batch):
    counts = batch.counts
    bad = ((counts < 0) | (counts > batch.xy.shape[1])).nonzero().flatten()[:8]
    rows = [(int(i), int(counts[i])) for i in bad]
    return ("native routing counts exceed batch capacity: "
            f"device={counts.device} xy={tuple(batch.xy.shape)} counts={tuple(counts.shape)} "
            f"min={int(counts.min())} max={int(counts.max())} illegal={rows}")


class TensorRouteEvaluator(CompiledRouteEvaluator):
    def _objective_crossings(self, starts, ends, mask, workspace_bytes):
        if self._span_cache is not None:
            return self._span_cache.lengths(starts, ends, mask, workspace_bytes)
        evaluate = crossing_lengths_reusing_spans if self.device.type == "cpu" else crossing_lengths
        return evaluate(starts, ends, mask, workspace_bytes)

    def __init__(self, problem, config):
        super().__init__(problem)
        self.config = config
        self.device = torch.device(config.devices[0])
        # Reuse one exact evaluator for all boundary fallbacks.  Constructing a
        # RouteEvaluator for every near-threshold route repeats validation and
        # cache setup on the hottest fallback path.
        self._reference = RouteEvaluator(problem)
        self.boundary_rechecks = 0
        self._index_cache = {}
        budget = config.gpu_memory_budget_mib * 1024**2
        self.workspace_bytes = min(64 * 1024**2, budget // 16)
        estimated = problem.dem.nbytes + problem.tower_blocked.nbytes + problem.crossing_mask.nbytes
        estimated += problem.dem.size  # One terrain class per cell.
        words = tiles = None
        self._cuda_building_deficits = None
        if self.device.type == "cuda" and problem.building_clearance_target_m is not None and not problem.building_index.empty:
            try:
                from .building_clearance_cuda import route_deficits
            except ModuleNotFoundError as exc:
                if not (exc.name or "").startswith("triton"):
                    raise
                raise RuntimeError("CUDA building clearance requires Triton for this PyTorch installation") from exc
            self._cuda_building_deficits = route_deficits
            words = problem.building_index.words
            tiles = problem.building_index.tile_distance
            estimated += words.nbytes + tiles.nbytes
        water = problem.water_query
        self.water_words = self.water_tiles = None
        if self.device.type == "cuda" and water is not None:
            estimated += water[0].nbytes + water[2].nbytes
        self.device_crossings = None
        if self.device.type == "cuda" and problem.existing_lines:
            index = problem.line_crossings
            estimated += index.segments.nbytes + index.blocks.nbytes + problem.span_exclusion_bounds.nbytes
        if problem.existing_line_distance is not None:
            estimated += problem.existing_line_distance.nbytes
        if problem.no_tower_zones:
            estimated += problem.dem.size * np.dtype(np.float32).itemsize
        if self.device.type == "cuda":
            if not torch.cuda.is_available():
                raise ValueError("routing explicitly requested CUDA but CUDA is unavailable")
            free, _ = torch.cuda.mem_get_info(self.device)
            allocated = torch.cuda.memory_allocated(self.device)
            if estimated + 4 * self.workspace_bytes > min(budget - allocated, free):
                raise MemoryError("routing scene and workspace exceed configured GPU memory budget")
        if self.device.type == "cuda" and problem.existing_lines:
            from .line_crossings_cuda import DeviceLineCrossings
            self.device_crossings = DeviceLineCrossings(problem.line_crossings, self.device)
        if self.device.type == "cuda" and water is not None:
            self.water_words = torch.as_tensor(water[0], device=self.device)
            self.water_tiles = torch.as_tensor(water[2], device=self.device)
        self.building_words = torch.as_tensor(words, device=self.device) if words is not None else None
        self.building_tiles = torch.as_tensor(tiles, device=self.device) if tiles is not None else None
        dem = np.array(problem.dem)
        blocked = np.asarray(problem.tower_blocked, dtype=bool)
        self.pricing_terrain = torch.tensor(problem.pricing_terrain, device=self.device)
        self.unit_prices = torch.tensor(problem.tower_pricing.unit_prices, device=self.device, dtype=torch.float64)
        self.ice_thresholds = self.ice_rates = None
        if problem.icing_costs is not None:
            self.ice_thresholds = torch.as_tensor(problem.icing_costs.thresholds, device=self.device)
            self.ice_rates = torch.as_tensor(problem.icing_costs.rates, device=self.device)
        self.dem = torch.tensor(dem, device=self.device)
        self.blocked = torch.tensor(blocked, device=self.device)
        self.crossing = torch.tensor(np.array(problem.crossing_mask), device=self.device)
        self._has_crossing_mask = bool(np.asarray(problem.crossing_mask).any())
        # The entry estimate budgets the key, value and Python mapping overhead.
        capacity = min(16384, tower_cache_budget(problem, config.context_cache_mib) // 256)
        self._span_cache = (CrossingSpanCache(capacity)
                            if self.device.type == "cpu" and self._has_crossing_mask and capacity else None)
        self.start = torch.tensor(np.asarray(problem.start), device=self.device, dtype=torch.float64)
        self.end = torch.tensor(np.asarray(problem.end), device=self.device, dtype=torch.float64)
        self.start_heading = (torch.tensor(np.asarray(problem.start_heading), device=self.device, dtype=torch.float64)
                              if problem.start_heading is not None else None)
        self.end_heading = (torch.tensor(np.asarray(problem.end_heading), device=self.device, dtype=torch.float64)
                            if problem.end_heading is not None else None)
        self.start_prices = self.start.new_tensor(problem.start_tower_prices) if problem.start_tower_prices else None
        self.end_prices = self.end.new_tensor(problem.end_tower_prices) if problem.end_tower_prices else None
        self.blocked_distance = self._distance_tensor(problem.blocked_distance)
        self.missing_distance = self._distance_tensor(problem.missing_distance)
        self.tower_zone_distance = self._distance_tensor(problem.tower_zone_distance) if problem.no_tower_zones else None
        self.no_tower_bounds = self._zone_bounds(problem.no_tower_zones, problem.constraints.tower_radius_m + DISTANCE_TOL_M)
        self.no_cross_bounds = torch.as_tensor(problem.span_exclusion_bounds, device=self.device)
        self.existing_line_distance = self._distance_tensor(problem.existing_line_distance)

    def _zone_bounds(self, zones, padding=0.):
        if not zones:
            return None
        bounds = np.array([zone.bounds for zone in zones], dtype=np.float64)
        if padding:
            bounds[:, :2] = np.nextafter(bounds[:, :2] - padding, -np.inf)
            bounds[:, 2:] = np.nextafter(bounds[:, 2:] + padding, np.inf)
        return torch.as_tensor(bounds, device=self.device)

    def _distance_tensor(self, field):
        if field is None:
            return torch.tensor(float("inf"), device=self.device)
        return torch.tensor(field, device=self.device)

    def possible_existing_line(self, points):
        if self.existing_line_distance.ndim != 2:
            return torch.ones(len(points), dtype=torch.bool, device=self.device)
        lower, _, known = _distance_bounds(self.existing_line_distance, points)
        limit = self.problem.constraints.tower_radius_m + DISTANCE_TOL_M + CENTERLINE_RASTER_SLACK_M
        return (~known) | (lower <= limit)

    def close(self):
        self._span_cache = self.device_crossings = None
        self.pricing_terrain = self.unit_prices = self.ice_rates = self.ice_thresholds = None
        self.dem = self.blocked = self.crossing = self.building_words = self.building_tiles = None
        self.blocked_distance = self.missing_distance = self.tower_zone_distance = None
        self.no_tower_bounds = self.no_cross_bounds = self.existing_line_distance = None
        self.water_words = self.water_tiles = None
        self._index_cache.clear()
        if self.device.type == "cuda":
            with torch.cuda.device(self.device):
                torch.cuda.empty_cache()

    def _indices(self, batch_size, capacity):
        key = (batch_size, capacity)
        cached = self._index_cache.get(key)
        if cached is not None:
            return cached
        cached = (
            torch.arange(batch_size, device=self.device),
            torch.arange(capacity, device=self.device),
            torch.arange(capacity + 2, device=self.device),
            torch.arange(capacity + 1, device=self.device),
        )
        self._index_cache[key] = cached
        if len(self._index_cache) > 8:
            self._index_cache.pop(next(iter(self._index_cache)))
        return cached

    def tower_flags(self, points, workspace_bytes=None):
        radius = self.problem.constraints.tower_radius_m
        outside, hit, missing, critical = tower_flags(
            self.dem, self.blocked, points, radius, workspace_bytes or self.workspace_bytes,
            self.blocked_distance, self.missing_distance)
        water = self.problem.water_query
        if water is not None:
            words, occupied, tiles, setback = water
            if self.device.type == "cuda":
                from .building_clearance_cuda import water_hits
                hit |= water_hits(points, self.water_words, self.water_tiles, radius, setback)
            else:
                gaps = capped_gaps(points.detach().numpy(), words, occupied, tiles, radius, setback)
                hit |= torch.from_numpy(gaps < setback)
        return outside, hit, missing, critical

    def _icing_multiplier(self, xy, height, tower_type):
        costs = self.problem.icing_costs
        if costs is None:
            limit = self.problem.icing_price_limit_m
            if not math.isfinite(limit):
                return 1., False
            critical = (height - limit).abs() <= 8 * torch.finfo(height.dtype).eps * max(1., abs(limit))
            return 1 + (height > limit).long(), critical
        region = costs.uniform_region
        if region == len(costs.thresholds):
            return self.ice_rates[tower_type, UNCLASSIFIED_BAND], False
        if region is None:
            # A single vector projection/GEOS query for the whole mixed-zone batch.
            ids = torch.as_tensor(costs.region_ids(xy.cpu().numpy()), device=xy.device, dtype=torch.long)
            thresholds = self.ice_thresholds[ids.clamp_max(len(costs.thresholds) - 1)]
        else:
            thresholds = self.ice_thresholds[region]
        delta = height[:, None] - thresholds
        band = (delta >= 0).sum(1)
        critical = (delta.abs() <= 8 * torch.finfo(height.dtype).eps * thresholds.abs().clamp_min(1)).any(1)
        if region is None:
            known = ids < len(costs.thresholds)
            critical &= known
            band = torch.where(known, band, UNCLASSIFIED_BAND)
        return self.ice_rates[tower_type, band], critical

    def _checkpoint_numeric(self, batch, with_details):
        # Whole routes use the exact checkpoint exemptions. Segment searches stay on the device.
        records = self._reference.evaluate_many(batch.routes(), details=with_details)
        exact = TensorEvaluationBatch.from_records(records, self.device, len(self.problem.objective_names))
        near = torch.zeros(len(records), dtype=torch.bool, device=self.device)
        if not with_details:
            return exact.objectives, exact.violations, near
        width = batch.xy.shape[1]
        elevations = np.zeros((len(records), width + 2))
        spans = np.zeros((len(records), width + 1, 3))
        for i, row in enumerate(records):
            elevations[i, :len(row.elevations)] = row.elevations
            spans[i, :len(row.spans)] = [
                (s["horizontal_m"], s["length_3d_m"], s["crossing_3d_m"]) for s in row.spans
            ]
        return exact.objectives, exact.violations, batch.xy.new_tensor(elevations), batch.xy.new_tensor(spans), near

    @torch.no_grad()
    def numeric(self, batch, *, with_details=True):
        if self.problem.checkpoint is not None:
            return self._checkpoint_numeric(batch, with_details)
        p, c = self.problem, self.problem.constraints
        xy, counts = batch.xy, batch.counts
        require_workspace(xy.device, 4 * self.workspace_bytes + xy.numel() * 64, self.config.gpu_memory_budget_mib)
        k = xy.shape[1]
        active_width = int(counts.max().item()) if len(counts) else 0
        rows, tower_columns, point_columns, span_columns = self._indices(len(xy), k)
        tower_valid = tower_columns[None, :] < counts[:, None]
        xy = torch.where(tower_valid[..., None], xy, 0)
        points = connected_points(xy, counts, self.start, self.end)
        point_valid = point_columns[None, :] < counts[:, None] + 2
        active_points = points[:, :active_width + 2]
        elevations = sample_dem(self.dem, active_points)
        if active_width < k:
            zero_elevation = sample_dem(self.dem, points.new_zeros((1, 1, 2)))
            elevations = torch.cat((elevations, zero_elevation.expand(len(xy), k - active_width)), 1)
        spans_valid = span_columns[None, :] < counts[:, None] + 1
        delta = active_points[:, 1:] - active_points[:, :-1]
        horizontal = torch.linalg.vector_norm(delta, dim=2)
        spatial = torch.hypot(horizontal, elevations[:, 1:active_width + 2] - elevations[:, :active_width + 1])
        unit = delta / horizontal.clamp_min(torch.finfo(torch.float64).tiny)[..., None]
        cross = unit[:, :-1, 0] * unit[:, 1:, 1] - unit[:, :-1, 1] * unit[:, 1:, 0]
        dot = (unit[:, :-1] * unit[:, 1:]).sum(-1)
        turns = torch.atan2(cross.abs(), dot)
        horizontal = torch.nn.functional.pad(horizontal, (0, k - active_width))
        spatial = torch.nn.functional.pad(spatial, (0, k - active_width))
        turns = torch.nn.functional.pad(turns, (0, k - active_width))
        values = xy.new_zeros((len(xy), 8))
        values[:, 0] = ((horizontal == 0) & spans_valid).sum(1)
        values[:, 3] = (~torch.isfinite(elevations[rows, 0])).long() + (~torch.isfinite(elevations[rows, counts + 1])).long()
        near = torch.zeros(len(xy), device=xy.device, dtype=torch.bool)
        tower_points = xy[tower_valid]
        outside, hit, missing, critical = self.tower_flags(tower_points)
        if p.terrain_classification_mode == "dem_semantic_fusion":
            terrain, pricing_near = center_terrain_classes(self.pricing_terrain, tower_points)
            if p.missing_distance is not None:
                peak, boundary = disk_terrain_classes(self.pricing_terrain, tower_points, c.tower_radius_m, self.workspace_bytes)
                missing |= peak == 2
                pricing_near |= boundary
        else:
            terrain, pricing_near = disk_terrain_classes(self.pricing_terrain, tower_points, c.tower_radius_m, self.workspace_bytes)
        missing |= outside | (terrain == 2)
        critical |= pricing_near
        pricing = p.tower_pricing
        deflection = turns[tower_valid] - math.radians(pricing.straight_turn_limit_deg)
        turn_type = deflection > TURN_TOL_RAD
        critical |= (deflection - TURN_TOL_RAD).abs() < 128 * torch.finfo(xy.dtype).eps
        height = elevations[:, 1:-1][tower_valid]
        tower_type = terrain.clamp_max(1).long() * 2 + turn_type.long()
        multiplier, ice_critical = self._icing_multiplier(tower_points, height, tower_type)
        critical |= ice_critical
        costs = self.unit_prices[tower_type] * multiplier
        investment = xy.new_zeros(tower_valid.shape)
        investment[tower_valid] = torch.where(missing | ~torch.isfinite(height), torch.inf, costs)
        for column, flags in ((1, outside), (2, hit), (3, missing)):
            work = xy.new_zeros((len(xy), k)); work[tower_valid] = flags.double()
            values[:, column] += work.sum(1)
        work = torch.zeros_like(tower_valid); work[tower_valid] = critical
        near |= work.any(1)
        if p.existing_lines and bool(tower_valid.any()):
            # The raster total already counted landuse hits. A centerline can add a hit
            # only where its distance bound reaches the tower radius; the rest of the route stays.
            unsure = self.possible_existing_line(tower_points)
            if bool(unsure.any()):
                candidates = tower_points[unsure].detach().cpu().numpy()
                already = hit[unsure].detach().cpu().numpy()
                extra = torch.zeros(int(tower_valid.sum()), device=xy.device, dtype=xy.dtype)
                hits = [not already[i] and tower_hits_existing_line(point, p) for i, point in enumerate(candidates)]
                extra[unsure] = extra.new_tensor([float(item) for item in hits])
                added = torch.zeros_like(tower_valid, dtype=xy.dtype)
                added[tower_valid] = extra
                values[:, 2] += added.sum(1)
        pair_step = max(1, self.workspace_bytes // max(1, len(xy) * max(1, k)) // 64)
        for begin in range(0, active_width, pair_step):
            stop = min(begin + pair_step, k)
            active_stop = min(stop, active_width)
            dist = torch.linalg.vector_norm(xy[:, :, None] - xy[:, None, begin:active_stop], dim=-1)
            cols = torch.arange(begin, active_stop, device=xy.device)
            valid = tower_valid[:, :, None] & (cols[None, None, :] < counts[:, None, None])
            valid &= tower_columns[None, :, None] < cols[None, None, :]
            overlap = 2 * c.tower_radius_m - dist
            contribution = torch.where(valid & (overlap > DISTANCE_TOL_M), overlap, 0)
            # Keep the original reduction width so removing storage-only
            # columns cannot perturb float64 summation order.
            contribution = torch.nn.functional.pad(contribution, (0, stop - active_stop))
            values[:, 4] += contribution.sum((1, 2))
            near |= (valid & ((overlap - DISTANCE_TOL_M).abs() <= 128 * torch.finfo(xy.dtype).eps * dist.clamp_min(1))).any((1, 2))
        excess = horizontal - c.max_span_m
        values[:, 5] = torch.where(spans_valid & (excess > DISTANCE_TOL_M), excess, 0).sum(1)
        excess_turn = turns - math.radians(c.max_turn_deg)
        values[:, 6] = torch.where(tower_valid & (excess_turn > 1e-12), excess_turn, 0).sum(1)
        near |= (spans_valid & ((excess - DISTANCE_TOL_M).abs() <= 128 * torch.finfo(xy.dtype).eps * horizontal.clamp_min(c.max_span_m))).any(1)
        near |= (tower_valid & ((excess_turn - 1e-12).abs() <= 128 * torch.finfo(xy.dtype).eps)).any(1)
        max_turn_rad = math.radians(c.max_turn_deg)
        total_cost = investment.sum(1)
        for heading, first, rates in ((self.start_heading, True, self.start_prices),
                                      (self.end_heading, False, self.end_prices)):
            if heading is None:
                continue
            edge = unit[:, 0] if first else unit[rows, counts]
            ok = (horizontal[:, 0] if first else horizontal[rows, counts]) > 0
            angle = torch.atan2((heading[0] * edge[:, 1] - heading[1] * edge[:, 0]).abs(),
                                heading[0] * edge[:, 0] + heading[1] * edge[:, 1])
            excess = angle - max_turn_rad
            values[:, 6] += torch.where(ok & (excess > 1e-12), excess, 0)
            near |= ok & ((excess - 1e-12).abs() <= 128 * torch.finfo(xy.dtype).eps)
            if rates is not None:
                delta = angle - math.radians(pricing.straight_turn_limit_deg)
                rate = torch.where(delta > TURN_TOL_RAD, rates[1], rates[0])
                total_cost += torch.where(ok, rate, 0)
                near |= ok & ((delta - TURN_TOL_RAD).abs() <= 128 * torch.finfo(xy.dtype).eps)
        within = point_valid & (points >= 0).all(-1) & (points[..., 0] <= p.frame.width) & (points[..., 1] <= p.frame.height)
        crossings = xy.new_zeros(horizontal.shape)
        if self._has_crossing_mask:
            traversal = spans_valid & (horizontal > 0) & within[:, :-1] & within[:, 1:]
            planar = self._objective_crossings(points[:, :-1][traversal], points[:, 1:][traversal],
                                               self.crossing, self.workspace_bytes)
            crossings[traversal] = spatial[traversal] * planar / horizontal[traversal]
        else:
            # Match the reference traversal when an in-frame span has unknown 3D length.
            invalid = spans_valid & (horizontal > 0) & within[:, :-1] & within[:, 1:] & ~torch.isfinite(spatial)
            crossings.masked_fill_(invalid, torch.nan)
        if p.no_tower_zones:
            missed = clearance_miss(self.tower_zone_distance, tower_points, c.tower_radius_m + DISTANCE_TOL_M)
            possible = boxes_meet_zones(tower_points, tower_points, self.no_tower_bounds, self.workspace_bytes)
            zone_hit = torch.zeros_like(tower_valid)
            zone_hit[tower_valid] = ~missed & possible
            near |= zone_hit.any(1)
        if len(p.span_exclusion_bounds):
            # Count a touched span here. A raster length of zero still includes boundary contact,
            # and that contact must not send the rest of the route through a full evaluation.
            active = spans_valid & (horizontal > 0) & within[:, :-1] & within[:, 1:]
            segment_lo = points[:, :-1].minimum(points[:, 1:])
            segment_hi = points[:, :-1].maximum(points[:, 1:])
            active &= boxes_meet_zones(segment_lo, segment_hi, self.no_cross_bounds, self.workspace_bytes)
            if bool(active.any()):
                route_ids, span_ids = active.nonzero(as_tuple=True)
                tile = zone_query_rows(self.workspace_bytes, len(p.no_cross_zones), 128)
                added = torch.zeros_like(active, dtype=xy.dtype)
                for start in range(0, len(span_ids), tile):
                    rows_in_tile = route_ids[start:start + tile]
                    spans_in_tile = span_ids[start:start + tile]
                    a = points[rows_in_tile, spans_in_tile].detach().cpu().numpy()
                    b = points[rows_in_tile, spans_in_tile + 1].detach().cpu().numpy()
                    hits = p.span_hits(a, b)
                    added[rows_in_tile, spans_in_tile] = torch.as_tensor(hits, device=xy.device, dtype=xy.dtype)
                values[:, 7] += added.sum(1)
        objectives = torch.stack((total_cost, torch.where(spans_valid, spatial, 0).sum(1),
            torch.where(spans_valid, crossings, 0).sum(1)), 1)
        if p.building_clearance_target_m is not None:
            if p.building_index.empty or not active_width:
                deficits = xy.new_zeros(len(xy))
            elif self.device.type == "cuda":
                deficits = self._cuda_building_deficits(xy[:, :active_width], counts, self.building_words,
                                                       self.building_tiles, c.tower_radius_m, p.building_clearance_target_m)
            else:
                deficits = xy.new_tensor([self.building_deficit(row[:n]) for row, n in zip(xy.numpy(), counts.numpy())])
            objectives = torch.column_stack((objectives, deficits))
        if p.existing_lines:
            if self.device_crossings is None:
                counts_per_route = torch.from_numpy(p.line_crossings.counts(active_points.numpy(), counts.numpy()))
            else:
                counts_per_route = self.device_crossings.counts(active_points, counts)
            objectives = torch.column_stack((objectives, counts_per_route))
        objectives = torch.where(torch.isfinite(objectives), objectives, torch.inf)
        if not with_details:
            return objectives, values, near
        spans = torch.stack((horizontal, spatial, crossings), -1)
        return objectives, values, elevations, spans, near

    @torch.no_grad()
    def evaluate_tensors(self, batch):
        from .compiled_evaluator import violation_sum
        if batch.xy.device != self.device or batch.xy.dtype != torch.float64:
            raise ValueError("native routing evaluation requires float64 on the evaluator device")
        if (batch.xy.ndim != 3 or batch.xy.shape[2] != 2 or batch.counts.shape != (len(batch.xy),)
                or batch.counts.dtype != torch.int64 or batch.counts.device != self.device):
            raise ValueError("native routing batch requires xy [B,K,2] and int64 counts [B]")
        if bool(((batch.counts < 0) | (batch.counts > batch.xy.shape[1])).any()):
            raise ValueError(_counts_failure(batch))
        _, tower_columns, _, _ = self._indices(len(batch.xy), batch.xy.shape[1])
        valid = tower_columns[None, :] < batch.counts[:, None]
        if not bool(torch.isfinite(torch.where(valid[..., None], batch.xy, 0)).all()):
            raise ValueError("active routing towers must be finite")
        blocks = []
        for begin in range(0, len(batch.xy), self.config.evaluation_batch_size):
            piece = TowerBatch(batch.xy[begin:begin + self.config.evaluation_batch_size],
                               batch.counts[begin:begin + self.config.evaluation_batch_size])
            objectives, values, near = self.numeric(piece, with_details=False)
            cv = violation_sum(values.T, self.problem.constraints.tower_radius_m,
                               self.problem.constraints.max_span_m)
            indices = near.nonzero().flatten()
            if len(indices):
                routes = piece.take(indices).routes()
                checked = self._reference.evaluate_many(routes, details=False)
                exact = TensorEvaluationBatch.from_records(checked, self.device)
                objectives[indices], values[indices], cv[indices] = exact.objectives, exact.violations, exact.violation
                self.boundary_rechecks += len(indices)
            blocks.append(TensorEvaluationBatch(objectives, values, cv))
        if not blocks:
            return TensorEvaluationBatch.from_records([], self.device, len(self.problem.objective_names))
        return TensorEvaluationBatch(*(torch.cat([getattr(block, name) for block in blocks])
                                       for name in ("objectives", "violations", "violation")))

    def evaluate_many(self, routes, *, details=True):
        if self.problem.checkpoint is not None:
            return self._reference.evaluate_many(routes, details=details)
        results = []
        for begin in range(0, len(routes), self.config.evaluation_batch_size):
            selected = routes[begin:begin + self.config.evaluation_batch_size]
            batch = TowerBatch.from_routes(selected, self.device)
            outputs = [a.cpu().numpy() for a in self.numeric(batch, with_details=details)]
            if details:
                objectives, values, elevations, spans, near = outputs
            else:
                objectives, values, near = outputs
            for i, route in enumerate(selected):
                # Shared closed-cell/threshold semantics win over device round-off.
                if near[i]:
                    self.boundary_rechecks += 1
                    value = self._reference.evaluate(route)
                    results.append(value if details else value.compact())
                else:
                    n = len(route.towers)
                    results.append(RouteEvaluation(objectives[i], dict(zip(VIOLATION_NAMES, values[i])),
                        total_violation(values[i], self.problem.constraints.tower_radius_m, self.problem.constraints.max_span_m),
                        elevations[i, :n + 2] if details else np.empty(0),
                        [dict(zip(("horizontal_m", "length_3d_m", "crossing_3d_m"), row)) for row in spans[i, :n + 1]] if details else [], []))
        return results
