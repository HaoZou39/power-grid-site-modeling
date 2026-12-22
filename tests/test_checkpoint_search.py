"""Coupled checkpoint search, including candidates hidden by ordinary segment objectives."""

from dataclasses import replace

import numpy as np
import pytest

from algorithms.routing.checkpoint_search import checkpoint_routing_search
from algorithms.routing.types import RoutingResult
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import Route, RoutingConstraints
from test_routing_checkpoint import _cpu_standard_config
from test_routing_context import make_problem


def problem_at(*, pair=((32., 30.), (68., 30.)), dem=None, land=None, radius=2.):
    return replace(make_problem(
        start=(6., 30.), end=(94., 30.), landuse=np.zeros((60, 100), np.int32) if land is None else land,
        dem=dem, constraints=RoutingConstraints(30., radius, 90., 0., 0.)), checkpoint=tuple(map(np.array, pair)))


def archive(part, routes, front=(0,)):
    rows = RouteEvaluator(part).evaluate_many(routes)
    return RoutingResult(routes, rows, list(front), len(rows), 0, 1, 1, [], "completed", 1, len(rows),
                         published_indices=list(front))


@pytest.mark.parametrize("x,missing,reason", [(1.9, None, "边界"), (2., 3, "高程"), (22., 25, "坡度")])
def test_preflight_checks_full_footprint_before_search(x, missing, reason):
    dem = np.zeros((60, 100))
    if missing is not None:
        dem[30, missing] = np.nan
    problem = problem_at(pair=((x, 30.), (68., 30.)), dem=dem)
    with pytest.raises(ValueError, match="入口塔.*" + reason):
        checkpoint_routing_search(problem, _cpu_standard_config(), lambda *a, **kw: pytest.fail("搜索已启动"))


def test_checkpoint_self_crossing_is_invalid_even_in_exempt_span():
    p = problem_at()
    route = Route(np.array([[26., 48.], [46., 48.], [46., 22.], [32., 22.], *p.checkpoint]))
    ev = RouteEvaluator(p).evaluate(route, report=True)
    assert ev.violations["invalid_geometry"] > 0
    assert {"kind": "self_intersection"} in ev.violation_details
    assert RouteEvaluator(replace(p, checkpoint=None)).evaluate(route).violations["invalid_geometry"] == 0


def test_post_filter_uses_dominated_segment_before_truncating():
    land = np.zeros((60, 100), np.int32)
    land[33, 19] = 2
    land[30, 68] = 2  # The fixed tower remains exempt.
    problem = replace(problem_at(land=land), building_clearance_filter_m=5.)
    def run(part, *args, **kw):
        if part.start_heading is not None:
            return archive(part, [Route(np.empty((0, 2)))])
        return archive(part, [Route(np.array([[19., 30.]])), Route(np.array([[19., 26.]]))])
    result = checkpoint_routing_search(problem, _cpu_standard_config(), run)
    assert result.published_indices
    assert result.routes[result.published_indices[0]].towers[0, 1] == 26.


@pytest.mark.parametrize("disconnected,total", [("prefix", 15), ("suffix", 18), (None, 19)])
def test_checkpoint_phase_includes_all_completed_work(disconnected, total):
    def run(part, *args, **kw):
        side = "prefix" if part.start_heading is None else "suffix"
        count = 15 if side == "prefix" else 3
        result = archive(part, [Route(np.empty((0, 2)))])
        return replace(result, evaluation_count=count,
                       stop_reason="engineering_disconnected" if side == disconnected else "completed",
                       execution={"phase_evaluations": {"initialization": count}})

    result = checkpoint_routing_search(problem_at(), _cpu_standard_config(), run)
    assert result.evaluation_count == total
    assert result.execution["phase_evaluations"] == {"checkpoint_search": total}


def test_segment_prices_include_both_fixed_towers_without_double_counting():
    p = problem_at()
    parts = []
    def run(part, *args, **kw):
        parts.append(part)
        return archive(part, [Route(np.empty((0, 2)))])
    result = checkpoint_routing_search(p, _cpu_standard_config(), run)
    assert result.published_indices
    price = p.tower_pricing
    assert result.evaluations[0].objectives[0] == 2 * price.flat_straight_wan
    for part in parts:
        ref = RouteEvaluator(part)
        assert ref.evaluate(Route(np.empty((0, 2)))).objectives[0] == price.flat_straight_wan
        for deg, rate in [(2.9, price.flat_straight_wan), (3., price.flat_straight_wan), (3.1, price.flat_turn_wan)]:
            xy = (part.start + part.end) / 2 + [0., 13 * np.tan(np.radians(deg))]
            assert ref.evaluate(Route(xy[None])).objectives[0] == price.flat_turn_wan + rate


def test_submission_checks_fixed_disks_in_scene_dem(tmp_path):
    import json
    from config.routing_task import RoutingRunConfig
    from experiments.routing_constraints import bind_routing_sources
    from test_routing_checkpoint import _long_frame

    frame = _long_frame(6000, 80)
    def point(x):
        lng, lat = frame.to_wgs84((x, 40.))
        return {"lng": lng, "lat": lat}

    (tmp_path / "data_metadata.json").write_text(json.dumps({
        "dem": {"shape": [80, 6000], "reference_crs": frame.crs, "target_transform": frame.transform}}))
    task = RoutingRunConfig.model_validate({
        "scene_name": "check", "experiment_name": "fixed", "start": point(100), "end": point(5900),
        "checkpoint": {"entry": point(3000), "exit": point(3020)}, "tower_radius_m": 10.,
        "building_cluster_zones": None, "shared_power_lines": None,
    })
    dem = np.zeros((80, 6000))
    np.save(tmp_path / "dem_1m.npy", dem)
    assert bind_routing_sources(tmp_path, task, replay=True, validate_endpoints=True) == task
    dem[40, 3029] = np.nan
    np.save(tmp_path / "dem_1m.npy", dem)
    with pytest.raises(ValueError, match="出口塔.*高程"):
        bind_routing_sources(tmp_path, task, replay=True, validate_endpoints=True)


@pytest.mark.parametrize("side", ["prefix", "suffix"])
def test_missing_segment_names_search_budget_without_proof(side):
    def run(part, *args, **kw):
        if (part.start_heading is None) == (side == "prefix"):
            return archive(part, [], ())
        return archive(part, [Route(np.empty((0, 2)))])
    result = checkpoint_routing_search(problem_at(), _cpu_standard_config(), run)
    assert not result.published_indices and result.stop_reason != "engineering_disconnected"
    message = result.execution["checkpoint"]["no_route_message"]
    assert ("前段" if side == "prefix" else "后段") in message and "预算" in message


def test_empty_filtered_segment_reports_clearance_instead_of_disconnection():
    land = np.zeros((60, 100), np.int32)
    land[33, 19] = 2
    problem = replace(problem_at(land=land), building_clearance_filter_m=5.)
    def run(part, *args, **kw):
        xy = np.array([[19., 30.]]) if part.start_heading is None else np.empty((0, 2))
        return archive(part, [Route(xy)])
    result = checkpoint_routing_search(problem, _cpu_standard_config(), run)
    assert not result.published_indices
    message = result.execution["checkpoint"]["no_route_message"]
    assert "前段" in message and "净距" in message


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_direct_and_turning_segments_match_whole_cost_on_every_backend(device):
    import torch
    from test_routing_tower_pricing import all_budgets

    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    # Raised eastern half triggers icing. The western checkpoint has a steep footprint.
    dem = np.zeros((60, 100))
    dem[:, 50:] = 999.
    dem[:, 31:34] = 16.
    p = problem_at(dem=dem)
    parts = []
    def run(part, *args, **kw):
        parts.append(part)
        return archive(part, [Route(np.empty((0, 2)))])
    checkpoint_routing_search(p, _cpu_standard_config(), run)
    routes = []
    for part in parts:
        center = (part.start + part.end) / 2
        lines = [Route(np.empty((0, 2)))]
        for angle in (2.9, 3., 3.1):
            lines.append(Route((center + [0., 13 * np.tan(np.radians(angle))])[None]))
        routes.append((lines, all_budgets(part, lines, device)))
    for i in range(4):
        towers = np.vstack((routes[0][0][i].towers, *p.checkpoint, routes[1][0][i].towers))
        full = RouteEvaluator(p).evaluate(Route(towers), report=True)
        assert full.is_feasible
        assert full.objectives[0] == sum(values[i].objectives[0] for _, values in routes)


@pytest.mark.parametrize("retry", [False, True])
def test_self_crossed_first_pair_falls_back_to_existing_archive_only(retry):
    crossed = Route([[26., 48.], [46., 48.], [46., 22.], [32., 22.]])
    direct = Route(np.empty((0, 2)))
    calls = []
    def run(part, *args, **kw):
        calls.append(part)
        if part.start_heading is not None:
            return archive(part, [direct])
        return archive(part, [crossed, direct] if retry else [crossed])
    result = checkpoint_routing_search(problem_at(), _cpu_standard_config(), run)
    info = result.execution["checkpoint"]
    assert len(calls) == 2 and info["retry_candidates"] == int(retry)
    if retry:
        assert result.published_indices and info["feasible_combined"] == 1
        assert len(result.routes[result.published_indices[0]].towers) == 2
    else:
        assert not result.published_indices
        assert "自交" in info["no_route_message"] and "顺序" in info["no_route_message"]


def test_retry_after_cross_segment_overlap_respects_clearance():
    # Each segment is feasible on its own. Their two ordinary towers are only 2 m apart.
    land = np.zeros((60, 100), np.int32)
    land[33, 19] = 2
    p = problem_at(land=land)
    p = replace(p, constraints=replace(p.constraints, max_span_m=60., max_turn_deg=170.),
                building_clearance_filter_m=5.)
    def run(part, *args, **kw):
        if part.start_heading is not None:
            return archive(part, [Route([[51., 18.]])])
        return archive(part, [Route([[49., 18.]]), Route([[19., 30.]]), Route([[15., 2.], [36., 3.]])])
    result = checkpoint_routing_search(p, _cpu_standard_config(), run)
    info = result.execution["checkpoint"]
    assert result.evaluations[0].violations["tower_overlap_m"] == 2.
    assert result.evaluations[0].violations["invalid_geometry"] == 0
    assert info["first_candidates"] == info["retry_candidates"] == info["feasible_combined"] == 1
    assert len(result.routes[result.published_indices[0]].towers) == 5


def test_successful_pair_does_not_launch_an_extra_round():
    def run(part, *args, **kw):
        return archive(part, [Route(np.empty((0, 2))), Route([(part.start + part.end) / 2])])
    result = checkpoint_routing_search(problem_at(), _cpu_standard_config(), run)
    assert result.published_indices and result.execution["checkpoint"]["retry_candidates"] == 0


def test_refiner_and_reviewer_reject_self_crossed_checkpoint():
    from algorithms.routing.terrain_refinement import TowerTerrainRefiner
    from config.project_config import load_default_config
    from experiments.routing_reevaluation import evaluate_submitted_routes

    p = problem_at()
    route = Route([[26., 48.], [46., 48.], [46., 22.], [32., 22.], *p.checkpoint])
    points = route.points(p.start, p.end)
    refiner = TowerTerrainRefiner(RouteEvaluator(p), load_default_config().routing_result)
    assert not refiner._can_move(points, [2], None, exempt_span=5)
    row = {"id": "crossed", "number": 1, "points": [
        {"x": x, "y": y, "role": "start" if i == 0 else "end" if i + 1 == len(points) else "tower"}
        for i, (x, y) in enumerate(points)]}
    reports, _ = evaluate_submitted_routes(p, [row])
    assert not reports[0]["is_feasible"]
    assert reports[0]["violation_details"] == [{"kind": "self_intersection"}]


def test_retry_cannot_exceed_actual_first_batch():
    def run(part, *args, **kw):
        direct = Route(np.empty((0, 2)))
        if part.start_heading is not None:
            return archive(part, [direct])
        crossed = Route([[26., 48.], [46., 48.], [46., 22.], [32., 22.]])
        return archive(part, [crossed, direct, Route([[19., 29.]])])
    result = checkpoint_routing_search(problem_at(), _cpu_standard_config(), run)
    info = result.execution["checkpoint"]
    assert info["first_candidates"] == info["retry_candidates"] == 1
    assert result.published_indices


def test_tangent_fixed_towers_survive_wgs84_round_trip():
    from test_routing_checkpoint import _long_frame

    frame = _long_frame()
    a = np.array([2729.748575613472, 740.5240659288074])
    b = np.array([2749.69725204037, 739.092175983694])
    assert np.linalg.norm(b - a) == pytest.approx(20., abs=1e-11)
    # Translate the round-tripped coordinates onto a small local test grid.
    pair = tuple(frame.to_local(*frame.to_wgs84(xy)) - a + [40., 30.] for xy in (a, b))
    p = problem_at(pair=pair, radius=10.)
    p = replace(p, constraints=replace(p.constraints, max_span_m=40.))
    assert RouteEvaluator(p).evaluate(Route(pair)).is_feasible
    with pytest.raises(ValueError, match="至少相距"):
        RouteEvaluator(replace(p, checkpoint=(pair[0], pair[1] - [0.001, 0.])))
