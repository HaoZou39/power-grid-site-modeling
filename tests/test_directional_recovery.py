from dataclasses import replace

import numpy as np
import pytest

from algorithms.routing import global_recovery as recovery, recovery_links as links
from config.project_config import load_default_config
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from test_routing_context import make_problem


def test_incoming_direction_and_remaining_distance_precede_expensive_checks(monkeypatch):
    limits = load_default_config().routing_global_recovery
    ev = CompiledRouteEvaluator(make_problem())
    source = links._HeadingLayer(1, np.array([[10., 8.]]), limits.heading_bins)
    source.costs[0, :2] = [8, 10]
    source.directions[0, :2] = [[1, 0], [0, 1]]
    target = links._HeadingLayer(2, np.array([[9., 9.], [9., 7.], [6., 8.], [11., 7.]]),
                                    limits.heading_bins)
    calls = []
    check = ev.spans_allowed

    def record(starts, ends):
        calls.extend(ends.tolist())
        return check(starts, ends)

    monkeypatch.setattr(ev, "spans_allowed", record)
    audit = dict(span_checks=0, allowed_spans=0)
    links._extend_heading_paths(source, target, False, ev, limits, 32., dict(span_checks=0), audit, lambda: None)
    assert calls == [[9., 9.], [11., 7.]]
    assert audit["turn_rejected"] == audit["length_rejected"] == 1
    assert target.costs[0].min() == pytest.approx(10 + np.sqrt(2))
    assert target.costs[3].min() == pytest.approx(8 + np.sqrt(2))
    assert np.isinf(target.costs[1:3]).all()


def test_prefilter_matches_exhaustive_shortest_prefix_per_heading():
    ev = CompiledRouteEvaluator(make_problem(no_cross_zones=[[[13, 7], [18, 3], [19, 9]]]))
    limits = load_default_config().routing_global_recovery
    rng = np.random.default_rng(402)
    prev = links._HeadingLayer(1, rng.uniform(2, 20, (20, 2)), limits.heading_bins)
    next_layer = links._HeadingLayer(2, rng.uniform(5, 28, (30, 2)), limits.heading_bins)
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
    links._extend_heading_paths(prev, next_layer, False, ev, limits, cap, dict(span_checks=0),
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
    layer = links._HeadingLayer(1, np.array([[9., 6.], [9., 15.]]), limits.heading_bins)
    layer.directions[:, 0] = [1, 0]
    layer.costs[:, 0] = [8, 12]
    pools = [ev.problem.start[None], layer.xy, np.array([[21., 11.]]), ev.problem.end[None]]
    audit = dict(span_checks=0, allowed_spans=0)
    links._prioritize(layer, pools, ev, limits, 45, dict(span_checks=0), audit, lambda: None)
    assert layer.order.tolist() == [1, 0]
    assert audit["preview_exits"] == depth


@pytest.mark.parametrize("side", ["left", "right"])
def test_join_requires_a_valid_turn_on_both_sides(side):
    ev = CompiledRouteEvaluator(make_problem())
    limits = load_default_config().routing_global_recovery
    left = [links._start(ev.problem.start[None], limits), links._HeadingLayer(1, np.array([[9., 8.]]), 1)]
    right = [links._start(ev.problem.end[None], limits), links._HeadingLayer(1, np.array([[19., 8.]]), 1)]
    for layer, dx in [(left[-1], 1), (right[-1], -1)]:
        layer.costs[0, 0] = 10.
        layer.directions[0, 0] = [dx, 0.]
        layer.parents[0, 0] = 0
    def candidates():
        return list(links._join(left, right, ev, limits, 45., dict(span_checks=0),
                                dict(span_checks=0, allowed_spans=0), lambda: None))
    route, = candidates()
    np.testing.assert_array_equal(route.towers, [[9, 8], [19, 8]])
    (left if side == "left" else right)[-1].directions *= -1
    assert not candidates()


def test_reverse_search_preserves_a_longer_approach_hidden_by_heading_bin():
    p = make_problem(end=(13, 22))
    ev = CompiledRouteEvaluator(p)
    limits = replace(load_default_config().routing_global_recovery, max_layer_jump=1)
    pools = [p.start[None], np.array([[9., 7.], [9., 6.5]]), np.array([[14., 8.]]),
             np.array([[12.55, 14.]]), p.end[None]]
    attempt = dict(span_checks=0, allowed_spans=0, over_tower_limit=0)
    args = (pools, ev, limits, 40., dict(span_checks=0), attempt, lambda: None)
    assert not list(links._connect_landings(*args))
    routes = list(links.meet_in_middle(*args))
    assert routes and ev.evaluate(routes[0]).is_feasible
    np.testing.assert_array_equal(routes[0].towers[0], [9, 6.5])


@pytest.mark.parametrize("coords,max_span,expected", [
    ([10, 17], 10, "move_1"),
    ([7, 16], 10, "move_2"),
    ([8, 12], 10, "insert"),
    ([8, 12], 6, None),
])
def test_local_retry_moves_at_most_two_and_inserts_at_most_one(monkeypatch, coords, max_span, expected):
    from modeling.routing.types import RoutingConstraints

    p = make_problem(constraints=RoutingConstraints(max_span, .4, 90, 0, 0))
    limits = replace(load_default_config().routing_global_recovery, local_repair=True,
                     max_layer_jump=1, join_width=64, sampling_windows=[[3, 1]])
    path = np.array([p.start, *[[x, 8.] for x in coords], p.end])
    monkeypatch.setattr(recovery, "find_recovery_corridors",
                        lambda *args: ([path, path], {"levels": [], "budget": None}))
    monkeypatch.setattr(recovery, "_sample_landings", lambda *args: [q[None] for q in path])
    ev = CompiledRouteEvaluator(p)
    route, audit = recovery.recover_global_seed(ev, max_tortuosity=1.5, limits=limits)
    attempt = audit["attempts"][0]
    assert attempt.get("repair_method") == expected
    if expected is None:
        assert route is None and audit["attempts"][1]["repair_status"] == "repeated_break"
    else:
        assert attempt["repair_status"] == "found"
        assert len(route.towers) == 2 + (expected == "insert")
        assert ev.evaluate(route).is_feasible
        if expected == "move_1":
            np.testing.assert_array_equal(route.towers[0], path[1])
    assert audit["span_checks"] == sum(a["span_checks"] for a in audit["attempts"])


def test_last_span_dead_end_can_be_repaired_even_when_jumps_are_allowed(monkeypatch):
    from modeling.routing.types import RoutingConstraints

    p = make_problem(constraints=RoutingConstraints(10, .4, 90, 0, 0))
    limits = replace(load_default_config().routing_global_recovery, local_repair=True, max_layer_jump=3,
                     bidirectional=False, sampling_windows=[[3, 1]], join_width=64)
    path = np.array([p.start, [10, 8], [17, 8], p.end])
    monkeypatch.setattr(recovery, "find_recovery_corridors",
                        lambda *args: ([path], {"levels": [], "budget": None}))
    monkeypatch.setattr(recovery, "_sample_landings", lambda *args: [q[None] for q in path])
    ev = CompiledRouteEvaluator(p)
    route, audit = recovery.recover_global_seed(ev, max_tortuosity=1.5, limits=limits)
    assert route is not None and ev.evaluate(route).is_feasible
    assert audit["attempts"][0]["blocked_after_layer"] == 2
    assert audit["attempts"][0]["repair_method"] == "move_1"
    np.testing.assert_array_equal(route.towers[0], path[1])


def test_shared_raster_restores_scale_specific_interiors():
    from algorithms.routing.recovery_corridors import _CorridorRaster

    p = make_problem(no_cross_zones=[[[2, 2], [25, 2], [25, 21], [2, 21]]])
    bounds = np.array([1, 1]), np.array([28, 26])
    raster = _CorridorRaster(p, *bounds)
    for step in (8, 4, 2, 1, 4, 2, 8):
        core, distance = raster.forbidden_core(step, lambda: None)
        expected = _CorridorRaster(p, *bounds).forbidden_core(step, lambda: None)
        np.testing.assert_array_equal(core, expected[0])
        np.testing.assert_array_equal(distance, expected[1])


@pytest.mark.parametrize("field,value", [
    ("corridor_limit", 6), ("lookahead_layers", 3), ("duplicate_fraction", 1.1),
    ("guidance_strength", np.inf), ("distinct_distance_m", 0), ("probe_width", True),
    ("bidirectional", 0), ("join_width", -1), ("local_repair", 1), ("local_repair_seconds", np.nan),
])
def test_reject_invalid_recovery_limits(field, value):
    with pytest.raises(ValueError, match="routing_global_recovery"):
        replace(load_default_config().routing_global_recovery, **{field: value})


def test_duplicate_check_respects_grid_budget_for_tiny_separation(monkeypatch):
    from algorithms.routing import recovery_guidance

    limits = replace(load_default_config().routing_global_recovery, distinct_distance_m=1.e-40,
                     max_grid_cells=10)
    line = np.array([[0., 0.], [4., 0.], [8., 1.]])
    interpolate = recovery_guidance.shapely.line_interpolate_point

    def bounded(path, distances, normalized):
        assert len(distances) <= limits.max_grid_cells
        return interpolate(path, distances, normalized=normalized)

    monkeypatch.setattr(recovery_guidance.shapely, "line_interpolate_point", bounded)
    assert recovery_guidance.similar(line, [line], limits)
