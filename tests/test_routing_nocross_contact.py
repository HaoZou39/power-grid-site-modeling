"""No-cross contact uses the same exact intersection on CPU and tensor paths."""

import numpy as np
import torch

from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.tensor_evaluator import TensorRouteEvaluator
from modeling.routing.tensor_queries import TensorRouteGeometry
from modeling.routing.types import Route, RoutingConstraints
from test_pilot_tensor_runtime import native_config
from test_routing_context import make_problem


POLYGON = ((10, 10), (16, 10), (16, 16), (10, 16))
CASES = {
    "boundary_tangency": ((8, 10), (18, 10), False),
    "vertex_contact": ((8, 12), (12, 8), False),
    "endpoint_contact": ((4, 10), (10, 10), False),
    "along_boundary": ((10, 10), (16, 10), False),
    "crossing": ((8, 13), (18, 13), False),
    "disjoint": ((2, 2), (8, 8), True),
    "box_overlap_without_contact": ((8, 15), (12, 20), True),
}


def test_span_queries_match_cpu_contact_cases():
    problem = make_problem(no_cross_zones=(POLYGON,), constraints=RoutingConstraints(30, 0.4, 90, 0, 0))
    engine = TensorRouteEvaluator(problem, native_config())
    geometry = TensorRouteGeometry(engine)
    starts = torch.tensor([item[0] for item in CASES.values()], dtype=torch.float64)
    ends = torch.tensor([item[1] for item in CASES.values()], dtype=torch.float64)
    try:
        allowed = geometry.spans(starts, ends).tolist()
    finally:
        engine.close()
    reference = [geometry.reference.span_allowed(a.numpy(), b.numpy()) for a, b in zip(starts, ends)]
    assert allowed == reference
    assert allowed == [item[2] for item in CASES.values()]
    # The disjoint span misses every box. The near miss still needs an exact answer.
    assert geometry.cpu_rechecks == len(CASES) - 1


def test_route_counts_match_cpu_without_reevaluating_a_clean_span():
    problem = make_problem(start=(2, 8), end=(20, 8), no_cross_zones=(POLYGON,),
                           constraints=RoutingConstraints(30, 0.4, 90, 0, 0))
    evaluator = TensorRouteEvaluator(problem, native_config())
    reference = RouteEvaluator(problem)
    routes = [Route(np.zeros((0, 2))), *(
        Route(np.array(towers, dtype=float)) for towers in (
            [[8, 10], [18, 10]],
            [[8, 13], [18, 13]],
            [[4, 4], [6, 6]],
        )
    )]
    try:
        actual = evaluator.evaluate_many(routes)
    finally:
        evaluator.close()
    for route, got in zip(routes, actual):
        expected = reference.evaluate(route)
        assert got.violations["forbidden_crossing_count"] == expected.violations["forbidden_crossing_count"]
        assert got.is_feasible == expected.is_feasible
    assert evaluator.boundary_rechecks == 0
