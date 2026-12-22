from dataclasses import replace

import numpy as np
import pytest
import torch

from algorithms.routing.search import routing_search
from algorithms.routing.terrain_refinement import TowerTerrainRefiner
from config.project_config import load_default_config
from config.routing_task import CheckpointSpan, ConnectionPoint, RoutingRunConfig
from experiments.launch_routing_run import resolve_checkpoint
from experiments.routing_output import checkpoint_report_fields, evaluated_route_report
from experiments.routing_reevaluation import EVALUATION_FIELDS, evaluate_submitted_routes, validate_submitted_routes
from modeling.routing.building_clearance import clearance_report
from modeling.routing.compiled_evaluator import CompiledRouteEvaluator
from modeling.routing.context import build_routing_problem
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.existing_lines import overlay_existing_lines
from modeling.routing.geometry import checkpoint_tower_indices
from modeling.routing.tensor_evaluator import TensorRouteEvaluator
from modeling.routing.types import Route, RoutingConstraints, RoutingFrame
from plugins.routing_plugin import RoutingPlugin
from plugins.routing_reevaluation_plugin import ReevaluateRoutesConfig
from test_routing_context import make_problem


def _long_frame(width=6000, height=2000):
    return RoutingFrame("EPSG:32651", (1.0, 0.0, 240000.0, 0.0, -1.0, 3050000.0), width, height)


def _cpu_standard_config(**overrides):
    defaults = load_default_config().routing
    pilot = replace(defaults.pilot, enabled_mechanisms=[], initialization_mode="legacy")
    flow = replace(defaults.flow_matching, mode="off")
    return replace(
        defaults,
        search_strategy="standard",
        evolution_backend="numpy",
        evaluation_backend="compiled_cpu",
        devices=["cpu"],
        pilot=pilot,
        flow_matching=flow,
        **overrides,
    )


def _tensor_eval_config(device):
    defaults = load_default_config().routing
    flow = replace(defaults.flow_matching, mode="off")
    return replace(defaults, evolution_backend="tensor", evaluation_backend="tensor", devices=[device], flow_matching=flow)


def test_config_schema_and_wire_format_without_checkpoint():
    defaults = load_default_config()
    assert defaults.routing_constraints.checkpoint_min_line_distance_m == 5000.0
    schema = RoutingPlugin().describe().config_schema
    assert schema["x-checkpoint-min-line-distance-m"] == 5000.0

    task = RoutingRunConfig.model_validate({
        "scene_name": "cangnan_utm",
        "experiment_name": "no_cp",
        "start": {"lng": 120.4, "lat": 27.5},
        "end": {"lng": 120.46, "lat": 27.5},
    })
    dumped = task.model_dump()
    assert "checkpoint" not in dumped
    assert "checkpoint" in EVALUATION_FIELDS


def test_checkpoint_task_and_threshold_validation():
    start = {"lng": 120.40, "lat": 27.50}
    end = {"lng": 120.46, "lat": 27.50}
    with pytest.raises(ValueError, match="重合"):
        RoutingRunConfig.model_validate({
            "scene_name": "cangnan_utm",
            "experiment_name": "dup",
            "start": start,
            "end": end,
            "checkpoint": {"entry": {"lng": 120.42, "lat": 27.5}, "exit": {"lng": 120.42, "lat": 27.5}},
        })
    with pytest.raises(ValueError, match="起终点重合"):
        RoutingRunConfig.model_validate({
            "scene_name": "cangnan_utm",
            "experiment_name": "same_end",
            "start": start,
            "end": end,
            "checkpoint": {"entry": start, "exit": {"lng": 120.43, "lat": 27.5}},
        })

    frame = _long_frame(6000, 2000)
    short_s, short_e = np.array([100.0, 500.0]), np.array([4000.0, 500.0])
    ta_lng, ta_lat = frame.to_wgs84((1500.0, 500.0))
    tb_lng, tb_lat = frame.to_wgs84((2200.0, 500.0))
    cp = CheckpointSpan(entry=ConnectionPoint(lng=ta_lng, lat=ta_lat),
                        exit=ConnectionPoint(lng=tb_lng, lat=tb_lat))
    with pytest.raises(ValueError, match="5000"):
        resolve_checkpoint(frame, short_s, short_e, cp)

    long_s, long_e = np.array([100.0, 500.0]), np.array([5500.0, 500.0])
    ta, tb = resolve_checkpoint(frame, long_s, long_e, cp)
    np.testing.assert_allclose(ta, [1500.0, 500.0], atol=1e-4)
    np.testing.assert_allclose(tb, [2200.0, 500.0], atol=1e-4)


def test_heading_constraints_match_across_cpu_compiled_and_tensor_evaluators():
    problem = replace(
        make_problem(start=(5, 16), end=(25, 16), constraints=RoutingConstraints(15, 0.4, 30, 0, 0)),
        start_heading=np.array([1.0, 0.0]),
        end_heading=np.array([1.0, 0.0]),
    )
    routes = [
        Route(np.array([[15.0, 16.0]])),                 # straight: feasible
        Route(np.array([[10.0, 25.0], [20.0, 25.0]])),  # steep departure/arrival turn: infeasible
        Route(np.array([[15.0, 18.0]])),                 # mild turn within 30 deg: feasible
    ]
    ref = RouteEvaluator(problem)
    comp = CompiledRouteEvaluator(problem)
    devices = ["cpu"] + (["cuda:0"] if torch.cuda.is_available() else [])
    for route in routes:
        r_ref = ref.evaluate(route)
        r_comp = comp.evaluate(route)
        assert r_ref.is_feasible == r_comp.is_feasible
        np.testing.assert_allclose(r_ref.objectives, r_comp.objectives, rtol=1e-10, atol=1e-8)
        assert r_ref.violations["turn_excess_rad"] == pytest.approx(r_comp.violations["turn_excess_rad"], abs=1e-10)
    for device in devices:
        tensor_eval = TensorRouteEvaluator(problem, _tensor_eval_config(device))
        t_res = tensor_eval.evaluate_many(routes)
        for route, r_t in zip(routes, t_res, strict=True):
            r_ref = ref.evaluate(route)
            assert r_ref.is_feasible == r_t.is_feasible
            np.testing.assert_allclose(r_ref.objectives, r_t.objectives, rtol=1e-9, atol=1e-7)
            assert r_ref.violations["turn_excess_rad"] == pytest.approx(r_t.violations["turn_excess_rad"], abs=1e-9)


def test_checkpoint_exemptions_accounting_and_retained_rules():
    landuse = np.zeros((40, 80), dtype=np.int32)
    landuse[18:22, 30:50] = 5  # water under both checkpoint towers and span
    landuse[18:22, 28:32] = 2  # building next to T_a
    no_tower = [[[28, 16], [52, 16], [52, 24], [28, 24]]]
    no_cross = [[[35, 10], [45, 10], [45, 30], [35, 30]]]
    base = build_routing_problem(
        np.full((40, 80), 100.0),
        landuse,
        np.empty((0, 4)),
        np.empty(0, dtype=np.int8),
        None,
        (5, 20),
        (75, 20),
        RoutingFrame("EPSG:32651", (1, 0, 221000, 0, -1, 3046000), 80, 40),
        RoutingConstraints(20.0, 2.0, 45.0, 0.0, 0.0, water_setback_m=5.0),
        no_tower_zones=no_tower,
        no_cross_zones=no_cross,
        building_clearance_target_m=15.0,
    )
    # Add an existing line crossing T_a -> T_b vertically at x=40.
    base = overlay_existing_lines(base, [{"id": "line-1", "points": [[40.0, 5.0], [40.0, 35.0]]}], 3.0)
    ta, tb = np.array([30.0, 20.0]), np.array([55.0, 20.0])  # span = 25m > max_span_m(20m)
    problem = replace(base, checkpoint=(ta, tb))
    evaluator = RouteEvaluator(problem)

    route = Route(np.array([[11.0, 20.0], ta, tb, [66.0, 20.0]]))
    ev = evaluator.evaluate(route, report=True)
    assert ev.is_feasible, ev.violations
    assert ev.spans[2]["checkpoint_exempt"] is True
    by_name = dict(zip(problem.objective_names, ev.objectives, strict=True))
    assert by_name["length_3d_m"] == pytest.approx(70.0)             # 3D length includes checkpoint span
    assert by_name["crossing_3d_m"] > 20.0                           # crossing length includes water + existing line buffer
    assert by_name["existing_line_crossing_count"] == 1.0            # existing line crossing counted
    assert by_name["building_clearance_deficit_m"] == 0.0            # building clearance deficit exempts T_a, T_b
    assert len(ev.tower_costs) == 4                                  # T_a and T_b priced normally

    # Tower type override on checkpoint tower works.
    ev_steel = evaluator.evaluate(route, report=True, tower_types=[None, "steel_pipe", None, None])
    assert ev_steel.tower_costs[1]["tower_type"] == "steel_pipe"
    assert ev_steel.objectives[0] != ev.objectives[0]

    # Building clearance report also skips checkpoint towers.
    cr = clearance_report(problem, route.towers)
    assert cr["building_clearance"]["status"] in ("met", "no_buildings")

    # Missing checkpoint -> invalid_geometry.
    ev_missing = evaluator.evaluate(Route(np.array([[18.0, 20.0], [66.0, 20.0]])))
    assert not ev_missing.is_feasible and ev_missing.violations["invalid_geometry"] > 0

    # Reversed order (T_b -> T_a) -> invalid_geometry.
    ev_rev = evaluator.evaluate(Route(np.array([[18.0, 20.0], tb, ta, [66.0, 20.0]])))
    assert not ev_rev.is_feasible and ev_rev.violations["invalid_geometry"] > 0

    # Sharp turn entering T_a (> 45 deg) -> turn_excess_rad.
    ev_turn = evaluator.evaluate(Route(np.array([[30.0, 5.0], ta, tb, [66.0, 20.0]])))
    assert not ev_turn.is_feasible and ev_turn.violations["turn_excess_rad"] > 0

    # Normal tower overlapping T_a (< 2 * radius = 4m) -> tower_overlap_m.
    ev_ov = evaluator.evaluate(Route(np.array([[28.0, 20.0], ta, tb, [66.0, 20.0]])))
    assert not ev_ov.is_feasible and ev_ov.violations["tower_overlap_m"] > 0

    with pytest.raises(ValueError, match="卡口.*4"):
        RouteEvaluator(replace(base, checkpoint=(ta, np.array([32., 20.]))))
    tangent = np.array([34., 20.])
    clear = make_problem(landuse=np.zeros_like(landuse), start=(5, 20), end=(75, 20),
                         constraints=base.constraints)
    evaluator = RouteEvaluator(replace(clear, checkpoint=(ta, tangent)))
    assert evaluator.evaluate(Route(np.array([[18., 20.], ta, tangent, [50., 20.], [65., 20.]]))).is_feasible


def test_checkpoint_search_bridges_wall_and_terrain_refiner_locks_checkpoint():
    landuse = np.zeros((40, 80), dtype=np.int32)
    landuse[:, 34:46] = 5  # river strip
    no_cross = [[[34, 0], [46, 0], [46, 40], [34, 40]]]
    cols = np.indices((40, 80))[1].astype(float)
    dem = 100.0 + 0.5 * cols
    dem[18:23, 18:23] += 15.0  # steep mound at normal tower candidate
    dem[18:23, 30:35] += 20.0  # steep mound at T_a

    ta, tb = np.array([32.0, 20.0]), np.array([50.0, 20.0])  # span 18m > max_span 15m
    problem = replace(
        make_problem(dem=dem, landuse=landuse, start=(5, 20), end=(75, 20),
                     constraints=RoutingConstraints(15.0, 1.5, 60.0, 0.0, 0.0),
                     no_cross_zones=no_cross),
        checkpoint=(ta, tb),
    )
    cfg = _cpu_standard_config(popsize=12, max_generations=6, seed=7)
    result = routing_search(problem, cfg)
    assert result.pareto_indices, f"Expected feasible checkpoint routes, got {result.execution}"
    assert result.execution["checkpoint"]["mode"] == "two_segment_coupled"

    best = result.routes[result.pareto_indices[0]]
    idx = checkpoint_tower_indices(best.towers, problem.checkpoint)
    assert idx is not None

    evaluator = RouteEvaluator(problem)
    refiner = TowerTerrainRefiner(evaluator, load_default_config().routing_result)
    refined, stats = refiner.refine(best)
    refined_idx = checkpoint_tower_indices(refined.towers, problem.checkpoint)
    assert refined_idx == idx
    assert stats["tower_displacements_m"][idx[0]] == 0.0
    assert stats["tower_displacements_m"][idx[1]] == 0.0
    assert evaluator.evaluate(refined).is_feasible


def test_checkpoint_unreachable_preflight_and_reevaluation_contract():
    landuse = np.zeros((40, 80), dtype=np.int32)
    landuse[5:36, 36:66] = 2  # surround T_b (50, 20)
    ta, tb = np.array([25.0, 20.0]), np.array([50.0, 20.0])
    problem = replace(
        make_problem(landuse=landuse, start=(5, 20), end=(75, 20),
                     constraints=RoutingConstraints(10.0, 1.0, 60.0, 0.0, 0.0)),
        checkpoint=(ta, tb),
    )
    cfg = _cpu_standard_config(popsize=8, max_generations=2)
    res = routing_search(problem, cfg)
    assert res.stop_reason == "endpoint_unreachable"
    assert "checkpoint_exit" in res.unreachable_endpoints
    assert res.execution["phase_evaluations"] == {"checkpoint_search": 0}

    # Report & reevaluation round-trip on a >= 5km frame.
    frame = _long_frame(6000, 1000)
    s_lng, s_lat = frame.to_wgs84((200.0, 500.0))
    e_lng, e_lat = frame.to_wgs84((5600.0, 500.0))
    ta_l, tb_l = np.array([2500.0, 500.0]), np.array([3300.0, 500.0])
    ta_lng, ta_lat = frame.to_wgs84(ta_l)
    tb_lng, tb_lat = frame.to_wgs84(tb_l)
    task = RoutingRunConfig.model_validate({
        "scene_name": "long_scene",
        "experiment_name": "reeval_cp",
        "start": {"lng": s_lng, "lat": s_lat},
        "end": {"lng": e_lng, "lat": e_lat},
        "checkpoint": {
            "entry": {"lng": ta_lng, "lat": ta_lat},
            "exit": {"lng": tb_lng, "lat": tb_lat},
        },
    })
    good_points = [
        {"x": 200.0, "y": 500.0, "role": "start"},
        {"x": 1400.0, "y": 500.0, "role": "tower"},
        {"x": 2500.0, "y": 500.0, "role": "tower", "fixed_checkpoint": True, "tower_type_override": "steel_pipe"},
        {"x": 3300.0, "y": 500.0, "role": "tower", "fixed_checkpoint": True},
        {"x": 4500.0, "y": 500.0, "role": "tower"},
        {"x": 5600.0, "y": 500.0, "role": "end"},
    ]
    bad_points = [p for p in good_points if not p.get("fixed_checkpoint")]
    validate_submitted_routes(frame, task, [{"id": "r1", "number": 1, "points": good_points}])
    with pytest.raises(ValueError, match="卡口固定两基塔"):
        validate_submitted_routes(frame, task, [{"id": "r1", "number": 1, "points": bad_points}])

    ReevaluateRoutesConfig.model_validate({
        **task.model_dump(),
        "expected_revision": "rev-1",
        "expected_frame_id": "frame-1",
        "routes": [{"id": "r1", "number": 1, "points": good_points}],
    })

    small_cp = replace(make_problem(landuse=np.zeros((40, 80), dtype=np.int32), start=(5, 20), end=(75, 20), constraints=RoutingConstraints(25, 1, 60, 0, 0)),
                       checkpoint=(np.array([25.0, 20.0]), np.array([50.0, 20.0])))
    route = Route(np.array([[25.0, 20.0], [50.0, 20.0]]))
    ev = RouteEvaluator(small_cp).evaluate(route, report=True)
    report = evaluated_route_report(small_cp, route, ev, "route-000001", is_pareto=True)
    assert report["points"][1]["fixed_checkpoint"] is True
    assert report["points"][2]["fixed_checkpoint"] is True
    assert report["points"][1]["role"] == "tower"
    assert "checkpoint" in checkpoint_report_fields(small_cp)

    saved, _ = evaluate_submitted_routes(small_cp, [{"id": "route-000001", "number": 1, "points": [
        {"x": 5.0, "y": 20.0, "role": "start"},
        {"x": 25.0, "y": 20.0, "role": "tower", "fixed_checkpoint": True, "tower_type_override": "steel_pipe"},
        {"x": 50.0, "y": 20.0, "role": "tower", "fixed_checkpoint": True},
        {"x": 75.0, "y": 20.0, "role": "end"},
    ]}])
    assert saved[0]["points"][1]["fixed_checkpoint"] is True
    assert saved[0]["points"][1]["tower_type_override"] == "steel_pipe"
    assert saved[0]["tower_costs"][0]["tower_type"] == "steel_pipe"


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_whole_checkpoint_tensor_batches_preserve_exemption_and_require_both_towers(device):
    from modeling.routing.tensor_types import TowerBatch

    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA required")
    pair = (np.array([9.5, 8.5]), np.array([22.5, 8.5]))
    p = replace(make_problem(start=(2.5, 8.5), end=(29.5, 8.5),
                             constraints=RoutingConstraints(10, 0.4, 90, 0, 0)), checkpoint=pair)
    routes = [Route(np.array(pair)), Route(np.array([[11.5, 8.5], [20.5, 8.5]])), Route(np.empty((0, 2)))]
    expected = RouteEvaluator(p).evaluate_many(routes)
    assert [r.is_feasible for r in expected] == [True, False, False]
    engine = TensorRouteEvaluator(p, _tensor_eval_config(device))
    try:
        batch = TowerBatch.from_routes(routes, device, capacity=4)
        actual = engine.evaluate_many(routes)
        native = engine.evaluate_tensors(batch)
        obj, violations, elevations, spans, _ = engine.numeric(batch)
        assert [r.is_feasible for r in actual] == [True, False, False]
        assert actual[0].spans[1]["checkpoint_exempt"]
        np.testing.assert_allclose(native.violation.cpu(), [r.violation for r in expected])
        np.testing.assert_allclose(violations.cpu(), [list(r.violations.values()) for r in expected])
        np.testing.assert_allclose(obj.cpu(), [r.objectives for r in expected])
        np.testing.assert_allclose(elevations[0, :4].cpu(), expected[0].elevations)
        assert spans[0, 1, 0].item() == 13
    finally:
        engine.close()


@pytest.mark.parametrize("snapshot", ["ordinary", "filtered", "legacy", "frame_only"])
def test_reviewer_cannot_drop_or_replace_archived_checkpoint(tmp_path, snapshot):
    import json
    from dataclasses import asdict
    from experiments.routing_edited_store import commit_route_reports, validate_fork_source

    case = tmp_path / "cp"
    case.mkdir()
    frame = _long_frame()
    def point(x):
        lng, lat = frame.to_wgs84((x, 500))
        return {"lng": lng, "lat": lat}

    pair = {"entry": point(1500), "exit": point(2100)}
    row = {"id": "r1", "number": 1, "points": [
        {"x": 100, "y": 500, "role": "start"},
        {"x": 1500, "y": 500, "role": "tower", "fixed_checkpoint": True},
        {"x": 2100, "y": 500, "role": "tower", "fixed_checkpoint": True},
        {"x": 5500, "y": 500, "role": "end"}]}
    (case / "run_summary.json").write_text(json.dumps({"scene_name": "demo"}))
    if snapshot != "filtered":
        (case / "resolved_config.json").write_text(json.dumps({"checkpoint": pair}))
    (case / "routes.json").write_text(json.dumps({"frame": asdict(frame), "routes": [row]}))
    if snapshot != "ordinary":
        filtered = {"candidates": [{"data": row, "original_number": 1}]}
        if snapshot == "filtered":
            filtered["context"] = {"task": {"checkpoint": pair}, "frame": {**asdict(frame), "frame_id": "grid"}}
        elif snapshot == "frame_only":
            filtered["context"] = {"frame": asdict(frame)}
        (case / "filter_snapshot.json").write_text(json.dumps(filtered))

    def save(config, route):
        return commit_route_reports(tmp_path, "cp", scene_name="demo", frame_id="grid",
                                    scene_revision="v1", evaluation=config, routes=[route], expected_revision=0)

    removed = {**row, "points": row["points"][::3]}
    with pytest.raises(ValueError, match="卡口"):
        save({}, removed)
    with pytest.raises(ValueError, match="卡口"):
        save({"checkpoint": {**pair, "exit": point(2150)}}, row)
    with pytest.raises(ValueError, match="卡口"):
        save({"checkpoint": pair}, removed)
    with pytest.raises(ValueError, match="卡口"):
        validate_fork_source(case, "demo", [removed], 0, frame)
    assert not (case / "routes_edited.json").exists()
    assert save({"checkpoint": pair}, row)["workspace_revision"] == 1


def test_favorite_keeps_checkpoint_parameters_and_omits_absent_checkpoint():
    from experiments.route_favorite_snapshot import favorite_snapshot
    pair = {"entry": {"lng": 120.42, "lat": 27.5}, "exit": {"lng": 120.43, "lat": 27.5}}
    report = {"is_feasible": True}
    assert favorite_snapshot(report, {"checkpoint": pair}, {})["parameters"]["checkpoint"] == pair
    assert "checkpoint" not in favorite_snapshot(report, {}, {})["parameters"]


def test_favorite_api_roundtrip_keeps_fixed_span_and_terrain_rules():
    from backend.app.api.route_favorites_routes import FavoriteSnapshot

    pair = {"entry": {"lng": 120.42, "lat": 27.5}, "exit": {"lng": 120.43, "lat": 27.5}}
    parameters = {"checkpoint": pair, "terrain_classification_mode": "dem_semantic_fusion"}
    report = {"id": "cp", "is_feasible": False, "is_pareto": False, "objectives": {},
              "points": [{"x": i, "y": 0, "role": role, "fixed_checkpoint": role == "tower"}
                         for i, role in enumerate(("start", "tower", "tower", "end"))],
              "spans": [{}, {"checkpoint_exempt": True}, {}]}
    payload = FavoriteSnapshot.model_validate({"report": report, "parameters": parameters})
    stored = payload.model_dump(mode="json", exclude_unset=True)
    assert stored["parameters"] == parameters
    assert stored["report"]["spans"][1]["checkpoint_exempt"] is True
    with pytest.raises(ValueError):
        FavoriteSnapshot.model_validate({"report": report, "parameters": {"checkpoint": 1}})
