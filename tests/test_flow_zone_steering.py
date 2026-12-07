"""Inference guidance on explicit project geometry with a frozen FM input map."""

from types import SimpleNamespace

import numpy as np
import pytest
import torch
from shapely.geometry import LineString, Polygon, box

from algorithms.routing.flow_matching.model import MAX_INTERIOR
from algorithms.routing.flow_matching.scene import FlowScene
from algorithms.routing.flow_matching.steering import _steering_step, canonical_to_world_torch, sample_steered
from algorithms.routing.flow_matching.model import LocalRouteFlowModel
from algorithms.routing.flow_matching.tiles import TiledFlowScene


def make_scene(tower=(), span=(), storage=FlowScene, device="cpu"):
    shape = (80, 128)
    empty = np.zeros(shape, dtype=bool)
    problem = SimpleNamespace(dem=empty.astype(np.float32), blocked_distance=None,
                              crossing_mask=empty, tower_blocked=empty, road_control=empty,
                              no_tower_zones=tower, no_cross_zones=span,
                              constraints=SimpleNamespace(tower_radius_m=2.0))
    return storage(problem, np.zeros((*shape, 3), np.uint8), torch.device(device), 2048)


def steer(scene, steps=1):
    a = torch.tensor([[10., 30.]], device=scene.device)
    b = torch.tensor([[110., 30.]], device=scene.device)
    x = torch.zeros((1, MAX_INTERIOR, 2), device=scene.device)
    x[0, :2, 0] = x.new_tensor([-.2, .2])
    for _ in range(steps):
        x = _steering_step(scene, x, torch.zeros_like(x), 0., torch.tensor([2], device=scene.device),
                           a, b, x.new_tensor([100.]))
    return canonical_to_world_torch(x, a, b)[0, :2].cpu().numpy()


def test_pure_span_crossing_pushes_both_safe_towers_to_nearer_side():
    zone = box(56.12, 26., 56.22, 42.)  # 10 cm wide: between adjacent soft raster probes
    start = steer(make_scene(), steps=0)
    assert LineString(start).intersects(zone)
    assert np.array_equal(steer(make_scene(tower=(zone,))), start)
    result = steer(make_scene(span=(zone,)), steps=4)
    assert (result[:, 1] < start[:, 1]).all()
    assert not LineString(result).intersects(zone)


def test_tower_inside_explicit_zone_moves_out_and_accounts_for_base_radius():
    zone = box(32., 25., 49., 49.)
    first = steer(make_scene(tower=(zone,)))[0]
    last = steer(make_scene(tower=(zone,)), steps=5)[0]
    assert first[1] < 30.
    assert last[1] < 25. - 2.


def test_crossing_near_fixed_anchor_steers_first_movable_tower():
    zone = box(21., 28., 23., 40.)
    start = steer(make_scene(), steps=0)
    assert LineString([(10., 30.), start[0]]).intersects(zone)
    result = steer(make_scene(span=(zone,)), steps=5)
    assert not LineString([(10., 30.), result[0]]).intersects(zone)
    np.testing.assert_array_equal(result[1], start[1])


def test_crossing_near_far_end_can_be_cleared_by_pivoting_one_tower():
    zone = box(74., 29., 77., 36.)
    start = steer(make_scene(), steps=0)
    result = steer(make_scene(span=(zone,)))
    np.testing.assert_array_equal(result[0], start[0])
    assert result[1, 1] < start[1, 1]


def test_clear_corridor_in_a_polygon_hole_leaves_route_intact():
    zone = Polygon(box(1, 1, 125, 70).exterior.coords, [box(4, 17, 120, 52).exterior.coords])
    np.testing.assert_array_equal(steer(make_scene(tower=(zone,), span=(zone,))), steer(make_scene(), steps=0))


def test_zone_windows_keep_both_parent_corridor_and_original_samples():
    class ConstantVelocity:
        sample_prior = staticmethod(LocalRouteFlowModel.sample_prior)
        def encode_map(self, patch):
            return (patch,)
        def predict_velocity(self, encoded, x, counts, t, cond):
            return torch.full_like(x, 0.012)

    scene = make_scene(span=(box(3., 65., 7., 68.),))
    a = torch.tensor([[10., 30.], [10., 30.]])
    b = torch.tensor([[110., 30.], [110., 30.]])
    prof = SimpleNamespace(num_samples=2, ode_steps=8, steer_start_step=6, polish_steps=1)
    args = (ConstantVelocity(), scene, a, torch.tensor([2, 2]), a, a, b, 150., prof)
    frozen = sample_steered(*args, torch.Generator().manual_seed(77))
    parent_uv = torch.zeros((2, MAX_INTERIOR, 2))
    parent_uv[:, :2, 0] = torch.tensor([-.15, .15])
    parent_uv[:, :2, 1] = .21
    local = sample_steered(*args, torch.Generator().manual_seed(77),
                           parent_uv=parent_uv, zone_rows=torch.tensor([True, False]))
    torch.testing.assert_close(local[1:], frozen[1:], rtol=0, atol=0)
    assert (local[0, :2, 1] - .21).abs().max() < .06


@pytest.mark.parametrize("device", ["cpu", "cuda"])
def test_full_and_tiled_use_same_polygon_guidance(device):
    if device == "cuda" and not torch.cuda.is_available():
        pytest.skip("CUDA unavailable")
    zones = dict(tower=(box(32., 25., 49., 49.),), span=(box(56., 26., 62., 42.),))
    full = steer(make_scene(**zones, device=device), steps=2)
    tiled = steer(make_scene(**zones, storage=TiledFlowScene, device=device), steps=2)
    np.testing.assert_allclose(full, tiled, atol=1e-4, rtol=0)
    assert full[0, 1] < 29.
