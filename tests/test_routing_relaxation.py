"""Joint setback relaxation: bisection order, value caps and the bounded quick probe."""
import numpy as np
import pytest

from algorithms.routing.relaxation import DISCONNECTED, FEASIBLE, NOT_FOUND, capped, find_cap, probe
from config.routing_task import RoutingRunConfig
from test_routing_context import make_problem
from test_routing_search import small_config


def test_cap_never_makes_either_setback_stricter():
    assert capped((10., 6.), 8.) == (8., 6.)
    assert capped((10., 6.), 0.) == (0., 0.)


def test_bisection_starts_at_zero_and_returns_the_largest_passing_cap():
    tested = []

    def test(cap):
        tested.append(cap)
        return FEASIBLE if cap <= 3.2 else NOT_FOUND

    cap, levels = find_cap((10., 6.), test, .5)
    assert cap == 3.
    assert tested[0] == 0. and 3.5 in tested
    assert all(value % .5 == 0 and 0 <= value < 10 for value in tested)
    assert len(tested) <= 1 + int(np.ceil(np.log2(20)))
    assert [level["cap_m"] for level in levels] == tested
    assert levels[0]["highrise_clearance_m"] == 0. and levels[0]["road_setback_m"] == 0.


def test_bisection_stops_when_zero_still_fails():
    cap, levels = find_cap((10., 10.), lambda cap: DISCONNECTED, .5)
    assert cap is None and len(levels) == 1 and levels[0]["outcome"] == DISCONNECTED


def task(**fields):
    lng, lat = 120.0, 27.0
    return RoutingRunConfig.model_validate({
        "scene_name": "s", "experiment_name": "e", "start": {"lng": lng, "lat": lat}, "end": {"lng": lng + .01, "lat": lat},
        "building_cluster_zones": None, "shared_power_lines": None, **fields})


def test_task_relaxation_records_originals_and_rejects_unsupported_cases():
    assert "relaxation" not in task().model_dump()
    replay = task(road_setback_m=3., relaxation={"source_experiment_id": "x", "original_road_setback_m": 12.})
    assert replay.relaxation_originals == (0., 12.)
    with pytest.raises(ValueError, match="都为 0"):
        task(road_setback_m=0., relaxation={"source_experiment_id": "x"})
    with pytest.raises(ValueError, match="卡口"):
        task(relaxation={"source_experiment_id": "x"},
             checkpoint={"entry": {"lng": 120.003, "lat": 27.0}, "exit": {"lng": 120.004, "lat": 27.0}})


def test_probe_finds_open_routes_and_respects_its_wall_clock():
    p, config = make_problem(), small_config()
    assert probe(p, config, 30.) == FEASIBLE
    assert probe(p, config, 1e-9) == NOT_FOUND


def test_probe_reports_a_full_barrier_without_feasible_routes():
    wall = [[[12, -1], [18, -1], [18, 33], [12, 33]]]
    assert probe(make_problem(no_cross_zones=wall), small_config(), 30.) in (DISCONNECTED, NOT_FOUND)
