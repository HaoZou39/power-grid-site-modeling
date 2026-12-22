"""站址到道路的距离公式。

距离由道路线段和 Voronoi 图计算。`site_model.RoadDistance` 调用这里。
改进站路径或道路距离的定义时改这个文件，不改搜索类。
"""

from __future__ import annotations

import torch


def compute_road_distance_loss(
    road_segments_local: torch.Tensor,
    road_voronoi: torch.Tensor,
    pose_batch: torch.Tensor,
    eps: float = 1e-9,
) -> torch.Tensor:
    if road_segments_local.ndim != 2 or road_segments_local.shape[1] != 4:
        raise ValueError("road_segments_local must have shape [N_seg, 4]")
    if road_voronoi.ndim != 2 or road_voronoi.dtype != torch.long:
        raise ValueError("road_voronoi must be a 2D long tensor")
    if pose_batch.ndim != 2 or pose_batch.shape[1] != 3:
        raise ValueError("pose_batch must have shape [B, 3]")
    if not (road_segments_local.device == road_voronoi.device == pose_batch.device):
        raise ValueError("road inputs must be on the same device")
    if not torch.isfinite(road_segments_local).all() or not torch.isfinite(pose_batch).all():
        raise ValueError("road inputs contain NaN or Inf")
    h, w = road_voronoi.shape
    if not h or not w:
        raise ValueError("road_voronoi grid must be nonempty")
    # Labels live at pixel centers. Clamp only the lookup, never the projection point.
    u = (pose_batch[:, 0] - 0.5).clamp(0, w - 1)
    v = (pose_batch[:, 1] - 0.5).clamp(0, h - 1)
    col, row = u.long(), v.long()
    right, bottom = (col + 1).clamp_max(w - 1), (row + 1).clamp_max(h - 1)
    seg_ids = torch.stack(
        [
            road_voronoi[row, col],
            road_voronoi[row, right],
            road_voronoi[bottom, col],
            road_voronoi[bottom, right],
        ],
        dim=1,
    )
    if seg_ids.min() < 0 or seg_ids.max() >= road_segments_local.shape[0]:
        raise ValueError("road_voronoi contains invalid segment ids")
    segments = road_segments_local[seg_ids]
    p = pose_batch[:, None, 0:2]
    a = segments[:, :, 0:2]
    b = segments[:, :, 2:4]
    ab = b - a
    denom = (ab * ab).sum(dim=-1).clamp_min(eps)
    t = ((p - a) * ab).sum(dim=-1) / denom
    t = t.clamp(0.0, 1.0)
    proj = a + t[:, :, None] * ab
    d = torch.sqrt(((p - proj) ** 2).sum(dim=-1) + eps)
    a_frac = u - col
    b_frac = v - row
    weights = torch.stack(
        [
            (1.0 - a_frac) * (1.0 - b_frac),
            a_frac * (1.0 - b_frac),
            (1.0 - a_frac) * b_frac,
            a_frac * b_frac,
        ],
        dim=1,
    )
    return (weights * d).sum(dim=1)

