import numpy as np
import pytest

from algorithms.common.weiszfeld import compute_demand_ideal_value, compute_weighted_geometric_median
from config.project_config import load_default_config


@pytest.mark.parametrize(("xs", "weights", "median", "ideal"), [
    ([0, 1, 2, 6, 21], None, 2, 5.2),
    ([0, 1, 4], [3, 1, 1], 0, 1),
    ([4, 1, 0], [1, 0, 3], 0, 1),
    ([0, 1, 1, 2], [1, 2, 1, 1], 1, 0.4),
    ([1, 1], [1, 1], 1, 0),
    ([0, 2], [1e308, 1e308], 1, 1),
])
def test_demand_median_at_and_away_from_initial_center(xs, weights, median, ideal):
    cfg = load_default_config().common
    options = dict(max_iters=cfg.weiszfeld_max_iters, tol=cfg.weiszfeld_tol, eps=cfg.weiszfeld_eps)
    points = np.column_stack((xs, np.zeros(len(xs))))
    result = compute_weighted_geometric_median(points, weights, **options)
    np.testing.assert_allclose(result, [median, 0.], atol=2 * cfg.weiszfeld_tol)
    assert compute_demand_ideal_value(points, weights, **options) == pytest.approx(ideal, abs=2 * cfg.weiszfeld_tol)
