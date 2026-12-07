from dataclasses import replace
import json
import threading
import time
from pathlib import Path

import numpy as np
import pytest
import torch

from algorithms.routing.evaluation_budget import EvaluationBudget
from algorithms.routing.search import routing_search
from config.project_config import load_default_config
from modeling.routing.context import build_routing_problem
from modeling.routing.evaluation_session import evaluation_session
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.tensor_evaluator import TensorRouteEvaluator
from modeling.routing.tensor_types import TowerBatch
from modeling.routing.types import Route, RoutingConstraints, RoutingFrame
from test_routing_context import make_problem


@pytest.mark.skipif(torch.cuda.device_count() < 2, reason="two CUDA devices required")
def test_dual_device_candidate_order_values_and_cleanup():
    problem = make_problem();rng = np.random.default_rng(48)
    routes = [Route(rng.uniform(1, 31, (i % 6, 2))) for i in range(19)]
    config = replace(load_default_config().routing, evolution_backend="tensor", evaluation_backend="tensor",
                     devices=["cuda:0", "cuda:1"], evaluation_batch_size=4)
    single = TensorRouteEvaluator(problem, replace(config, devices=["cuda:0"]))
    expected = single.evaluate_many(routes)
    with evaluation_session(problem, config) as dual:
        actual = dual.evaluate_many(routes)
        assert len(actual) == len(expected)
        for a, b in zip(actual, expected):
            assert a.is_feasible == b.is_feasible
            np.testing.assert_allclose(a.objectives, b.objectives, atol=1e-8, rtol=1e-10)
            np.testing.assert_allclose(list(a.violations.values()), list(b.violations.values()), atol=1e-10)
    assert not any(t.name.startswith("routing-eval") for t in threading.enumerate())


@pytest.mark.skipif(torch.cuda.device_count() < 2, reason="two CUDA devices required")
def test_dual_search_fixed_budget_repeats_and_cancels_cleanly():
    from backend.app.domain.jobs import JobCancelled
    problem = make_problem()
    config = replace(load_default_config().routing, evolution_backend="tensor", evaluation_backend="tensor",
        devices=["cuda:0", "cuda:1"], popsize=8, max_generations=2, max_evaluations=57, reference_count=2, expansion_interval=1)
    first, second = routing_search(problem, config), routing_search(problem, config)
    assert first.generation_count == second.generation_count == config.max_generations
    assert first.evaluation_count == second.evaluation_count
    for a, b in zip(first.routes, second.routes):
        np.testing.assert_array_equal(a.towers, b.towers)
    for index in first.pareto_indices:
        assert RouteEvaluator(problem).evaluate(first.routes[index]).is_feasible
    def cancel(_progress, stage, _message):
        if stage == "evolution":
            raise JobCancelled("test cancellation")
    with pytest.raises(JobCancelled):
        routing_search(problem, config, cancel)
    assert not any(t.name.startswith("routing-eval") for t in threading.enumerate())


def _config(devices, **kwargs):
    return replace(load_default_config().routing, evolution_backend="tensor", evaluation_backend="tensor",
                   devices=list(devices), gpu_memory_budget_mib=2048, context_cache_mib=128,
                   evaluation_batch_size=4, **kwargs)


def _mixed_routes():
    rng = np.random.default_rng(7)
    routes = [Route(rng.uniform(1, 31, (count, 2))) for count in (0, 1, 2, 5, 3, 0, 4, 6, 2, 1)]
    routes.append(routes[3])
    routes.append(routes[0])
    return routes


def _evaluations(problem, routes, devices):
    host = devices[0]
    batch = TowerBatch.from_routes(routes, host)
    if batch.xy.numel():
        batch.xy.add_(0)
    with evaluation_session(problem, _config(devices)) as evaluator:
        values = evaluator.evaluate_tensors(batch)
        packed = torch.cat((values.objectives, values.violations, values.violation[:, None]), 1).detach().cpu()
    restored = TowerBatch.from_routes(routes, host)
    torch.testing.assert_close(batch.xy.cpu(), restored.xy.cpu())
    assert torch.equal(batch.counts.cpu(), restored.counts.cpu())
    return packed.numpy()


def _assert_same_evaluations(problem, routes, devices):
    expected = _evaluations(problem, routes, [devices[0]])
    actual = _evaluations(problem, routes, devices)
    np.testing.assert_allclose(actual, expected, atol=1e-8, rtol=1e-8)
    many_devices = _config(devices)
    with evaluation_session(problem, _config([devices[0]])) as single, evaluation_session(problem, many_devices) as multi:
        for a, b in zip(single.evaluate_many(routes, details=False), multi.evaluate_many(routes, details=False)):
            assert a.is_feasible == b.is_feasible
            np.testing.assert_allclose(a.objectives, b.objectives, atol=1e-8, rtol=1e-8)
            np.testing.assert_allclose(list(a.violations.values()), list(b.violations.values()), atol=1e-8, rtol=1e-8)


@pytest.mark.skipif(torch.cuda.device_count() < 2, reason="two CUDA devices required")
def test_native_batches_match_single_gpu_for_both_device_orders():
    problem, routes = make_problem(), _mixed_routes()
    for devices in (["cuda:0", "cuda:1"], ["cuda:1", "cuda:0"]):
        _assert_same_evaluations(problem, routes[:1], devices)
        _assert_same_evaluations(problem, routes[:5], devices)
        _assert_same_evaluations(problem, routes, devices)
        for _ in range(4):
            _assert_same_evaluations(problem, routes, devices)


@pytest.mark.skipif(torch.cuda.device_count() < 2, reason="two CUDA devices required")
def test_duplicate_routes_keep_order_after_budget_dedup():
    problem, routes = make_problem(), _mixed_routes()
    devices = ["cuda:0", "cuda:1"]
    batch = TowerBatch.from_routes(routes, devices[0])
    with evaluation_session(problem, _config([devices[0]])) as single, evaluation_session(problem, _config(devices)) as dual:
        expected = EvaluationBudget(single, None, time.perf_counter()).evaluate_tensors(batch, "offspring")
        actual = EvaluationBudget(dual, None, time.perf_counter()).evaluate_tensors(batch, "offspring")
    for name in ("objectives", "violations", "violation"):
        torch.testing.assert_close(getattr(actual, name).cpu(), getattr(expected, name).cpu(), atol=1e-8, rtol=1e-8)


@pytest.mark.skipif(torch.cuda.device_count() < 2, reason="two CUDA devices required")
def test_illegal_counts_still_fail_before_evaluation():
    problem = make_problem()
    xy = torch.zeros((2, 3, 2), device="cuda:0", dtype=torch.float64)
    counts = torch.tensor([1, 4], device="cuda:0", dtype=torch.int64)
    with evaluation_session(problem, _config(["cuda:0", "cuda:1"])) as dual:
        with pytest.raises(ValueError, match="native routing counts exceed batch capacity"):
            dual.evaluate_tensors(TowerBatch(xy, counts))


@pytest.mark.skipif(torch.cuda.device_count() < 2, reason="two CUDA devices required")
@pytest.mark.parametrize("use_contextual", [False, True])
def test_dual_search_survives_expansion_and_contextual_counts(use_contextual):
    problem = make_problem()
    config = _config(["cuda:0", "cuda:1"], popsize=8, max_generations=3, expansion_interval=1, reference_count=2)
    mechanisms = [name for name in config.pilot.enabled_mechanisms if name != "ctx_ql"]
    if use_contextual:
        mechanisms.append("ctx_ql")
    config = replace(config, pilot=replace(config.pilot, enabled_mechanisms=mechanisms))
    result = routing_search(problem, config)
    assert result.generation_count == config.max_generations
    checker = RouteEvaluator(problem)
    for index in result.pareto_indices:
        assert checker.evaluate(result.routes[index]).is_feasible


def _cangnan_problem():
    scene = Path("scenes/cangnan-utm-v2")
    frame = RoutingFrame.from_metadata(json.loads((scene / "data_metadata.json").read_text(encoding="utf-8")))
    return build_routing_problem(
        np.load(scene / "dem_1m.npy"), np.load(scene / "landuse_1m.npy"),
        np.load(scene / "road_segments_local.npy"), np.load(scene / "road_segment_kind.npy"),
        np.load(scene / "protected_farmland_mask_1m.npy"),
        frame.to_local(120.186892452, 27.502591167), frame.to_local(120.189835335, 27.498388328),
        frame, RoutingConstraints(200, 10, 90, 5, 30))


@pytest.mark.skipif(torch.cuda.device_count() < 2, reason="two CUDA devices required")
def test_formal_cangnan_population_stays_feasible_on_one_and_two_gpus(capsys):
    problem = _cangnan_problem()
    base = replace(load_default_config().routing, evolution_backend="tensor", evaluation_backend="tensor",
                   popsize=1536, max_generations=24, seed=123, gpu_memory_budget_mib=8192, context_cache_mib=512)
    checker = RouteEvaluator(problem)
    with capsys.disabled():
        for devices in (["cuda:0"], ["cuda:0", "cuda:1"]):
            started = time.perf_counter()
            result = routing_search(problem, replace(base, devices=devices))
            elapsed = time.perf_counter() - started
            print(f"{','.join(devices)} wall_s={elapsed:.1f} evaluations={result.evaluation_count} "
                  f"generations={result.generation_count}", flush=True)
            assert result.generation_count == 24
            for index in result.pareto_indices:
                checked = checker.evaluate(result.routes[index])
                assert checked.is_feasible
                assert np.isfinite(checked.objectives).all()
