from __future__ import annotations

import torch
import pytest

from modeling.demand_model import compute_demand_distance_loss
from modeling.dem_model import compute_dem_soft_loss
from modeling.masks import compute_soft_footprint
from modeling.obstacle_model import compute_obstacle_soft_loss
from modeling.pose import decode_raw_pose
from modeling.road_model import compute_road_distance_loss


@pytest.mark.parametrize("vertical", [True, False])
def test_road_interpolation_uses_pixel_centers_and_original_pose(model_device, vertical):
    segments = torch.tensor([[0.5, 0., 0.5, 1.], [1.5, 0., 1.5, 1.]], device=model_device)
    labels = torch.tensor([[0, 1]], device=model_device)
    x = torch.tensor([0., 0.5, 0.75, 1., 1.5, 2.], device=model_device)
    poses = torch.stack([x, torch.full_like(x, 0.5), torch.zeros_like(x)], 1)
    if not vertical:
        segments = segments[:, [1, 0, 3, 2]]
        labels = labels.T
        poses = poses[:, [1, 0, 2]]
    poses.requires_grad_()
    loss = compute_road_distance_loss(segments, labels, poses)
    # At 0.75 the two distances 0.25 and 0.75 carry weights 0.75 and 0.25.
    expected = x.new_tensor([0.5, 0., 0.375, 0.5, 0., 0.5])
    torch.testing.assert_close(loss, expected, atol=4e-5, rtol=0)
    loss.sum().backward()
    assert torch.isfinite(poses.grad).all()
    assert poses.grad[2, 0 if vertical else 1].item() == pytest.approx(1.)


def test_distance_with_large_finite_demand_weights(model_device):
    points = torch.tensor([[0., 0.], [4., 0.]], device=model_device)
    pose = torch.tensor([[1., 0., 0.]], device=model_device)
    weights = torch.full((2,), 2e38, device=model_device)
    torch.testing.assert_close(compute_demand_distance_loss(points, weights, pose), pose.new_tensor([2.]))


def test_obstacle_validation_finds_values_outside_the_footprint_with_bounded_memory(model_device, monkeypatch):
    obstacle = torch.zeros((1, 1, 128, 128), device=model_device)
    grid = torch.zeros((1, 2, 2, 2), device=model_device)
    weights = torch.ones((1, 2, 2), device=model_device)
    isfinite = torch.isfinite

    def bounded_isfinite(tensor):
        assert tensor.numel() < obstacle.numel(), "allocated a scene-sized finite mask"
        return isfinite(tensor)

    monkeypatch.setattr(torch, "isfinite", bounded_isfinite)
    assert compute_obstacle_soft_loss(obstacle, grid, weights).item() == 0
    for bad in (float("nan"), float("inf"), -float("inf")):
        obstacle[0, 0, 0, 0] = bad
        with pytest.raises(ValueError, match="NaN or Inf"):
            compute_obstacle_soft_loss(obstacle, grid, weights)


def test_soft_objectives_stay_on_device_and_backpropagate(model_device: torch.device) -> None:
    h, w = 64, 64
    y = torch.arange(h, dtype=torch.float32, device=model_device)[:, None]
    x = torch.arange(w, dtype=torch.float32, device=model_device)[None, :]
    dem = (0.2 * x + 0.5 * y)[None, None, :, :]
    obstacle = torch.zeros((1, 1, h, w), dtype=torch.float32, device=model_device)
    obstacle[:, :, 25:34, 28:36] = 1.0

    road_segments = torch.tensor(
        [[0.0, 8.0, 63.0, 8.0], [12.0, 0.0, 12.0, 63.0]],
        dtype=torch.float32,
        device=model_device,
    )
    road_voronoi = torch.zeros((h, w), dtype=torch.long, device=model_device)
    road_voronoi[:, :32] = 1

    demand_points = torch.tensor(
        [[8.0, 8.0], [48.0, 52.0], [30.0, 18.0]],
        dtype=torch.float32,
        device=model_device,
    )
    demand_weights = torch.tensor([1.0, 2.0, 1.5], dtype=torch.float32, device=model_device)

    raw_pose = torch.tensor(
        [[0.0, 0.0, 0.0], [0.4, -0.6, 0.2]],
        dtype=torch.float32,
        device=model_device,
        requires_grad=True,
    )
    pose = decode_raw_pose(raw_pose, (h, w), rect_w_m=8.0, rect_h_m=6.0)
    footprint = compute_soft_footprint(pose, 8.0, 6.0, (h, w), sharpness=8.0)

    losses = {
        "dem": compute_dem_soft_loss(dem, footprint["grid"], footprint["weights"]),
        "obstacle": compute_obstacle_soft_loss(obstacle, footprint["grid"], footprint["weights"]),
        "road": compute_road_distance_loss(road_segments, road_voronoi, pose),
        "demand": compute_demand_distance_loss(demand_points, demand_weights, pose),
    }

    total = torch.zeros((), dtype=torch.float32, device=model_device)
    for loss in losses.values():
        assert loss.shape == (2,)
        assert loss.device == model_device
        assert torch.isfinite(loss).all()
        total = total + loss.sum()

    total.backward()
    assert raw_pose.grad is not None
    assert raw_pose.grad.device == model_device
    assert torch.isfinite(raw_pose.grad).all()

