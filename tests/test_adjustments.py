"""User-authored adjustment rounds survive case snapshots and late evaluations."""

from copy import deepcopy
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from agent.tools import build_tools
from backend.app.application.agent_gateway import live_tool_context
from backend.app.domain.adjustments import SaveAdjustment
from backend.app.infrastructure.adjustments import AdjustmentRepository
from backend.app.main import create_app
from test_agent import snapshot as agent_snapshot
from test_filter_cases import snapshot as filter_snapshot


def point(x):
    return {"x": x, "y": 3, "theta": 0}


def payload(mode="site"):
    form = {"scene_name": "scene-a", "rect_w_m": 5} if mode == "site" else {"scene_name": "scene-a", "max_span_m": 5}
    before = {"scene_revision": "v1", "geometry": point(0), "conditions": form,
              "evaluation": {"feasible": True, "metrics": {"road_distance": 8}}}
    after = {**before, "geometry": point(4), "evaluation": None}
    if mode == "routing":
        def line(ids):
            return {"points": [{"role": key if key in ("start", "end") else "tower", "id": key, "x": x, "y": 1} for key, x in ids]}
        before["geometry"] = line([("start", 0), ("a", 2), ("b", 3), ("c", 6), ("end", 8)])
        before["evaluation"] = {"feasible": True, "metrics": {"length_3d_m": 11}}
        after["geometry"] = line([("start", 0), ("n", 1), ("a", 2), ("b", 4), ("end", 8)])
    return {"grid": {"crs": "EPSG:32651", "transform": [1, 0, 0, 0, -1, 100], "width": 50, "height": 50},
            "id": "round-1", "workspace_id": "auto", "source_experiment_id": "auto", "candidate_id": "s-0",
            "scene_name": "scene-a", "frame_id": "grid", "problem_type": mode, "before": before, "after": after,
            "reason": "避开现场既有设施，方便检修。"}


@pytest.mark.parametrize("mode", ["site", "routing"])
def test_pending_and_frozen_case_history(tmp_path, mode):
    root = tmp_path / "cases"
    app = create_app(experiment_root=root, favorite_db_path=tmp_path / "state.db", redis_url="")
    client = TestClient(app)
    url = "/api/v1/adjustments"
    body = payload(mode)
    query = {key: body[key] for key in ("scene_name", "problem_type", "workspace_id", "candidate_id")}
    saved = client.post(url, json=body)
    assert saved.status_code == 201, saved.text
    record = saved.json()
    assert record["reason"] == body["reason"] and record["after"]["evaluation"] is None
    if mode == "routing":
        changes = {r["tower_id"]: r for r in record["changes"]}
        assert set(changes) == {"b", "n", "c"}
        assert (changes["b"]["before_number"], changes["b"]["after_number"], changes["b"]["distance_m"]) == (2, 3, 1)
    else:
        rotation = {k: v for k, v in body.items() if k not in {"id", "reason"}}
        rotation["after"] = {**body["before"], "geometry": {**point(0), "theta": -0.5}}
        turn = client.post(url + "/preview", json=rotation).json()
        assert turn[0]["direction"] == "逆时针" and turn[0]["rotation_deg"] == pytest.approx(-28.64789)
    assert client.post(url, json=body).json() == record
    assert client.post(url, json={**body, "reason": "其他内容"}).status_code == 422
    assert client.post(url, json={**body, "id": "empty", "after": body["before"]}).status_code == 422
    assert client.post(url, json={**body, "id": "blank", "reason": "  "}).status_code == 422
    repo = app.state.adjustments
    version = {"frame_id": "grid", "scene_revision": "v1"}
    form = {**body["after"]["conditions"], "source_experiment_id": "auto"}
    geo = body["after"]["geometry"]
    rows = ([{"id": "s-0", "pose": geo, "metrics": {"road_distance": 5, "is_feasible": False}}] if mode == "site"
            else [{"id": "s-0", **geo, "is_feasible": False, "objectives": {"length_3d_m": 8}}])
    repo.observe(mode, form, {**version, "scene_revision": "later"}, rows)
    repo.observe(mode, {**form, "max_span_m" if mode == "routing" else "rect_w_m": 6}, version, rows)
    repo.observe(mode, {**form, "source_experiment_id": "another"}, version, rows)
    wrong = deepcopy(rows)
    if mode == "routing":
        changed_type = deepcopy(rows)
        changed_type[0]["points"][1]["tower_type_override"] = "steel_pipe"
        repo.observe(mode, form, version, changed_type)
    if mode == "site":
        wrong[0]["pose"]["x"] += 1
    else:
        wrong[0]["points"][1]["x"] += 1
    repo.observe(mode, form, version, wrong)
    assert client.get(url, params=query).json()[0]["after"]["evaluation"] is None
    repo.observe(mode, form, version, rows)
    record = client.get(url, params=query).json()[0]
    assert record["after"]["evaluation"]["feasible"] is False
    assert list(record["metric_changes"].values()) == [-3]

    snap = filter_snapshot(mode)
    snap["source_experiment_id"] = "auto"
    response = client.post("/api/v1/filter-cases", json={"name": "决策案例", "snapshot": snap})
    assert response.status_code == 201, response.text
    case = response.json()["id"]
    frozen = json.loads((root / case / "filter_snapshot.json").read_text())
    assert frozen["candidates"][0]["adjustments"] == [record]
    assert "adjustments" not in frozen["candidates"][1]
    second = {**body, "id": "round-2", "workspace_id": case, "source_experiment_id": case,
              "before": body["after"], "after": body["before"]}
    assert client.post(url, json=second).status_code == 201
    assert [r["id"] for r in client.get(url, params={**query, "workspace_id": case}).json()] == ["round-2", "round-1"]
    assert json.loads((root / case / "filter_snapshot.json").read_text()) == frozen

    ctx = live_tool_context(agent_snapshot().model_copy(update={"problem_type": mode, "scene_name": "scene-a"}),
                            app.state.experiment_catalog, app.state.job_service.registry, adjustments=repo)
    tool = next(t for t in build_tools(ctx) if t.name == "list_adjustments")
    result = tool.handler({"experiment_id": case, "candidate_id": "s-0"})
    assert result["total"] == 2 and result["records"][1]["reason"] == body["reason"]
    frozen["source_experiment_id"] = case
    child = client.post("/api/v1/filter-cases", json={"name": "第二版", "snapshot": frozen}).json()["id"]
    assert client.delete("/api/v1/experiments/" + case).is_success
    assert len(client.get(url, params={**query, "workspace_id": child}).json()) == 2
    assert tool.handler({})["total"] == 2


def test_concurrent_save_manual_workspace_and_earlier_evaluation(tmp_path):
    store = AdjustmentRepository(tmp_path / "history.db")
    body = payload()
    body.update(source_experiment_id=None, workspace_id="manual-new")
    target = body["after"]
    target["conditions"] = {"rect_w_m": 9}
    form = {**target["conditions"], "scene_name": body["scene_name"]}
    pose = {**target["geometry"], "adjustment_workspace": body["workspace_id"]}
    store.observe("site", form, {"frame_id": "grid", "scene_revision": "v1"}, [
        {"id": "s-0", "pose": pose, "metrics": {"is_feasible": True, "road_distance": 0}}])
    store.observe("site", form, {"frame_id": "grid", "scene_revision": "v1"}, [
        {"id": "s-0", "pose": {**pose, "x": 12}, "metrics": {"is_feasible": False, "road_distance": 6}}])
    item = SaveAdjustment.model_validate(body)
    with ThreadPoolExecutor(2) as threads:
        first, retry = threads.map(store.save, [item, item])
    assert first == retry
    assert first["after"]["evaluation"]["metrics"]["road_distance"] == 0
    assert first["metric_changes"] is None
    assert len(AdjustmentRepository(tmp_path / "history.db").history("scene-a", "site")) == 1
    other = {**body, "id": "replacement", "workspace_id": "manual-replacement", "source_experiment_id": "manual-new"}
    store.save(SaveAdjustment.model_validate(other))
    assert len(store.history("scene-a", "site", "manual-new")) == 2
    assert [r["id"] for r in store.history("scene-a", "site", "manual-new", "s-0")] == ["round-1"]
