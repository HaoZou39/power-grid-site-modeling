"""不可建设区域的重叠公式。

`compute_obstacle_soft_loss` 是软重叠，给单目标搜索做惩罚。
`compute_obstacle_hard_loss` 统计硬足迹压到的禁止格，不参与反向传播。
"""

from __future__ import annotations

import math

import numpy as np
import torch
import torch.nn.functional as F
from numba import njit

from .masks import TensorHardFootprint, _rectangle_leaves_grid, raster_is_finite


@njit(cache=True, nogil=True)
def compute_cpu_obstacle_violation(mask, poses, rect_w_m, rect_h_m):
    """Count the scalar footprint's forbidden and outside pixels without storing indices."""
    if mask.ndim != 2 or mask.size == 0:
        raise ValueError("building mask must be a non-empty 2D array")
    if poses.ndim != 2 or poses.shape[1] != 3 or not np.isfinite(poses).all():
        raise ValueError("poses must be finite with shape [B, 3]")
    if not (0 < rect_w_m < np.inf and 0 < rect_h_m < np.inf):
        raise ValueError("rectangle dimensions must be positive and finite")
    height, width = mask.shape
    half_diag = 0.5 * math.sqrt(rect_w_m**2 + rect_h_m**2)
    result = np.empty(len(poses), dtype=np.float32)
    for i in range(len(poses)):
        x = np.float64(poses[i, 0])
        y = np.float64(poses[i, 1])
        theta = np.float64(poses[i, 2])
        cos_t, sin_t = math.cos(theta), math.sin(theta)
        col_min, col_max = math.floor(x - half_diag - 1), math.ceil(x + half_diag + 1)
        row_min, row_max = math.floor(y - half_diag - 1), math.ceil(y + half_diag + 1)
        inside, forbidden, outside = 0, 0, 0
        for row in range(row_min, row_max + 1):
            dy = row + 0.5 - y
            for col in range(col_min, col_max + 1):
                dx = col + 0.5 - x
                if abs(cos_t * dx + sin_t * dy) <= rect_w_m / 2 and abs(-sin_t * dx + cos_t * dy) <= rect_h_m / 2:
                    if 0 <= row < height and 0 <= col < width:
                        inside += 1
                        forbidden += mask[row, col] > 0
                    else:
                        outside += 1
        if not inside:
            raise ValueError("hard footprint contains no pixels")
        if not outside and _rectangle_leaves_grid(x, y, theta, rect_w_m, rect_h_m, height, width):
            outside = 1
        result[i] = np.float32(forbidden) + np.float32(outside)
    return result


def compute_obstacle_tensor_violation(obstacle_mask: torch.Tensor, footprint: TensorHardFootprint) -> torch.Tensor:
    forbidden = obstacle_mask[footprint.rows, footprint.cols] > 0
    count = (footprint.inside & forbidden).sum((1, 2))
    return (count + footprint.outside_count).to(torch.float64)


def compute_obstacle_soft_loss(
    obstacle_mask: torch.Tensor,
    grid: torch.Tensor,
    soft_mask: torch.Tensor,
) -> torch.Tensor:
    if obstacle_mask.shape[:2] != (1, 1):
        raise ValueError(f"obstacle_mask must have shape [1, 1, H, W], got {tuple(obstacle_mask.shape)}")
    if not (obstacle_mask.device == grid.device == soft_mask.device):
        raise ValueError("obstacle_mask, grid, and soft_mask must be on the same device")
    if not raster_is_finite(obstacle_mask) or not torch.isfinite(grid).all() or not torch.isfinite(soft_mask).all():
        raise ValueError("obstacle soft loss inputs contain NaN or Inf")
    b = grid.shape[0]
    patch = F.grid_sample(
        obstacle_mask.expand(b, -1, -1, -1),
        grid,
        mode="bilinear",
        padding_mode="border",
        align_corners=False,
    )
    values = patch[:, 0, :, :]
    denom = soft_mask.sum(dim=(1, 2)).clamp_min(torch.finfo(obstacle_mask.dtype).eps)
    return (soft_mask * values).sum(dim=(1, 2)) / denom


def compute_obstacle_hard_loss(
    obstacle_mask: np.ndarray,
    hard_indices: list[np.ndarray],
    device: str = "cuda",
) -> dict[str, torch.Tensor]:
    if obstacle_mask.ndim != 2 or obstacle_mask.size == 0 or not np.isfinite(obstacle_mask).all():
        raise ValueError("obstacle_mask must be a finite non-empty 2D array")
    counts: list[float] = []
    ratios: list[float] = []
    for idx in hard_indices:
        if idx.ndim != 2 or idx.shape[1] != 2 or idx.size == 0:
            raise ValueError("hard_indices entries must have shape [N, 2]")
        values = obstacle_mask[idx[:, 0], idx[:, 1]] > 0
        counts.append(float(np.count_nonzero(values)))
        ratios.append(float(np.mean(values)))
    return {
        "obstacle_hard_count": torch.tensor(counts, dtype=torch.float32, device=device),
        "obstacle_hard_ratio": torch.tensor(ratios, dtype=torch.float32, device=device),
    }

