"""Decision snapshots must survive source cleanup and preserve the complete selection."""
import json
from pathlib import Path
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.infrastructure.filter_cases import FilterSnapshot


def test_snapshot_writer_does_not_load_modeling_or_tensor_runtime():
    result = subprocess.run([sys.executable, "-c", "import sys; import experiments.filter_case_artifacts, experiments.routing_table_metrics; "
        "assert 'modeling.context' not in sys.modules; assert 'torch' not in sys.modules"],
        cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def snapshot(problem_type="routing"):
    def data(i):
        if problem_type == "site":
            return {"id": f"s-{i}", "x": i, "y": i, "theta": 0, "feasible": "可行", "paretoLayer": 1,
                    "rawMetrics": {"demSoft": i + 0.123456789012345, "offroadHaul": 10, "haulRise": 1}}
        return {"id": f"s-{i}", "objectives": {"tower_count": 1, "length_3d_m": i + 0.123456789012345,
                "bend_sum_rad": 0, "crossing_3d_m": 2}, "points": [{"x": 0, "y": 0}, {"x": i, "y": 10}],
                "is_feasible": True, "is_pareto": True, "violations": {}}
    return {
        "schema_version": 1, "problem_type": problem_type, "scene_name": "scene-a",
        "source_experiment_id": "already-cleaned-auto-run", "scene_version": {"scene_revision": "v1"},
        "captured_at": "2026-11-19T04:00:00Z", "scope": {"display_mode": "all"},
        "context": {"frame": {"crs": "EPSG:32651", "transform": [1, 0, 0, 0, -1, 100], "width": 50, "height": 50, "frame_id": "frame-a"},
                    "task": {"scene_name": "scene-a"}, "widthM": 10, "heightM": 20, "form": {}},
        "candidates": [{"id": f"s-{i}", "original_number": i + 1,
                        "metrics": {"length": i + 0.123456789012345},
                        "geometry": {"points": [[i, i + 0.123456789012345]]},
                        "data": data(i)} for i in range(75)],
        "retained_ids": [f"s-{i}" for i in reversed(range(61))],
        "stages": [{"key": "length", "direction": "descending", "lower": 0, "upper": 61, "retained_count": 61}],
        "display_sort": {"key": "length", "direction": "descending"},
    }


@pytest.mark.parametrize("empty", [False, True])
def test_workspace_saves_all_corridors_and_restores_independent_rules(tmp_path, empty):
    value = snapshot()
    value["scope"] = {"display_mode": "filtered", "save_all_candidates": True, "corridor_id": "second"}
    value["stages"], value["display_sort"] = [], None
    first = [f"s-{i}" for i in range(40)]
    second = [f"s-{i}" for i in range(40, 75)]
    value["ranking_scopes"] = {
        "first": {"candidate_ids": first, "retained_ids": [] if empty else first[:10],
                  "stages": [{"key": "length", "direction": "ascending", "lower": 0, "upper": 0 if empty else 10,
                              "retained_count": 0 if empty else 10}], "display_sort": None},
        "second": {"candidate_ids": second, "retained_ids": [] if empty else list(reversed(second[:5])),
                   "stages": [{"key": "length", "direction": "descending", "lower": 40, "upper": 40 if empty else 45,
                               "retained_count": 0 if empty else 5}], "display_sort": None},
    }
    value["retained_ids"] = [key for scope in value["ranking_scopes"].values() for key in scope["retained_ids"]]
    with TestClient(create_app("sqlite://:memory:", "", experiment_root=tmp_path)) as client:
        response = client.post("/api/v1/filter-cases", json={"name": "workspace", "snapshot": value})
        assert response.status_code == 201, response.text
        assert response.json()["solution_count"] == 75
        folder = tmp_path / response.json()["id"]
        reopened = json.loads((folder / "filter_snapshot.json").read_text(encoding="utf-8"))
        assert reopened["scope"]["corridor_id"] == "second"
        assert reopened["ranking_scopes"] == value["ranking_scopes"]
        assert len(json.loads((folder / "routes.json").read_text(encoding="utf-8"))["routes"]) == 75
        value["ranking_scopes"]["second"]["candidate_ids"].append("s-0")
        assert client.post("/api/v1/filter-cases", json={"name": "bad", "snapshot": value}).status_code == 422


def test_corridor_validation_does_not_serialize_the_snapshot(monkeypatch):
    value = snapshot()
    ids = [item["id"] for item in value["candidates"]]
    value.update(retained_ids=ids, stages=[], display_sort=None, ranking_scopes={
        key: {"candidate_ids": [key], "retained_ids": [key], "stages": [], "display_sort": None}
        for key in ids})

    def unexpected_dump(*args, **kwargs):
        pytest.fail("Corridor validation serialized the complete candidate catalog")

    monkeypatch.setattr(FilterSnapshot, "model_dump", unexpected_dump)
    assert FilterSnapshot.model_validate(value).retained_ids == ids


def test_corridor_save_rechecks_tortuosity_against_the_archived_geometry(tmp_path):
    value = snapshot()
    value["candidates"] = value["candidates"][:1]
    value["candidates"][0]["metrics"]["tortuosity_k"] = 3
    value.update(retained_ids=["s-0"], stages=[], display_sort=None, ranking_scopes={
        "corridor": {"candidate_ids": ["s-0"], "retained_ids": ["s-0"], "display_sort": None,
                     "stages": [{"key": "tortuosity_k", "direction": "ascending",
                                 "lower": 2, "upper": 4, "retained_count": 1}]}})
    with TestClient(create_app("sqlite://:memory:", "", experiment_root=tmp_path)) as client:
        result = client.post("/api/v1/filter-cases", json={"name": "invalid K", "snapshot": value})
        assert result.status_code == 422
        assert "轮次保留数量" in result.text
    assert not list(tmp_path.glob("saved-*"))


@pytest.mark.parametrize("problem_type", ["site", "routing"])
def test_save_reopen_and_version_without_source(tmp_path, problem_type):
    payload = {"name": "筛选案例", "snapshot": snapshot(problem_type)}
    with TestClient(create_app("sqlite://:memory:", "", experiment_root=tmp_path)) as client:
        result = client.post("/api/v1/filter-cases", json=payload)
        assert result.status_code == 201, result.text
        case_id = result.json()["id"]
        assert result.json()["solution_count"] == 61  # All pages, not ten or fifty.
        records = client.get("/api/v1/experiments?cases_only=true").json()
        assert records[0]["summary"]["case_kind"] == "filter_result"
        artifact = next(item for item in records[0]["artifacts"] if item["name"] == "filter_snapshot.json")
        reopened = client.get(artifact["url"]).json()
        if problem_type == "site":
            assert reopened["candidates"] == payload["snapshot"]["candidates"]
        else:
            for old, candidate in zip(payload["snapshot"]["candidates"], reopened["candidates"], strict=True):
                assert candidate["id"] == old["id"] and candidate["original_number"] == old["original_number"]
                assert candidate["data"]["points"] == candidate["geometry"]["points"]
                assert candidate["data"]["tortuosity_k"] == candidate["metrics"]["tortuosity_k"] == 1
                assert candidate["data"]["objectives"] == old["data"]["objectives"]
                for point, original in zip(candidate["data"]["points"], old["data"]["points"], strict=True):
                    assert (point["x"], point["y"]) == (original["x"], original["y"])
                    assert -180 <= point["longitude_deg"] <= 180 and -90 <= point["latitude_deg"] <= 90
                    assert point["z"] is None
        assert reopened["retained_ids"] == payload["snapshot"]["retained_ids"]
        assert reopened["stages"] == payload["snapshot"]["stages"]
        second = client.post("/api/v1/filter-cases", json=payload)
        assert second.status_code == 201 and second.json()["id"] != case_id
        assert len(list(tmp_path.glob("saved-*"))) == 2
        names = {item["name"] for item in records[0]["artifacts"]}
        assert {"solutions.csv", "pareto_solutions.csv", "resolved_config.json", "data_metadata.json", "filter_snapshot.json"} <= names
        metadata = json.loads((tmp_path / case_id / "data_metadata.json").read_text(encoding="utf-8"))
        assert metadata["frame"] == payload["snapshot"]["context"]["frame"]
        assert metadata["coordinate_context"]["scene_id"] == payload["snapshot"]["scene_name"]
        assert metadata["coordinate_context"]["frame"] == payload["snapshot"]["context"]["frame"]
        artifact_name = "workspace_solutions.json" if problem_type == "site" else "routes.json"
        domain = json.loads((tmp_path / case_id / artifact_name).read_text(encoding="utf-8"))
        rows = domain["solutions" if problem_type == "site" else "routes"]
        assert [item["id"] for item in rows] == reopened["retained_ids"]
        assert len(rows) == 61
        if problem_type == "routing":
            assert [row["number"] for row in rows] == list(reversed(range(1, 62)))
        metric = rows[0]["dem_soft"] if problem_type == "site" else rows[0]["objectives"]["length_3d_m"]
        assert metric == 60 + 0.123456789012345
        assert json.loads((tmp_path / case_id / "filter_snapshot.json").read_text(encoding="utf-8"))["retained_ids"] == reopened["retained_ids"]


@pytest.mark.parametrize("problem_type", ["site", "routing"])
def test_workspace_archive_includes_excluded_candidates(tmp_path, problem_type):
    value = snapshot(problem_type)
    value["scope"]["save_all_candidates"] = True
    with TestClient(create_app("sqlite://:memory:", "", experiment_root=tmp_path)) as client:
        response = client.post("/api/v1/filter-cases", json={"name": "workspace", "snapshot": value})
        assert response.status_code == 201, response.text
        assert response.json()["solution_count"] == 75
        folder = tmp_path / response.json()["id"]
        doc = json.loads((folder / ("routes.json" if problem_type == "routing" else "workspace_solutions.json")).read_text(encoding="utf-8"))
        rows = doc["routes"] if problem_type == "routing" else doc["solutions"]
        assert len(rows) == 75


@pytest.mark.parametrize("bad", ["count", "order", "duplicate", "bounds", "empty", "data_id", "duplicate_number", "data_number"])
def test_inconsistent_snapshot_is_rejected_without_partial_case(tmp_path, bad):
    value = snapshot()
    if bad == "count": value["stages"][0]["retained_count"] = 10
    if bad == "order": value["retained_ids"].reverse()
    if bad == "duplicate": value["candidates"][1]["id"] = "s-0"
    if bad == "bounds": value["stages"][0]["lower"] = 100
    if bad == "empty": value.update(stages=[], candidates=[], retained_ids=[])
    if bad == "data_id": value["candidates"][0]["data"]["id"] = "other"
    if bad == "duplicate_number": value["candidates"][1]["original_number"] = 1
    if bad == "data_number": value["candidates"][0]["data"]["number"] = 99
    with TestClient(create_app("sqlite://:memory:", "", experiment_root=tmp_path)) as client:
        response = client.post("/api/v1/filter-cases", json={"name": "invalid", "snapshot": value})
        assert response.status_code == 422
    assert not list(tmp_path.glob("saved-*"))


def test_open_slider_end_keeps_values_outside_the_stored_numbers(tmp_path):
    value = snapshot("site")
    value["display_sort"] = None
    value["stages"] = [{"key": "length", "direction": "ascending", "lower": 40, "upper": 10.2,
                         "lowerOpen": True, "retained_count": 11}]
    value["retained_ids"] = [f"s-{i}" for i in range(11)]
    closed = snapshot("site")
    closed["display_sort"] = None
    closed["stages"] = [{"key": "length", "direction": "ascending", "lower": 40, "upper": 10.2, "retained_count": 11}]
    closed["retained_ids"] = [f"s-{i}" for i in range(11)]
    with TestClient(create_app("sqlite://:memory:", "", experiment_root=tmp_path)) as client:
        response = client.post("/api/v1/filter-cases", json={"name": "open-end", "snapshot": value})
        assert response.status_code == 201, response.text
        saved = json.loads((tmp_path / response.json()["id"] / "filter_snapshot.json").read_text(encoding="utf-8"))
        assert saved["stages"][0]["lowerOpen"] is True and "upperOpen" not in saved["stages"][0]
        assert saved["retained_ids"] == value["retained_ids"]
        assert client.post("/api/v1/filter-cases", json={"name": "closed-end", "snapshot": closed}).status_code == 422


def test_edited_geometry_is_preserved_without_counting_it_as_feasible(tmp_path):
    value = snapshot("routing")
    row = value["candidates"][0]["data"]
    row.update(is_feasible=None, is_pareto=False, manual_edit_pending_evaluation=True)
    row["objectives"].update(length_3d_m=None, crossing_3d_m=None)
    with TestClient(create_app("sqlite://:memory:", "", experiment_root=tmp_path)) as client:
        response = client.post("/api/v1/filter-cases", json={"name": "pending", "snapshot": value})
        assert response.status_code == 201, response.text
    directory = tmp_path / response.json()["id"]
    summary = json.loads((directory / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["n_feasible"] == summary["n_pareto"] == len(value["retained_ids"]) - 1
    saved = json.loads((directory / "routes.json").read_text(encoding="utf-8"))["routes"][-1]
    assert saved["id"] == row["id"] and [(p["x"], p["y"]) for p in saved["points"]] == [(p["x"], p["y"]) for p in row["points"]]
    assert saved["is_feasible"] is None and saved["manual_edit_pending_evaluation"] is True


def test_global_upper_bound_applies_after_local_rounds_and_is_reversible():
    data = snapshot()
    ids = [item["id"] for item in data["candidates"]]
    for i, item in enumerate(data["candidates"]):
        item["metrics"]["tortuosity_k"] = 1 + i / 10
    scope = dict(candidate_ids=ids, retained_ids=ids[:3], display_sort=None,
                 stages=[dict(key="length", lower=0, upper=8, direction="ascending", retained_count=8)])
    data.update(stages=[], display_sort=None, ranking_scopes={"a": scope}, retained_ids=ids[:3])
    data["scope"]["max_tortuosity"] = 1.2
    assert FilterSnapshot.model_validate(data).scope["max_tortuosity"] == 1.2
    for invalid in (True, "1.2", 0, float("inf"), 10**400, 3):
        data["scope"]["max_tortuosity"] = invalid
        with pytest.raises(ValueError):
            FilterSnapshot.model_validate(data)
    data["scope"]["max_tortuosity"] = None
    data["retained_ids"] = scope["retained_ids"] = ids[:8]
    assert FilterSnapshot.model_validate(data).retained_ids == ids[:8]
