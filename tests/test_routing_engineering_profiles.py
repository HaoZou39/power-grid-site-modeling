"""Freeze user-selected engineering rules and preserve archived cases during upgrades."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict

import pytest
from fastapi.testclient import TestClient

from backend.app.infrastructure.routing_engineering import RoutingEngineeringRepository
from config.routing_engineering import SceneEngineeringUpdate
from config.routing_task import RoutingRunConfig, resolve_new_engineering
from experiments.scene_version import scene_data_version
from test_routing_reevaluation import _route, _scene, _task


def test_settings_are_durable_independent_per_voltage_and_checked_at_submission(tmp_path, monkeypatch):
    from backend.app.main import create_app

    scene, frame = _scene(tmp_path)
    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    db = tmp_path / "state.sqlite3"
    client = TestClient(create_app("sqlite://:memory:", "", experiment_root=tmp_path / "out", favorite_db_path=db))
    url = f"/api/v1/scenes/{scene.name}/routing-engineering"
    settings = client.get(url).json()
    assert settings["icing_return_period_years"] is None
    assert settings["selected_voltage_kv"] is None
    assert settings["profiles"]["110"]["mountain_straight_wan"] + settings["profiles"]["110"]["flat_turn_wan"] == 155
    assert settings["profiles"]["220"]["mountain_straight_wan"] + settings["profiles"]["220"]["flat_turn_wan"] == 220

    def submit(**change):
        return client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2",
                           "config": {**_task(frame).model_dump(exclude_unset=True), **change}})

    assert submit().status_code == 422
    assert submit(voltage_kv=110).status_code == 422
    update = {"voltage_kv": 220, "icing_return_period_years": 50,
              "profile": {**settings["profiles"]["220"], "steel_pipe_wan": 129, "highrise_clearance_m": 0}}
    assert client.put(url, json=update).status_code == 200
    assert client.get("/api/v1/scenes/does-not-exist/routing-engineering").status_code == 404
    assert submit(engineering_rules_version=0).status_code == 422
    assert client.put(url, json={**update, "profile": {**update["profile"], "highrise_clearance_m": -1}}).status_code == 422
    response = submit(voltage_kv=220)
    assert response.status_code == 202, response.text
    job = response.json()
    frozen = job["config"]
    assert (frozen["voltage_kv"], frozen["icing_return_period_years"], frozen["steel_pipe_wan"]) == (220, 50, 129)
    assert frozen["highrise_clearance_m"] == 0 and frozen["parallel_line_clearance_m"] == 15
    assert frozen["icing_thresholds_m"]["south"]["100"] == [200, 300, 450, 650, 850, 1150]
    client.put(url, json={**update, "icing_return_period_years": 100})
    assert client.get("/api/v1/jobs/" + job["job_id"]).json()["config"] == frozen
    restored = RoutingEngineeringRepository(db).get(scene.name)
    assert restored["profiles"]["110"] == settings["profiles"]["110"] and restored["icing_return_period_years"] == 100
    assert restored["selected_voltage_kv"] == 220


def test_legacy_engineering_rows_gain_voltage_without_losing_saved_profiles(tmp_path):
    import sqlite3

    db = tmp_path / "legacy.sqlite3"
    from config.project_config import load_default_config
    profile = {**load_default_config().routing_engineering.profiles["220"], "steel_pipe_wan": 129}
    with sqlite3.connect(db) as connection:
        connection.execute("CREATE TABLE routing_engineering (scene TEXT PRIMARY KEY, period INTEGER NOT NULL, profiles TEXT NOT NULL)")
        connection.execute("INSERT INTO routing_engineering VALUES ('alpha', 50, ?)",
                           (json.dumps({"220": profile}),))
    repo = RoutingEngineeringRepository(db)
    restored = repo.get("alpha")
    assert restored["icing_return_period_years"] == 50 and restored["selected_voltage_kv"] is None
    assert restored["profiles"]["220"]["steel_pipe_wan"] == 129
    repo.set("alpha", SceneEngineeringUpdate(voltage_kv=220, icing_return_period_years=50,
                                            profile=restored["profiles"]["220"]))
    saved = RoutingEngineeringRepository(db).get("alpha")
    assert saved["selected_voltage_kv"] == 220 and saved["profiles"]["110"] == restored["profiles"]["110"]
    repo.set("beta", SceneEngineeringUpdate(voltage_kv=110, icing_return_period_years=30,
                                           profile=saved["profiles"]["110"]))
    assert repo.get("alpha")["selected_voltage_kv"] == 220 and repo.get("beta")["selected_voltage_kv"] == 110


def test_concurrent_profile_updates_keep_both_tiers(tmp_path):
    repo = RoutingEngineeringRepository(tmp_path / "state.db")
    settings = repo.get("alpha")
    def edit(kv):
        profile = {**settings["profiles"][str(kv)], "parallel_line_clearance_m": kv / 10}
        repo.set("alpha", SceneEngineeringUpdate(voltage_kv=kv, icing_return_period_years=30, profile=profile))
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(edit, [110, 220]))
    assert [row["parallel_line_clearance_m"] for row in repo.get("alpha")["profiles"].values()] == [11, 22]
    saved = repo.get("alpha")
    assert saved["selected_voltage_kv"] in (110, 220)
    assert repo.get("beta") == settings


def test_old_task_replays_and_new_snapshot_retains_saved_thresholds(tmp_path):
    _, frame = _scene(tmp_path)
    legacy = _task(frame)
    assert "voltage_kv" not in legacy.model_dump()
    assert RoutingRunConfig.model_validate(legacy.model_dump()).engineering_rules_version == 0
    raw = resolve_new_engineering({**legacy.model_dump(exclude_unset=True), "voltage_kv": 110, "icing_return_period_years": 30})
    snapshot = RoutingRunConfig.model_validate(raw).model_dump()
    snapshot["icing_thresholds_m"]["south"]["30"][0] += 1
    assert RoutingRunConfig.model_validate(snapshot).icing_thresholds_m["south"]["30"][0] == 201
    snapshot["icing_thresholds_m"]["south"]["30"][1] = 10
    with pytest.raises(ValueError):
        RoutingRunConfig.model_validate(snapshot)


def test_new_review_forks_once_and_preserves_archived_geometry_favorites_and_revisions(tmp_path, monkeypatch):
    from backend.app.infrastructure.route_favorites import RouteFavoriteRepository
    from plugins.routing_reevaluation_plugin import ReevaluateRoutesPlugin

    scene, frame = _scene(tmp_path)
    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    version = scene_data_version(scene)
    root = tmp_path / "out"
    old = root / "legacy"
    old.mkdir(parents=True)
    task = _task(frame)
    routes = [_route(1, [(12, 8)])]
    for filename, data in {"routes.json": {"routes": routes, "frame": asdict(frame)}, "resolved_config.json": task.model_dump(),
                           "run_summary.json": {"scene_name": scene.name, "problem_type": "routing"}}.items():
        (old / filename).write_text(json.dumps(data))
    archive = {p.name: p.read_bytes() for p in old.iterdir()}
    repo = RouteFavoriteRepository(tmp_path / "favorites.sqlite", root)
    points = [dict(zip(("lng", "lat"), frame.to_wgs84((p["x"], p["y"])))) for p in routes[0]["points"]]
    repo.create(scene.name, points, experiment_id=old.name, route_id=routes[0]["id"])
    favorites = repo.list_for_scene(scene.name)
    config = resolve_new_engineering({**task.model_dump(exclude_unset=True), "voltage_kv": 220, "icing_return_period_years": 50})
    config.update(routes=routes, source_experiment_id=old.name, expected_edit_revision=0,
                  expected_revision=version["scene_revision"], expected_frame_id=version["frame_id"])
    plugin = ReevaluateRoutesPlugin(repo)
    with pytest.raises(ValueError, match="另存"):
        plugin.run(config, lambda *_: None)
    with pytest.raises(ValueError, match="已被修改"):
        plugin.run({**config, "fork_engineering_version": True, "expected_edit_revision": 1}, lambda *_: None)
    report = plugin.run({**config, "fork_engineering_version": True}, lambda *_: None).data
    case = root / report["experiment_id"]
    assert case != old and case.is_dir() and not report["edit_committed"] and not report["synced_favorites"]
    stored = json.loads((case / "routes.json").read_text())
    assert stored["voltage_kv"] == 220 and stored["routes"][0]["objectives"]["tower_investment_wan"] == 100
    assert [(p["x"], p["y"]) for p in stored["routes"][0]["points"]] == [(2, 8), (12, 8), (28, 8)]
    assert json.loads((case / "resolved_config.json").read_text())["icing_thresholds_m"] == config["icing_thresholds_m"]
    assert {p.name: p.read_bytes() for p in old.iterdir()} == archive
    assert repo.list_for_scene(scene.name) == favorites
    repeated = plugin.run({**config, "fork_engineering_version": True, "source_experiment_id": case.name},
                          lambda *_: None).data
    latest = root / repeated["experiment_id"]
    assert latest != case
    assert json.loads((latest / "run_summary.json").read_text())["display_name"] == "legacy · 220 kV 重评"


@pytest.mark.parametrize("voltage, flat_turn, mountain_straight", [(110, 110, 45), (220, 150, 70)])
def test_two_tower_engineering_budget(voltage, flat_turn, mountain_straight):
    from dataclasses import replace
    import numpy as np
    from experiments.routing_icing import task_icing_profile
    from test_routing_context import make_problem
    from test_routing_tower_pricing import all_budgets, route

    dem = np.full((32, 32), 1200.)
    dem[:, :13] += np.arange(13)
    base = make_problem(dem=dem, start=(2.5, 8.5), end=(24.5, 16.5))
    raw = {**_task(base.frame).model_dump(exclude_unset=True), "voltage_kv": voltage, "icing_return_period_years": 50}
    task = RoutingRunConfig.model_validate(raw)
    problem = replace(base, tower_pricing=task.tower_pricing, icing_profile=task_icing_profile(task), engineering_rules_version=1)
    result, = all_budgets(problem, [route((8.5, 8.5), (16.5, 8.5))], "cpu")
    assert [item["investment_wan"] for item in result.tower_costs] == [mountain_straight, flat_turn]
    assert result.objectives[0] == flat_turn + mountain_straight


def test_terrain_options_are_frozen_and_legacy_fusion_does_not_upgrade(tmp_path):
    from config.project_config import load_default_config
    from experiments.routing_reevaluation import EVALUATION_FIELDS

    _, frame = _scene(tmp_path)
    raw = {**_task(frame).model_dump(exclude_unset=True), "voltage_kv": 110, "icing_return_period_years": 30}
    cfg = load_default_config().routing_terrain_classification
    snapshot = RoutingRunConfig.model_validate(resolve_new_engineering(raw)).model_dump()
    assert snapshot["terrain_options"] == {"relief_factor": cfg.relief_factors[0],
                                            "valley_strength": cfg.default_valley_strength, "method": "slope_support"}
    frozen = {**snapshot, "terrain_options": {"relief_factor": 2., "valley_strength": "standard"}}
    assert RoutingRunConfig.model_validate(frozen).model_dump() == frozen
    assert resolve_new_engineering(frozen)["terrain_options"] == {**frozen["terrain_options"], "method": "slope_support"}
    assert "terrain_options" in EVALUATION_FIELDS
    old = {k: v for k, v in snapshot.items() if k != "terrain_options"}
    assert RoutingRunConfig.model_validate(old).model_dump() == old
    assert "terrain_options" not in RoutingRunConfig.model_validate(
        {**old, "terrain_classification_mode": "disk_max_slope"}).model_dump()
    with pytest.raises(ValueError):
        RoutingRunConfig.model_validate({**snapshot, "terrain_classification_mode": "disk_max_slope"})
    with pytest.raises(ValueError):
        RoutingRunConfig.model_validate({**snapshot, "terrain_options": {"relief_factor": 1, "valley_strength": "?"}})


def test_scene_terrain_is_independent_of_voltage_and_applied_to_new_jobs(tmp_path, monkeypatch):
    from backend.app.main import create_app
    from config.routing_engineering import SceneTerrainSettings

    scene, frame = _scene(tmp_path)
    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    db = tmp_path / "user.sqlite3"
    client = TestClient(create_app("sqlite://:memory:", "", experiment_root=tmp_path/"out", favorite_db_path=db))
    url = f"/api/v1/scenes/{scene.name}/routing-engineering"
    original = client.get(url).json()
    assert original["terrain"] == SceneTerrainSettings.defaults().model_dump()
    custom = {"mountain_slope_deg": 18, "terrain_options": {"relief_factor": 1.5, "valley_strength": "off"}}
    # A scene saved before versioning keeps all three choices when opened for new work.
    previous = custom
    custom = {**previous, "terrain_options": {**previous["terrain_options"], "method": "slope_support"}}
    assert client.put(url, json=previous).json()["terrain"] == custom
    assert client.put(url, json={**custom, "mountain_slope_deg": 100}).status_code == 422
    update = dict(voltage_kv=110, icing_return_period_years=30, profile=original["profiles"]["110"])
    assert client.put(url, json=update).json()["terrain"] == custom
    assert client.get(url).json()["selected_voltage_kv"] == 110
    repo = RoutingEngineeringRepository(db)
    assert repo.get("other")["terrain"] == original["terrain"]
    raw = {**_task(frame).model_dump(exclude_unset=True), "voltage_kv": 220}
    current = resolve_new_engineering(raw, repo.for_submission(scene.name))
    assert all(current[k] == v for k, v in custom.items())
    terrain_saved = client.put(url, json={**update, "terrain": original["terrain"]}).json()
    assert terrain_saved["terrain"] == original["terrain"] and terrain_saved["selected_voltage_kv"] == 110
    assert client.put(url, json=original["terrain"]).json()["selected_voltage_kv"] == 110
    assert current["terrain_options"] == custom["terrain_options"]
    repo.delete_for_scene(scene.name)
    assert repo.get(scene.name)["terrain"] == original["terrain"]


def test_replay_inherits_missing_terrain_even_with_an_explicit_ice_table(tmp_path):
    from experiments.routing_edited_store import check_engineering_version, EditedRoutesError, inherit_source_engineering

    directory = tmp_path / "snapshot"
    directory.mkdir()
    (directory / "run_summary.json").write_text("{}")
    raw = resolve_new_engineering({"voltage_kv": 110, "icing_return_period_years": 30,
                                   "mountain_slope_deg": 18., "scene_name": "a"})
    path = directory / "resolved_config.json"
    path.write_text(json.dumps(raw))
    older_client = {k: v for k, v in raw.items()
                    if k not in ("terrain_options", "terrain_classification_mode", "mountain_slope_deg")}
    assert inherit_source_engineering(tmp_path, "snapshot", older_client) == raw
    assert inherit_source_engineering(tmp_path, "snapshot", {**older_client, "mountain_slope_deg": 13.})["mountain_slope_deg"] == 13.
    first_fusion = {**raw, "terrain_options": {"relief_factor": 1, "valley_strength": "standard"}}
    with pytest.raises(EditedRoutesError, match="山地"):
        check_engineering_version(directory, first_fusion)
    legacy = {k: v for k, v in raw.items() if k != "terrain_options"}
    with pytest.raises(EditedRoutesError, match="山地"):
        check_engineering_version(directory, legacy)
    path.write_text(json.dumps(legacy))
    assert inherit_source_engineering(tmp_path, "snapshot", legacy) == legacy
    with pytest.raises(EditedRoutesError, match="山地"):
        check_engineering_version(directory, raw)


def test_valley_profiles_require_finite_ordered_thresholds():
    from dataclasses import replace
    from config.project_config import load_default_config

    cfg = load_default_config().routing_terrain_classification
    rules = cfg.valley_rules
    with pytest.raises(ValueError):
        replace(cfg, relief_factors=[1., .5])
    with pytest.raises(ValueError):
        replace(cfg, valley_probe_m=float("nan"))
    with pytest.raises(ValueError):
        replace(cfg, valley_rules={"standard": rules["standard"]})
    with pytest.raises(ValueError):
        replace(cfg, valley_rules={**rules, "enhanced": replace(rules["enhanced"], min_rise_m=rules["standard"].min_rise_m + 1)})
    with pytest.raises(ValueError):
        replace(rules["standard"], max_slope_deg=91)
