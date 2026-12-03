from dataclasses import replace

import numpy as np
import pytest
import torch

from config.project_config import load_default_config
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.tensor_evaluator import TensorRouteEvaluator
from modeling.routing.tensor_types import TowerBatch
from modeling.routing.types import Route, RoutingConstraints
from test_routing_context import make_problem


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_directed_span_reuse_keeps_crossings_bit_identical(device):
    from modeling.routing.tensor_geometry import crossing_lengths, crossing_lengths_reusing_spans

    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    rng = np.random.default_rng(2026)
    mask = torch.as_tensor(rng.random((160, 160)) < .3, device=device)
    spans = rng.uniform(0, 160, (80, 2, 2))
    spans[:2] = [[[0, 31], [160, 31]], [[160, 31], [0, 31]]]
    repeated = torch.as_tensor(spans[rng.integers(0, len(spans), 400)], device=device)
    starts, ends = repeated[:, 0].contiguous(), repeated[:, 1].contiguous()
    baseline = crossing_lengths(starts, ends, mask, 2**20)
    reused = crossing_lengths_reusing_spans(starts, ends, mask, 2**20)
    assert torch.equal(baseline, reused)


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_tensor_objective_span_reuse_dispatch_is_cpu_only(device, monkeypatch):
    from modeling.routing import tensor_evaluator

    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    monkeypatch.setattr(tensor_evaluator, "crossing_lengths", lambda *args: "original")
    monkeypatch.setattr(tensor_evaluator, "crossing_lengths_reusing_spans", lambda *args: "reuse")
    config = replace(load_default_config().routing, devices=[device], context_cache_mib=0)
    evaluator = TensorRouteEvaluator(make_problem(), config)
    starts = torch.empty((0, 2), dtype=torch.float64, device=device)
    measured = evaluator._objective_crossings(starts, starts, None, 1)
    assert measured == ("original" if device.startswith("cuda") else "reuse")
    evaluator.close()


def test_cpu_span_cache_preserves_width_direction_and_original_order(monkeypatch):
    from modeling.routing import tensor_crossing_cache
    from modeling.routing.tensor_geometry import crossing_lengths_reusing_spans

    mask = (torch.arange(200).reshape(10, 20) % 3 == 0)
    starts = torch.tensor([[0.2, 0.3], [1.0, 8.0], [19.0, 0.5]], dtype=torch.float64)
    ends = torch.tensor([[8.1, 3.7], [2.0, 0.2], [0.3, 8.0]], dtype=torch.float64)
    cache = tensor_crossing_cache.CrossingSpanCache(6)
    original = tensor_crossing_cache.crossing_lengths
    called = []

    def track(a, b, *args):
        called.append(len(a))
        return original(a, b, *args)

    monkeypatch.setattr(tensor_crossing_cache, "crossing_lengths", track)
    for rows, reverse in (([0, 1, 2, 0], False), ([2, 0, 1], False), ([0, 0], False),
                          ([0, 1, 2], True), ([2, 0, 1], False)):
        a, b = (ends[rows], starts[rows]) if reverse else (starts[rows], ends[rows])
        assert torch.equal(cache.lengths(a, b, mask, 1 << 16),
                           crossing_lengths_reusing_spans(a, b, mask, 1 << 16))
    assert called[:2] == [3, 1]
    assert len(called) == 4 and len(cache.entries) == cache.capacity


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
@pytest.mark.parametrize("batch_size", [1, 17])
def test_tensor_evaluation_matches_every_objective_and_constraint(device, batch_size):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    rng = np.random.default_rng(40)
    dem = rng.uniform(-20, 100, (32, 32));dem[20, 20] = np.nan
    land = rng.integers(0, 6, (32, 32), dtype=np.int32)
    problem = make_problem(dem=dem, landuse=land)
    config = replace(load_default_config().routing, devices=[device], evaluation_backend="tensor", evaluation_batch_size=batch_size)
    fast = TensorRouteEvaluator(problem, config)
    routes = [Route(rng.uniform(-1, 33, (i % 6, 2))) for i in range(23)]
    for route, actual in zip(routes, fast.evaluate_many(routes)):
        expected = RouteEvaluator(problem).evaluate(route)
        assert expected.is_feasible == actual.is_feasible
        np.testing.assert_allclose(expected.objectives, actual.objectives, atol=1e-8, rtol=1e-10)
        np.testing.assert_allclose(list(expected.violations.values()), list(actual.violations.values()), atol=1e-10)


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_tensor_closed_edges_tangency_nodata_and_ignored_padding(device):
    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    land = np.zeros((32, 32), dtype=np.int32);land[8, 10] = 2
    problem = make_problem(landuse=land, constraints=RoutingConstraints(13, .4, 90, 0, 0))
    config = replace(load_default_config().routing, devices=[device], evaluation_backend="tensor")
    fast = TensorRouteEvaluator(problem, config)
    routes = [Route(np.array(r).reshape(-1, 2)) for r in ([], [[9.6, 8.5]], [[9.59, 8.5]], [[15, 8]], [[2, 8]])]
    for route, actual in zip(routes, fast.evaluate_many(routes)):
        expected = RouteEvaluator(problem).evaluate(route)
        assert actual.is_feasible == expected.is_feasible
        np.testing.assert_allclose(actual.objectives, expected.objectives, atol=1e-8)
    batch = TowerBatch.from_routes(routes, device, 4)
    batch.xy[torch.arange(4, device=device)[None, :] >= batch.counts[:, None]] = torch.nan
    outputs = fast.numeric(batch)
    assert torch.isfinite(outputs[0]).all()
    assert fast.boundary_rechecks > 0


def test_tensor_exact_polygon_boundary_is_reference_checked():
    polygon = [[[14, 5], [17, 5], [17, 11], [14, 11]]]
    problem = make_problem(no_tower_zones=polygon, no_cross_zones=polygon)
    evaluator = TensorRouteEvaluator(problem, replace(load_default_config().routing, devices=["cpu"]))
    routes = [Route(np.empty((0, 2))), Route(np.array([[15, 8]]))]
    for route, result in zip(routes, evaluator.evaluate_many(routes)):
        expected = RouteEvaluator(problem).evaluate(route)
        assert result.violations == expected.violations
    # The empty route only touches the no-cross polygon, so its count stays on the span.
    # The interior tower still needs the no-tower reference check.
    assert evaluator.boundary_rechecks == 1


def test_cuda_scene_budget_rejected_before_allocation():
    if not torch.cuda.is_available():
        pytest.skip("CUDA required")
    problem = make_problem(landuse=np.zeros((1024, 1024), dtype=np.int32), start=(2, 8), end=(28, 8))
    config = replace(load_default_config().routing, devices=["cuda:0"], gpu_memory_budget_mib=1)
    before = torch.cuda.memory_allocated()
    with pytest.raises(MemoryError, match="budget"):
        TensorRouteEvaluator(problem, config)
    assert torch.cuda.memory_allocated() == before


def test_tensor_search_uses_exact_batched_evaluation():
    from algorithms.routing.search import routing_search
    problem = make_problem()
    config = replace(load_default_config().routing, evolution_backend="tensor", evaluation_backend="tensor", devices=["cpu"],
                     popsize=8, max_generations=2, max_evaluations=57, reference_count=2, expansion_interval=1)
    first, second = routing_search(problem, config), routing_search(problem, config)
    assert first.generation_count == second.generation_count == config.max_generations
    assert first.evaluation_count == second.evaluation_count
    assert first.pareto_indices == second.pareto_indices
    for a, b in zip(first.routes, second.routes):
        np.testing.assert_array_equal(a.towers, b.towers)
