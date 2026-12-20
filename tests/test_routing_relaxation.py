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


def _relaxed_run(tmp_path, monkeypatch, **fields):
    import json
    from experiments.launch_routing_run import launch_routing_run
    from test_routing_output import routing_task
    task, _ = routing_task(tmp_path, monkeypatch, road_setback_m=3., relaxation={"source_experiment_id": "source"}, **fields)
    progress = []
    output = launch_routing_run(task, lambda value, stage, message: progress.append((value, stage, message)),
                                output_root=tmp_path / "runs")
    read = lambda name: json.loads((output / name).read_text(encoding="utf-8"))
    return read("routes.json"), read("routes_all_pareto.json"), read("resolved_config.json"), read("run_summary.json"), progress


def test_relaxed_run_writes_the_cap_and_judges_every_saved_geometry_by_the_original_setbacks(tmp_path, monkeypatch):
    routes, pareto, config, summary, progress = _relaxed_run(tmp_path, monkeypatch)
    record = routes["relaxation"]
    # Originals (0, 3): 0 m passes, bisection over six 0.5 m levels never tests 3 m itself.
    assert record["cap_m"] == record["road_setback_m"] == 2.5 and record["stricter"]["outcome"] == "source_task"
    assert [level["cap_m"] for level in record["levels"]] == [0., 1.5, 2., 2.5]
    assert config["road_setback_m"] == 2.5 and config["relaxation"] == {
        "source_experiment_id": "source", "original_highrise_clearance_m": 0., "original_road_setback_m": 3.}
    assert summary["relaxation"] == record and summary["timings"]["relaxation_s"] > 0
    variants = [r["terrain_variant"] for r in pareto["routes"] if "terrain_variant" in r]
    saved = [*routes["routes"], *pareto["routes"], *variants]
    assert variants and all(isinstance(r["original_issues"]["feasible"], bool) for r in saved)
    probes = [(value, message) for value, stage, message in progress if stage == "relaxation" and message.endswith("能否接通")]
    assert [value for value, _ in probes] == sorted(value for value, _ in probes) and all(.1 <= v < .2 for v, _ in probes)
    assert probes[0][1].startswith("第 1 档（至多 4 档）")


def test_relaxed_run_stops_without_a_full_search_when_zero_still_fails(tmp_path, monkeypatch):
    wall = [[12, 0], [18, 0], [18, 32], [12, 32]]
    routes, _, config, summary, _ = _relaxed_run(tmp_path, monkeypatch, no_cross_zones=[wall])
    record = routes["relaxation"]
    assert record["cap_m"] is None and record["stricter"] is None and len(record["levels"]) == 1
    assert routes["routes"] == [] and "references" not in routes
    assert summary["stop_reason"] == "relaxation_exhausted" and summary["generation_count"] == 0
    assert config["road_setback_m"] == 3.
