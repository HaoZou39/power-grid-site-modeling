"""Shared ice-pricing edits are validated, durable and frozen only into new routing jobs."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.infrastructure.routing_engineering import IcingPricingChanged, RoutingEngineeringRepository
from config.routing_engineering import ICING_TOWER_TYPES, IcingPricingUpdate
from config.routing_task import RoutingRunConfig
from test_routing_reevaluation import _scene, _task


def test_settings_actual_job_and_archived_price_isolation(tmp_path, monkeypatch):
    from backend.app.main import create_app

    scene, frame = _scene(tmp_path)
    monkeypatch.setenv("SCENE_ROOT", str(tmp_path))
    db = tmp_path / "settings.sqlite"
    app = create_app("sqlite://:memory:", "", experiment_root=tmp_path / "runs", favorite_db_path=db)
    client = TestClient(app)
    url = "/api/v1/settings/icing-pricing"
    settings = client.get(url)
    assert settings.status_code == 200
    settings = settings.json()
    assert settings["base_prices_wan"]["110"]["mountain_straight"] == 45
    assert set(settings["tables"]) == {"110", "220"}
    for table in settings["tables"].values():
        assert set(table) == set(ICING_TOWER_TYPES)
        assert all(row == [1.0] + [1.5] * 7 for row in table.values())

    old = settings["tables"]["110"]
    change = deepcopy(old)
    change["mountain_straight"][2] = 2.25
    change["steel_pipe"][7] = 1.8
    body = {"expected_multipliers": old, "multipliers": change}
    saved = client.put(f"{url}/110", json=body)
    assert saved.status_code == 200, saved.text
    assert saved.json()["tables"]["220"] == settings["tables"]["220"]
    assert client.put(f"{url}/110", json=body).status_code == 200  # Retry after a lost response.
    other = deepcopy(old)
    other["flat_straight"][2] = 2.
    assert client.put(f"{url}/110", json={**body, "multipliers": other}).status_code == 409
    assert client.put(f"{url}/500", json=body).status_code == 422
    overflow = deepcopy(change)
    overflow["steel_pipe"][0] = 1e308
    assert client.put(f"{url}/110", json={"expected_multipliers": change, "multipliers": overflow}).status_code == 422
    assert RoutingEngineeringRepository(db).pricing_settings() == saved.json()

    raw = {**_task(frame).model_dump(exclude_unset=True), "voltage_kv": 110, "icing_return_period_years": 50,
           "mountain_straight_wan": 50, "icing_cost_multipliers": old}
    job = client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2", "config": raw})
    assert job.status_code == 202, job.text
    snapshot = job.json()["config"]
    assert snapshot["icing_cost_multipliers"] == change
    assert snapshot["mountain_straight_wan"] == 50
    assert client.put(f"{url}/110", json={"expected_multipliers": change, "multipliers": other}).status_code == 200
    assert client.get("/api/v1/jobs/" + job.json()["job_id"]).json()["config"] == snapshot
    assert RoutingRunConfig.model_validate(snapshot).icing_cost_multipliers == change
    snapshot.pop("icing_cost_multipliers")
    historical = RoutingRunConfig.model_validate(snapshot)
    assert historical.icing_cost_multipliers is None and "icing_cost_multipliers" not in historical.model_dump()
    repo = RoutingEngineeringRepository(db)
    assert repo.for_submission("another-scene")["icing_cost_multipliers"]["110"] == other
    repo.delete_for_scene(scene.name)
    assert repo.for_submission(scene.name)["icing_cost_multipliers"]["110"] == other


@pytest.mark.parametrize("malformation", ["missing_type", "extra_type", "missing_band", "extra_band", "negative",
                                          "infinite", "nan", "string", "boolean"])
def test_incomplete_or_non_numeric_table_is_rejected(tmp_path, malformation):
    repository = RoutingEngineeringRepository(tmp_path / "defaults.db")
    old = repository.pricing_settings()["tables"]["110"]
    change = deepcopy(old)
    column = change["flat_straight"]
    if malformation == "missing_type":
        change.pop("flat_turn")
    elif malformation == "extra_type":
        change["other"] = list(column)
    elif malformation == "missing_band":
        column.pop()
    elif malformation == "extra_band":
        column.append(1.5)
    else:
        column[0] = {"negative": -1, "infinite": float("inf"), "nan": float("nan"), "string": "1.2", "boolean": True}[malformation]
    with pytest.raises(ValidationError):
        IcingPricingUpdate(expected_multipliers=old, multipliers=change)


def test_concurrent_writers_preserve_each_voltage_and_detect_stale_cells(tmp_path):
    repo = RoutingEngineeringRepository(tmp_path / "settings.db")
    defaults = repo.pricing_settings()["tables"]

    def change(voltage, value):
        table = deepcopy(defaults[voltage])
        table["steel_pipe"][7] = value
        try:
            repo.set_pricing(voltage, IcingPricingUpdate(multipliers=table, expected_multipliers=defaults[voltage]))
            return True
        except IcingPricingChanged:
            return False

    with ThreadPoolExecutor(max_workers=3) as pool:
        requests = [pool.submit(change, "220", 1.8), pool.submit(change, "110", 2.), pool.submit(change, "110", 3.)]
        assert [f.result() for f in requests].count(True) == 2
    tables = repo.pricing_settings()["tables"]
    assert tables["220"]["steel_pipe"][7] == 1.8
    assert tables["110"]["steel_pipe"][7] in (2., 3.)


def test_normal_job_uses_saved_price_table_and_scene_base_during_search(tmp_path, monkeypatch):
    import json
    import numpy as np
    from backend.app.main import create_app
    from test_routing_output import routing_task

    task, scene = routing_task(tmp_path, monkeypatch, max_span_m=18.)
    np.save(scene / "dem_1m.npy", np.full((32, 32), 450., dtype=np.float64))
    root = tmp_path / "out"
    monkeypatch.setenv("EXPERIMENT_OUTPUT_ROOT", str(root))
    app = create_app("sqlite://:memory:", "", experiment_root=root, favorite_db_path=tmp_path / "settings.db")
    client = TestClient(app)
    url = "/api/v1/settings/icing-pricing"
    system = client.get(url).json()
    old = system["tables"]["110"]
    changed = deepcopy(old)
    # This real WGS84 Cangnan grid and 450 m test DEM fall in the 10–15 mm band at 50 years.
    changed["flat_straight"][2] = 1.75
    changed["flat_turn"][2] = 2.25
    assert client.put(f"{url}/110", json={"expected_multipliers": old, "multipliers": changed}).status_code == 200
    scene_url = f"/api/v1/scenes/{scene.name}/routing-engineering"
    profile = client.get(scene_url).json()["profiles"]["110"]
    profile.update(flat_straight_wan=50., flat_turn_wan=80.)
    assert client.put(scene_url, json={"voltage_kv": 110, "icing_return_period_years": 50, "profile": profile}).status_code == 200
    response = client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2",
                            "config": {**task.model_dump(exclude_unset=True), "voltage_kv": 110}})
    assert response.status_code == 202, response.text
    record = app.state.job_service.execute_job(response.json()["job_id"])
    assert record.status.value == "succeeded", record.error
    result = root / record.result["data"]["experiment_id"]
    assert json.loads((result / "resolved_config.json").read_text())["icing_cost_multipliers"] == changed
    routes = json.loads((result / "routes_all_pareto.json").read_text())["routes"]
    assert routes
    for route in routes:
        costs = route["tower_costs"]
        assert costs
        for c in costs:
            assert c["terrain"] == "flat" and c["icing_thickness_mm"] == [10, 15]
            key = "flat_" + c["tower_type"]
            assert not c["icing_cost_provisional"] and c["icing_cost_multiplier"] == changed[key][2]
            assert c["investment_wan"] == pytest.approx(profile[key + "_wan"] * changed[key][2])
        assert route["objectives"]["tower_investment_wan"] == pytest.approx(sum(c["investment_wan"] for c in costs))
