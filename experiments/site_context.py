"""Prepare siting constraints and haul fields from a published scene."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
from typing import Any

import numpy as np

from config.project_config import ModelingConfig
from experiments.constraint_mask import (
    ROAD, LandusePolicy, SiteConstraints, access_policy, compose_hard_mask, parse_max_elevation,
    polygons_from_form, policy_from_form, rasterize_exclusions, soft_cost_mask,
)
from experiments.protected_farmland import access_road_width_m, dilate_mask
from modeling.context import SiteProblemContext
from modeling.haul_field import HaulField


def access_constraint_mask(landuse: np.ndarray, policy: LandusePolicy,
                           feasible: list[list[tuple[float, float]]], farmland: np.ndarray | None) -> np.ndarray:
    """Hard access mask before applying the road-width buffer to permanent farmland."""
    hard = compose_hard_mask(landuse, [], access_policy(policy), feasible)
    if farmland is not None:
        if farmland.shape != hard.shape:
            raise ValueError("farmland mask must match the landuse grid")
        np.logical_or(hard, farmland, out=hard)
    return hard


def access_connector_mask(farmland: np.ndarray | None) -> np.ndarray | None:
    return None if farmland is None else dilate_mask(farmland, access_road_width_m())


def walkable_access_cells(hard: np.ndarray, connector_blocked: np.ndarray | None) -> np.ndarray:
    walkable = hard == 0
    return walkable if connector_blocked is None else walkable & ~connector_blocked


def haul_origin(form: dict[str, Any]) -> tuple[float, float] | None:
    """进货原点。不填就不比较沿路运输长度。"""

    x = form.get("origin_x")
    y = form.get("origin_y")
    if x is None and y is None:
        return None
    if x is None or y is None:
        raise ValueError("进货原点需要同时给出 x 和 y")
    return float(x), float(y)


def _form_snapshot(form: dict[str, Any]) -> dict:
    from experiments.scene_store import DEFAULT_SCENE, read_scene_snapshot
    name = str(form.get("scene_name") or DEFAULT_SCENE)
    snapshot = read_scene_snapshot(name, writable=True)
    expected = form.get("expected_revision")
    if expected and snapshot["metadata"]["data_version"]["scene_revision"] != expected:
        raise ValueError("场景版本已变化，请刷新后重新计算。")
    return snapshot


def _site_constraints(form: dict[str, Any], snapshot: dict) -> SiteConstraints:
    zones = polygons_from_form(form)
    feasible = polygons_from_form(form, "feasible_zones")
    landuse = snapshot["arrays"]["landuse"]
    policy = policy_from_form(form)
    access_mask = access_constraint_mask(landuse, policy, feasible, snapshot["farmland"])
    # Class 3 and drawn exclusions forbid buildings only. Both masks share the burned feasible area.
    hard_mask = access_mask | (landuse == ROAD)
    if zones:
        hard_mask |= rasterize_exclusions(zones, hard_mask.shape) != 0
    soft_mask = soft_cost_mask(landuse, hard_mask, policy)
    return SiteConstraints(building_hard=hard_mask, building_soft=soft_mask, access_hard=access_mask,
                           connector_blocked=access_connector_mask(snapshot["farmland"]),
                           max_elevation_m=parse_max_elevation(form.get("max_elevation_m")),
                           exclusion_zones=tuple(map(tuple, zones)), feasible_zones=tuple(map(tuple, feasible)))


def constrained_problem(form: dict[str, Any], device: Any, modeling: ModelingConfig) -> tuple[SiteProblemContext, dict[str, Any]]:
    snapshot = _form_snapshot(form)
    return _constrained_problem(form, device, modeling, snapshot=snapshot, constraints=_site_constraints(form, snapshot))


def _constrained_problem(form: dict[str, Any], device: Any, modeling: ModelingConfig, *, snapshot: dict,
                         constraints: SiteConstraints) -> tuple[SiteProblemContext, dict[str, Any]]:
    from experiments.scene_store import DEFAULT_SCENE, load_scene
    from modeling.context import require_road_setback_m, require_water_setback_m

    setback = require_road_setback_m(form.get("road_setback_m", modeling.road_setback_m))
    water_setback = require_water_setback_m(form.get("water_setback_m", modeling.water_setback_m))
    problem, metadata = load_scene(
        str(form.get("scene_name") or DEFAULT_SCENE), device, snapshot=snapshot,
        road_setback_m=setback, water_setback_m=water_setback,
        highway_setback_m=require_road_setback_m(form.get("highway_setback_m", modeling.highway_setback_m)),
        constraints=constraints,
    )
    metadata = {
        **metadata,
        "field_policy": str(form.get("field_policy") or "allowed"),
        "mountain_policy": str(form.get("mountain_policy") or "allowed"),
        "field_cost": float(form.get("field_cost", 0.5)),
        "exclusion_zone_count": len(constraints.exclusion_zones),
        "feasible_zone_count": len(constraints.feasible_zones),
        "road_setback_m": setback,
        "water_setback_m": water_setback,
        "highway_setback_m": float(form.get("highway_setback_m", modeling.highway_setback_m)),
        "max_elevation_m": constraints.max_elevation_m,
        "elevation_unit": "m",
        # 场景 DEM 只记录源 CRS 和米制重采样，没有垂直基准。
        "elevation_vertical_datum": None,
    }
    return problem, metadata


def prepare_pose_evaluation(form: dict[str, Any], device: Any, modeling: ModelingConfig,
                            access_elevation_weight: float) -> tuple[SiteProblemContext, HaulField]:
    """Prepare the independent building and access calculations from the same locked snapshot."""
    started = perf_counter()
    snapshot = _form_snapshot(form)
    constraints = _site_constraints(form, snapshot)
    arrays = snapshot["arrays"]
    ready = perf_counter()
    with ThreadPoolExecutor(max_workers=1) as executor:
        field = executor.submit(_field_from_access, arrays["dem"], arrays["road_segments"], arrays["road_segment_kinds"],
                                constraints.access_hard, constraints.connector_blocked, snapshot["metadata"],
                                form, access_elevation_weight)
        problem, _ = _constrained_problem(form, device, modeling, snapshot=snapshot, constraints=constraints)
        building_seconds = perf_counter() - ready
        resolved = field.result()
    logging.getLogger("uvicorn.error").info(
        "pose_objectives scene_build inputs_s=%.3f building_s=%.3f total_s=%.3f scene=%s",
        ready - started, building_seconds, perf_counter() - started, snapshot["metadata"]["scene_id"],
    )
    return problem, resolved


def shared_haul_field(
    problem: SiteProblemContext,
    metadata: dict[str, Any],
    form: dict[str, Any],
    access_elevation_weight: float = 1.0,
) -> HaulField:
    """Use the scene volume so Worker and API can share one compatible field."""

    return _field_from_access(problem.dem, problem.road_segments, problem.road_segment_kinds, problem.obstacle_mask,
                              problem.access_connector_blocked, metadata, form, access_elevation_weight)


def _field_from_access(dem: np.ndarray, segments: np.ndarray, kinds: np.ndarray | None, hard: np.ndarray,
                       connector_blocked: np.ndarray | None, metadata: dict[str, Any], form: dict[str, Any],
                       access_elevation_weight: float) -> HaulField:
    from experiments.haul_field_cache import (
        compatible_haul_field,
        get_or_build_haul_field,
        haul_memory_identity,
        remember_compatible_haul_field,
    )
    origin = haul_origin(form)
    identity = haul_memory_identity(
        metadata["scene_dir"],
        form,
        origin,
        access_elevation_weight,
        uses_landuse=True,
        diagonal=True,
        source_signature=metadata.get("scene_signature"),
    )
    # 只改禁区时道路掩膜不变，同一进程直接复用已校验的距离场，不再读约 2 GB 的磁盘缓存。
    reused = compatible_haul_field(identity)
    if reused is not None:
        return reused
    walkable = walkable_access_cells(hard, connector_blocked)
    result = get_or_build_haul_field(
        metadata["scene_dir"],
        dem,
        walkable,
        segments,
        origin,
        form,
        uses_landuse=True,
        access_elevation_weight=access_elevation_weight,
        connector_blocked=connector_blocked,
        segment_kinds=kinds,
        source_signature=metadata.get("scene_signature"),
    )
    # The disk key already checked this field. Later reports reuse the object, not a copy.
    remember_compatible_haul_field(identity, result.field)
    return result.field
