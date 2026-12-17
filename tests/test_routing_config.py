import json
from dataclasses import asdict, replace

import numpy as np
import pytest
from pyproj import Transformer

from config.project_config import DEFAULT_CONFIG_PATH, load_default_config, load_project_config
from modeling.routing.types import OBJECTIVE_NAMES, Route, RoutingConstraints, RoutingFrame


def test_default_routing_values_have_one_source():
    raw = json.loads(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
    assert asdict(load_default_config().routing) == raw["routing"]
    assert asdict(load_default_config().routing_recovery) == raw["routing_recovery"]
    assert asdict(load_default_config().routing_global_recovery) == raw["routing_global_recovery"]
    assert asdict(load_default_config().routing_detour) == raw["routing_detour"]
    assert OBJECTIVE_NAMES == ("tower_investment_wan", "length_3d_m", "crossing_3d_m")


@pytest.mark.parametrize("change", [
    {"enabled": 1}, {"grid_steps_m": []}, {"grid_steps_m": [8, 3]},
    {"sampling_windows": [[10, 0]]}, {"max_seconds": float("nan")},
    {"max_graph_pairs": 0}, {"max_span_checks": True}, {"max_layer_jump": 0}, {"corridor_band_m": float("inf")},
    {"nearest_landing_fraction": 1.01}, {"sampling_jitter_fraction": float("nan")},
])
def test_global_recovery_rejects_invalid_budgets(change):
    with pytest.raises(ValueError, match="routing_global_recovery"):
        replace(load_default_config().routing_global_recovery, **change)


@pytest.mark.parametrize("change", [{"devices": []}, {"devices": ["cpu", "cuda:0"]},
    {"devices": ["cuda:0", "cuda:0"]}, {"devices": ["cuda"]}, {"evolution_backend": "guess"},
    {"evaluation_backend": "approximate"}, {"evaluation_batch_size": 0}, {"gpu_memory_budget_mib": True}])
def test_execution_settings_are_explicit(change):
    with pytest.raises(ValueError):
        replace(load_default_config().routing, **change)


@pytest.mark.parametrize("change", ["missing", "extra", "invalid"])
def test_routing_config_rejects_bad_fields(tmp_path, change):
    raw = json.loads(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
    if change == "missing":
        del raw["routing"]["seed"]
    elif change == "extra":
        raw["routing"]["crossing_price"] = 10
    else:
        raw["routing"]["popsize"] = True
    path = tmp_path / "config.json"
    path.write_text(json.dumps(raw))
    with pytest.raises((TypeError, ValueError)):
        load_project_config(path)


@pytest.mark.parametrize("field,value", [("max_span_m", 0), ("tower_radius_m", -1),
    ("max_turn_deg", 181), ("road_setback_m", -1), ("water_setback_m", -1), ("water_setback_m", float("nan")), ("highway_setback_m", float("inf")),
    ("parallel_line_clearance_m", -1), ("parallel_line_clearance_m", float("inf")),
    ("parallel_line_angle_deg", -1), ("parallel_line_angle_deg", 91), ("max_span_m", True)])
def test_constraints_are_explicit_and_finite(field, value):
    valid = RoutingConstraints(100, 2, 60, 0, 0)
    with pytest.raises(ValueError):
        replace(valid, **{field: value})


def test_plugin_constraint_defaults_follow_config_without_replacing_saved_values():
    from config.routing_task import RoutingRunConfig
    from plugins.routing_plugin import RoutingPlugin

    expected = asdict(load_default_config().routing_constraints)
    checkpoint_min = expected.pop("checkpoint_min_line_distance_m")
    assert RoutingPlugin().describe().config_schema["x-checkpoint-min-line-distance-m"] == checkpoint_min
    schema = RoutingRunConfig.model_json_schema()["properties"]
    assert {key: schema[key]["default"] for key in expected} == expected
    task = {"experiment_name": "defaults", "start": {"lng": 120.0, "lat": 27.0}, "end": {"lng": 120.01, "lat": 27.01}}
    current = RoutingRunConfig.model_validate(task)
    assert {key: getattr(current, key) for key in expected} == expected
    assert RoutingRunConfig.model_validate({**task, "max_span_m": 275.0}).max_span_m == 275.0


def test_historical_turn_improvement_threshold_loads_without_becoming_a_current_parameter():
    from config.routing_task import RoutingParameters

    saved = asdict(load_default_config().routing)
    saved["pilot"]["core"]["smooth_margin"] = 0.0001
    parsed = RoutingParameters.model_validate(saved)
    assert parsed.model_dump() == asdict(load_default_config().routing)


def test_zero_tower_route_keeps_endpoints_out_of_genes():
    route = Route(np.empty((0, 2)))
    np.testing.assert_array_equal(route.points((1, 2), (8, 9)), [[1, 2], [8, 9]])
    assert route.towers.shape == (0, 2)
    assert not route.towers.flags.writeable


def test_frame_matches_independent_projection_and_rejects_outside():
    frame = RoutingFrame("EPSG:32651", (1, 0, 221000, 0, -1, 3046000), 1800, 1800)
    lng, lat = Transformer.from_crs(32651, 4326, always_xy=True).transform(221123.5, 3045678.75)
    point = frame.to_local(lng, lat)
    np.testing.assert_allclose(point, [123.5, 321.25], atol=1e-7)
    np.testing.assert_allclose(frame.to_wgs84(point), [lng, lat], atol=1e-10)
    with pytest.raises(ValueError, match="outside"):
        frame.to_local(lng + 1, lat)
    with pytest.raises(ValueError):
        frame.validate_point([float("nan"), 1])


def test_wgs84_roundtrip_preserves_grid_edges_without_rounding_real_offsets():
    frame = RoutingFrame("EPSG:32651", (1, 0, 247192.57636577394, 0, -1, 3050166.89280367), 1800, 1800)
    # The first tower on a Lingjiang route touches the west boundary at a 10 m radius.
    x, y = 10.0, 1165.7116703378128
    restored = frame.to_local(*frame.to_wgs84((x, y)))
    assert restored[0] == x
    assert restored[1] == pytest.approx(y, abs=1e-8)
    for corner in ((0, 0), (0, 1800), (1800, 0), (1800, 1800)):
        np.testing.assert_array_equal(frame.to_local(*frame.to_wgs84(corner)), corner)
    assert frame.to_local(*frame.to_wgs84((x - 1e-6, y)))[0] < x
    with pytest.raises(ValueError, match="outside"):
        frame.validate_point([-1e-10, y])


def test_saved_task_without_generations_keeps_the_old_generation_ceiling():
    import math
    from config.routing_task import RoutingParameters
    raw = asdict(load_default_config().routing)
    del raw["max_generations"]
    raw["popsize"] = 48
    raw["max_evaluations"] = 100
    assert RoutingParameters.model_validate(raw).max_generations == math.ceil(100 / 48)
    raw["max_generations"] = 9
    assert RoutingParameters.model_validate(raw).max_generations == 9


def test_grid_must_be_metric_and_one_metre():
    with pytest.raises(ValueError):
        RoutingFrame("EPSG:3857", (1, 0, 0, 0, -1, 0), 100, 100)
    with pytest.raises(ValueError):
        RoutingFrame("EPSG:32651", (2, 0, 0, 0, -2, 0), 100, 100)


def test_cd_ql_is_opt_in_and_exclusive():
    from config.routing_task import RoutingParameters

    base = load_default_config().routing
    assert not {"cd_rl", "cd_ql"}.intersection(base.pilot.enabled_mechanisms)
    without_ctx = [name for name in base.pilot.enabled_mechanisms if name != "ctx_ql"]
    legacy = asdict(base)
    legacy["pilot"].pop("q_learning")
    legacy["pilot"]["enabled_mechanisms"] = [*without_ctx, "cd_rl"]
    assert RoutingParameters.model_validate(legacy).pilot.enabled_mechanisms[-1] == "cd_rl"
    ql = replace(base.pilot, enabled_mechanisms=[*without_ctx, "cd_ql"])
    assert replace(base, pilot=ql).pilot.q_learning == base.pilot.q_learning
    with pytest.raises(ValueError, match="mutually exclusive"):
        replace(base, pilot=replace(ql, enabled_mechanisms=[*ql.enabled_mechanisms, "cd_rl"]))
    with pytest.raises(ValueError, match="q_learning"):
        replace(base, pilot=replace(ql, q_learning=None))
    with pytest.raises(ValueError, match="tensor"):
        replace(base, pilot=ql, evolution_backend="numpy", evaluation_backend="compiled_cpu")


def test_ctx_ql_is_default_and_preserves_historical_parameters():
    from config.routing_task import RoutingParameters

    base = load_default_config().routing
    assert "ctx_ql" in base.pilot.enabled_mechanisms
    saved = asdict(base)
    saved["pilot"]["enabled_mechanisms"].remove("ctx_ql")
    assert "ctx_ql" not in RoutingParameters.model_validate(saved).pilot.enabled_mechanisms
    saved["pilot"].pop("contextual_q_learning")
    saved["pilot"]["enabled_mechanisms"].append("cd_ql")
    restored = RoutingParameters.model_validate(saved)
    assert restored.pilot.enabled_mechanisms[-1] == "cd_ql"
    assert "ctx_ql" not in restored.pilot.enabled_mechanisms

    pilot = base.pilot
    selected = base
    assert RoutingParameters.model_validate_json(RoutingParameters.model_validate(asdict(selected)).model_dump_json()).pilot == pilot
    for scheduler in ("cd_rl", "cd_ql"):
        with pytest.raises(ValueError, match="mutually exclusive"):
            replace(base, pilot=replace(pilot, enabled_mechanisms=[*pilot.enabled_mechanisms, scheduler]))
    with pytest.raises(ValueError, match="contextual_q_learning"):
        replace(base, pilot=replace(pilot, contextual_q_learning=None))
    with pytest.raises(ValueError, match="tensor"):
        replace(base, pilot=pilot, evolution_backend="numpy", evaluation_backend="compiled_cpu")
    with pytest.raises(ValueError, match="merge_pair_limit"):
        replace(pilot.contextual_q_learning, merge_pair_limit=0)
