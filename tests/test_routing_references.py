"""Offline reference lines never relax the engineering result."""
from dataclasses import replace

import numpy as np
import pytest

from algorithms.routing.reference_search import search_references
from algorithms.routing.types import RoutingResult
from config.project_config import load_default_config
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.reference_issues import violation_profile
from modeling.routing.types import Route, RoutingConstraints
from test_routing_context import make_problem


def profile(p, towers):
    evaluator = RouteEvaluator(p)
    route = Route(np.asarray(towers, dtype=float).reshape(-1, 2))
    return violation_profile(evaluator, route, evaluator.evaluate(route, report=True))


def test_comparison_prefers_no_contact_then_smaller_gaps_before_cost():
    zone = [[[10., 8.], [15., 8.], [15., 11.], [10., 11.]]]
    p = make_problem(no_cross_zones=zone)
    p = replace(p, building_cluster_zones=p.no_cross_zones, engineering_rules_version=1, highrise_clearance_m=3.)
    cross = profile(p, [])
    near = profile(p, [[10, 6], [15, 6]])
    better = profile(p, [[10, 5.5], [15, 5.5]])
    assert cross.severe_count == 1
    assert near.severe_count == 0 and near.locations == 3
    assert better.key < near.key < cross.key
    assert near.details[1]["gap_m"] == pytest.approx(2.)
    assert near.details[1]["shortfall_m"] == pytest.approx(1.)


def test_road_block_and_span_excess_are_located_and_invalid_inputs_excluded():
    p = make_problem(segments=[[12, 1, 12, 28]], kinds=[0], constraints=RoutingConstraints(15, .4, 90, 1, 0))
    issue = profile(p, [[12, 8]])
    assert issue.severe_count == 1 and issue.locations == 2
    assert issue.details[0]["blocked_by"] == ["road"]
    assert issue.details[1]["shortfall_m"] == 1
    assert profile(p, [[.1, 8]]) is None
    assert profile(p, [[2, 8]]) is None


def empty():
    return RoutingResult([], [], [], 0, 0, 0, 0, [], "generation_limit", 0, 0)


def run(p, result=None, **options):
    config = replace(load_default_config().routing_references, **options)
    result = result or empty()
    search_references(p, result, config, seed=123)
    return result


def test_barrier_can_only_return_diagnostic_contacts_and_verified_new_endpoint_conditions():
    wall = [[[12, 0], [18, 0], [18, 32], [12, 32]]]
    p = make_problem(no_cross_zones=wall)
    original = p.start.copy(), p.end.copy()
    result = run(p)
    assert not result.published_indices and not result.pareto_indices
    near = [item for item in result.references if item.endpoint is None]
    assert near and all(item.profile.severe_count and not item.evaluation.is_feasible for item in near)
    trial = [item for item in result.references if item.endpoint]
    assert {item.endpoint for item in trial} == {"start", "end"}
    for item in trial:
        endpoint = item.endpoint
        assert 0 < np.linalg.norm(getattr(p, endpoint) - getattr(item.problem, endpoint)) <= p.constraints.max_span_m
        other = "end" if endpoint == "start" else "start"
        np.testing.assert_array_equal(getattr(item.problem, other), getattr(p, other))
        assert RouteEvaluator(item.problem).evaluate(item.route).is_feasible
    np.testing.assert_array_equal((p.start, p.end), original)


def test_actual_solution_discovered_in_references_goes_to_official_results():
    result = run(make_problem())
    assert result.published_indices and result.evaluations[result.published_indices[0]].is_feasible
    assert not result.references


def test_only_failing_a_presentation_threshold_does_not_start_reference_search():
    p = make_problem()
    route = Route(np.array([[13., 8.]]))
    result = empty()
    result.routes = [route]
    result.evaluations = [RouteEvaluator(p).evaluate(route)]
    run(replace(p, building_clearance_filter_m=10), result)
    assert result.references == [] and "reference_search" not in result.execution


def test_reference_search_checks_cancellation_and_ignores_no_data():
    def cancel(*args):
        raise RuntimeError("cancelled")
    with pytest.raises(RuntimeError, match="cancelled"):
        search_references(make_problem(), empty(), load_default_config().routing_references, seed=1, reporter=cancel)
    p = make_problem(constraints=RoutingConstraints(10, .4, 90, 0, 0))
    result = run(p, max_seconds=1e-12)
    assert result.execution["reference_search"]["timed_out"]
    assert not result.references


def test_checkpoint_pair_is_preserved_and_its_special_span_never_blames_the_user():
    p = make_problem(no_cross_zones=[[[6, 0], [8, 0], [8, 32], [6, 32]]])
    cp = np.array([11., 8.]), np.array([22., 8.])
    p = replace(p, constraints=replace(p.constraints, max_span_m=10), checkpoint=cp)
    result = run(p)
    assert result.references
    for item in result.references:
        route = item.route
        i = next(i for i, tower in enumerate(route.towers) if np.array_equal(tower, cp[0]))
        np.testing.assert_array_equal(route.towers[i+1], cp[1])
        assert item.evaluation.spans[i+1]["checkpoint_exempt"]

