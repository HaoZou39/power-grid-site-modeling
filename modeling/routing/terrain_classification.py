"""DEM terrain-morphology and 1 m landuse semantic fusion for tower pricing."""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import math

import numpy as np
from numba import get_num_threads, njit
from scipy.ndimage import distance_transform_edt, gaussian_filter, label

from config.project_config import RoutingTerrainClassificationConfig, ValleyRule, load_default_config
from config.routing_engineering import TerrainOptions
from .terrain_profiles import profile_limits, support_rows, valley_rows


def _fill_nonfinite(grid: np.ndarray, valid: np.ndarray) -> np.ndarray:
    if valid.all():
        return grid
    if not valid.any():
        return np.zeros_like(grid)
    indices = distance_transform_edt(~valid, return_distances=False, return_indices=True)
    return grid[tuple(indices)]


def _disk_minima(grid: np.ndarray, radii: list[int]) -> Iterator[np.ndarray]:
    """Exact nearest-edge disk erosion for all valley scales, on finite values or +inf."""
    h, w = grid.shape
    pad_y, pad_x = min(max(radii), h - 1), min(max(radii), w - 1)
    table = [np.pad(grid, ((pad_y, pad_y), (pad_x, pad_x)), mode="edge")]
    # Level k stores the minimum of 2**k consecutive columns. Prefer the first pixel on ties.
    step = 1
    while step <= pad_x:
        last = table[-1]
        table.append(np.minimum(last[:, step:], last[:, :-step]))
        step *= 2

    chord = np.empty_like(grid)
    for radius in radii:
        out = np.full_like(grid, np.inf)
        for dy in range(-radius, radius + 1):
            dx = min(pad_x, math.isqrt(radius * radius - dy * dy))
            length = 2 * dx + 1
            level = length.bit_length() - 1
            start = pad_y + min(pad_y, max(-pad_y, dy))
            band = table[level][start:start + h]
            left = pad_x - dx
            right = left + length - (1 << level)
            np.minimum(band[:, right:right + w], band[:, left:left + w], out=chord)
            np.minimum(chord, out, out=out)
        yield out


def _bilinear_weights(length: int, stride: float, coarse_length: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    coords = np.clip(np.arange(length, dtype=np.float64) / stride, 0.0, max(0, coarse_length - 1))
    i0 = np.floor(coords).astype(np.intp)
    i1 = np.minimum(i0 + 1, max(0, coarse_length - 1))
    frac = (coords - i0).astype(np.float32)
    return i0, i1, frac


@njit(inline="always")
def _bilinear_pixel(grid, rows, cols, y, x):
    y0, y1, fy = rows[0][y], rows[1][y], rows[2][y]
    x0, x1, fx = cols[0][x], cols[1][x], cols[2][x]
    # Keep each operation float32, in the same order as the NumPy array expressions.
    wx, wy = np.float32(1) - fx, np.float32(1) - fy
    top = grid[y0, x0] * wx + grid[y0, x1] * fx
    bottom = grid[y1, x0] * wx + grid[y1, x1] * fx
    return top * wy + bottom * fy


@njit(nogil=True)
def _fuse_rows(start, stop, terrain, dem, landuse, slopes, ratios, reliefs, cy, cx, vy, vx,
               core, natural, non_natural, foothill_ratio, foothill_relief,
               valley_mask, valley_slope, valley_relief, supported):
    for y in range(start, stop):
        for x in range(dem.shape[1]):
            if not np.isfinite(dem[y, x]):
                terrain[y, x] = 2
                continue
            land = landuse[y, x]
            if land == 5:
                terrain[y, x] = 0
                continue
            ratio = _bilinear_pixel(ratios, vy, vx, y, x)
            cutoff = np.float32(1) if land == 4 else foothill_ratio
            slope = _bilinear_pixel(slopes, cy, cx, y, x)
            if ratio >= cutoff and (supported.size == 0 or slope >= core
                                    or _bilinear_pixel(supported, vy, vx, y, x) >= cutoff):
                if (valley_mask.size == 0 or _bilinear_pixel(valley_mask, vy, vx, y, x) < .5
                        or slope > valley_slope or _bilinear_pixel(reliefs, vy, vx, y, x) > valley_relief):
                    terrain[y, x] = 1
                    continue
            if land == 4:
                terrain[y, x] = slope >= natural and (
                    slope >= core or _bilinear_pixel(reliefs, vy, vx, y, x) >= foothill_relief
                )
            else:
                terrain[y, x] = slope >= non_natural


def _kernel_grid(grid: np.ndarray) -> np.ndarray:
    # Numba requires native byte order and cannot read float16 arrays.
    dtype = np.float32 if grid.dtype.type is np.float16 else grid.dtype.type
    return np.asarray(grid, dtype=dtype)


def _fuse_terrain(dem: np.ndarray, landuse: np.ndarray, *args) -> np.ndarray:
    # A GIL-free serial kernel on disjoint rows keeps first-call compilation short.
    out = np.empty(dem.shape, dtype=np.uint8)
    inputs = (out, _kernel_grid(dem), _kernel_grid(landuse), *args)
    _run_rows(_fuse_rows, len(dem), *inputs)
    return out


def _run_rows(kernel, height, *inputs):
    workers = min(get_num_threads(), load_default_config().routing.cpu_threads, height)
    if workers == 1:
        kernel(0, height, *inputs)
        return
    rows = math.ceil(height / workers)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        tasks = [pool.submit(kernel, y, min(y + rows, height), *inputs) for y in range(0, height, rows)]
        for task in tasks:
            task.result()


@dataclass(frozen=True)
class TerrainFeatures:
    step: int
    valley_step: float
    slope: np.ndarray
    ratio: np.ndarray
    relief: np.ndarray
    heights: np.ndarray | None = None

    @property
    def nbytes(self) -> int:
        return sum(a.nbytes for a in (self.slope, self.ratio, self.relief, self.heights) if a is not None)


def _opposing_rise(heights: np.ndarray, distance: float) -> np.ndarray:
    """Best lower side of an opposing pair. No extrapolation beyond the scene."""
    axial = max(1, round(distance))
    diagonal = max(1, round(distance / math.sqrt(2)))
    h, w = heights.shape
    best = np.full_like(heights, -np.inf)
    for dy, dx in ((0, axial), (axial, 0), (diagonal, diagonal), (diagonal, -diagonal)):
        if 2 * dy >= h or 2 * abs(dx) >= w:
            continue
        y, x = dy, abs(dx)
        left = heights[:h - 2*y, x - dx:w - x - dx]
        right = heights[2*y:, x + dx:w - x + dx]
        center = best[y:h - y, x:w - x]
        np.fmax(center, np.minimum(left, right), out=center)
    return (best - heights).astype(np.float32)


def _valley_mask(features: TerrainFeatures, rule: ValleyRule, probe_m, count) -> np.ndarray:
    heights = features.heights
    if heights is None:
        raise ValueError("valley recognition requires terrain heights")
    stride = int(features.valley_step / features.step)
    gentle = (np.isfinite(heights) & (features.relief <= rule.max_relief_m)
              & (features.slope[::stride, ::stride] <= rule.max_slope_deg))
    regions, _ = label(gentle)
    large = np.bincount(regions.ravel()) * features.valley_step**2 >= rule.min_area_m2
    large[0] = False
    if count is None:
        rise = _opposing_rise(heights, probe_m / features.valley_step)
        return (large[regions] & (rise >= rule.min_rise_m)).astype(np.uint8)
    mask = np.zeros(heights.shape, dtype=np.uint8)
    _run_rows(valley_rows, len(mask), heights, large[regions], count, rule.min_rise_m, rule.max_relief_m, mask)
    return mask


def classify_dem_semantic_terrain(
    dem: np.ndarray,
    landuse: np.ndarray,
    mountain_slope_deg: float,
    config: RoutingTerrainClassificationConfig | None = None,
    *, options: TerrainOptions | None = None,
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
    features = prepare_terrain_features(dem_arr, cfg)
    return classify_terrain_features(dem_arr, lu_arr, mountain_slope_deg, cfg, features, options)


def prepare_terrain_features(dem_arr: np.ndarray, cfg: RoutingTerrainClassificationConfig) -> TerrainFeatures | None:
    """Coarse DEM-only grids. Never retain the full-resolution scene in the feature cache."""
    height, width = dem_arr.shape
    if min(height, width) < 2:
        return None

    step = cfg.coarse_step_m
    if min(height // step, width // step) < 2:
        step = 1
    dem_c = np.asarray(dem_arr[::step, ::step], dtype=np.float64)
    valid_c = np.isfinite(dem_c)
    if not valid_c.any():
        return None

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
    radii = [max(1, round(radius / eff_step_v)) for radius, _ in sorted_scales]
    for scale_index, valley in enumerate(_disk_minima(dem_v_for_min, radii)):
        r_px = radii[scale_index]
        relief_thresh_m = sorted_scales[scale_index][1]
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

    heights = np.where(valid_c[::stride_v, ::stride_v], dem_v, np.nan)
    for grid in (macro_slope_c, elev_ratio_v, local_relief_v, heights):
        grid.flags.writeable = False
    return TerrainFeatures(step, eff_step_v, macro_slope_c, elev_ratio_v, local_relief_v, heights)


def classify_terrain_features(dem: np.ndarray, landuse: np.ndarray, mountain_slope_deg: float,
                              cfg: RoutingTerrainClassificationConfig, features: TerrainFeatures | None,
                              options: TerrainOptions | None = None) -> np.ndarray:
    if features is None:
        return np.full(dem.shape, 2, dtype=np.uint8)
    height, width = dem.shape
    cy = _bilinear_weights(height, features.step, features.slope.shape[0])
    cx = _bilinear_weights(width, features.step, features.slope.shape[1])
    vy = _bilinear_weights(height, features.valley_step, features.ratio.shape[0])
    vx = _bilinear_weights(width, features.valley_step, features.ratio.shape[1])
    ratio = features.ratio
    if options is not None and options.relief_factor != 1:
        # max(near, far/factor) == max(near, max(near, far)/factor) for factor >= 1.
        near = features.relief / min(cfg.valley_scales_m, key=lambda pair: pair[0])[1]
        ratio = np.maximum(near, ratio / options.relief_factor)
        ratio.flags.writeable = False
    core = float(mountain_slope_deg)
    count = None
    supported = np.empty((0, 0), dtype=np.float32)
    if options is not None and options.method == "slope_support":
        if features.heights is None:
            raise ValueError("slope support requires terrain heights")
        count, limits, grade = profile_limits(cfg.valley_scales_m, features.valley_step, options.relief_factor, core)
        supported = np.empty_like(ratio)
        _run_rows(support_rows, len(ratio), features.heights, ratio, count, limits, grade,
                  cfg.foothill_local_relief_m, supported)
        # A nearby steep flank can support a bench between the sampled downhill rays.
        stride = int(features.valley_step / features.step)
        slopes = features.slope[::stride, ::stride]
        radius = max(1, round(min(r for r, _ in cfg.valley_scales_m) / features.valley_step))
        local = np.where(np.isfinite(features.heights), -slopes, np.inf)
        flank = -next(_disk_minima(local, [radius]))
        bench = (features.relief >= cfg.foothill_local_relief_m) & (flank >= core)
        supported[bench] = ratio[bench]
    rule = cfg.valley_rules[options.valley_strength] if options and options.valley_strength != "off" else None
    valley_mask = (_valley_mask(features, rule, cfg.valley_probe_m, count)
                   if rule else np.empty((0, 0), dtype=np.uint8))
    return _fuse_terrain(
        dem, landuse, features.slope, ratio, features.relief, cy, cx, vy, vx,
        np.float32(core), np.float32(max(0., core - cfg.natural_slope_offset_deg)),
        np.float32(core + cfg.non_natural_slope_offset_deg),
        np.float32(cfg.foothill_relief_ratio), np.float32(cfg.foothill_local_relief_m),
        valley_mask, np.float32(rule.max_slope_deg if rule else 0), np.float32(rule.max_relief_m if rule else 0), supported,
    )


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
