"""Constrained compiled A* keeps the Python path, cost and check counts."""

import numpy as np
import pytest

from modeling.routing.existing_lines import overlay_existing_lines
from modeling.routing.geometry import sample_dem
from modeling.routing.types import RoutingConstraints
from test_pilot_components import state_for
from test_routing_context import make_problem


def _cost(problem, path):
    elevation = sample_dem(problem.dem, path)
    delta = np.diff(np.column_stack([path, elevation]), axis=0)
    return float(np.linalg.norm(delta, axis=1).sum())


@pytest.mark.parametrize("corridor", [True, False])
def test_constrained_compiled_astar_matches_python_path_and_cost(corridor, monkeypatch):
    import algorithms.routing.pilot_reference.astar as astar
    from modeling.routing.compiled_evaluator import CompiledRouteEvaluator

    landuse = np.zeros((48, 48), dtype=np.int32)
    landuse[10:30, 20:24] = 2
    dem = np.linspace(0, 6, 48 * 48).reshape(48, 48)
    problem = make_problem(landuse=landuse, dem=dem, start=(3.0, 6.0), end=(44.0, 40.0),
                           constraints=RoutingConstraints(12.0, 1.0, 90, 0, 0),
                           no_tower_zones=(((18, 8), (24, 8), (24, 14), (18, 14)),),
                           no_cross_zones=(((22, 16), (28, 16), (28, 36), (22, 36)),))
    problem = overlay_existing_lines(problem, [{"id": "line-1", "points": [[8, 20], [16, 28], [20, 22]]}], 1)

    def run(compiled):
        if not compiled:
            monkeypatch.setattr(astar, "CompiledRouteEvaluator", type("Off", (), {}))
        state = state_for(problem)
        state.adapter.evaluator = CompiledRouteEvaluator(problem)
        state.adapter.problem = problem
        path = astar.metric_astar(state, 4, corridor=corridor)
        monkeypatch.undo()
        return path, state.diagnostics["astar_expanded_nodes"], state.adapter.node_checks

    compiled, python = run(True), run(False)
    assert compiled[0] is not None and python[0] is not None
    np.testing.assert_array_equal(compiled[0], python[0])
    assert _cost(problem, compiled[0]) == _cost(problem, python[0])
    assert compiled[1:] == python[1:]


def test_strict_wall_and_corridor_crossing_stay_distinct(monkeypatch):
    import algorithms.routing.pilot_reference.astar as astar
    from modeling.routing.compiled_evaluator import CompiledRouteEvaluator

    problem = make_problem(start=(4.0, 16.0), end=(28.0, 16.0),
                           constraints=RoutingConstraints(10.0, 0.8, 90, 0, 0),
                           no_cross_zones=(((14, 0), (18, 0), (18, 32), (14, 32)),))

    def run(compiled, corridor):
        if not compiled:
            monkeypatch.setattr(astar, "CompiledRouteEvaluator", type("Off", (), {}))
        state = state_for(problem)
        state.adapter.evaluator = CompiledRouteEvaluator(problem)
        path = astar.metric_astar(state, 4, corridor=corridor)
        monkeypatch.undo()
        return path

    assert run(True, False) is None and run(False, False) is None
    corridor_compiled, corridor_python = run(True, True), run(False, True)
    assert corridor_compiled is not None
    np.testing.assert_array_equal(corridor_compiled, corridor_python)
