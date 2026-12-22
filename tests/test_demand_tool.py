import numpy as np
import pytest

from data_tools.demand_tool import generate_demand_points


@pytest.mark.parametrize(("shape", "cell", "seed"), [
    ((2, 1800), (0, 1798), 757),
    ((1799, 2), (1798, 0), 16283),
])
def test_float32_demand_stays_in_the_chosen_buildable_cell(shape, cell, seed):
    mask = np.ones(shape, dtype=np.float32)
    mask[cell] = 0
    points, _, _ = generate_demand_points(1, seed, shape, True, mask)
    assert points.dtype == np.float32
    np.testing.assert_array_equal(np.floor(points[0]), cell[::-1])
