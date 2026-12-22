"""Site-model inheritance. These tests do not run a search."""

import numpy as np
import pytest
import torch

from algorithms.common.scalarization import OBJECTIVE_NAMES
from algorithms.common.search import SiteSearch
from algorithms.cma_es.cma_es import CmaEsSearch
from modeling.evaluator import compute_hard_constraints, evaluate_site_objectives
from modeling.site_model import (
    DemandDistance,
    DemSoft,
    ObstacleCountConstraint,
    ObstacleSoft,
    RoadDistance,
    SiteConstraint,
    SiteModel,
    SiteObjective,
    default_site_model,
)


def test_default_model_keeps_the_pareto_objective_names() -> None:
    model = default_site_model()
    names = [item.name for item in model.objectives]
    assert list(OBJECTIVE_NAMES) == [name for name in names if name in OBJECTIVE_NAMES]
    assert "obstacle_soft" in names
    assert all(isinstance(item, SiteObjective) for item in model.objectives)
    assert isinstance(model.constraint, SiteConstraint)
    assert [type(item) for item in model.objectives] == [DemSoft, ObstacleSoft, RoadDistance, DemandDistance]


@pytest.mark.parametrize("misaligned", ["obstacle", "road_voronoi"])
def test_only_requested_objectives_require_aligned_grids(misaligned):
    obstacle = torch.zeros((1, 1, 8, 16 if misaligned == "obstacle" else 8))
    voronoi = torch.zeros((16 if misaligned == "road_voronoi" else 8, 8), dtype=torch.long)
    inputs = (
        torch.zeros((1, 1, 8, 8)), obstacle, torch.tensor([[1., 0., 1., 8.]]), voronoi,
        torch.zeros((1, 2)), None, torch.tensor([[3.5, 3.5, 0.]]), 2., 2., 8.,
    )
    values = default_site_model().evaluate_objectives(*inputs, objective_names=("dem_soft",))
    assert values["dem_soft"].item() == 0.
    with pytest.raises(ValueError, match=misaligned):
        evaluate_site_objectives(*inputs)


def test_hard_constraints_reject_misaligned_mask_even_when_indices_fit():
    with pytest.raises(ValueError, match="obstacle"):
        compute_hard_constraints(
            np.zeros((8, 8)), np.zeros((16, 8)), torch.tensor([[3.5, 3.5, 0.]]), 2., 2., "cpu"
        )


@pytest.mark.parametrize("device", ["cpu", "cuda"])
def test_dem_soft_rechecks_nonfinite_cells_outside_the_footprint(device):
    from modeling.dem_model import compute_dem_soft_loss

    if device == "cuda" and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    shared = np.zeros((1, 1, 32, 32), dtype=np.float32)
    dem = torch.from_numpy(shared).to(device)
    grid = torch.zeros((1, 1, 1, 2), device=device)
    weight = torch.ones((1, 1, 1), device=device)
    assert compute_dem_soft_loss(dem, grid, weight).item() == 0.
    for invalid in (np.nan, np.inf, -np.inf):
        if device == "cpu":
            shared[0, 0, 0, 0] = invalid
        else:
            dem[0, 0, 0, 0] = invalid
        with pytest.raises(ValueError, match="NaN or Inf"):
            compute_dem_soft_loss(dem, grid, weight)


def test_constraint_subclass_is_what_the_model_reports() -> None:
    class Marked(ObstacleCountConstraint):
        def metrics(self, dem, obstacle_mask, pose_batch, rect_w_m, rect_h_m, device="cuda"):
            reported = super().metrics(dem, obstacle_mask, pose_batch, rect_w_m, rect_h_m, device)
            return {**reported, "constraint_violation": reported["obstacle_hard_count"] + 7}

    dem = np.zeros((6, 6), dtype=np.float32)
    mask = np.zeros((6, 6), dtype=np.float32)
    pose = torch.tensor([[2.5, 2.5, 0.0]])
    reported = SiteModel((), Marked()).hard_metrics(dem, mask, pose, 2.0, 2.0, device="cpu")
    assert float(reported["constraint_violation"][0]) == 7.0
    assert float(reported["obstacle_hard_count"][0]) == 0.0


def test_cma_es_uses_the_same_search_parent() -> None:
    assert issubclass(CmaEsSearch, SiteSearch)
    assert CmaEsSearch(object(), object()).algorithm_name == "cma_es"
