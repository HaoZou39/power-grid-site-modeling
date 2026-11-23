import pytest

from backend.app.application.registry import build_registry
from backend.app.application.service import JobService
from backend.app.infrastructure.queue import InMemoryTaskQueue
from backend.app.infrastructure.repository import SQLiteJobRepository
from config.project_config import load_default_config
from plugins.routing_plugin import RoutingPlugin
from test_routing_output import routing_task


def test_schema_defaults_and_required_engineering_inputs():
    schema = RoutingPlugin().describe().config_schema
    assert schema["properties"]["algorithm"]["default"]["seed"] == load_default_config().routing.seed
    assert {"max_span_m", "tower_radius_m", "max_turn_deg", "start", "end"} <= set(schema["required"])
    with pytest.raises(ValueError):
        RoutingPlugin().validate_config({"scene_name": "missing"})


@pytest.mark.parametrize("population,budget,saved_backends,expected_backends,generations", [
    (48, 768, ("numpy", "reference"), ("numpy", "reference"), 16),
    (64, 32768, ("tensor", "compiled_cpu"), ("tensor", "compiled_cpu"), 512),
    (24, 384, (), ("numpy", "reference"), 16),  # earliest routing-cangnan-check
])
def test_historical_parameters_resolve_for_editing_and_job_submission(
    tmp_path, monkeypatch, population, budget, saved_backends, expected_backends, generations,
):
    from fastapi.testclient import TestClient
    from backend.app.main import create_app
    from config.routing_task import RoutingRunConfig

    task, _ = routing_task(tmp_path, monkeypatch)
    client = TestClient(create_app("sqlite://:memory:", ""))
    raw = {"algorithm_name": "routing_nsga2", "popsize": population, "max_evaluations": budget}
    if saved_backends:
        raw.update(zip(("evolution_backend", "evaluation_backend"), saved_backends))
        raw["devices"] = ["cpu"]
    config = {**task.model_dump(), "algorithm": raw}
    direct = RoutingRunConfig.model_validate(config).algorithm.model_dump(mode="json")
    assert direct["max_generations"] == generations
    assert direct["search_strategy"] == "standard"
    assert direct["pilot"]["enabled_mechanisms"] == []
    assert (direct["evolution_backend"], direct["evaluation_backend"]) == expected_backends
    assert direct["devices"] == ["cpu"]
    response = client.post("/api/v1/routing/resolve-parameters", json=raw)
    assert response.status_code == 200 and response.json() == direct
    for algorithm in (raw, response.json()):
        response = client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2", "config": {**config, "algorithm": algorithm}})
        assert response.status_code == 202, response.json()
        job_id = response.json()["job_id"]
        assert client.post(f"/api/v1/jobs/{job_id}/cancel").status_code == 200
    response = client.post("/api/v1/routing/resolve-parameters", json={**raw, "max_generations": 5})
    assert response.json()["max_generations"] == 5


@pytest.mark.parametrize("profile,overrides", [
    ("q_learning", {"discount": .8}),
    ("lookahead", {"discount": .8}),
    ("core", {"unknown_parameter": 1}),
])
def test_malformed_nested_routing_profiles_are_rejected_before_queueing(tmp_path, monkeypatch, profile, overrides):
    from fastapi.testclient import TestClient
    from backend.app.main import create_app

    task, _ = routing_task(tmp_path, monkeypatch)
    config = task.model_dump()
    config["algorithm"]["pilot"][profile] = overrides
    client = TestClient(create_app("sqlite://:memory:", ""), raise_server_exceptions=False)
    assert client.post("/api/v1/routing/resolve-parameters", json=config["algorithm"]).status_code == 422
    response = client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2", "config": config})
    assert response.status_code == 422
    assert profile in response.json()["detail"]["message"]


def test_registered_job_runs_through_existing_service(tmp_path, monkeypatch):
    task, _ = routing_task(tmp_path, monkeypatch)
    monkeypatch.setenv("EXPERIMENT_OUTPUT_ROOT", str(tmp_path / "runs"))
    service = JobService(SQLiteJobRepository(":memory:"), InMemoryTaskQueue(), build_registry())
    created = service.create_job("routing.nsga2", task.model_dump())
    final = service.execute_job(created.id)
    assert final.status.value == "succeeded"
    assert final.result["data"]["problem_type"] == "routing"


def test_invalid_regions_and_unknown_cost_fields_rejected(tmp_path, monkeypatch):
    task, _ = routing_task(tmp_path, monkeypatch)
    with pytest.raises(ValueError):
        RoutingPlugin().validate_config({**task.model_dump(), "road_price": 99})
    with pytest.raises(ValueError):
        RoutingPlugin().validate_config({**task.model_dump(), "no_cross_zones": [[[0, 0], [1, 1]]]})


def test_queued_routing_job_blocks_scene_import_changes(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app.main import create_app
    task, _ = routing_task(tmp_path, monkeypatch)
    client = TestClient(create_app("sqlite://:memory:", ""))
    response = client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2", "config": task.model_dump()})
    assert response.status_code == 202
    assert client.delete(f"/api/v1/scenes/{task.scene_name}/protected-farmland").status_code == 409
