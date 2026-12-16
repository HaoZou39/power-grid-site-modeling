from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from algorithms.routing.flow_matching import rewrite
from algorithms.routing.flow_matching.model import MAX_INTERIOR
from algorithms.routing.flow_matching.rewrite import FlowRewriter
from algorithms.routing.flow_matching.zone_windows import ZoneWindowPool
from algorithms.routing.pilot_reference.tensor_geometry import PilotTensorGeometry
from algorithms.routing.pilot_reference.tensor_runtime import TensorRunState
from config.project_config import load_default_config
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.geometry import horizontal_tortuosity
from modeling.routing.tensor_evaluator import TensorRouteEvaluator
from modeling.routing.tensor_queries import TensorRouteGeometry
from modeling.routing.tensor_types import TowerBatch
from modeling.routing.types import Route, RoutingConstraints
from shapely.geometry import Polygon
from test_pilot_components import state_for
from test_pilot_tensor_runtime import native_config
from test_routing_context import make_problem


# Less than one raster pixel. A span crosses it while both tower footprints miss it.
CROSS = [(225., 218.), (225.2, 218.), (225.2, 230.), (225., 230.)]


def setup_flow(*, crossing=(CROSS,), tower=(), max_span=75, start=(136, 224), end=(312, 224), clusters=()):
    p = make_problem(landuse=np.zeros((448, 448), dtype=np.uint8), start=start, end=end,
                     no_cross_zones=crossing, no_tower_zones=tower, constraints=RoutingConstraints(max_span, .4, 90, 0, 0))
    p = replace(p, building_cluster_zones=tuple(Polygon(ring) for ring in clusters))
    cfg = native_config("cpu")
    host = state_for(p, config=cfg)
    engine = TensorRouteEvaluator(p, cfg)
    host.budget.evaluator = engine
    state = TensorRunState(host, PilotTensorGeometry(TensorRouteGeometry(engine), cfg), torch.Generator())
    profile = replace(load_default_config().routing.flow_matching, n_targets=1, num_samples=1)
    fm = FlowRewriter(profile, 123, np.zeros((448, 448, 3), dtype=np.uint8))
    fm.device = state.device
    return fm, state


def score(state, *routes):
    return state.score(TowerBatch.from_routes(routes, state.device), state.budget.window("initialization", len(routes)))


def line(y):
    return Route(np.array([[194., y], [254., y]]))


@pytest.mark.parametrize("kind", ["span", "footprint"])
def test_precise_conflict_located_even_after_parent_left_population(kind):
    # For the tower test only the rim hits a polygon, the center remains clear.
    near_tower = [(194.2, 224.), (194.3, 224.), (194.3, 225.), (194.2, 225.)]
    fm, state = setup_flow(crossing=(CROSS,) if kind == "span" else (),
                           tower=(near_tower,) if kind == "footprint" else ())
    parent = score(state, line(224))
    valid_population = score(state, line(244))
    culprit = "forbidden_crossing_count" if kind == "span" else "blocked_tower_count"
    values = RouteEvaluator(state.problem).evaluate(line(224)).violations
    assert values[culprit] == 1 and sum(values.values()) == 1
    targets = fm._select_windows(valid_population, state)
    assert len(targets) == 1 and targets[0]["zone_parent_id"] == parent.ids.item()
    assert (targets[0]["start_i"], targets[0]["m"]) == (0, 2)
    assert fm.stats["fm_zone_conflict_routes"] == fm.stats["fm_zone_targets_selected"] == 1


@pytest.mark.parametrize("proposed_y,qualified", [(238., True), (224., False), (315., True)])
def test_zone_candidate_must_pass_complete_line_and_publication_gates(monkeypatch, proposed_y, qualified):
    fm, state = setup_flow(max_span=128)
    score(state, line(224))
    incumbent = score(state, line(244))
    proposed = line(proposed_y)
    ev = RouteEvaluator(state.problem).evaluate(proposed)
    if proposed_y == 224.:
        assert ev.violations["forbidden_crossing_count"] > 0
    else:
        assert ev.is_feasible
        assert (horizontal_tortuosity(proposed.points(state.problem.start, state.problem.end))
                > load_default_config().routing_result.max_tortuosity) == (proposed_y == 315.)

    def sample(_model, _scene, patches, counts, conditions, a, b, span, profile, generator, *, parent_uv, zone_rows):
        assert zone_rows.tolist() == [True]
        torch.testing.assert_close(parent_uv[0, :2, 1], a.new_zeros(2))
        # Chord is parallel to x, true anchor-to-anchor distance is 176 m.
        uv = a.new_zeros((1, 1, MAX_INTERIOR, 2))
        uv[0, 0, :2] = (torch.tensor(proposed.towers, dtype=a.dtype) - (a + b) / 2) / 176.
        return uv

    monkeypatch.setattr(rewrite, "load_model", lambda device: object())
    monkeypatch.setattr(rewrite, "sample_steered", sample)
    fm.cache = SimpleNamespace(extract_patches=lambda *args: None)
    result = fm(incumbent, SimpleNamespace(lower=1, upper=3), state, lambda merged: merged.take([-1]))
    assert fm.stats["fm_zone_candidates"] == 1
    assert fm.stats["fm_zone_qualified"] == fm.stats["fm_zone_survivors"] == int(qualified)
    assert len(state.budget.records) == 2 + int(qualified)
    if qualified:
        route, actual = state.budget.records[result.ids.item()]
        assert actual.is_feasible
        np.testing.assert_allclose(route.towers, proposed.towers, atol=1e-4)
    else:
        assert result.ids.tolist() == incumbent.ids.tolist()


def test_auto_cluster_ignores_unrelated_hand_drawn_crossing_without_loading_model(monkeypatch):
    far = [(190., 70.), (200., 70.), (200., 80.), (190., 80.)]
    fm, state = setup_flow(crossing=(CROSS, far), clusters=(far,))
    fm.conflicts_only = True
    parents = score(state, line(224.))
    assert not state.budget.records[0][1].is_feasible
    monkeypatch.setattr(rewrite, "make_flow_scene", lambda *args: pytest.fail("No cluster influence"))
    monkeypatch.setattr(rewrite, "load_model", lambda *args: pytest.fail("No cluster influence"))
    result = fm(parents, SimpleNamespace(lower=1, upper=3), state, None)
    assert result is parents
    assert fm.stats["fm_zone_conflict_routes"] == fm.stats["fm_zone_targets_selected"] == 0


def test_conflict_crop_near_scene_edge_uses_real_in_bounds_towers():
    zone = [(225., 39.), (225.2, 39.), (225.2, 46.), (225., 46.)]
    fm, state = setup_flow(crossing=(zone,), start=(136, 42), end=(312, 42), clusters=(zone,))
    fm.conflicts_only = True
    parents = score(state, line(42.))
    points = line(42.).points(state.problem.start, state.problem.end)
    assert not fm._window_geometry_valid(points, 2, 75)[0]
    assert fm._select_windows(parents, state)[0]["zone_parent_id"] == 0
    assert fm.stats["fm_zone_partial_crop_targets"] == 1
    points[1, 1] = -1.
    assert not fm._window_geometry_valid(points, 2, 75, zone=True)[0]


def test_window_makes_both_sides_of_conflicting_spans_movable():
    from algorithms.routing.flow_matching.zone_windows import conflict_window
    # Two successive spans share the center tower. Three free towers permit either side to move.
    points = np.column_stack((np.arange(7) * 60., np.zeros(7)))
    def fit(sub, count, span, *, zone=False):
        return True, .8, 0., np.zeros((count, 2))
    window = conflict_window(points, np.array([], dtype=int), np.array([2, 3]), 75., fit, max_length=540.)
    assert (window["start_i"], window["m"]) == (1, 3)


@pytest.mark.parametrize("tower_count,crossing_count,expected_towers", [
    (130, 0, 96), (0, 130, 0), (130, 130, 48), (130, 10, 86), (10, 130, 10),
])
def test_zone_geometry_shortlist_shares_one_budget(monkeypatch, tower_count, crossing_count, expected_towers):
    fm, state = setup_flow(tower=(CROSS,))
    records = state.budget.records
    keys = []
    for idx in range(tower_count + crossing_count):
        is_tower = idx < tower_count
        defects = 1 + idx % 4
        total = defects + 10 * (idx % 3)
        route = line(float(idx))
        ev = SimpleNamespace(is_feasible=False, violation=total, violations={
            "blocked_tower_count": defects if is_tower else 0,
            "forbidden_crossing_count": 0 if is_tower else defects,
        })
        records.append((route, ev))
        keys.append((defects, total, idx))

    # Record every route sent to the exact checker, including those it rejects.
    checked = []
    def tower_hits(index, towers, radius):
        checked.append(int(towers[0, 1]))
        return np.zeros(len(towers), dtype=bool)

    def span_hits(index, starts, ends):
        checked.append(int(ends[0, 1]))
        return np.zeros(len(starts), dtype=bool)

    index_type = type(state.problem.zone_index)
    monkeypatch.setattr(index_type, "tower_hits", tower_hits)
    monkeypatch.setattr(index_type, "span_hits", span_hits)
    pool = ZoneWindowPool()
    pool.select(state, fm.profile, fm.stats, fm._window_geometry_valid, False)

    assert len(checked) == len(set(checked)) == 96
    best_towers = sorted(keys[:tower_count])[:expected_towers]
    best_crossings = sorted(keys[tower_count:])[:96 - expected_towers]
    assert checked == [idx for _, _, idx in sorted(best_towers + best_crossings)]
