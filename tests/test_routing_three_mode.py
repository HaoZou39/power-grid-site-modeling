"""Three-mode preview: frozen A5 groups, frozen R3, and additive files."""

import json
from pathlib import Path

import numpy as np
import pytest

from algorithms.routing.three_mode import (
    LEGACY_PORTFOLIO_MESSAGE,
    build_filtered_portfolio,
    build_three_mode,
    horizontal_tortuosity,
    legacy_portfolio_message,
)
from config.project_config import load_default_config
from experiments.routing_three_mode_output import write_legacy_manifest, write_three_mode_documents

ROOT = Path(__file__).resolve().parents[1]
DIAGNOSTIC_RULES = ROOT / "diagnostics/CANGNAN_ENGINEERING_PREFERENCE_PORTFOLIO/portfolio_rules.py"
needs_diagnostics = pytest.mark.skipif(
    not DIAGNOSTIC_RULES.is_file(),
    reason="historical R3 check reads local diagnostic rules",
)


def test_preview_keeps_dem_elevation_and_geographic_coordinates_with_the_frozen_line():
    from experiments.materialize_routing_three_mode_preview import _route
    frame = {"crs": "EPSG:32651", "transform": [1, 0, 221000, 0, -1, 3046000]}
    coords = np.array([[0.5, 0.5], [1.5, 1.5], [2.5, 0.5]])
    for dem, elevation in [(None, None), (np.full((3, 3), -1.25), -1.25)]:
        record = _route("frozen", np.array([1, 3, 90, 0]), coords, frame, dem)
        assert record["points"][1]["z"] == elevation
        assert record["points"][1]["longitude_deg"] > 120 and record["points"][1]["latitude_deg"] > 27
        assert record["tortuosity_k"] == pytest.approx(np.sqrt(2.0))


def _front():
    ids = ["route-000001", "route-000002", "route-000003", "route-000004", "route-000005"]
    objectives = np.array([
        [5, 1000, 10, 50],
        [6, 900, 20, 80],
        [7, 1100, 5, 70],
        [9, 1200, 30, 20],
        [5, 1005, 10.2, 52],
    ], dtype=float)
    lines = [np.array([[0.0, 0.0], [10.0, float(index)], [20.0, 0.0]]) for index in range(5)]
    distance = np.full((5, 5), 100.0)
    np.fill_diagonal(distance, 0.0)
    distance[0, 4] = distance[4, 0] = 1.0
    return ids, objectives, lines, distance


def test_three_mode_write_does_not_read_a_preview_flag():
    import algorithms.routing.three_mode as three_mode
    assert not hasattr(three_mode, "preview_enabled")
    assert legacy_portfolio_message(12, 400) == LEGACY_PORTFOLIO_MESSAGE
    assert "12" not in LEGACY_PORTFOLIO_MESSAGE
    assert "400" not in LEGACY_PORTFOLIO_MESSAGE


@needs_diagnostics
def test_a5_partition_and_r3_subset():
    ids, objectives, lines, distance = _front()
    portfolio = build_three_mode(ids, objectives, lines, distance=distance, shape={"stable": False, "macro": np.zeros(5), "macro_m": 0})
    members = [route for group in portfolio["groups"] for route in group["member_route_ids"]]
    assert sorted(members) == sorted(ids)
    assert all(group["representative_route_id"] in group["member_route_ids"] for group in portfolio["groups"])
    assert all(group["engineering_review_status"] == "NOT_REVIEWED" for group in portfolio["groups"])
    assert all("CROSSING_OBJECTS_DATA_MISSING" in group["group_risk_flags"] for group in portfolio["groups"])
    assert portfolio["counts"] == {"all_pareto": 5, "a5_groups": 4, "recommended": 4}
    recommended = {item["route_id"] for item in portfolio["recommendations"]}
    representatives = {group["representative_route_id"] for group in portfolio["groups"]}
    assert recommended <= representatives <= set(ids)
    assert "route-000005" not in recommended
    assert any(group["member_route_ids"] == ["route-000001", "route-000005"] or set(group["member_route_ids"]) == {"route-000001", "route-000005"} for group in portfolio["groups"])


def test_documents_do_not_replace_published_routes(tmp_path):
    published = tmp_path / "routes.json"
    published.write_text('{"routes":[{"id":"route-000001"}]}', encoding="utf-8")
    before = published.read_bytes()
    ids, objectives, lines, distance = _front()
    portfolio = build_filtered_portfolio(ids, objectives, lines, distance=distance, max_tortuosity=1.5)
    geometries = [{"id": route_id, "objectives": {"tower_count": 1, "length_3d_m": 2, "bend_sum_rad": 3, "crossing_3d_m": 4}} for route_id in ids]
    write_three_mode_documents(tmp_path, {"schema_version": 1, "scene_name": "scene"}, geometries, portfolio,
                               {"source_revision": "abc", "retention": "keep newest 2"}, experiment_id="test-experiment")
    assert published.read_bytes() == before
    manifest = json.loads((tmp_path / "routing_portfolio_manifest.json").read_text())
    assert manifest["all_pareto_count"] == 5
    assert manifest["filtered_count"] == 4
    assert manifest["recommended_count"] is None
    assert "route-000005" not in manifest["filtered_route_ids"]
    saved = json.loads((tmp_path / "routes_all_pareto.json").read_text())["routes"]
    assert saved[0]["tortuosity_status"] == "ok"
    assert saved[0]["objectives"]["length_3d_m"] == 2
    assert manifest["files"]["published"]["name"] == "routes.json"
    saved_ids = [item["id"] for item in json.loads((tmp_path / "routes_all_pareto.json").read_text())["routes"]]
    assert saved_ids == ids


def test_tortuosity_filter_runs_before_similarity_dedup():
    result_config = load_default_config().routing_result
    assert result_config.max_tortuosity == 1.5
    assert result_config.corridor_similarity_percentile == 0.9
    assert result_config.corridor_similarity_m == 80.0
    straight = np.array([[0.0, 0.0], [100.0, 0.0]])
    assert horizontal_tortuosity(straight) == 1.0
    height = 25.0 * np.sqrt(5.0)
    limit = np.array([[0.0, 0.0], [50.0, height], [100.0, 0.0]])
    assert horizontal_tortuosity(limit) == pytest.approx(1.5)
    bent = np.array([[0.0, 0.0], [0.0, 80.0], [100.0, 0.0]])
    assert horizontal_tortuosity(bent) > 1.5
    assert horizontal_tortuosity(np.array([[0.0, 0.0], [0.0, 0.0]])) is None
    assert horizontal_tortuosity(np.array([[0.0, 0.0], [np.nan, 1.0]])) is None
    # A is the tower extreme and within A5 of B, but its K is above the limit.
    # Deduping the full front first would keep A and drop B. Filtering first keeps B.
    ids = ["bend", "kept", "other"]
    objectives = np.array([[4, 1000, 10, 40], [5, 1010, 11, 42], [8, 1300, 20, 70]], dtype=float)
    lines = [bent, limit, straight]
    distance = np.full((3, 3), 100.0)
    np.fill_diagonal(distance, 0.0)
    distance[0, 1] = distance[1, 0] = 1.0
    portfolio = build_filtered_portfolio(ids, objectives, lines, distance=distance, max_tortuosity=1.5)
    assert portfolio["counts"]["all_pareto"] == 3
    assert portfolio["counts"]["tortuosity_rejected"] == 1
    assert portfolio["counts"]["tortuosity_invalid"] == 0
    assert portfolio["filtered_route_ids"] == ["kept", "other"]
    assert portfolio["recommendations"] == []
    assert objectives.tolist() == [[4, 1000, 10, 40], [5, 1010, 11, 42], [8, 1300, 20, 70]]
    assert np.array_equal(lines[1], limit)


def test_formal_filter_does_not_load_diagnostics(monkeypatch):
    import algorithms.routing.three_mode as three_mode
    monkeypatch.setattr(three_mode, "_verified", lambda: (_ for _ in ()).throw(AssertionError("formal filter loaded diagnostics")))
    ids, objectives, lines, _distance = _front()
    portfolio = build_filtered_portfolio(ids, objectives, lines, max_tortuosity=1.5)
    assert portfolio["counts"]["all_pareto"] == 5
    assert portfolio["counts"]["filtered"] == 4
    assert set(portfolio["filtered_route_ids"]) <= set(ids)
    assert portfolio["recommendations"] == []
    assert "diagnostics" not in Path(three_mode.symmetric_hausdorff.__code__.co_filename).parts


def test_filter_failure_keeps_published_routes(tmp_path, monkeypatch):
    from experiments.routing_three_mode_output import display_completion_message, write_three_mode_outputs
    (tmp_path / "routes.json").write_text("{}", encoding="utf-8")
    (tmp_path / "run_summary.json").write_text(json.dumps({"n_pareto": 3, "stop_reason": "generation_limit"}), encoding="utf-8")

    def boom(*_args, **_kwargs):
        raise FileNotFoundError("diagnostics/CANGNAN_ENGINEERING_PREFERENCE_PORTFOLIO/portfolio_rules.py")

    monkeypatch.setattr("experiments.routing_three_mode_output.build_from_result", boom)
    outcome = write_three_mode_outputs(tmp_path, None, None,
                                       {"scene_name": "scene", "experiment_name": "failed-portfolio"}, {"data_version": {}}, None)
    manifest = json.loads((tmp_path / "routing_portfolio_manifest.json").read_text())
    summary = json.loads((tmp_path / "run_summary.json").read_text())
    message = display_completion_message(outcome)
    assert outcome["status"] == "failed"
    assert manifest["status"] == "failed"
    assert manifest["experiment_id"] == "failed-portfolio"
    assert manifest["all_pareto_saved"] is False
    assert manifest["filtered_saved"] is False
    assert manifest["published_routes_saved"] is True
    assert "portfolio_rules.py" in manifest["message"]
    assert summary["optimization_completed"] is True
    assert summary["published_routes_saved"] is True
    assert summary["all_pareto_saved"] is False
    assert summary["filtered_saved"] is False
    assert summary["three_mode_status"] == "failed"
    assert summary["n_pareto"] == 3
    assert "筛选方案没有生成" in message
    assert "筛选方案已保存" not in message
    assert (tmp_path / "routes.json").read_text() == "{}"
    assert not (tmp_path / "routes_all_pareto.json").exists()


def test_legacy_manifest_does_not_invent_a_front(tmp_path):
    write_legacy_manifest(tmp_path, "scene", 12, 400)
    manifest = json.loads((tmp_path / "routing_portfolio_manifest.json").read_text())
    assert manifest["status"] == "legacy_published_only"
    assert manifest["all_pareto_count"] is None
    assert manifest["message"] == LEGACY_PORTFOLIO_MESSAGE
    assert not (tmp_path / "routes_all_pareto.json").exists()
    assert "12" not in manifest["message"]


def _historical_case(name, ids, objectives, lines, distance):
    from algorithms.routing.three_mode import _column_winners, _verified, corridor_shape
    rules, _p4, _p8, _grouping, _towers = _verified()
    shape = corridor_shape(lines)
    portfolio = build_three_mode(ids, objectives, lines, distance=distance, shape=shape)
    winners = _column_winners(objectives, rules.normalized_sum)
    kept, _assignment = rules.a5_keep(distance, objectives, list(dict.fromkeys(winners)))
    kept_portfolio = build_three_mode(
        ids, objectives, lines, distance=distance, shape=shape, representative_order=list(kept),
    )
    reversed_portfolio = build_three_mode(
        ids, objectives, lines, distance=distance, shape=shape, representative_order=list(reversed(kept)),
    )
    return name, portfolio, kept_portfolio, reversed_portfolio


@needs_diagnostics
def test_historical_fronts_are_independent_of_representative_order():
    # Exact ties use the original front index. The published P8 Yongjia files
    # used a5_keep insertion order instead, so those two counts stay different.
    expected = {
        "cangnan-E1": {"all_pareto": 449, "a5_groups": 46, "recommended": 5},
        "cangnan-E4": {"all_pareto": 428, "a5_groups": 47, "recommended": 5},
        "yongjia-123": {"all_pareto": 701, "a5_groups": 242, "recommended": 10},
        "yongjia-124": {"all_pareto": 976, "a5_groups": 288, "recommended": 7},
        "yongjia-125": {"all_pareto": 671, "a5_groups": 161, "recommended": 6},
    }
    front_index_ids = {
        "yongjia-123": [
            "s123-300039", "s123-272605", "s123-307427", "s123-91152", "s123-306276",
            "s123-251850", "s123-297384", "s123-144616", "s123-303635", "s123-288710",
        ],
        "yongjia-124": [
            "s124-107708", "s124-295121", "s124-211164", "s124-88977", "s124-285060",
            "s124-167969", "s124-75011",
        ],
    }
    published_p8_ids = {
        "yongjia-123": [
            "s123-300039", "s123-272605", "s123-307427", "s123-91152", "s123-306276",
            "s123-252790", "s123-297384", "s123-144616", "s123-288710",
        ],
        "yongjia-124": [
            "s124-107708", "s124-295121", "s124-211164", "s124-88977", "s124-285060", "s124-167969",
        ],
    }
    for name, portfolio, kept_portfolio, reversed_portfolio in _historical_portfolios():
        assert portfolio["counts"] == expected[name]
        recommended = [item["route_id"] for item in portfolio["recommendations"]]
        assert [item["route_id"] for item in kept_portfolio["recommendations"]] == recommended
        assert [item["route_id"] for item in reversed_portfolio["recommendations"]] == recommended
        if name in front_index_ids:
            assert recommended == front_index_ids[name]
            assert recommended != published_p8_ids[name]


def _historical_portfolios():
    cangnan_fronts = ROOT / "diagnostics/CANGNAN_EPSILON_S1_S2_COMPARISON/s2_runs"
    cangnan_distance = ROOT / "diagnostics/CANGNAN_ENGINEERING_PREFERENCE_PORTFOLIO"
    for level in ("E1", "E4"):
        archive = np.load(cangnan_fronts / level / "exact_pareto.npz")
        objectives = archive["objectives"].astype(float)
        objectives[:, 2] = np.degrees(objectives[:, 2])
        offsets = archive["offsets"]
        lines = [archive["xy"][int(start):int(stop)].copy() for start, stop in zip(offsets[:-1], offsets[1:])]
        ids = [f"{level}-{int(index)}" for index in archive["route_index"]]
        distance = np.load(cangnan_distance / f"hausdorff_{level}.npy")
        yield _historical_case(f"cangnan-{level}", ids, objectives, lines, distance)
    yongjia = ROOT / "diagnostics/ROUTING_THREE_OBJECTIVE_REOPTIMIZATION/runs"
    hausdorff = ROOT / "diagnostics/YONGJIA_P5_FROZEN_TRANSFER"
    for seed, count_name in ((123, "yongjia-123"), (124, "yongjia-124"), (125, "yongjia-125")):
        archive = np.load(yongjia / f"E0_seed{seed}" / "exact_pareto.npz")
        objectives = archive["objectives"].astype(float)
        objectives[:, 2] = np.degrees(objectives[:, 2])
        offsets = archive["offsets"]
        lines = [archive["xy"][int(start):int(stop)].copy() for start, stop in zip(offsets[:-1], offsets[1:])]
        ids = [f"s{seed}-{int(index)}" for index in archive["route_index"]]
        distance = np.load(hausdorff / f"hausdorff_s{seed}.npy")
        yield _historical_case(count_name, ids, objectives, lines, distance)


def test_new_portfolio_keeps_detours_and_rejects_invalid_geometry():
    lines = [np.array([[0., 0.], [0., 6.], [10., 6.], [10., 0.]]), np.zeros((2, 2))]
    result = build_filtered_portfolio(["long", "invalid"], np.ones((2, 3)), lines)
    assert result["max_tortuosity"] is None
    assert result["filtered_route_ids"] == ["long"]
    assert result["counts"]["tortuosity_invalid"] == 1
    assert result["counts"]["tortuosity_rejected"] == 0
