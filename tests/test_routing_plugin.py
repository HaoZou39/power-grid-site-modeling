import pytest

from backend.app.application.registry import build_registry
from backend.app.application.service import JobService
from backend.app.infrastructure.queue import InMemoryTaskQueue
from backend.app.infrastructure.repository import SQLiteJobRepository
from config.project_config import load_default_config
from plugins.routing_plugin import RoutingPlugin
from test_routing_output import routing_task


def test_schema_exposes_engineering_defaults_and_requires_endpoints():
    schema = RoutingPlugin().describe().config_schema
    defaults = load_default_config().routing
    algorithm = schema["properties"]["algorithm"]["default"]
    assert algorithm["seed"] == defaults.seed
    assert algorithm["devices"] == defaults.devices
    assert algorithm["pilot"]["enabled_mechanisms"] == defaults.pilot.enabled_mechanisms
    assert "ctx_ql" in algorithm["pilot"]["enabled_mechanisms"]
    assert len(defaults.devices) == 1 and defaults.devices[0].startswith("cuda:")
    assert {"start", "end", "experiment_name"} <= set(schema["required"])
    for key in ("max_span_m", "tower_radius_m", "max_turn_deg"):
        assert key not in schema["required"]
        assert schema["properties"][key]["default"] == getattr(load_default_config().routing_constraints, key)
    with pytest.raises(ValueError):
        RoutingPlugin().validate_config({"scene_name": "missing"})


@pytest.mark.parametrize("evaluation", ["reference", "compiled_cpu"])
def test_implicit_cpu_device_for_numpy_tasks(evaluation):
    from config.routing_task import RoutingParameters

    config = {"evolution_backend": "numpy", "evaluation_backend": evaluation}
    default = RoutingParameters.model_validate(config)
    assert default.devices == ["cpu"]
    assert "ctx_ql" not in default.pilot.enabled_mechanisms
    assert default.pilot.initialization_mode == load_default_config().routing.pilot.initialization_mode
    partial = RoutingParameters.model_validate({**config, "pilot": {"initialization_budget_factor": 3}})
    assert partial.pilot.initialization_budget_factor == 3
    assert partial.pilot.enabled_mechanisms == default.pilot.enabled_mechanisms
    with pytest.raises(ValueError, match="ctx_ql requires tensor"):
        RoutingParameters.model_validate({**config, "pilot": {"enabled_mechanisms": ["ctx_ql"]}})
    with pytest.raises(ValueError, match="pilot_reference requires NumPy/reference"):
        RoutingParameters.model_validate({**config, "evolution_backend": "tensor", "devices": ["cpu"]})
    with pytest.raises(ValueError, match="requires NumPy/reference or compiled_cpu on CPU"):
        RoutingParameters.model_validate({**config, "devices": load_default_config().routing.devices})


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
    config = {**task.model_dump(), "voltage_kv": 110, "icing_return_period_years": 30, "algorithm": raw}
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
    ("contextual_q_learning", {"discount": .5}),
    ("lookahead", {"discount": .8}),
    ("core", {"unknown_parameter": 1}),
])
def test_malformed_nested_routing_profiles_are_rejected_before_queueing(tmp_path, monkeypatch, profile, overrides):
    from fastapi.testclient import TestClient
    from backend.app.main import create_app

    task, _ = routing_task(tmp_path, monkeypatch)
    config = {**task.model_dump(), "voltage_kv": 110, "icing_return_period_years": 30}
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
    created = service.create_job("routing.nsga2", {**task.model_dump(), "voltage_kv": 110, "icing_return_period_years": 30})
    final = service.execute_job(created.id)
    assert final.status.value == "succeeded"
    assert final.result["data"]["problem_type"] == "routing"


@pytest.mark.parametrize("device", ["cpu", "cuda:0"])
def test_contextual_scheduler_jobs_replay_and_publish_cpu_checked_front(tmp_path, monkeypatch, device):
    from dataclasses import asdict, replace
    import json

    import torch

    from config.routing_task import RoutingRunConfig

    if device.startswith("cuda") and not torch.cuda.is_available():
        pytest.skip("CUDA unavailable")
    base = load_default_config().routing
    assert "ctx_ql" in base.pilot.enabled_mechanisms
    config = replace(base, devices=[device], popsize=16, max_generations=4)
    task, _ = routing_task(tmp_path, monkeypatch, max_span_m=10, algorithm=asdict(config))
    out = tmp_path / "runs"
    monkeypatch.setenv("EXPERIMENT_OUTPUT_ROOT", str(out))
    service = JobService(SQLiteJobRepository(":memory:"), InMemoryTaskQueue(), build_registry())

    def run(job_task):
        created = service.create_job("routing.nsga2", {**job_task.model_dump(), "voltage_kv": 110, "icing_return_period_years": 30})
        final = service.execute_job(created.id)
        assert final.status.value == "succeeded", final.error
        directory = out / job_task.experiment_name
        summary = json.loads((directory / "run_summary.json").read_text())
        front = json.loads((directory / "routes_all_pareto.json").read_text())
        saved = json.loads((directory / "resolved_config.json").read_text())
        return summary, front, saved

    summary, front, saved = run(task)
    assert summary["generation_count"] == config.max_generations
    assert summary["execution_details"]["evolution_device"] == device
    stats = summary["execution_details"]["pilot_initialization"]
    assert stats["cd_bandit_updates"] > 1
    assert stats["cd_ql_transitions"] > 0
    assert stats["cd_ctx_td_bootstraps"] > 0
    assert "cd_ql_replay_sweeps" not in stats
    assert front["routes"] and all(route["is_feasible"] and route["is_pareto"] for route in front["routes"])
    assert summary["output_evaluations"] == len(front["routes"])
    assert summary["validation_evaluations"] >= len(front["routes"])

    replay = RoutingRunConfig.model_validate({
        **task.model_dump(), "algorithm": saved["algorithm"], "experiment_name": "routing-replay",
    })
    assert replay.algorithm.pilot == config.pilot
    replay_summary, replay_front, _ = run(replay)
    assert replay_summary["evaluation_count"] == summary["evaluation_count"]
    assert replay_front["routes"] == front["routes"]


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
    response = client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2", "config": {**task.model_dump(), "voltage_kv": 110, "icing_return_period_years": 30}})
    assert response.status_code == 202
    assert client.delete(f"/api/v1/scenes/{task.scene_name}/protected-farmland").status_code == 409


@pytest.mark.parametrize(("gpus", "device"), [([], "cpu"), ([{"index": 2}], "cuda:2")])
def test_jobs_freezes_worker_defaults_before_queueing(tmp_path, monkeypatch, gpus, device):
    from fastapi.testclient import TestClient
    from backend.app.main import create_app
    task, _ = routing_task(tmp_path, monkeypatch)
    inventory = {"cuda": bool(gpus), "gpus": gpus, "available_cpus": 2}
    monkeypatch.setattr("experiments.compute_resources.compute_inventory", lambda: inventory)
    client = TestClient(create_app("sqlite://:memory:", ""))
    body = {**task.model_dump(), "algorithm": {}, "voltage_kv": 110, "icing_return_period_years": 30}
    response = client.post("/api/v1/jobs", json={"plugin_id": "routing.nsga2", "config": body})
    assert response.status_code == 202, response.text
    assert response.json()["config"]["algorithm"] == {"devices": [device], "cpu_threads": 2}
