"""Keep scalar CPU front traversal, cutoff ties and tournament inputs exact."""

import numpy as np
import pytest

from algorithms.common import nsga2
from algorithms.guided_search.cpu_selection import rank_and_select


def check_selection(objectives, violation, keep):
    def population():
        return [nsga2.Individual(np.array([i]), row.copy(), cv)
                for i, (row, cv) in enumerate(zip(objectives, violation))]

    reference = population()
    if keep is not None:
        reference = nsga2.select_population(reference, keep)
    nsga2.nondominated_sort(reference)
    actual = rank_and_select(population(), keep)
    for field in ("genes", "rank", "crowding"):
        np.testing.assert_array_equal([getattr(p, field) for p in actual], [getattr(p, field) for p in reference])


@pytest.mark.parametrize("nobj", [1, 2, 3, 4, 5])
def test_cpu_selection_matches_scalar_fronts_including_ties(nobj):
    rng = np.random.default_rng(436)
    for _ in range(5):
        objectives = rng.integers(-2, 3, (42, nobj)).astype(float)
        for cv in (np.zeros(42), rng.integers(-2, 3, 42), rng.integers(1, 4, 42)):
            for keep in (None, 1, 12, 21, 41):
                check_selection(objectives, cv, keep)


def test_cpu_selection_unordered_and_infinite_values():
    obj = np.array([[2., 1.], [2., 0.], [np.inf, 0.], [1., 0.], [1., 2.], [-np.inf, 2.]])
    for cv in (np.zeros(6), np.array([np.nan, 1., -1., np.inf, np.nan, 1.])):
        for keep in (None, 2, 5):
            check_selection(obj, cv, keep)
    obj[1, 0] = np.nan
    check_selection(obj, np.zeros(6), 3)


def test_cpu_selection_resolves_one_ulp_objective_and_violation_differences():
    high = np.nextafter(1., np.inf)
    low = np.nextafter(1., 0.)
    obj = np.array([[1., high], [1., 1.], [low, high], [low, 1.], [1., low], [high, low]])
    for cv in (np.zeros(6), np.array([1., high, 1., low, high, 1.])):
        for keep in (None, 2, 3, 5):
            check_selection(obj, cv, keep)
