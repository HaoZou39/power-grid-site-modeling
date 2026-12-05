"""Guided-search objectives, exact CPU footprint counts and haul queries."""

from __future__ import annotations

import numpy as np
import torch

from .context import building_hard_mask, soft_obstacle_tensor
from .haul_field import query_exact
from .pose import decode_raw_pose
from .site_model import default_site_model


class NumpySiteEvaluator:
    def __init__(self, problem, modeling, field, *, include_demand=False, pose_bounds=None, batch_size=None):
        self.problem, self.modeling, self.field = problem, modeling, field
        self.pose_bounds = pose_bounds
        if batch_size is not None and batch_size < 1:
            raise ValueError("evaluation_batch_size must be positive")
        self.batch_size = batch_size
        self.names = ("dem_soft", "demand_distance") if include_demand else ("dem_soft",)
        self.mask = building_hard_mask(problem)
        if self.mask.shape != problem.dem.shape or not np.isfinite(self.mask).all():
            raise ValueError("building mask must be finite and match the DEM shape")
        self.model = default_site_model()

    @torch.no_grad()
    def __call__(self, raw: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        problem, model = self.problem, self.modeling
        pose = decode_raw_pose(torch.as_tensor(raw, dtype=torch.float32, device=problem.device),
            problem.dem.shape, model.rect_w_m, model.rect_h_m, self.pose_bounds)
        parts = []
        chunks = (pose,) if self.batch_size is None else pose.split(self.batch_size)
        for chunk in chunks:
            values = self.model.evaluate_objectives(problem.dem_tensor, soft_obstacle_tensor(problem),
                problem.road_segments_tensor, problem.road_voronoi_tensor,
                problem.demand_points_tensor, problem.demand_weights_tensor, chunk,
                model.rect_w_m, model.rect_h_m, model.soft_mask_sharpness, self.names)
            parts.append(torch.stack([values[name] for name in self.names], dim=1))
        objectives = torch.cat(parts).cpu().numpy().astype(np.float64)
        decoded = pose.cpu().numpy().astype(np.float64)
        violation = self.model.constraint.numpy_violation(self.mask, decoded, model.rect_w_m, model.rect_h_m)
        haul, blocked = query_exact(self.field, decoded[:, :2])
        return np.concatenate((objectives, haul), axis=1), violation + blocked
