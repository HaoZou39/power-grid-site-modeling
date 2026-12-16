from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from algorithms.routing.pilot_reference import hybrid
from algorithms.routing.pilot_reference.global_detour import detour_trials
from config.project_config import load_default_config
from modeling.routing.types import Route
from test_pilot_components import state_for
from test_routing_context import make_problem


BOUNDS = SimpleNamespace(lower=0, upper=4)


def route(*towers):
    return Route(np.asarray(towers, dtype=float).reshape(-1, 2))


def prepared(*, run_limit=4):
    problem = make_problem(no_cross_zones=[[[12, 6], [16, 6], [16, 10], [12, 10]]])
    state = state_for(problem)
    settings = load_default_config()
    state.detour_settings = replace(settings, routing_detour=replace(
        settings.routing_detour, enabled=True, failed_rrt_attempts=2,
        max_attempts_per_generation=1, max_attempts_per_run=run_limit))
    init = state.budget.window("initialization", 3)
    crossing = state.score(route((7, 8), (24, 8)), init)
    guide = state.score(route((12, 13), (16, 13)), init)
    assert crossing.evaluation.violations["forbidden_crossing_count"] == 1 and guide.evaluation.is_feasible
    return state, crossing, guide


def build(state, parent):
    window = state.budget.window("global_search", 1)
    return hybrid.build_population(state, BOUNDS, window, 1, category="global",
                                   include_astar=False, include_rrt=True, fallback=[parent])


@pytest.mark.parametrize("towers", [((7, 8), (14, 12), (24, 8)), ((2, 24), (28, 24))])
def test_repair_replaces_tree_attempts_and_scores_exact_towers_once(monkeypatch, towers):
    from algorithms.routing import local_detour
    state, crossing, guide = prepared()
    expected = route(*towers)
    actual = []
    monkeypatch.setattr(hybrid, "rrt_seed", lambda *_args, **kwargs: actual.append("rrt"))

    def repair(evaluator, selected, *, guides, **kwargs):
        actual.append("repair")
        assert selected is crossing.route
        assert guide.route in guides
        return expected, {"status": "found", "elapsed_s": .01}

    monkeypatch.setattr(local_detour, "repair_local_detour", repair)
    candidates = build(state, guide)
    assert actual == ["rrt", "rrt", "repair"]
    assert len(candidates) == 1 and candidates[0].route is expected and candidates[0].evaluation.is_feasible
    assert state.budget.counts == {"initialization": 2, "global_search": 1}
    assert state.budget.records[candidates[0].evaluation_index][0] is expected
    assert state.origins[candidates[0].key] == "global_local_detour"
    assert state.diagnostics["local_detour_reallocated_rrt_attempts"] == 2
    assert state.diagnostics["global_sources"] == {"local_detour": 1}


@pytest.mark.parametrize("reason", ["duplicate", "tower_bounds", "evaluation_rejected"])
def test_invalid_or_already_known_geometry_does_not_enter_population(monkeypatch, reason):
    from algorithms.routing import local_detour
    state, original, guide = prepared()
    result = {"duplicate": guide.route, "tower_bounds": route(*(5 * [(8, 8)])),
              "evaluation_rejected": route((7, 8), (23, 8))}[reason]
    monkeypatch.setattr(local_detour, "repair_local_detour",
                        lambda *args, **kwargs: (result, {"status": "found", "elapsed_s": .01}))
    proposals = list(detour_trials(state, [guide], BOUNDS, state.budget.window("global_search", 1)))
    assert proposals == [None]
    assert state.diagnostics["local_detour_outcomes"] == {reason: 1}
    assert state.budget.counts.get("global_search", 0) == int(reason == "evaluation_rejected")
    assert state.detour_pool.tried == {original.key}
    state.budget.completed_generations = state.config.max_generations - 1
    remaining = list(detour_trials(state, [guide], BOUNDS, state.budget.window("global_search", 1)))
    # A rejected proposal is itself a new evaluated crossing in the archive.
    assert remaining == ([None] if reason == "evaluation_rejected" else [])


def test_one_attempt_per_generation_and_task_cap(monkeypatch):
    from algorithms.routing import local_detour
    state, _, guide = prepared(run_limit=2)
    state.config = replace(state.config, max_generations=3)
    init = state.budget.window("initialization", 2)
    for x in (8, 9):
        state.score(route((x, 8), (24, 8)), init)
    monkeypatch.setattr(local_detour, "repair_local_detour",
                        lambda *args, **kwargs: (None, {"status": "no_path", "elapsed_s": 0.}))
    results = []
    for generation in range(3):
        state.budget.completed_generations = generation
        results.append(list(detour_trials(state, [guide], BOUNDS, state.budget.window("global_search", 1))))
    assert results == [[None], [None], []]
    assert len(state.detour_pool.tried) == state.diagnostics["local_detour_attempts"] == 2


def test_no_crossing_candidates_preserve_random_stream_and_original_inputs(monkeypatch):
    from algorithms.routing import local_detour
    def unexpected(*args, **kwargs):
        pytest.fail("planner invoked without a conflicting span")
    monkeypatch.setattr(local_detour, "repair_local_detour", unexpected)
    runs = []
    for enabled in (False, True):
        state, crossing, guide = prepared()
        del state.candidates[crossing.key]
        if not enabled:
            state.detour_settings = None
        monkeypatch.setattr(hybrid, "rrt_seed", lambda *_args, **kwargs: None)
        rows = build(state, guide)
        runs.append(([c.key for c in rows], state.adapter.python_rng.getstate(), state.diagnostics))
    assert runs[0] == runs[1]


def test_actual_geometry_joins_the_global_pool_with_original_outer_towers(monkeypatch):
    state, crossing, guide = prepared()
    monkeypatch.setattr(hybrid, "rrt_seed", lambda *_args, **kwargs: None)
    # Keep enough wall time for the first compilation on a cold CI machine.
    state.detour_settings = replace(state.detour_settings, routing_detour=replace(
        state.detour_settings.routing_detour, max_seconds_per_attempt=8.))
    result, = build(state, guide)
    assert state.diagnostics["local_detour_accepted"] == 1
    assert result.evaluation.is_feasible
    np.testing.assert_array_equal(result.route.towers[[0, -1]], crossing.route.towers)
    assert state.origins[result.key] == "global_local_detour"


@pytest.mark.parametrize("has_window", [False, True])
def test_unsuccessful_detours_preserve_all_tree_attempts_and_random_draws(monkeypatch, has_window):
    from algorithms.routing import local_detour
    snapshots = []
    monkeypatch.setattr(local_detour, "local_conflict_windows",
                        lambda *args, **kwargs: ((1, 2),) if has_window else None)
    monkeypatch.setattr(local_detour, "repair_local_detour",
                        lambda *args, **kwargs: (None, {"status": "no_candidate", "elapsed_s": 0.}))
    for enabled in (False, True):
        state, _, guide = prepared()
        if not enabled:
            state.detour_settings = None
        tries = []
        monkeypatch.setattr(hybrid, "rrt_seed", lambda *_a, **_k: tries.append(state.adapter.python_rng.random()))
        selected = build(state, guide)
        snapshots.append((tries, state.adapter.python_rng.getstate(), [c.key for c in selected], state.budget.counts))
        assert state.diagnostics.get("local_detour_reallocated_rrt_attempts", 0) == 0
        assert state.diagnostics.get("local_detour_attempts", 0) == int(enabled and has_window)
    assert snapshots[0] == snapshots[1]


def test_later_generations_see_new_conflicts_after_a_budget_pause(monkeypatch):
    from algorithms.routing import local_detour
    state, crossing, guide = prepared(run_limit=2)
    state.config = replace(state.config, max_generations=8)
    offered = []
    def record(_evaluator, route, **kwargs):
        offered.append(route.towers.tobytes())
        return None, {"status": "no_candidate", "elapsed_s": 0.}
    monkeypatch.setattr(local_detour, "repair_local_detour", record)
    for gen in range(5):
        state.budget.completed_generations = gen
        if gen == 1:
            later = state.score(route((8, 8), (24, 8)), state.budget.window("offspring", 1))
        list(detour_trials(state, [guide], BOUNDS, state.budget.window("global_search", 1)))
        assert len(offered) == (1 if gen < 4 else 2)
    assert offered == [crossing.key, later.key]


@pytest.mark.parametrize("has_anchor", [False, True])
def test_successful_detour_preserves_ordinary_fill_bases(monkeypatch, has_anchor):
    from algorithms.routing import local_detour
    state, crossing, guide = prepared()
    repaired = route((7, 8), (14, 12), (24, 8))
    parent_paths = [state.adapter.path(c.route) for c in (crossing, guide)]
    anchor = state.adapter.path(route((10, 12), (19, 12)))
    monkeypatch.setattr(hybrid, "metric_astar", lambda *args, **kwargs: anchor if has_anchor else None)
    monkeypatch.setattr(hybrid, "rrt_seed", lambda *args, **kwargs: None)
    monkeypatch.setattr(local_detour, "repair_local_detour",
                        lambda *args, **kwargs: (repaired, {"status": "found", "elapsed_s": 0.}))
    fill_inputs = []
    def choose(bases):
        fill_inputs.append([path.tobytes() for path in bases])
        return bases[0]
    monkeypatch.setattr(state.adapter.python_rng, "choice", choose)
    monkeypatch.setattr(hybrid, "sample_route", lambda *args: route((9, 13), (20, 13)))
    rows = hybrid.build_population(state, BOUNDS, state.budget.window("global_search", 2), 2, category="global",
                                   include_astar=False, include_rrt=True, anchor_for_fill=True,
                                   fallback=[crossing, guide])
    expected = ([anchor] if has_anchor else parent_paths) + [state.adapter.path(repaired)]
    assert [state.origins[c.key] for c in rows] == ["global_local_detour", "global_fill"]
    assert fill_inputs == [[path.tobytes() for path in expected]]
