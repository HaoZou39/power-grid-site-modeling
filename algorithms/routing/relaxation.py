"""Largest common cap on highrise and road setbacks at which a bounded quick search connects."""

from time import perf_counter

import numpy as np

from modeling.routing.endpoint_preflight import unreachable_endpoints

from .evaluation_budget import EvaluationBudget
from .strict_seed import eligible
from .types import ENGINEERING_DISCONNECTED

FEASIBLE, DISCONNECTED, NOT_FOUND, UNREACHABLE = "feasible", "disconnected", "not_found", "endpoint_unreachable"


class _Deadline(Exception):
    pass


def capped(originals, cap):
    """(highrise_clearance_m, road_setback_m) under one cap; neither value becomes stricter."""
    return tuple(min(value, cap) for value in originals)


def probe(problem, config, seconds, reporter=None):
    """Initialization and recovery only. The recovery's own certificate decides `disconnected`."""
    from modeling.routing.evaluation_session import evaluation_session
    from .components import builtin_components
    from .initial_recovery import recover_initial_population

    if unreachable_endpoints(problem):
        return UNREACHABLE
    started = perf_counter()

    def report(stage, message):
        if reporter is not None:
            reporter(message)
        if perf_counter() - started >= seconds:
            raise _Deadline

    with evaluation_session(problem, config) as evaluator:
        budget = EvaluationBudget(evaluator, None, started)
        try:
            initial = builtin_components(config).initializer(evaluator, config, np.random.default_rng(config.seed), budget, report)
            recover_initial_population(initial, evaluator, budget, report, seed=config.seed)
        except _Deadline:
            pass
        if any(eligible(problem, route, evaluation) for route, evaluation in budget.records):
            return FEASIBLE
        return DISCONNECTED if budget.stop_reason == ENGINEERING_DISCONNECTED else NOT_FOUND


def find_cap(originals, test, step):
    """Bisect on multiples of `step` in [0, max(originals)). The original values are known to fail.

    Returns the largest passing cap (or None) and every tested level in order.
    """
    levels = []

    def passes(cap):
        started = perf_counter()
        outcome = test(cap)
        levels.append({"cap_m": cap, "highrise_clearance_m": capped(originals, cap)[0],
                       "road_setback_m": capped(originals, cap)[1], "outcome": outcome,
                       "elapsed_s": perf_counter() - started})
        return outcome == FEASIBLE

    if not passes(0.):
        return None, levels
    low, high = 0, int(np.ceil(max(originals) / step))
    while high - low > 1:
        mid = (low + high) // 2
        if passes(mid * step):
            low = mid
        else:
            high = mid
    return low * step, levels
