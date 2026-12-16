"""Tests for DEM-morphology + 1 m semantic terrain classification and pricing parity."""

from dataclasses import replace

import numpy as np
import pytest
import torch

from algorithms.routing.terrain_refinement import TowerTerrainRefiner
from config.project_config import TowerPricing, load_default_config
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
