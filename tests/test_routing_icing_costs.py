"""Tower location and ice class participate in every search budget backend."""
from copy import deepcopy
from dataclasses import replace

import numpy as np
import pytest
import torch
from shapely.geometry import box

from algorithms.routing.terrain_refinement import TowerTerrainRefiner
from data_tools.scene_coordinates import projection
from config.routing_task import RoutingRunConfig, resolve_new_engineering
from experiments.routing_icing import task_icing_profile
from experiments.routing_reevaluation import evaluate_submitted_routes
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import RoutingFrame
from test_routing_context import make_problem
from test_routing_terrain_refinement import terrain_problem
from test_routing_tower_pricing import all_budgets, route


def new_task(voltage=110):
    return RoutingRunConfig.model_validate(resolve_new_engineering({
        "voltage_kv": voltage, "icing_return_period_years": 50, "experiment_name": "ice-costs",
        "start": {"lng": 120.18, "lat": 27.5}, "end": {"lng": 120.19, "lat": 27.5},
    }))


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_differentiated_rates_change_optimization_order_across_backends(device):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    task = new_task()
    dem = np.full((32, 32), 50.)
    dem[:, :13] = 200.  # Exactly the first south boundary.
    p = replace(make_problem(dem=dem, start=(2.5, 8.5), end=(28.5, 8.5)), tower_pricing=task.tower_pricing,
                engineering_rules_version=1, icing_profile=task_icing_profile(task))
    lines = [route((8.5, 8.5)), route((23.5, 14.5)), route((22.5, 8.5)), route()]
    assert p.icing_costs.uniform_region == 0
    rows = all_budgets(p, lines, device)
    assert [r.objectives[0] for r in rows] == [97.5, 110., 65., 0.]
    rates = deepcopy(p.icing_profile.cost_multipliers)
    rates["flat_straight"][1] = 2.
    p = replace(p, icing_profile=replace(p.icing_profile, cost_multipliers=rates))
    rows = all_budgets(p, lines, device)
    assert [r.objectives[0] for r in rows] == [130., 110., 65., 0.]
    assert rows[0].is_feasible and rows[1].is_feasible
    assert rows[0].tower_costs[0]["icing_cost_multiplier"] == 2.
    assert rows[0].tower_costs[0]["icing_cost_provisional"] is False


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_mixed_regions_and_provisional_prices_use_each_subpixel_position(device):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    task = new_task(220)
    p = make_problem(dem=np.full((32, 32), 450.), start=(2., 16.), end=(30., 16.))
    mid = p.frame.to_wgs84([16., 16.])[0]
    # A narrow gap puts two towers in the same raster cell on opposite sides of its boundary.
    polygons = {"south": box(mid - 1., 25., mid, 30.), "central": box(mid + .00004, 25., mid + 1., 30.)}
    rates = deepcopy(task.icing_cost_multipliers)
    rates["flat_straight"] = [1., 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7]
    rates["steel_pipe"][7] = 2.
    profile = replace(task_icing_profile(task), regions=polygons, cost_multipliers=rates)
    p = replace(p, tower_pricing=task.tower_pricing, icing_profile=profile, engineering_rules_version=1)
    lines = [route((15.995, 16.)), route((16.005, 16.)), route((24., 16.)), route()]
    assert p.icing_costs.uniform_region is None
    rows = all_budgets(p, lines, device)
    assert [r.objectives[0] for r in rows] == [120., 170., 130., 0.]
    route_points = [{"x": x, "y": y} for x, y in lines[1].points(p.start, p.end)]
    route_points[1]["tower_type_override"] = "steel_pipe"
    saved, = evaluate_submitted_routes(p, [{"id":"mixed", "number":1, "points":route_points}])[0]
    cost, = saved["tower_costs"]
    assert cost["icing_region"] is None and cost["icing_thickness_mm"] is None
    assert cost["icing_cost_provisional"] is True and cost["icing_cost_multiplier"] == 2.
    assert cost["investment_wan"] == cost["base_wan"] * 2 == 240.


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_missing_dem_is_an_invalid_budget_even_in_provisional_area(device):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    dem = np.full((32, 32), 1500.)
    dem[8, 10] = np.nan
    task = new_task()
    shape = box(0., 0., 1., 1.)
    profile = replace(task_icing_profile(task), regions={"south": shape, "central": shape})
    p = replace(make_problem(dem=dem), icing_profile=profile, engineering_rules_version=1, tower_pricing=task.tower_pricing)
    assert p.icing_costs.uniform_region == 2
    rows = all_budgets(p, [route((10.5, 8.5)), route((20.5, 8.5)), route((15.5, 10.5)), route()], device)
    broken = rows[0]
    assert not broken.is_feasible and np.isinf(broken.objectives[0])
    assert broken.tower_costs[0]["investment_wan"] is None and broken.tower_costs[0]["icing_cost_multiplier"] is None
    assert not broken.tower_costs[0]["icing_cost_provisional"]
    assert rows[1].tower_costs[0]["icing_cost_provisional"]


def test_refinement_refuses_a_flatter_tower_site_if_ice_repricing_raises_total():
    baseline, refiner = terrain_problem((4, 12), (28, 12))
    original = route((8, 12), (16, 12), (24, 12))
    flat, _ = refiner.refine(original)
    np.testing.assert_array_equal(flat.towers, original.towers + [0, 4])
    task = new_task()
    rates = deepcopy(task.icing_cost_multipliers)
    # The flat variant lies in the lowest ice band, in which the user raised this tower price.
    rates["flat_straight"][0] = 4.
    profile = replace(task_icing_profile(task), cost_multipliers=rates)
    evaluator = RouteEvaluator(replace(baseline.problem, icing_profile=profile, engineering_rules_version=1))
    assert evaluator.evaluate(flat).objectives[0] > evaluator.evaluate(original).objectives[0]
    np.testing.assert_array_equal(TowerTerrainRefiner(evaluator, refiner.config).refine(original)[0].towers, original.towers)


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_real_oujiang_regions_drive_search_prices_in_one_batch(device):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    task = new_task()
    x, y = projection(4326, 32651).transform(120.67, 28.04)
    shape = (5200, 12)
    frame = RoutingFrame("EPSG:32651", (1, 0, x-6, 0, -1, y+1300), 12, 5200)
    rates = deepcopy(task.icing_cost_multipliers)
    rates["flat_straight"] = [1., 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7]
    profile = replace(task_icing_profile(task), cost_multipliers=rates)
    p = make_problem(dem=np.full(shape, 450.), landuse=np.zeros(shape, np.int32), start=(6., 100.), end=(6., 5000.))
    p = replace(p, frame=frame, tower_pricing=task.tower_pricing, icing_profile=profile, engineering_rules_version=1)
    lines = [route((6., 800.)), route((6., 2300.)), route((6., 4100.)), route()]
    rows = all_budgets(p, lines, device)
    np.testing.assert_allclose([r.objectives[0] for r in rows], np.array([1.3, 1.7, 1.2, 0.]) * task.flat_straight_wan)
    assert [r.tower_costs[0]["icing_cost_provisional"] for r in rows[:3]] == [False, True, False]
