"""Exact constrained NSGA-II selection with the scalar CPU backend's tie order."""

import numpy as np
from numba import njit

from algorithms.common import nsga2
from algorithms.common.nsga2 import Individual


@njit(cache=True)
def _dominates(left, right):
    better = False
    for j in range(left.size):
        if left[j] > right[j]:
            return False
        better |= left[j] < right[j]
    return better


@njit(cache=True, nogil=True)
def _front_ranks(objectives, violation, lex_order):
    """A dominator must precede its candidate in lexicographic order."""
    n = len(lex_order)
    ranks = np.empty(n, dtype=np.intp)
    heads = np.full(n, -1, dtype=np.intp)
    following = np.empty(n, dtype=np.intp)
    group_start = front_count = 0
    for pos, row in enumerate(lex_order):
        if pos:
            previous = lex_order[pos - 1]
            if violation[row] != violation[previous]:
                group_start = front_count
            elif np.array_equal(objectives[row], objectives[previous]):
                ranks[row] = ranks[previous]
                continue
        lo, hi = group_start, front_count
        while lo < hi:
            mid = (lo + hi) // 2
            member = heads[mid]
            while member >= 0 and not _dominates(objectives[member], objectives[row]):
                member = following[member]
            # A dominance chain reaches every earlier front within this group.
            if member >= 0:
                lo = mid + 1
            else:
                hi = mid
        ranks[row] = lo
        following[row] = heads[lo]
        heads[lo] = row
        if lo == front_count:
            front_count += 1
    return ranks


@njit(cache=True, nogil=True)
def _restore_front_order(objectives, violation, order, offsets):
    """The scalar traversal releases each row when its last dominator is visited."""
    released_by = np.full(len(order), -1, dtype=np.intp)
    for rank in range(1, len(offsets) - 1):
        start, end = offsets[rank], offsets[rank + 1]
        if violation[order[start]] != violation[order[start - 1]]:
            # Every row in the preceding violation group dominates this whole front.
            continue
        front = order[start:end]
        for row in front:
            for pos in range(start - 1, offsets[rank - 1] - 1, -1):
                if _dominates(objectives[order[pos]], objectives[row]):
                    released_by[row] = pos
                    break
        front[:] = front[np.argsort(released_by[front], kind="mergesort")]
    return released_by


def rank_and_select(population: list[Individual], keep: int | None = None) -> list[Individual]:
    """Rank initial parents in place, or select and rescore the next parents."""
    objectives = np.stack([person.objectives for person in population])
    violation = np.maximum([person.violation for person in population], 0.0)
    if np.isnan(objectives).any() or np.isnan(violation).any():
        # Unordered comparisons need the original pairwise rules.
        survivors = population if keep is None else nsga2.select_population(population, keep)
        nsga2.nondominated_sort(survivors)
        return survivors
    if keep is not None:
        cutoff = np.partition(violation, keep - 1)[keep - 1]
        eligible = np.flatnonzero(violation <= cutoff)
        population = [population[i] for i in eligible]
        objectives, violation = objectives[eligible], violation[eligible]

    lex_order = np.lexsort((*objectives.T[::-1], violation))
    ranks = _front_ranks(objectives, violation, lex_order)
    order = np.argsort(ranks, kind="stable")
    offsets = np.r_[0, np.cumsum(np.bincount(ranks))]
    released_by = _restore_front_order(objectives, violation, order, offsets)
    survivors = []
    for rank, (start, end) in enumerate(zip(offsets[:-1], offsets[1:])):
        front = order[start:end].tolist()
        for row in front:
            population[row].rank = rank
        nsga2._assign_crowding(population, front)
        if keep is None:
            continue
        slots = keep - len(survivors)
        if len(front) > slots:
            front = sorted(front, key=lambda row: population[row].crowding, reverse=True)[:slots]
            # New row order breaks release ties when the survivors are ranked again.
            nsga2._assign_crowding(population, sorted(front, key=released_by.__getitem__))
        survivors.extend(population[row] for row in front)
        if len(survivors) == keep:
            break
    return population if keep is None else survivors
