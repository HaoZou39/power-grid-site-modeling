from dataclasses import replace

import numpy as np
import pytest
import torch

from algorithms.routing.pareto import routing_front_indices
from algorithms.routing.similarity import a5_keep
from config.project_config import load_default_config
from config.routing_task import RoutingRunConfig
from experiments.routing_reevaluation import evaluate_submitted_routes
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.tensor_evaluator import TensorRouteEvaluator
from modeling.routing.tensor_types import TowerBatch
from modeling.routing.types import Route
from test_routing_context import make_problem


def route(*towers):
    return Route(np.array(towers, dtype=float).reshape(-1, 2))


def all_budgets(problem, routes, device):
    reference = [RouteEvaluator(problem).evaluate(r, report=True) for r in routes]
    compiled = CompiledRouteEvaluator(problem)
    engine = TensorRouteEvaluator(problem, replace(load_default_config().routing, devices=[device]))
    try:
        batch = TowerBatch.from_routes(routes, device, 6)
        # Also cover the device kernel before any numerical-boundary rechecks.
        numeric, violations, _ = engine.numeric(batch, with_details=False)
        actual = engine.evaluate_tensors(batch)
        for values in (numeric, actual.objectives):
            np.testing.assert_allclose(values.cpu(), [r.objectives for r in reference])
        np.testing.assert_allclose(violations.cpu(), [list(r.violations.values()) for r in reference], atol=1e-12)
        for results in (compiled.evaluate_many(routes), compiled.evaluate_many(routes, details=False)):
            np.testing.assert_allclose([r.objectives for r in results], [r.objectives for r in reference])
            assert [r.is_feasible for r in results] == [r.is_feasible for r in reference]
    finally:
        engine.close()
    return reference


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_four_types_ice_and_fixed_connections(device):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    dem = np.zeros((32, 32))
    dem[:, 13:] = 900. + np.arange(19)
    p = make_problem(dem=dem, start=(2.5, 8.5), end=(24.5, 16.5))
    assert p.tower_pricing.straight_turn_limit_deg == 3.0
    # The two single-tower routes turn by about 2.12° and 19.65°.
    routes = [route((8.5, 8.5), (16.5, 8.5)), route(), route((8.5, 12.5)), route((19., 14.5)), route((8.5, 10.5))]
    rows = all_budgets(p, routes, device)
    rates = p.tower_pricing
    assert rows[0].objectives[0] == rates.flat_straight_wan + 2 * rates.mountain_turn_wan == 49
    assert rows[1].objectives[0] == 0 and rows[1].tower_costs == []
    assert rows[2].objectives[0] == rates.flat_turn_wan
    assert rows[3].objectives[0] == 2 * rates.mountain_straight_wan
    assert rows[4].objectives[0] == rates.flat_straight_wan
    assert rows[4].tower_costs[0]["tower_type"] == "straight"
    costs = rows[0].tower_costs
    assert [(c["tower_number"], c["terrain"], c["tower_type"], c["iced"]) for c in costs] == [
        (1, "flat", "straight", False), (2, "mountain", "turn", True)]
    assert sum(c["investment_wan"] for c in costs) == rows[0].objectives[0]


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_turn_pricing_straddles_configured_limit_and_respects_old_tasks(device):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    problem = make_problem(start=(2., 16.), end=(30., 16.))
    limit = load_default_config().routing_tower_pricing.straight_turn_limit_deg
    # Symmetric spans give a deflection of twice the angle of one span.
    routes = [route((16., 16. + 14. * np.tan(np.deg2rad(angle / 2))))
              for angle in (limit - .001, limit, limit + .001)]
    rows = all_budgets(problem, routes, device)
    assert [r.tower_costs[0]["tower_type"] for r in rows] == ["straight", "straight", "turn"]
    legacy = replace(problem, tower_pricing=replace(problem.tower_pricing, straight_turn_limit_deg=0.))
    assert all(r.tower_costs[0]["tower_type"] == "turn" for r in all_budgets(legacy, routes, device))


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_threshold_equality_and_missing_gradient(device):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    dem = np.tile(800. + np.arange(32) - 16, (32, 1))
    dem[7, 11] = np.nan
    p = make_problem(dem=dem, start=(2.5, 8.5), end=(16.5, 20.5))
    p = replace(p, tower_pricing=replace(p.tower_pricing, flat_straight_wan=10, straight_turn_limit_deg=90, mountain_slope_deg=45))
    rows = all_budgets(p, [route((16.5, 8.5)), route((11.5, 8.5)), route(), route((17.5, 8.5))], device)
    cost, = rows[0].tower_costs
    assert (cost["turn_deg"], cost["max_slope_deg"], cost["elevation_m"]) == (90, 45, 800)
    assert (cost["terrain"], cost["tower_type"], cost["iced"]) == ("mountain", "straight", False)
    assert rows[1].violations["invalid_dem_count"] == 1 and rows[1].objectives[0] == np.inf
    assert rows[1].tower_costs[0]["investment_wan"] is None
    assert rows[3].tower_costs[0]["iced"]
    plateau = make_problem(dem=np.full((32, 32), 800.))
    rows = all_budgets(plateau, [route((12.123456, 8.95432))] * 4, device)
    assert rows[0].tower_costs[0]["elevation_m"] == 800 and not rows[0].tower_costs[0]["iced"]

    # The tower center is level. Only the outer part of its disk reaches the steep bank.
    bank = np.zeros((32, 32))
    bank[:, 14:] = 20
    p = make_problem(dem=bank)
    p = replace(p, constraints=replace(p.constraints, tower_radius_m=2.))
    edge = all_budgets(p, [route((11.5, 8.5))], device)[0].tower_costs[0]
    assert edge["terrain"] == "mountain" and edge["elevation_m"] == 0


def test_budget_front_and_neighbor_repricing_after_manual_move():
    dem = np.zeros((32, 32))
    dem[13:18, 13:18] = 1000.
    p = make_problem(dem=dem, start=(2.5, 8.5), end=(28.5, 8.5))
    routes = [route((15.5, 15.5)), route((8.5, 8.5), (20.5, 8.5)), route((15.5, 8.5))]
    evaluations = [RouteEvaluator(p).evaluate(r) for r in routes]
    values = np.array([e.objectives for e in evaluations])
    assert all(e.is_feasible for e in evaluations)
    kept, _ = a5_keep(np.zeros((2, 2)), values[[0, 2]], [], objective_names=p.objective_names)
    assert sorted(kept) == [0, 1]
    assert routing_front_indices(values[:2], [True, True]).tolist() == [1]
    assert routing_front_indices(values[[0, 2]], [True, True]).tolist() == [1]

    def review(r):
        points = [{"x": x, "y": y} for x, y in r.points(p.start, p.end)]
        return evaluate_submitted_routes(p, [{"id": "line", "number": 1, "points": points}])[0][0]

    before = review(route((8.5, 8.5), (15.5, 8.5), (22.5, 8.5)))
    after = review(route((8.5, 8.5), (15.5, 10.5), (22.5, 8.5)))
    assert [c["tower_type"] for c in before["tower_costs"]] == ["straight"] * 3
    assert [c["tower_type"] for c in after["tower_costs"]] == ["turn"] * 3
    assert after["objectives"]["tower_investment_wan"] == 3 * p.tower_pricing.flat_turn_wan


def test_manual_type_changes_only_tower_prices_and_survives_review():
    dem = np.zeros((32, 32))
    dem[:, 13:] = 900. + np.arange(19)
    p = make_problem(dem=dem, start=(2.5, 8.5), end=(24.5, 16.5))
    points = [{"x": x, "y": y} for x, y in route((8.5, 8.5), (16.5, 8.5)).points(p.start, p.end)]
    def review(points, problem=p):
        return evaluate_submitted_routes(problem, [{"id": "line", "number": 1, "points": points}])[0][0]

    original = review(points)
    points[1]["tower_type_override"] = "turn"
    points[2]["tower_type_override"] = "straight"
    selected = review(points)
    assert selected["objectives"]["tower_investment_wan"] == p.tower_pricing.flat_turn_wan + 2 * p.tower_pricing.mountain_straight_wan
    for point in points[1:-1]:
        point["tower_type_override"] = "steel_pipe"
    selected = review(points)
    unit = p.tower_pricing.steel_pipe_wan
    assert [c["investment_wan"] for c in selected["tower_costs"]] == [unit, 2 * unit]
    assert [c["tower_type"] for c in selected["tower_costs"]] == ["steel_pipe", "steel_pipe"]
    assert selected["objectives"]["tower_investment_wan"] == 3 * unit
    assert selected["violations"] == original["violations"] and selected["turns_deg"] == original["turns_deg"]
    changed = replace(p, tower_pricing=replace(p.tower_pricing, steel_pipe_wan=27.5))
    assert review(selected["points"], changed)["objectives"]["tower_investment_wan"] == 82.5
    for point in selected["points"][1:-1]:
        del point["tower_type_override"]
    assert review(selected["points"])["objectives"] == original["objectives"]


def test_pricing_parameters_round_trip_and_reject_equal_prices():
    task = dict(experiment_name="pricing", start=dict(lng=120., lat=27.), end=dict(lng=120.1, lat=27.))
    defaults = load_default_config().routing_tower_pricing
    custom = replace(defaults, mountain_turn_wan=23.75, icing_elevation_m=-10)
    saved = RoutingRunConfig.model_validate({**task, **vars(custom)}).model_dump()
    assert RoutingRunConfig.model_validate(saved).tower_pricing == custom
    with pytest.raises(ValueError, match="转角塔"):
        RoutingRunConfig.model_validate({**task, "flat_turn_wan": defaults.flat_straight_wan})
