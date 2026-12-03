"""Worker inventory and the routing CPU thread pool."""

import json

import pytest

from experiments.compute_resources import (available_cpu_count, compute_inventory, cpu_thread_scope,
    load_published_inventory, logical_cpu_count, parse_cfs_quota, parse_cpu_max, publish_worker_inventory,
    require_routing_resources)


def test_cpu_quota_parser():
    assert parse_cpu_max("max 100000\n") is None
    assert parse_cpu_max("200000 100000") == 2
    assert parse_cfs_quota(-1, 100000) is None
    assert parse_cfs_quota(50000, 100000) == 0.5


def test_inventory_reports_this_process_and_caches_the_probe(monkeypatch):
    import experiments.compute_resources as resources
    calls = {"n": 0}

    def probe():
        calls["n"] += 1
        return False, []

    monkeypatch.setattr(resources, "_INVENTORY", None)
    monkeypatch.setattr(resources, "_probe_gpus", probe)
    first = resources.compute_inventory()
    second = resources.compute_inventory()
    assert calls["n"] == 1
    assert 1 <= first["available_cpus"] <= first["logical_cpus"] == logical_cpu_count()
    assert second == first


def test_published_inventory_is_what_a_separate_worker_reports(tmp_path):
    inventory = publish_worker_inventory(tmp_path / "user-state/worker-compute.json")
    assert load_published_inventory(tmp_path / "user-state/worker-compute.json") == inventory
    with pytest.raises(FileNotFoundError, match="尚未报告"):
        load_published_inventory(tmp_path / "missing.json")


def test_default_threads_and_illegal_values():
    from config.project_config import load_default_config
    from config.routing_task import RoutingParameters
    inventory = compute_inventory()
    assert load_default_config().routing.cpu_threads == 16
    assert inventory["available_cpus"] == available_cpu_count()
    saved = RoutingParameters.model_validate({"algorithm_name": "routing_nsga2", "devices": ["cuda:3"]}).model_dump()
    assert saved["cpu_threads"] == 16 and saved["devices"] == ["cuda:3"]
    require_routing_resources(["cpu"], min(16, inventory["available_cpus"]))
    with pytest.raises(ValueError, match="CPU计算线程数"):
        require_routing_resources(["cpu"], inventory["available_cpus"] + 1)
    with pytest.raises(ValueError, match="cuda:99"):
        require_routing_resources(["cuda:99"], 1)
    if len(inventory["gpus"]) >= 2:
        require_routing_resources(["cuda:0", "cuda:1"], 1)
    elif inventory["gpus"]:
        require_routing_resources([f"cuda:{inventory['gpus'][0]['index']}"], 1)
    else:
        with pytest.raises(ValueError, match="cuda:0"):
            require_routing_resources(["cuda:0"], 1)


def test_consecutive_jobs_change_the_thread_pools():
    import numba
    import torch
    before = torch.get_num_threads()
    with cpu_thread_scope(4) as first:
        assert torch.get_num_threads() == 4
        assert numba.get_num_threads() == 4
        assert torch.get_num_interop_threads() == 1
        assert first["cpu_threads"] == 4
        if "omp_threads" in first:
            assert first["omp_threads"] == 4
    with cpu_thread_scope(8) as second:
        assert torch.get_num_threads() == 8
        assert numba.get_num_threads() == 8
        assert second["torch_interop_threads"] == 1
    assert torch.get_num_threads() == before


def test_local_worker_inventory_endpoint(tmp_path):
    from fastapi.testclient import TestClient
    from backend.app.main import create_app
    with TestClient(create_app("sqlite://:memory:", "", experiment_root=tmp_path)) as client:
        response = client.get("/api/v1/compute-inventory")
    assert response.status_code == 200
    body = response.json()
    assert body["logical_cpus"] == logical_cpu_count()
    assert body["available_cpus"] <= body["logical_cpus"]
    published = json.loads((tmp_path / "user-state/worker-compute.json").read_text(encoding="utf-8"))
    assert published["available_cpus"] == body["available_cpus"]
