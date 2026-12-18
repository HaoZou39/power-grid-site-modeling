"""Keep route scoring exact when another job temporarily occupies a GPU."""

from contextlib import nullcontext
from dataclasses import replace

import numpy as np
import pytest
import torch

from config.project_config import load_default_config
from modeling.routing.device_memory import require_workspace
from modeling.routing.tensor_evaluator import TensorRouteEvaluator
from modeling.routing.tensor_types import TowerBatch
from modeling.routing.types import Route
from test_routing_context import make_problem


MIB = 1024**2


def simulate_memory(monkeypatch, free, allocated, reserved):
    released = []
    monkeypatch.setattr(torch.cuda, "mem_get_info", lambda device: (free[len(released)] * MIB, 1024 * MIB))
    monkeypatch.setattr(torch.cuda, "memory_allocated", lambda device: allocated * MIB)
    monkeypatch.setattr(torch.cuda, "memory_reserved", lambda device: reserved * MIB)
    monkeypatch.setattr(torch.cuda, "device", lambda device: nullcontext())
    monkeypatch.setattr(torch.cuda, "empty_cache", lambda: released.append(True))
    return released


def test_cache_is_rechecked_once_and_not_counted_as_free(monkeypatch):
    released = simulate_memory(monkeypatch, [1, 16], 12, 90)
    assert require_workspace("cuda:0", 8 * MIB, 100) == 16 * MIB
    assert len(released) == 1
    released = simulate_memory(monkeypatch, [1, 2], 12, 90)
    with pytest.raises(MemoryError, match="设备空闲") as error:
        require_workspace("cuda:1", 8 * MIB, 100)
    assert "cuda:1" in str(error.value) and "2.00 MiB" in str(error.value)
    assert len(released) == 1


def test_process_budget_cannot_be_bypassed_by_free_memory(monkeypatch):
    released = simulate_memory(monkeypatch, [512], 12, 90)
    assert require_workspace("cuda:0", 4 * MIB, 16) == 4 * MIB
    with pytest.raises(MemoryError, match="每卡预算"):
        require_workspace("cuda:0", 4 * MIB + 1, 16)
    assert not released
    assert require_workspace("cpu", 1000 * MIB, 1) is None


@pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA required")
def test_low_free_memory_keeps_cuda_scores_and_restores_normal_tiles(monkeypatch):
    rng = np.random.default_rng(72)
    land = rng.integers(0, 5, (90, 90), dtype=np.int32)
    zones = [[[15., 3.], [22., 3.], [22., 20.], [15., 20.]]]
    p = make_problem(landuse=land, start=(2., 8.), end=(80., 40.), no_cross_zones=zones)
    cfg = replace(load_default_config().routing, devices=["cuda:0"], evaluation_batch_size=64)
    routes = [Route(rng.uniform(5, 25, (i % 24, 2))) for i in range(81)]
    batch = TowerBatch.from_routes(routes, "cuda:0", 32)
    engine = TensorRouteEvaluator(p, cfg)
    try:
        original = engine.numeric(batch)
        expected = engine.evaluate_tensors(batch)
        normal = engine.workspace_bytes
        with monkeypatch.context() as pressure:
            pressure.setattr(torch.cuda, "mem_get_info", lambda device: (4 * MIB, 1024 * MIB))
            limited = engine.numeric(batch)
            actual = engine.evaluate_tensors(batch)
            records = engine.evaluate_many(routes)
        for a, b in zip(original, limited, strict=True):
            torch.testing.assert_close(a, b, rtol=0, atol=0, equal_nan=True)
        for key in ("objectives", "violations", "violation"):
            assert torch.equal(getattr(expected, key), getattr(actual, key))
        np.testing.assert_allclose([r.objectives for r in records], expected.objectives.cpu(), rtol=1e-10)
        assert engine.workspace_bytes == normal
        assert torch.equal(engine.evaluate_tensors(batch).objectives, expected.objectives)
    finally:
        engine.close()


@pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA required")
def test_crossing_reduction_preserves_original_row_alignment_under_pressure():
    # Each span crosses 128 vertical grid lines, giving an odd number of intervals.
    rng = np.random.default_rng(17)
    mask = torch.as_tensor(rng.random((96, 130)) < .5, device="cuda:0")
    y = rng.uniform(1, 95, 111)
    def points(x):
        return torch.as_tensor(np.column_stack((x, y)), device=mask.device)
    start, end = points(rng.uniform(0, 1, len(y))), points(rng.uniform(128, 129, len(y)))
    cfg = replace(load_default_config().routing, devices=["cuda:0"])
    engine = TensorRouteEvaluator(make_problem(), cfg)
    try:
        original = engine._objective_crossings(start, end, mask, engine.workspace_bytes)
        limited = engine._objective_crossings(start, end, mask, 130 * 160 * 7)
        assert torch.equal(original, limited)
    finally:
        engine.close()


@pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA required")
def test_scene_preflight_accepts_small_workspace_but_stops_before_unsafe_upload(monkeypatch):
    cfg = replace(load_default_config().routing, devices=["cuda:0"])
    p = make_problem()
    monkeypatch.setattr(torch.cuda, "mem_get_info", lambda device: (96 * MIB, 1024 * MIB))
    engine = TensorRouteEvaluator(p, cfg)
    try:
        assert engine.evaluate(Route(np.empty((0, 2)))).is_feasible
    finally:
        engine.close()
    monkeypatch.setattr(torch.cuda, "mem_get_info", lambda device: (1, 1024 * MIB))
    with pytest.raises(MemoryError, match="设备空闲"):
        TensorRouteEvaluator(p, cfg)
