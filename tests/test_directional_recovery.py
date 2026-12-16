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
