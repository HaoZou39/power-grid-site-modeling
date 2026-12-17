"""Read-only routing context assembled from prepared metric products."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
import math
from typing import Literal, Sequence

import numpy as np
from shapely.geometry import Polygon

from config.project_config import TowerPricing, load_default_config
from config.routing_engineering import TerrainOptions
from .icing import IcingProfile, SceneIcingCosts
from .geometry import slope_degrees
from .terrain_classification import classify_dem_semantic_terrain
from modeling.road_control import highway_building_buffer, rasterize_osm_centerlines, road_building_buffer
from .building_clearance import BuildingIndex, LanduseCellIndex
from .clearance import center_distance, covered_zone_mask
from .line_crossings import LineCrossingIndex
from .types import RoutingConstraints, RoutingFrame, routing_objective_names
from .zone_index import RouteZoneIndex


def readonly(array: np.ndarray) -> np.ndarray:
    view = np.asarray(array).view()
    view.flags.writeable = False
    return view


def mask_distance(mask: np.ndarray) -> np.ndarray | None:
    return readonly(center_distance(mask)) if mask.any() else None


def tower_clearance(problem: RoutingProblem) -> np.ndarray | None:
    """Distance to the nearest cell that is tower-blocked or lacks DEM; None when neither exists."""
    fields = [field for field in (problem.blocked_distance, problem.missing_distance) if field is not None]
    return fields[0] if len(fields) == 1 else (np.minimum(*fields) if fields else None)


def polygons(rings: Sequence) -> tuple[Polygon, ...]:
    result = []
    for ring in rings:
        points = np.asarray(ring, dtype=np.float64)
        if points.ndim != 2 or points.shape[1] != 2 or len(points) < 3 or not np.isfinite(points).all():
            raise ValueError("region must contain at least three finite [x, y] points")
        polygon = Polygon(points)
        if not polygon.is_valid or polygon.area <= 0:
            raise ValueError("region must be a valid polygon with positive area")
        result.append(polygon)
    return tuple(result)


@dataclass(frozen=True)
class RoutingProblem:
    dem: np.ndarray
    landuse: np.ndarray
    road_control: np.ndarray
    tower_blocked: np.ndarray
    crossing_mask: np.ndarray
    # 像元中心到最近不可立塔 / 缺高程像元中心的距离（格），float32；掩膜为空时为 None。
    blocked_distance: np.ndarray | None
    missing_distance: np.ndarray | None
    start: np.ndarray
    end: np.ndarray
    frame: RoutingFrame
    constraints: RoutingConstraints
    no_tower_zones: tuple[Polygon, ...]
    no_cross_zones: tuple[Polygon, ...]
    existing_lines: tuple = ()
    existing_line_mask: np.ndarray | None = None
    existing_line_distance: np.ndarray | None = None
    existing_line_buffer_m: float = 0.0
    building_clearance_target_m: float | None = None
    cached_buildings: BuildingIndex | None = field(default=None, repr=False, compare=False)
    building_clearance_filter_m: float | None = None
    existing_line_sources: tuple = ()
    building_cluster_zones: tuple[Polygon, ...] = ()
    building_cluster_ids: tuple[str, ...] = ()
    highrise_clearance_m: float = 0.
    engineering_rules_version: int | None = None
    terrain_classification_mode: Literal["disk_max_slope", "dem_semantic_fusion"] = "disk_max_slope"

    tower_pricing: TowerPricing = load_default_config().routing_tower_pricing

    icing_profile: IcingProfile | None = None
    checkpoint: tuple[np.ndarray, np.ndarray] | None = None
    start_heading: np.ndarray | None = None
    end_heading: np.ndarray | None = None
    # Only a checkpoint segment has a priced endpoint (straight, turn), in 万元.
    start_tower_prices: tuple[float, float] | None = None
    end_tower_prices: tuple[float, float] | None = None
    terrain_options: TerrainOptions | None = None
    _cached_pricing_terrain: tuple | None = field(default=None, repr=False, compare=False)

    @property
    def icing_price_limit_m(self):
        return math.inf if self.icing_profile is not None else self.tower_pricing.icing_elevation_m

    @cached_property
    def icing_costs(self):
        if self.icing_profile is None or self.icing_profile.cost_multipliers is None:
            return None
        return SceneIcingCosts(self.frame, self.icing_profile)

    @property
    def pricing_terrain(self):
        """Plain (0), mountain (1), or unknown (2) according to terrain_classification_mode."""
        key_slope = float(self.tower_pricing.mountain_slope_deg)
        key = (self.terrain_classification_mode, key_slope, self.terrain_options)
        cached = self._cached_pricing_terrain
        if (cached is not None and cached[0] is self.dem and cached[1] is self.landuse
                and cached[2] == key):
            return cached[3]
        fusion = self.terrain_classification_mode == "dem_semantic_fusion"
        terrain = (classify_dem_semantic_terrain(self.dem, self.landuse, key_slope, options=self.terrain_options)
                   if fusion else np.empty(self.dem.shape, dtype=np.uint8))
        # A missing neighbor outside the disk can invalidate a slope inside it.
        if min(terrain.shape) < 2:
            terrain.fill(2)
        elif not fusion or self.missing_distance is not None:
            for start in range(0, len(terrain), 256):
                stop = min(start + 256, len(terrain))
                top = max(0, start - 1)
                slopes = slope_degrees(self.dem[top:stop + 1])[start - top:stop - top]
                valid = np.isfinite(slopes) & np.isfinite(self.dem[start:stop])
                if fusion:
                    terrain[start:stop][~valid] = 2
                else:
                    terrain[start:stop] = np.where(valid, slopes >= key_slope, 2)
        terrain = readonly(terrain)
        object.__setattr__(self, "_cached_pricing_terrain",
                           (self.dem, self.landuse, key, terrain))
        return terrain

    def __post_init__(self):
        if self.terrain_classification_mode not in ("disk_max_slope", "dem_semantic_fusion"):
            raise ValueError(f"unsupported terrain_classification_mode: {self.terrain_classification_mode!r}")
        if self.terrain_options is not None and (not isinstance(self.terrain_options, TerrainOptions)
                                                 or self.terrain_classification_mode != "dem_semantic_fusion"):
            raise ValueError("terrain_options require DEM fusion and valid terrain settings")
        if not math.isfinite(self.highrise_clearance_m) or self.highrise_clearance_m < 0:
            raise ValueError("楼群中心线退距必须为非负有限米数。")
        if self.building_cluster_ids and len(self.building_cluster_ids) != len(self.building_cluster_zones):
            raise ValueError("楼群编号与已确认的区域不匹配。")
        if self.building_clearance_target_m is not None and self.building_clearance_filter_m is not None:
            raise ValueError("building clearance modes are mutually exclusive")
        target = self.clearance_distance
        if target is not None and (isinstance(target, bool) or not math.isfinite(target) or target <= 0):
            raise ValueError("building clearance distance must be positive and finite")
        if self.checkpoint is not None:
            if len(self.checkpoint) != 2:
                raise ValueError("checkpoint must be an ordered pair (entry, exit)")
            entry = self.frame.validate_point(self.checkpoint[0])
            exit_ = self.frame.validate_point(self.checkpoint[1])
            if np.array_equal(entry, exit_):
                raise ValueError("checkpoint towers must be distinct")
            if any(np.array_equal(p, q) for p in (entry, exit_) for q in (self.start, self.end)):
                raise ValueError("checkpoint towers must differ from start and end")
        for name in ("start_heading", "end_heading"):
            heading = getattr(self, name)
            if heading is not None:
                vec = np.asarray(heading, dtype=np.float64)
                if vec.shape != (2,) or not np.isfinite(vec).all() or abs(float(np.linalg.norm(vec)) - 1.0) > 1e-6:
                    raise ValueError(f"{name} must be a finite unit 2D vector")

    @property
    def clearance_distance(self):
        return self.building_clearance_filter_m if self.building_clearance_filter_m is not None else self.building_clearance_target_m

    @property
    def objective_names(self):
        return routing_objective_names(self.building_clearance_target_m, self.existing_lines)

    @cached_property
    def line_crossings(self):
        return LineCrossingIndex(self.existing_lines) if self.existing_lines else None

    @cached_property
    def check_parallel_lines(self):
        return bool(self.existing_lines) and self.constraints.parallel_line_clearance_m > 0

    @cached_property
    def span_exclusion_bounds(self):
        raw = self.manual_span_zones if self.highrise_clearance_m else self.no_cross_zones
        bounds = np.array([zone.bounds for zone in raw], dtype=np.float64).reshape(-1, 4)
        if self.highrise_clearance_m and self.building_cluster_zones:
            boxes = np.asarray([p.bounds for p in self.building_cluster_zones])
            bounds = np.concatenate((bounds, np.column_stack((
                np.nextafter(boxes[:, :2] - self.highrise_clearance_m, -np.inf),
                np.nextafter(boxes[:, 2:] + self.highrise_clearance_m, np.inf)))))
        if self.check_parallel_lines:
            blocks = self.line_crossings.blocks
            gap = self.constraints.parallel_line_clearance_m
            expanded = np.column_stack((np.nextafter(blocks[:, :2] - gap, -np.inf),
                                        np.nextafter(blocks[:, 2:] + gap, np.inf)))
            bounds = np.concatenate((bounds, expanded))
        return bounds

    def span_hit(self, start, end):
        if self.no_cross_zones and self.zone_index.span_hit(start, end):
            return True
        return self.check_parallel_lines and math.isfinite(self.line_crossings.parallel_conflict(start, end, self.constraints)[0])

    def span_hits(self, starts, ends):
        hits = self.zone_index.span_hits(starts, ends)
        if self.check_parallel_lines:
            hits |= self.line_crossings.parallel_hits(starts, ends, self.constraints)
        return hits

    @cached_property
    def manual_span_zones(self):
        if not self.building_cluster_zones:
            return self.no_cross_zones
        # Remove exactly one copy per confirmed cluster: a hand-drawn copy still applies.
        from collections import Counter
        remaining = Counter(self.building_cluster_zones)
        zones = []
        for zone in self.no_cross_zones:
            if remaining[zone]:
                remaining[zone] -= 1
            else:
                zones.append(zone)
        return tuple(zones)

    @cached_property
    def span_guidance_zones(self):
        if not self.highrise_clearance_m or not self.building_cluster_zones:
            return self.no_cross_zones
        return self.manual_span_zones + tuple(zone.buffer(self.highrise_clearance_m) for zone in self.building_cluster_zones)

    @cached_property
    def zone_index(self):
        return RouteZoneIndex(self.no_tower_zones, self.existing_lines,
                              self.manual_span_zones if self.highrise_clearance_m else self.no_cross_zones,
                              clearance_zones=self.building_cluster_zones, clearance_m=self.highrise_clearance_m)

    @cached_property
    def building_cluster_index(self):
        return RouteZoneIndex(self.building_cluster_zones, (), self.building_cluster_zones,
                              clearance_zones=self.building_cluster_zones, clearance_m=self.highrise_clearance_m)

    @cached_property
    def tower_zone_distance(self):
        if self.no_tower_zones:
            return mask_distance(covered_zone_mask(self.no_tower_zones, self.dem.shape))
        return None

    @cached_property
    def span_zone_distance(self):
        if not self.no_cross_zones:
            return None
        if self.no_cross_zones == self.no_tower_zones or set(self.no_cross_zones) == set(self.no_tower_zones):
            return self.tower_zone_distance
        return mask_distance(covered_zone_mask(self.no_cross_zones, self.dem.shape))

    @cached_property
    def water_query(self):
        """Packed water cells and the task setback for compiled CPU and device queries."""
        setback = self.constraints.water_setback_m
        if setback == 0:
            return None
        index = LanduseCellIndex(self.landuse, 5)
        if index.empty:
            return None
        return index.words, index.occupied, index.tile_distance, setback

    @property
    def building_index(self):
        return self.report_building_index if self.clearance_distance is not None else None

    @cached_property
    def report_building_index(self):
        if self.cached_buildings is not None and self.cached_buildings.landuse is self.landuse:
            return self.cached_buildings
        return BuildingIndex(self.landuse)


def needs_exact_tower(problem: RoutingProblem) -> bool:
    """Polygons and existing centerlines stay on the exact tower check."""
    return bool(problem.no_tower_zones or problem.existing_lines)


def build_routing_problem(
    dem: np.ndarray,
    landuse: np.ndarray,
    road_segments: np.ndarray,
    road_kinds: np.ndarray,
    protected_farmland: np.ndarray | None,
    start: Sequence[float],
    end: Sequence[float],
    frame: RoutingFrame,
    constraints: RoutingConstraints,
    *,
    no_tower_zones: Sequence = (),
    no_cross_zones: Sequence = (),
    building_clearance_target_m: float | None = None,
    building_clearance_filter_m: float | None = None,
    terrain_options: TerrainOptions | None = None,
    tower_pricing: TowerPricing = load_default_config().routing_tower_pricing,
    terrain_classification_mode: Literal["disk_max_slope", "dem_semantic_fusion"] = "disk_max_slope",
) -> RoutingProblem:
    shape = (frame.height, frame.width)
    if dem.shape != shape or landuse.shape != shape:
        raise ValueError("DEM, landuse and routing frame must share one 1 m shape")
    if not np.issubdtype(dem.dtype, np.number) or np.iscomplexobj(dem):
        raise ValueError("DEM must be a real numeric matrix")
    if not np.issubdtype(landuse.dtype, np.integer) or landuse.min() < 0 or landuse.max() > 5:
        raise ValueError("landuse must contain integer class IDs 0 through 5")
    segments, kinds = np.asarray(road_segments), np.asarray(road_kinds)
    if segments.ndim != 2 or segments.shape[1] != 4 or not np.isfinite(segments).all():
        raise ValueError("road_segments must be finite [S, 4]")
    if kinds.shape != (len(segments),) or not np.issubdtype(kinds.dtype, np.integer) or not np.isin(kinds, [0, 1, 2, 3]).all():
        raise ValueError("road kinds must be one integer 0..3 for each segment")
    if protected_farmland is None:
        farmland = np.zeros(shape, dtype=bool)
    else:
        farmland = np.asarray(protected_farmland)
        if farmland.shape != shape or farmland.dtype != np.bool_:
            raise ValueError("protected farmland must be a boolean matrix matching DEM")
    start_point, end_point = frame.validate_point(start), frame.validate_point(end)
    if np.array_equal(start_point, end_point):
        raise ValueError("start and end connection points must be different")
    road = road_building_buffer(landuse, rasterize_osm_centerlines(segments[kinds == 0], shape), constraints.road_setback_m)
    road |= highway_building_buffer(segments, kinds, shape, constraints.highway_setback_m)
    crossing = (landuse == 2) | (landuse == 5) | road
    blocked = crossing | farmland
    return RoutingProblem(
        readonly(dem), readonly(landuse), readonly(road), readonly(blocked), readonly(crossing),
        mask_distance(blocked), mask_distance(~np.isfinite(dem)),
        readonly(start_point.copy()), readonly(end_point.copy()), frame, constraints,
        polygons(no_tower_zones), polygons(no_cross_zones), building_clearance_target_m=building_clearance_target_m,
        building_clearance_filter_m=building_clearance_filter_m, tower_pricing=tower_pricing,
        terrain_classification_mode=terrain_classification_mode, terrain_options=terrain_options,
    )
