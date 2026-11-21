"""Conservative proof that a fixed endpoint has no possible neighboring tower."""

import math

import numpy as np

from .geometry import DISTANCE_TOL_M


def unreachable_endpoints(problem) -> tuple[str, ...]:
    span = problem.constraints.max_span_m
    if math.hypot(*(problem.end - problem.start)) <= span + DISTANCE_TOL_M:
        return ()
    width, height = problem.frame.width, problem.frame.height
    half_diagonal = math.sqrt(.5)
    reach = min(span + half_diagonal + DISTANCE_TOL_M, math.hypot(width, height) + 1)
    radius = problem.constraints.tower_radius_m
    # The stored distance field is float32. Only reject cells with strict slack.
    inner = radius - half_diagonal - 2 * np.finfo(np.float32).eps * max(1., radius)
    return tuple(name for name in ("start", "end")
                 if not _possible_neighbor(problem, getattr(problem, name), reach, inner))


def _possible_neighbor(problem, endpoint, reach, inner):
    x, y = endpoint
    left = max(0, math.floor(x - reach))
    right = min(problem.frame.width, math.ceil(x + reach))
    top = max(0, math.floor(y - reach))
    bottom = min(problem.frame.height, math.ceil(y + reach))
    dx2 = (np.arange(left, right) + .5 - x) ** 2
    for row in range(top, bottom, 128):
        last = min(bottom, row + 128)
        window = np.s_[row:last, left:right]
        dy2 = (np.arange(row, last) + .5 - y) ** 2
        possible = dx2[None, :] + dy2[:, None] <= reach * reach
        possible &= ~problem.tower_blocked[window] & np.isfinite(problem.dem[window])
        if inner > 0:
            for field in (problem.blocked_distance, problem.missing_distance):
                if field is not None:
                    possible &= field[window] > inner
        if possible.any():
            return True
    return False
