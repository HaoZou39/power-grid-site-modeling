from dataclasses import replace

import numpy as np
import pytest

from algorithms.routing import global_recovery as recovery
from config.project_config import load_default_config
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from test_routing_context import make_problem


def test_incoming_direction_and_remaining_distance_precede_expensive_checks(monkeypatch):
    limits = load_default_config().routing_global_recovery
    ev = CompiledRouteEvaluator(make_problem())
    source = recovery._HeadingLayer(1, np.array([[10., 8.]]), limits.heading_bins)
    source.costs[0, :2] = [8, 10]
    source.directions[0, :2] = [[1, 0], [0, 1]]
    target = recovery._HeadingLayer(2, np.array([[9., 9.], [9., 7.], [6., 8.], [11., 7.]]),
                                    limits.heading_bins)
    calls = []
    check = ev.spans_allowed

    def record(starts, ends):
        calls.extend(ends.tolist())
        return check(starts, ends)

    monkeypatch.setattr(ev, "spans_allowed", record)
    audit = dict(span_checks=0, allowed_spans=0)
    recovery._extend_heading_paths(source, target, False, ev, limits, 32., dict(span_checks=0), audit, lambda: None)
    assert calls == [[9., 9.], [11., 7.]]
    assert audit["turn_rejected"] == audit["length_rejected"] == 1
    assert target.costs[0].min() == pytest.approx(10 + np.sqrt(2))
    assert target.costs[3].min() == pytest.approx(8 + np.sqrt(2))
    assert np.isinf(target.costs[1:3]).all()


def test_prefilter_matches_exhaustive_shortest_prefix_per_heading():
    ev = CompiledRouteEvaluator(make_problem(no_cross_zones=[[[13, 7], [18, 3], [19, 9]]]))
    limits = load_default_config().routing_global_recovery
    rng = np.random.default_rng(402)
    prev = recovery._HeadingLayer(1, rng.uniform(2, 20, (20, 2)), limits.heading_bins)
    next_layer = recovery._HeadingLayer(2, rng.uniform(5, 28, (30, 2)), limits.heading_bins)
    for i in range(len(prev.xy)):
        for j in range(4):
            angle = rng.uniform(-np.pi, np.pi)
            prev.directions[i, j] = [np.cos(angle), np.sin(angle)]
            prev.costs[i, j] = rng.uniform(5, 30)
    cap = 38
    expected = np.full_like(next_layer.costs, np.inf)
    for i, a in enumerate(prev.xy):
        for j, b in enumerate(next_layer.xy):
            dist = np.linalg.norm(b - a)
            if dist < .8 or dist > 30 or not ev.span_allowed(a, b):
                continue
            unit = (b - a) / dist
            h = int((np.arctan2(*unit[::-1]) + np.pi) * limits.heading_bins / (2 * np.pi)) % limits.heading_bins
            for k in range(4):
                cost = prev.costs[i, k] + dist
                if unit @ prev.directions[i, k] >= 0 and cost + np.linalg.norm(ev.problem.end - b) <= cap:
                    expected[j, h] = min(expected[j, h], cost)
    recovery._extend_heading_paths(prev, next_layer, False, ev, limits, cap, dict(span_checks=0),
                                   dict(span_checks=0, allowed_spans=0), lambda: None)
    np.testing.assert_allclose(next_layer.costs, expected)


def test_coarse_diversity_includes_two_sides_and_shared_entrances():
    from scipy.sparse import csr_matrix
    from algorithms.routing.recovery_corridors import _CorridorRaster
    from algorithms.routing.recovery_guidance import diversify, similar

    p = make_problem(start=(2, 16), end=(30, 16))
    limits = replace(load_default_config().routing_global_recovery, distinct_distance_m=1., duplicate_fraction=.8)
    nodes = np.array([p.start, p.end, [5, 16], [27, 16], [16, 16], [16, 9], [16, 23]])
    a = [0, 1, 2, 2, 2, 3, 3, 3]
    b = [2, 3, 4, 5, 6, 4, 5, 6]
    graph = csr_matrix((np.linalg.norm(nodes[a] - nodes[b], axis=1), (a, b)), shape=(7, 7))
    saved = graph.data.copy()
    raster = _CorridorRaster(p, np.zeros(2, int), np.full(2, 32))
    primary = nodes[[0, 2, 4, 3, 1]]
    options = diversify(graph, nodes, primary, raster, limits, lambda: None)
    assert [name for name, path in options] == ["left", "right"]
    assert options[0][1][2, 1] < 16 < options[1][1][2, 1]
    assert similar(primary + .01, [primary], limits)
    assert not similar(options[0][1], [options[1][1]], limits)
    np.testing.assert_array_equal(graph.data, saved)


def test_alternative_is_refined_only_after_primary_failed(monkeypatch):
    p = make_problem(no_cross_zones=[[[12, 4], [18, 4], [18, 14], [12, 14]]])
    ev = CompiledRouteEvaluator(p)
    limits = replace(load_default_config().routing_global_recovery, sampling_windows=[[.02, .02]],
                     max_landings=3, max_layer_jump=1)
    alternative = np.array([p.start, (11, 16), (20, 16), p.end])
    calls = []

    def search(problem, k, limits, check, options, guide):
        calls.append(guide)
        if guide is None:
            options["alternatives"] = [("left", alternative), ("right", alternative)]
            return [np.array([p.start, p.end])], {"levels": [], "budget": None}
        return [guide], {"levels": [], "budget": "corridor_band"}

    monkeypatch.setattr(recovery, "find_recovery_corridors", search)
    route, report = recovery.recover_global_seed(ev, max_tortuosity=1.5, limits=limits)
    assert len(calls) == 2 and report["selected_strategy"] == "left"
    assert ev.evaluate(route).is_feasible


def test_interior_mask_never_skips_a_legal_span():
    from algorithms.routing.recovery_corridors import _CorridorRaster
    from algorithms.routing.recovery_guidance import crosses_core

    p = make_problem(no_cross_zones=[[[10, 2], [16, 8], [10, 20]]])
    ev = CompiledRouteEvaluator(p)
    r = _CorridorRaster(p, np.array([2, 1]), np.array([24, 24]))
    core, _ = r.forbidden_core(1, lambda: None)
    a, b = np.random.default_rng(512).uniform(1, 30, (2, 1000, 2))
    blocked = crosses_core(a, b, r.origin, core)
    assert blocked.any()
    assert not ev.spans_allowed(a[blocked], b[blocked]).any()


@pytest.mark.parametrize("depth", [1, 2])
def test_lookahead_prefers_open_exit_but_retains_the_other_arrival(depth):
    ev = CompiledRouteEvaluator(make_problem(no_cross_zones=[[[14, 3], [17, 3], [17, 10], [14, 10]]]))
    limits = replace(load_default_config().routing_global_recovery, lookahead_layers=depth)
    layer = recovery._HeadingLayer(1, np.array([[9., 6.], [9., 15.]]), limits.heading_bins)
    layer.directions[:, 0] = [1, 0]
    layer.costs[:, 0] = [8, 12]
    pools = [ev.problem.start[None], layer.xy, np.array([[21., 11.]]), ev.problem.end[None]]
    audit = dict(span_checks=0, allowed_spans=0)
    recovery._prioritize(layer, pools, ev, limits, 45, dict(span_checks=0), audit, lambda: None)
    assert layer.order.tolist() == [1, 0]
    assert audit["preview_exits"] == depth
