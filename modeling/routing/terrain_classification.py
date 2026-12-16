"""DEM terrain-morphology and 1 m landuse semantic fusion for tower pricing."""

from __future__ import annotations

import math

import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter, minimum_filter

from config.project_config import RoutingTerrainClassificationConfig, load_default_config


def _fill_nonfinite(grid: np.ndarray, valid: np.ndarray) -> np.ndarray:
    if valid.all():
        return grid
    if not valid.any():
        return np.zeros_like(grid)
    indices = distance_transform_edt(~valid, return_distances=False, return_indices=True)
    return grid[tuple(indices)]


def _bilinear_weights(length: int, stride: float, coarse_length: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    coords = np.clip(np.arange(length, dtype=np.float64) / stride, 0.0, max(0, coarse_length - 1))
    i0 = np.floor(coords).astype(np.intp)
    i1 = np.minimum(i0 + 1, max(0, coarse_length - 1))
    frac = (coords - i0).astype(np.float32)
    return i0, i1, frac


def _bilinear_chunk(
    grid: np.ndarray,
    ry0: np.ndarray,
    ry1: np.ndarray,
    fy: np.ndarray,
    cx0: np.ndarray,
    cx1: np.ndarray,
    fx: np.ndarray,
) -> np.ndarray:
    top = grid[ry0][:, cx0] * (1.0 - fx) + grid[ry0][:, cx1] * fx
    bottom = grid[ry1][:, cx0] * (1.0 - fx) + grid[ry1][:, cx1] * fx
    return (top * (1.0 - fy)[:, None] + bottom * fy[:, None]).astype(np.float32, copy=False)


def classify_dem_semantic_terrain(
    dem: np.ndarray,
    landuse: np.ndarray,
    mountain_slope_deg: float,
    config: RoutingTerrainClassificationConfig | None = None,
) -> np.ndarray:
    """Classify each 1 m cell into plain (0), mountain (1), or unknown (2).

    Combines coarse valid-normalized DEM smoothing, multi-scale valley-floor
    relative relief (preserving broad ridges, summit plateaus, and high-altitude
    terraces), and 1 m landuse boundary refinement in the foothill transition.
    """
    dem_arr = np.asarray(dem)
    lu_arr = np.asarray(landuse)
    if dem_arr.ndim != 2 or lu_arr.shape != dem_arr.shape:
        raise ValueError("dem and landuse must be 2D arrays with matching shapes")
    if not math.isfinite(mountain_slope_deg) or not 0.0 <= mountain_slope_deg <= 90.0:
        raise ValueError("mountain_slope_deg must be in [0, 90]")

    cfg = load_default_config().routing_terrain_classification if config is None else config
    height, width = dem_arr.shape
    terrain = np.full((height, width), 2, dtype=np.uint8)
    if min(height, width) < 2:
        return terrain

    step = cfg.coarse_step_m
    if min(height // step, width // step) < 2:
        step = 1
    dem_c = np.asarray(dem_arr[::step, ::step], dtype=np.float64)
    valid_c = np.isfinite(dem_c)
    if not valid_c.any():
        return terrain

    sigma_c = cfg.smooth_sigma_m / step
    weights_c = gaussian_filter(valid_c.astype(np.float64), sigma=sigma_c, mode="nearest")
    num_c = gaussian_filter(np.where(valid_c, dem_c, 0.0), sigma=sigma_c, mode="nearest")
    smooth_valid_c = weights_c > 1e-6
    dem_smooth_c = np.where(smooth_valid_c, num_c / np.maximum(weights_c, 1e-6), np.nan)
    filled_c = _fill_nonfinite(dem_smooth_c, smooth_valid_c)
    gy, gx = np.gradient(filled_c, float(step))
    macro_slope_c = np.degrees(np.arctan(np.hypot(gx, gy)))
    macro_slope_c = _fill_nonfinite(macro_slope_c, smooth_valid_c).astype(np.float32)

    stride_v = max(1, round(cfg.valley_step_m / step))
    eff_step_v = float(step * stride_v)
    dem_v = dem_smooth_c[::stride_v, ::stride_v]
    valid_v = np.isfinite(dem_v)
    dem_v_for_min = np.where(valid_v, dem_v, np.inf)
    elev_ratio_v = np.zeros_like(dem_v, dtype=np.float64)
    local_relief_v = np.zeros_like(dem_v, dtype=np.float64)
    sorted_scales = sorted(cfg.valley_scales_m, key=lambda item: item[0])
    for scale_index, (radius_m, relief_thresh_m) in enumerate(sorted_scales):
        r_px = max(1, int(round(radius_m / eff_step_v)))
        yy, xx = np.ogrid[-r_px:r_px + 1, -r_px:r_px + 1]
        footprint = (xx * xx + yy * yy) <= r_px * r_px
        valley = minimum_filter(dem_v_for_min, footprint=footprint, mode="nearest")
        valley_valid = np.isfinite(valley)
        sigma_v = max(1.0, r_px / 3.0)
        vw = gaussian_filter(valley_valid.astype(np.float64), sigma=sigma_v, mode="nearest")
        vnum = gaussian_filter(np.where(valley_valid, valley, 0.0), sigma=sigma_v, mode="nearest")
        valley_s = np.where(vw > 1e-6, vnum / np.maximum(vw, 1e-6), np.nan)
        rel = np.where(valid_v & np.isfinite(valley_s), np.maximum(0.0, dem_v - valley_s), 0.0)
        if scale_index == 0:
            local_relief_v = rel
        elev_ratio_v = np.maximum(elev_ratio_v, rel / float(relief_thresh_m))

    elev_ratio_v = _fill_nonfinite(elev_ratio_v, valid_v).astype(np.float32)
    local_relief_v = _fill_nonfinite(local_relief_v, valid_v).astype(np.float32)

    cy0, cy1, cfy = _bilinear_weights(height, float(step), dem_c.shape[0])
    cx0, cx1, cfx = _bilinear_weights(width, float(step), dem_c.shape[1])
    vy0, vy1, vfy = _bilinear_weights(height, eff_step_v, dem_v.shape[0])
    vx0, vx1, vfx = _bilinear_weights(width, eff_step_v, dem_v.shape[1])

    core_slope = float(mountain_slope_deg)
    natural_slope = max(0.0, core_slope - cfg.natural_slope_offset_deg)
    non_natural_slope = core_slope + cfg.non_natural_slope_offset_deg
    foothill_ratio = float(cfg.foothill_relief_ratio)
    foothill_relief = float(cfg.foothill_local_relief_m)

    for start in range(0, height, 512):
        stop = min(start + 512, height)
        slope = _bilinear_chunk(macro_slope_c, cy0[start:stop], cy1[start:stop], cfy[start:stop], cx0, cx1, cfx)
        ratio = _bilinear_chunk(elev_ratio_v, vy0[start:stop], vy1[start:stop], vfy[start:stop], vx0, vx1, vfx)
        relief = _bilinear_chunk(local_relief_v, vy0[start:stop], vy1[start:stop], vfy[start:stop], vx0, vx1, vfx)
        lu = lu_arr[start:stop]
        is_water = lu == 5
        is_natural = lu == 4
        mountain = (
            (ratio >= foothill_ratio)
            | (is_natural & (ratio >= 1.0))
            | (is_natural & (slope >= natural_slope) & ((slope >= core_slope) | (relief >= foothill_relief)))
            | ((~is_natural) & (slope >= non_natural_slope))
        )
        mountain &= ~is_water
        valid_dem = np.isfinite(dem_arr[start:stop])
        terrain[start:stop] = np.where(valid_dem, mountain.astype(np.uint8), 2)

    return terrain


def point_terrain_classes(pricing_terrain: np.ndarray, points: np.ndarray) -> np.ndarray:
    """Sample tower-center 1 m pricing_terrain classes with boundary clamping."""
    pts = np.asarray(points, dtype=np.float64)
    if len(pts) == 0:
        return np.empty(0, dtype=np.uint8)
    height, width = pricing_terrain.shape
    classes = np.full(len(pts), 2, dtype=np.uint8)
    inside = np.isfinite(pts).all(axis=1) & (pts[:, 0] >= 0.0) & (pts[:, 0] <= width) & (pts[:, 1] >= 0.0) & (pts[:, 1] <= height)
    if inside.any():
        cols = np.clip(np.floor(pts[inside, 0]).astype(np.intp), 0, width - 1)
        rows = np.clip(np.floor(pts[inside, 1]).astype(np.intp), 0, height - 1)
        classes[inside] = pricing_terrain[rows, cols]
    return classes
