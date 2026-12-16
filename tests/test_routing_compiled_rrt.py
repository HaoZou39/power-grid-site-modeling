"""Compiled RRT must follow the Python tree, including exact zone and line pauses."""

import numpy as np
import pytest

from algorithms.routing.pilot_reference.adapter import PilotAdapter
from algorithms.routing.pilot_reference.rrt import compiled_rrt_path, corridor_extension_allowed, rrt_path
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.existing_lines import overlay_existing_lines
from modeling.routing.types import RoutingConstraints
from test_routing_context import make_problem


def _run(problem, *, corridor, seed, max_iters, goal_bias, min_step, max_step, free_attempts):
    upper = np.array([problem.frame.width, problem.frame.height], dtype=float)
    python_adapter = PilotAdapter(CompiledRouteEvaluator(problem), seed)
    compiled_adapter = PilotAdapter(CompiledRouteEvaluator(problem), seed)
    events = []

    def sample_free():
        for _ in range(free_attempts):
            point = np.array([python_adapter.python_rng.uniform(0, size) for size in upper])
            ok = python_adapter.tower_allowed(point)
            events.append((1, point[0], point[1], float(ok), np.nan, np.nan, 0.0))
            if ok:
                return point
        return None

    def extension_allowed(path, target, fixed_endpoint=False):
        if corridor:
            ok = corridor_extension_allowed(python_adapter.evaluator, path, target, fixed_endpoint=fixed_endpoint)
        else:
            ok = python_adapter.extension_allowed(path, target, fixed_endpoint=fixed_endpoint)
        parent = np.asarray(path[-1], dtype=float)
        point = np.asarray(target, dtype=float)
        events.append((2, point[0], point[1], float(ok), parent[0], parent[1], float(fixed_endpoint)))
        return ok

    stats = {"rrt_iterations": 0}
    python_path = rrt_path(problem.start, problem.end, upper, max_iters=max_iters, goal_bias=goal_bias,
        min_step=min_step, max_step=max_step, python_rng=python_adapter.python_rng,
        numpy_rng=python_adapter.numpy_rng, sample_free=sample_free, extension_allowed=extension_allowed,
        stats=stats)
    trace = np.full((max_iters * (free_attempts + 4), 7), np.nan)
    compiled_stats = {"rrt_iterations": 0}
    compiled_path = compiled_rrt_path(compiled_adapter, upper, max_iters=max_iters, goal_bias=goal_bias,
        min_step=min_step, max_step=max_step, free_attempts=free_attempts, corridor=corridor,
        stats=compiled_stats, trace=trace)
    return {
        "python_path": python_path, "compiled_path": compiled_path, "events": events,
        "trace": trace, "python_stats": stats, "compiled_stats": compiled_stats,
        "python_adapter": python_adapter, "compiled_adapter": compiled_adapter,
    }


def _assert_same(problem, **kwargs):
    ran = _run(problem, **kwargs)
    python_path, compiled_path = ran["python_path"], ran["compiled_path"]
    assert (python_path is None) == (compiled_path is None)
    if python_path is not None:
        np.testing.assert_array_equal(python_path, compiled_path)
    assert ran["python_stats"] == ran["compiled_stats"]
    assert ran["python_adapter"].python_rng.getstate() == ran["compiled_adapter"].python_rng.getstate()
    python_numpy = ran["python_adapter"].numpy_rng.get_state()
    compiled_numpy = ran["compiled_adapter"].numpy_rng.get_state()
    assert python_numpy[0] == compiled_numpy[0]
    np.testing.assert_array_equal(python_numpy[1], compiled_numpy[1])
    assert python_numpy[2:] == compiled_numpy[2:]
    assert ran["python_adapter"].node_checks == ran["compiled_adapter"].node_checks
    assert ran["python_adapter"].edge_checks == ran["compiled_adapter"].edge_checks
    events = np.asarray(ran["events"], dtype=float)
    used = ran["trace"][:len(events)]
    assert ran["trace"].shape[0] > len(events)
    np.testing.assert_allclose(used, events, equal_nan=True)
    assert np.isnan(ran["trace"][len(events):]).all()
    return ran


def _line(problem, points):
    return overlay_existing_lines(problem, [{"id": "line-1", "points": points}], 0)


ARGS = dict(seed=11, max_iters=48, goal_bias=0.35, min_step=4.0, max_step=12.0, free_attempts=6)


@pytest.mark.parametrize("corridor", [False, True])
def test_compiled_rrt_matches_python_without_vector_constraints(corridor):
    land = np.zeros((32, 32), dtype=np.int32)
    land[14:18, 4:8] = 2
    problem = make_problem(landuse=land, start=(3.2, 6.4), end=(27.5, 24.2),
                           constraints=RoutingConstraints(12, 0.6, 70, 0, 0))
    _assert_same(problem, corridor=corridor, **ARGS)


@pytest.mark.parametrize("corridor", [False, True])
def test_compiled_rrt_matches_python_for_a_far_no_tower_zone(corridor):
    problem = make_problem(start=(8, 16), end=(26, 16), constraints=RoutingConstraints(12, 0.8, 80, 0, 0),
                           no_tower_zones=(((0.4, 0.4), (1.6, 0.4), (1.6, 1.8), (0.4, 1.8)),))
    ran = _assert_same(problem, corridor=corridor, **ARGS)
    assert ran["compiled_adapter"].rrt_profile["exact_tower"] < ran["compiled_adapter"].node_checks


@pytest.mark.parametrize("corridor", [False, True])
def test_compiled_rrt_matches_python_for_a_corridor_no_tower_zone(corridor):
    # The first goal-biased step lands inside the polygon, so the pause is not optional.
    problem = make_problem(start=(4, 10), end=(28, 18), constraints=RoutingConstraints(14, 1.0, 60, 0, 0),
                           no_tower_zones=(((12, 8), (18, 8), (18, 16), (12, 16)),))
    ran = _assert_same(problem, corridor=corridor, seed=2, max_iters=16, goal_bias=1.0,
                       min_step=10.0, max_step=10.0, free_attempts=4)
    assert ran["compiled_adapter"].rrt_profile["exact_tower"] > 0


@pytest.mark.parametrize("corridor", [False, True])
def test_compiled_rrt_matches_python_for_a_no_cross_zone(corridor):
    problem = make_problem(start=(4, 8), end=(28, 8), constraints=RoutingConstraints(16, 0.5, 90, 0, 0),
                           no_cross_zones=(((10, 8), (18, 8), (18, 14), (10, 14)),))
    ran = _assert_same(problem, corridor=corridor, **ARGS)
    # Corridor growth does not consult no-cross polygons. Strict growth does.
    if corridor:
        assert ran["compiled_adapter"].rrt_profile["exact_extension"] == 0
    else:
        assert ran["compiled_adapter"].rrt_profile["exact_extension"] > 0


def test_compiled_rrt_matches_python_for_an_existing_line():
    problem = _line(make_problem(start=(4, 6), end=(28, 20), constraints=RoutingConstraints(14, 1.2, 70, 0, 0)),
                    [[4, 6], [28, 20]])
    ran = _assert_same(problem, corridor=False, seed=4, max_iters=16, goal_bias=1.0,
                       min_step=8.0, max_step=8.0, free_attempts=4)
    assert ran["compiled_adapter"].rrt_profile["exact_tower"] > 0


def test_blocked_extension_rejected_before_polygon_callback():
    land = np.zeros((32, 32), dtype=np.int32)
    land[8, 12] = 2
    problem = make_problem(landuse=land, start=(4, 8), end=(28, 8),
                           constraints=RoutingConstraints(10, 1, 90, 0, 0),
                           no_cross_zones=(((6, 7), (7, 7), (7, 9), (6, 9)),))
    ran = _assert_same(problem, corridor=False, seed=3, max_iters=8, goal_bias=1.0,
                       min_step=8., max_step=8., free_attempts=2)
    assert ran["compiled_path"] is None
    assert ran["compiled_adapter"].edge_checks == 8
    assert ran["compiled_adapter"].rrt_profile["exact_extension"] == 0


def test_proven_clear_span_still_checks_target_on_an_existing_line():
    from dataclasses import replace
    from shapely.geometry import Polygon, box

    p = make_problem(landuse=np.zeros((64, 64), dtype=np.int32), start=(16, 20), end=(48, 20),
                     constraints=RoutingConstraints(15, 1, 90, 0, 0, parallel_line_clearance_m=0.))
    courtyard = Polygon(box(1, 1, 62, 62).exterior.coords, holes=[box(5, 5, 58, 58).exterior.coords])
    p = _line(replace(p, no_cross_zones=(courtyard,)), [[28, 10], [28, 38]])
    ran = _assert_same(p, corridor=False, seed=3, max_iters=8, goal_bias=1.0,
                       min_step=12., max_step=12., free_attempts=2)
    assert ran["compiled_path"] is None
    profile = ran["compiled_adapter"].rrt_profile
    assert profile["exact_extension"] == 0 and profile["exact_tower"] == 8


def test_compiled_rrt_matches_python_with_zones_and_an_existing_line():
    problem = make_problem(start=(4, 8), end=(28, 22), constraints=RoutingConstraints(14, 1.0, 50, 0, 0),
                           no_tower_zones=(((12, 10), (16, 10), (16, 15), (12, 15)),),
                           no_cross_zones=(((18, 12), (22, 12), (22, 18), (18, 18)),))
    problem = _line(problem, [[6, 18], [26, 18]])
    _assert_same(problem, corridor=False, **ARGS)


def test_fixed_endpoint_inside_a_no_tower_zone_stays_exempt():
    problem = make_problem(start=(4, 8), end=(28, 8), constraints=RoutingConstraints(30, 0.5, 90, 0, 0),
                           no_tower_zones=(((27.2, 7.2), (29.2, 7.2), (29.2, 9.2), (27.2, 9.2)),))
    ran = _assert_same(problem, corridor=False, seed=3, max_iters=20, goal_bias=1.0, min_step=6.0,
                       max_step=30.0, free_attempts=4)
    assert ran["compiled_path"] is not None
    np.testing.assert_array_equal(ran["compiled_path"][-1], problem.end)


def test_no_feasible_extension_consumes_the_same_budget():
    land = np.full((32, 32), 2, dtype=np.int32)
    problem = make_problem(landuse=land, start=(2, 2), end=(30, 30), constraints=RoutingConstraints(8, 0.4, 90, 0, 0))
    ran = _assert_same(problem, corridor=False, seed=9, max_iters=24, goal_bias=0.2, min_step=2.0,
                       max_step=8.0, free_attempts=3)
    assert ran["compiled_path"] is None
    assert ran["compiled_stats"]["rrt_iterations"] == 24


def test_compiled_rrt_checkpoint_still_runs_every_64_iterations():
    land = np.full((32, 32), 2, dtype=np.int32)
    problem = make_problem(landuse=land, start=(2, 2), end=(30, 30), constraints=RoutingConstraints(6, 0.4, 90, 0, 0))
    adapter = PilotAdapter(CompiledRouteEvaluator(problem), 1)
    seen = []

    def checkpoint():
        seen.append(len(seen))
        if len(seen) == 2:
            raise RuntimeError("cancelled")

    stats = {"rrt_iterations": 0}
    with pytest.raises(RuntimeError, match="cancelled"):
        compiled_rrt_path(adapter, np.array([32.0, 32.0]), max_iters=200, goal_bias=0.0, min_step=2.0,
                          max_step=8.0, free_attempts=2, corridor=True, checkpoint=checkpoint, stats=stats)
    assert seen == [0, 1]
    assert stats["rrt_iterations"] == 64
    assert adapter.python_rng.random() >= 0
