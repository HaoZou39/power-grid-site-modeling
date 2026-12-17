"""Tests for DEM-morphology + 1 m semantic terrain classification and pricing parity."""

from dataclasses import replace

import numpy as np
import pytest
import torch

from algorithms.routing.terrain_refinement import TowerTerrainRefiner
from config.project_config import TowerPricing, load_default_config
from config.routing_engineering import SceneTerrainSettings, TerrainOptions
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.terrain_classification import classify_dem_semantic_terrain
from modeling.routing.types import RoutingConstraints, RoutingFrame
from test_routing_context import make_problem
from test_routing_tower_pricing import all_budgets, route


def _synthetic_ridge_scene(size: int = 420):
    """Mountain ridge with a flat summit plateau, steep valley slopes, foothill farmland and water."""
    y, x = np.mgrid[0:size, 0:size].astype(np.float64)
    # Conical/ridge hill centered at (210, 210) with flat top plateau of radius 45 m at 140 m elevation.
    dist = np.hypot(x - 210.0, y - 210.0)
    dem = np.clip(140.0 - np.maximum(0.0, dist - 45.0) * 1.1, 10.0, 140.0)
    landuse = np.full((size, size), 4, dtype=np.int32)  # Natural mountain/forest cover.
    # Foothill farmland along the bottom valley (x < 95).
    landuse[:, :95] = 1
    # High-altitude terrace farmland on the summit side (must stay mountain under E >= foothill_relief_ratio).
    landuse[185:235, 195:245] = 1
    # Water channel on the eastern valley (always flat).
    landuse[:, 340:370] = 5
    return dem, landuse


def test_fusion_fills_summit_plateau_keeps_high_terrace_and_clips_foothill_water():
    dem, landuse = _synthetic_ridge_scene()
    terrain = classify_dem_semantic_terrain(dem, landuse, mountain_slope_deg=15.0)

    # Summit plateau center (flat 0 deg locally, 130 m above valley) -> mountain (1).
    assert terrain[210, 210] == 1
    # High-altitude terrace inside the summit plateau -> preserved as mountain (1).
    assert terrain[210, 220] == 1
    # Valley farmland outside mountain foot (dist > 164 -> x < 46, check x=25).
    assert terrain[210, 25] == 0
    # Water channel -> always flat (0), even near slope edge.
    assert np.all(terrain[:, 340:370] == 0)
    # Flat natural park in valley (x=380, dist=170 -> elev=10 m) -> flat (0).
    assert terrain[210, 395] == 0


def test_nan_does_not_bleed_and_marks_only_nonfinite_dem_cells_unknown():
    dem, landuse = _synthetic_ridge_scene(size=160)
    dem[80, 80] = np.nan
    terrain = classify_dem_semantic_terrain(dem, landuse, mountain_slope_deg=15.0)
    assert terrain[80, 80] == 2
    assert np.all(terrain[76:85, 76:85][np.isfinite(dem[76:85, 76:85])] != 2)


def test_pricing_terrain_cache_and_invalidation():
    dem, landuse = _synthetic_ridge_scene(size=96)
    p = make_problem(dem=dem, landuse=landuse, start=(10.5, 10.5), end=(80.5, 10.5))
    t_old = p.pricing_terrain
    p_fusion = replace(p, terrain_classification_mode="dem_semantic_fusion")
    t_new = p_fusion.pricing_terrain
    assert not np.array_equal(t_old, t_new)

    # Reusing start/end preserves cached pricing_terrain.
    p_moved = replace(p_fusion, start=np.array([12.5, 10.5]))
    assert p_moved.pricing_terrain is t_new

    # Changing mountain_slope_deg invalidates the cached pricing_terrain.
    p_steep = replace(p_fusion, tower_pricing=replace(p_fusion.tower_pricing, mountain_slope_deg=35.0))
    assert p_steep.pricing_terrain is not t_new


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_four_backends_parity_center_pixel_and_disk_nan_handling(device):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    dem = np.full((64, 64), 10.0)
    # Steep cliff starting at x >= 24.
    dem[:, 24:] = 10.0 + (np.arange(40) * 1.0)
    dem[12, 46] = np.nan  # Finite center at (40.5, 12.5) with radius=8 has NaN inside disk.
    landuse = np.full((64, 64), 4, dtype=np.int32)
    landuse[:, :24] = 1  # Foothill farmland up to x=24.

    frame = RoutingFrame("EPSG:32651", (1, 0, 221000, 0, -1, 3046000), 64, 64)
    pricing = TowerPricing(
        flat_straight_wan=65.0, flat_turn_wan=110.0,
        mountain_straight_wan=45.0, mountain_turn_wan=65.0,
        steel_pipe_wan=90.0, straight_turn_limit_deg=0.0,
        mountain_slope_deg=15.0, icing_elevation_m=5000.0,
    )
    base = make_problem(dem=dem, landuse=landuse, start=(10.5, 48.5), end=(54.5, 48.5))
    base = replace(
        base,
        frame=frame,
        constraints=RoutingConstraints(100.0, 8.0, 90.0, 0.0, 0.0, water_setback_m=0.0),
        tower_pricing=pricing,
    )

    # Tower at (18.5, 48.5): center is on flat farmland (x=18.5 < 24), but 8 m disk touches x >= 24 slope!
    # Tower at (40.5, 48.5): center & disk are on mountain slope.
    # Tower at (40.5, 12.5): center is finite, disk covers NaN at (46, 12).
    routes = [route((18.5, 48.5)), route((40.5, 48.5)), route((40.5, 12.5)), route()]

    old_rows = all_budgets(base, routes, device)
    assert old_rows[0].tower_costs[0]["terrain"] == "mountain"
    assert old_rows[0].objectives[0] == pricing.mountain_straight_wan

    fusion = replace(base, terrain_classification_mode="dem_semantic_fusion")
    new_rows = all_budgets(fusion, routes, device)
    assert new_rows[0].tower_costs[0]["terrain"] == "flat"
    assert new_rows[0].tower_costs[0]["max_slope_deg"] >= 15.0
    assert new_rows[0].objectives[0] == pricing.flat_straight_wan
    assert new_rows[1].tower_costs[0]["terrain"] == "mountain"
    assert new_rows[1].objectives[0] == pricing.mountain_straight_wan
    assert new_rows[2].violations["invalid_dem_count"] == 1
    assert np.isinf(new_rows[2].objectives[0])


def test_refiner_moves_to_flatter_ridge_bench_without_false_budget_jump():
    # A 10 m wide gentle ridge bench (2 deg slope) inside a larger 30 deg slope with 110 kV prices (flat > mountain).
    size = 128
    y, x = np.mgrid[0:size, 0:size].astype(np.float64)
    dem = 10.0 + np.clip(x - 16.0, 0.0, None) * 0.7
    # Carve a locally flat summit bench on x in [72, 92], y in [48, 80] at high elevation.
    dem[48:80, 72:92] = dem[48:80, 72:73]
    landuse = np.full((size, size), 4, dtype=np.int32)
    landuse[:, :16] = 1
    pricing = TowerPricing(
        flat_straight_wan=65.0, flat_turn_wan=110.0,
        mountain_straight_wan=45.0, mountain_turn_wan=65.0,
        steel_pipe_wan=90.0, straight_turn_limit_deg=0.0,
        mountain_slope_deg=15.0, icing_elevation_m=5000.0,
    )
    frame = RoutingFrame("EPSG:32651", (1, 0, 221000, 0, -1, 3046000), size, size)
    constraints = RoutingConstraints(200.0, 3.0, 90.0, 0.0, 0.0, water_setback_m=0.0)
    base = replace(
        make_problem(dem=dem, landuse=landuse, start=(10.5, 64.5), end=(116.5, 64.5)),
        frame=frame, constraints=constraints, tower_pricing=pricing,
    )
    cfg = replace(load_default_config().routing_result, terrain_step_m=[8.0], terrain_expansion_stages_m=[])
    candidate = route((70.5, 64.5))  # 8 m east is (78.5, 64.5), whose 3 m disk lies wholly on the flat bench [72, 92].

    # Old disk_max_slope classifies the bench as flat (65 > 45), so refiner blocks moving onto it.
    old_refined, old_meta = TowerTerrainRefiner(RouteEvaluator(base), cfg).refine(candidate)
    assert old_meta["moved_towers"] == 0
    np.testing.assert_array_equal(old_refined.towers, candidate.towers)

    # New dem_semantic_fusion preserves the ridge bench as mountain (45 == 45), allowing movement onto flatter bench.
    fusion = replace(base, terrain_classification_mode="dem_semantic_fusion")
    new_refined, new_meta = TowerTerrainRefiner(RouteEvaluator(fusion), cfg).refine(candidate)
    assert new_meta["moved_towers"] == 1
    assert new_meta["max_slope_after_deg"] < new_meta["max_slope_before_deg"]


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_missing_height_outside_disk_invalidates_edge_gradient_on_all_backends(device):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    dem = np.full((100, 100), 10.)
    dem[50, 61] = np.nan
    p = make_problem(dem=dem, landuse=np.zeros_like(dem, dtype=np.int32),
                     start=(5.5, 50.5), end=(95.5, 50.5),
                     constraints=RoutingConstraints(400, 10, 90, 0, 0))
    p = replace(p, terrain_classification_mode="dem_semantic_fusion")
    # Only the first disk needs the missing adjacent sample for a central difference.
    rows = all_budgets(p, [route((x, 50.5)) for x in (50.5, 49.5, 48.5, 47.5)], device)
    assert [r.violations["invalid_dem_count"] for r in rows] == [1, 0, 0, 0]
    assert np.isinf(rows[0].objectives[0])
    assert all(r.is_feasible for r in rows[1:])


@pytest.mark.parametrize("shape", [(1, 7), (8, 1), (11, 18), (30, 23)])
def test_valley_disk_minima_match_scipy_at_edges_and_missing_cells(shape):
    from scipy.ndimage import minimum_filter
    from modeling.routing.terrain_classification import _disk_minima

    values = np.random.default_rng(217).normal(size=shape)
    values[::3, ::2] = np.inf
    values.flat[1:3] = [0., -0.]
    radii = [1, 2, 3, 5, 5, 11, 16]
    for radius, actual in zip(radii, _disk_minima(values, radii), strict=True):
        y, x = np.ogrid[-radius:radius + 1, -radius:radius + 1]
        expected = minimum_filter(values, footprint=x*x + y*y <= radius**2, mode="nearest")
        assert actual.tobytes() == expected.tobytes()


def test_fused_terrain_preserves_float32_thresholds_and_numpy_interpolation():
    from modeling.routing.terrain_classification import (
        TerrainFeatures, _bilinear_weights, classify_terrain_features,
    )

    rng = np.random.default_rng(5)
    shape = (39, 52)
    dem = rng.normal(size=shape).astype(np.float32)
    dem[::11] = np.nan
    landuse = rng.integers(0, 6, size=shape, dtype=np.int32)
    slope = rng.uniform(0, 29, size=(6, 8)).astype(np.float32)
    ratio = rng.uniform(.5, 1.5, size=(2, 3)).astype(np.float32)
    relief = rng.uniform(0, 13, size=(2, 3)).astype(np.float32)

    # Both locations pass only if the Python threshold is compared in float32.
    dem[0, [0, 21]] = 20.
    landuse[0, [0, 21]] = [4, 1]
    slope[0, [0, 3]] = [15., 0.]
    ratio[0, :2] = [.5, 1.125]
    relief[0, 0] = 0.

    def weights(step, grid):
        return tuple(_bilinear_weights(n, step, m) for n, m in zip(shape, grid.shape, strict=True))

    def interpolate(grid, rows, cols):
        y, yy, fy = rows
        x, xx, fx = cols
        top = grid[y][:, x] * (1. - fx) + grid[y][:, xx] * fx
        bottom = grid[yy][:, x] * (1. - fx) + grid[yy][:, xx] * fx
        return top * (1. - fy)[:, None] + bottom * fy[:, None]

    coarse, valley = weights(7, slope), weights(21, ratio)
    s = interpolate(slope, *coarse)
    r = interpolate(ratio, *valley)
    h = interpolate(relief, *valley)
    natural = landuse == 4
    core, fraction, height = 15. + 1.e-8, 1.125 + 1.e-8, 7.31
    cfg = replace(load_default_config().routing_terrain_classification,
                  coarse_step_m=7, valley_step_m=21, foothill_relief_ratio=fraction, foothill_local_relief_m=height)
    low = max(0., core - cfg.natural_slope_offset_deg)
    high = core + cfg.non_natural_slope_offset_deg
    expected = ((r >= fraction) | (natural & (r >= 1.)) |
                (natural & (s >= low) & ((s >= core) | (h >= height))) | (~natural & (s >= high)))
    expected = np.where(np.isfinite(dem), expected & (landuse != 5), 2).astype(np.uint8)
    assert expected[0, 0] == expected[0, 21] == 1
    features = TerrainFeatures(7, 21., slope, ratio, relief)
    actual = classify_terrain_features(dem, landuse, core, cfg, features)
    np.testing.assert_array_equal(actual, expected)


@pytest.mark.parametrize("dem_dtype,land_dtype", [(">f4", ">i4"), ("f2", "u1"), ("f4", "f2")])
def test_fusion_preserves_half_precision_and_non_native_input_grids(dem_dtype, land_dtype):
    dem = np.broadcast_to(np.arange(64) * .5, (32, 64)).astype(dem_dtype)
    dem[3, 7] = np.nan
    landuse = np.full(dem.shape, 4, dtype=land_dtype)
    landuse[:, -8:] = 5
    expected = classify_dem_semantic_terrain(dem.astype(np.float32), landuse.astype(np.int32), 15.)
    assert set(np.unique(expected)) == {0, 1, 2}
    np.testing.assert_array_equal(classify_dem_semantic_terrain(dem, landuse, 15.), expected)


def test_relief_factor_weakens_only_distant_scales_and_off_preserves_original():
    from config.routing_engineering import TerrainOptions
    from modeling.routing.terrain_classification import TerrainFeatures, classify_terrain_features

    cfg = load_default_config().routing_terrain_classification
    land = np.ones((4, 4), dtype=np.int32)
    dem = np.ones_like(land, dtype=np.float32)
    ratio = np.full_like(dem, 1.35)
    relief = np.zeros_like(dem)
    relief[1] = cfg.valley_scales_m[0][1] * 1.35
    land[2] = 5
    dem[3] = np.nan
    features = TerrainFeatures(1, 1., np.zeros_like(dem), ratio, relief)
    original = classify_terrain_features(dem, land, 15., cfg, features)
    for factor in cfg.relief_factors:
        options = TerrainOptions(relief_factor=factor, valley_strength="off")
        actual = classify_terrain_features(dem, land, 15., cfg, features, options)
        if factor == 1:
            np.testing.assert_array_equal(actual, original)
        else:
            assert not actual[0].any()
        assert np.all(actual[1] == 1) and not actual[2].any() and np.all(actual[3] == 2)
    with pytest.raises(ValueError):
        TerrainOptions(relief_factor=1.1, valley_strength="off")


@pytest.mark.parametrize("degrees", [3.2, 5.0])
def test_uniform_gentle_trend_is_not_a_mountain_even_with_valley_review_off(degrees):
    dem = np.tile(np.arange(3000) * np.tan(np.deg2rad(degrees)), (96, 1))
    land = np.ones(dem.shape, np.uint8)
    land[:48] = 4
    options = SceneTerrainSettings.defaults().terrain_options
    legacy = TerrainOptions(relief_factor=options.relief_factor, valley_strength=options.valley_strength)
    before = classify_dem_semantic_terrain(dem, land, 15., options=legacy)
    assert before[:48].any() and before[48:].any()
    for strength in ("standard", "off"):
        current = options.model_copy(update={"valley_strength": strength})
        assert not classify_dem_semantic_terrain(dem, land, 15., options=current).any()


def _wide_valley(width):
    # Flat strip above a steep drop to a distant plain along the valley axis.
    x = np.arange(1600) - 800
    dem = np.tile(100. + np.clip((abs(x) - width / 2) * .6, 0, 85), (1200, 1))
    dem[960:] = 0.
    return dem, np.ones_like(dem, dtype=np.uint8)


@pytest.mark.parametrize("width", [250, 350, 450, 600, 800])
def test_valley_walls_need_not_be_equidistant_or_inside_fixed_probe_radius(width):
    dem, land = _wide_valley(width)
    opts = SceneTerrainSettings.defaults().terrain_options
    off = classify_dem_semantic_terrain(dem, land, 15., options=opts.model_copy(update={"valley_strength": "off"}))
    actual = classify_dem_semantic_terrain(dem, land, 15., options=opts)
    inside = slice(800 - width // 2 + 40, 800 + width // 2 - 40)
    assert off[480, 800] == 1
    assert not actual[:500, inside].any()  # Even along the north edge, both side walls are observed.
    assert actual[480, 800 - width//2 - 65] == 1
    if width >= 450:
        legacy = TerrainOptions(relief_factor=opts.relief_factor, valley_strength=opts.valley_strength)
        assert classify_dem_semantic_terrain(dem, land, 15., options=legacy)[480, 800] == 1


def test_higher_slope_threshold_requires_steeper_support_even_on_a_summit():
    dem, land = _synthetic_ridge_scene()
    opts = SceneTerrainSettings.defaults().terrain_options
    previous = classify_dem_semantic_terrain(dem, land, 15., options=opts)
    assert previous[210, 210] == 1
    for angle in (25., 45., 80.):
        current = classify_dem_semantic_terrain(dem, land, angle, options=opts)
        assert np.all(current <= previous)
        previous = current
    assert not previous.any()


@pytest.mark.parametrize("barrier", [np.nan, 40.])
def test_search_for_opposite_wall_stops_before_a_gap_or_a_ravine(barrier):
    dem, land = _wide_valley(600)
    options = SceneTerrainSettings.defaults().terrain_options
    assert classify_dem_semantic_terrain(dem, land, 15., options=options)[480, 800] == 0
    dem[:, 576:672] = barrier
    assert classify_dem_semantic_terrain(dem, land, 15., options=options)[480, 800] == 1


def test_short_steep_flanks_support_a_high_bench_above_a_long_gentle_slope():
    x = abs(np.arange(2400) - 1200)
    height = 170. - np.clip((x - 48.) * .4, 0., 21.) - np.maximum(x - 104., 0.) * .07
    dem = np.tile(height, (96, 1))
    land = np.ones_like(dem, dtype=np.uint8)
    options = SceneTerrainSettings.defaults().terrain_options
    assert classify_dem_semantic_terrain(dem, land, 15., options=options)[48, 1200] == 1
    assert classify_dem_semantic_terrain(dem, land, 30., options=options)[48, 1200] == 0


def _raised_valley():
    y, x = np.mgrid[:960, :896]
    # A high valley above a distant plain. The valley walls are flat on top.
    dem = 140. + np.clip((np.abs(x - 448) - 96) * .65, 0., 80.)
    dem[y >= 840] = 0.
    landuse = np.ones_like(x, dtype=np.int32)
    landuse[:, 365:385] = 5
    dem[432, 444] = np.nan
    return dem, landuse


def test_valley_only_rechecks_continuous_gentle_basin_with_two_higher_sides():
    from config.routing_engineering import SceneTerrainSettings
    from modeling.routing.terrain_classification import prepare_terrain_features, classify_terrain_features

    dem, land = _raised_valley()
    cfg = load_default_config().routing_terrain_classification
    opts = SceneTerrainSettings.defaults().terrain_options
    features = prepare_terrain_features(dem, cfg)
    original = classify_terrain_features(dem, land, 15., cfg, features)
    assert original[448, 448] == 1
    previous = original
    for strength in ("off", "conservative", "standard", "enhanced"):
        changed = opts.model_copy(update={"valley_strength": strength})
        actual = classify_terrain_features(dem, land, 15., cfg, features, changed)
        assert np.all(actual <= previous)
        if strength == "off":
            np.testing.assert_array_equal(original, actual)
        else:
            assert np.all(actual[440:456, 440:456] == 0)
        assert actual[448, 32] == actual[448, 288] == 1  # summit and steep slope
        assert actual[432, 444] == 2
        assert not actual[:, 365:385].any()
        previous = actual

    for one_side in (False, True):
        # A broad hillside bench has at most one uphill side.
        bench = dem.copy()
        bench[:840, :448 if one_side else 896] = 140.
        assert classify_dem_semantic_terrain(bench, land, 15., options=opts)[448, 448] == 1


def test_valley_rechecks_each_metre_and_respects_connected_area_and_landuse():
    from config.routing_engineering import SceneTerrainSettings
    from modeling.routing.terrain_classification import prepare_terrain_features, classify_terrain_features

    dem, land = _raised_valley()
    cfg = load_default_config().routing_terrain_classification
    opts = SceneTerrainSettings.defaults().terrain_options
    features = prepare_terrain_features(dem, cfg)
    land[448, 448] = 4
    assert classify_terrain_features(dem, land, 0., cfg, features, opts)[448, 448] == 1
    assert classify_terrain_features(dem, land, 15., cfg, features, opts)[448, 448] == 0

    slope = features.slope.copy()
    slope[112, 113] = 10.
    assert classify_terrain_features(dem, land, 15., cfg, replace(features, slope=slope), opts)[448, 452] == 1
    slope[:] = 20.
    slope[112, 112] = 0.
    assert classify_terrain_features(dem, land, 15., cfg, replace(features, slope=slope), opts)[448, 448] == 1
    dem[:, :352] = np.nan
    assert classify_dem_semantic_terrain(dem, land, 15., options=opts)[448, 448] == 1


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_valley_pricing_changes_only_the_tariff_on_all_backends(device):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    from config.routing_engineering import SceneTerrainSettings

    dem, land = _raised_valley()
    base = make_problem(dem=dem, landuse=land, start=(428.5, 448.5), end=(468.5, 448.5))
    options = SceneTerrainSettings.defaults().terrain_options
    with pytest.raises(ValueError, match="terrain_options"):
        replace(base, terrain_options=options)
    old = replace(base, terrain_classification_mode="dem_semantic_fusion")
    line = route((448.5, 448.5))
    before, = all_budgets(old, [line], device)
    new = replace(old, terrain_options=options)
    after, = all_budgets(new, [line], device)
    assert old.pricing_terrain[448, 448] == 1 and new.pricing_terrain[448, 448] == 0
    assert before.is_feasible and after.is_feasible and before.violations == after.violations
    assert before.objectives[0] == old.tower_pricing.mountain_straight_wan
    assert after.objectives[0] == new.tower_pricing.flat_straight_wan
    np.testing.assert_array_equal(after.objectives[1:], before.objectives[1:])


def test_opposing_rise_needs_two_valid_higher_points_on_the_same_axis():
    from modeling.routing.terrain_classification import _opposing_rise

    sample = np.zeros((11, 13))
    sample[5, 3] = sample[2, 6] = 70.
    sample[5, 9] = np.nan
    assert _opposing_rise(sample, 3.)[5, 6] == 0
    sample[3, 4], sample[7, 8] = 22., 31.
    rise = _opposing_rise(sample, 3.)
    assert rise[5, 6] == 22. and np.isnan(rise[5, 9])
    assert rise[0, 0] < 0
