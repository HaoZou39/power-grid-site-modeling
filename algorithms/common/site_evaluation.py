"""Batch evaluation and fixed normalization samples for site search and reporting."""

from __future__ import annotations

import numpy as np
import torch

from algorithms.common.scalarization import compute_normalization_from_samples
from algorithms.common.weiszfeld import compute_demand_ideal_value
from config.project_config import AlgorithmCommonConfig, ModelingConfig
from modeling.context import SiteProblemContext, soft_obstacle_tensor
from modeling.evaluator import evaluate_site_objectives
from modeling.pose import decode_raw_pose


def evaluate_raw_pose_batch(
    problem: SiteProblemContext,
    modeling: ModelingConfig,
    raw_pose_batch: np.ndarray,
    pose_bounds: tuple[float, float, float, float] | None = None,
) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    raw = torch.as_tensor(raw_pose_batch, dtype=torch.float32, device=problem.device)
    with torch.no_grad():
        pose = decode_raw_pose(raw, problem.dem.shape, modeling.rect_w_m, modeling.rect_h_m, pose_bounds)
    return evaluate_pose_batch(problem, modeling, pose)


def evaluate_pose_batch(
    problem: SiteProblemContext,
    modeling: ModelingConfig,
    pose_batch: np.ndarray | torch.Tensor,
) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Decoded `[N, 3]` poses in 1 m local meters, not raw search genes."""

    pose = torch.as_tensor(pose_batch, dtype=torch.float32, device=problem.device)
    with torch.no_grad():
        objectives_t = evaluate_site_objectives(
            problem.dem_tensor,
            soft_obstacle_tensor(problem),
            problem.road_segments_tensor,
            problem.road_voronoi_tensor,
            problem.demand_points_tensor,
            problem.demand_weights_tensor,
            pose,
            modeling.rect_w_m,
            modeling.rect_h_m,
            modeling.soft_mask_sharpness,
        )
    objectives = {name: value.detach().cpu().numpy().astype(np.float64) for name, value in objectives_t.items()}
    return pose.detach().cpu().numpy().astype(np.float64), objectives


def compute_normalization(
    problem: SiteProblemContext,
    modeling: ModelingConfig,
    common: AlgorithmCommonConfig,
) -> dict[str, float | int]:
    if common.normalization_samples <= 0:
        raise ValueError("normalization_samples must be positive")
    rng = np.random.default_rng(common.normalization_seed)
    raw = rng.normal(size=(common.normalization_samples, 3)).astype(np.float32)
    _, objectives = evaluate_raw_pose_batch(problem, modeling, raw)
    demand_ideal = compute_demand_ideal_value(
        problem.demand_points,
        problem.demand_weights,
        common.weiszfeld_max_iters,
        common.weiszfeld_tol,
        common.weiszfeld_eps,
    )
    return compute_normalization_from_samples(
        objectives,
        demand_ideal,
        common.normalization_scale_percentile,
        common.normalization_samples,
        common.normalization_seed,
    )
