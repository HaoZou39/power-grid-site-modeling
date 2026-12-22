"""The same conditional transitions must hold on SQLite and PostgreSQL."""

import os
from unittest.mock import patch
from uuid import uuid4

import pytest

from backend.app.application.registry import build_registry
from backend.app.application.service import JobService
from backend.app.infrastructure.queue import InMemoryTaskQueue
from backend.app.infrastructure.repository import SQLiteJobRepository


@pytest.fixture(params=["sqlite", "postgres"])
def repository(request, tmp_path):
    if request.param == "sqlite":
        return SQLiteJobRepository(tmp_path / "jobs.db")
    url = os.getenv("TEST_JOB_DATABASE_URL")
    if not url:
        pytest.skip("requires an isolated TEST_JOB_DATABASE_URL")
    from backend.app.infrastructure.postgres_repository import PostgresJobRepository
    return PostgresJobRepository(url)


def test_checkpoints_publish_without_reloading_config_and_stop_on_cancel(repository, monkeypatch):
    registry = build_registry()
    service = JobService(repository, InMemoryTaskQueue(), registry)
    job = service.create_job("demo.algorithm", {"values": [1]})
    reads_per_report = []

    def run(config, report):
        for progress in (.25, .25, .5):
            with patch.object(repository, "get_job", wraps=repository.get_job) as read:
                report(progress, "evolution", "checking towers")
            reads_per_report.append(read.call_count)
            stored = repository.get_job(job.id)
            assert (stored.progress, stored.stage, stored.message) == (progress, "evolution", "checking towers")
        repository.cancel_job(job.id)
        report(.75, "evolution", "checking towers")
        pytest.fail("plugin continued after the first checkpoint following cancellation")

    monkeypatch.setattr(registry.get("demo.algorithm"), "run", run)
    assert service.execute_job(job.id).status.value == "cancelled"
    assert reads_per_report == [0, 0, 0]


def test_claim_and_cancellation_are_conditional_on_current_status(repository):
    record = repository.create_job(str(uuid4()), "demo.algorithm", "0", {"scene_name": "database-test"})
    assert repository.start_job(record.id)
    assert not repository.start_job(record.id)
    repository.cancel_job(record.id)
    assert repository.get_job(record.id).status.value == "cancelling"
    assert "database-test" in repository.active_scene_names()
    repository.fail_job(record.id, {"message": "late failure"})
    assert not repository.succeed_job(record.id, {})
    assert repository.get_job(record.id).status.value == "cancelling"
    assert repository.finish_cancel(record.id)
    assert not repository.finish_cancel(record.id)
    assert repository.get_job(record.id).status.value == "cancelled"


@pytest.mark.parametrize("recover", [False, True])
def test_cancel_just_before_failure_write_releases_scene(repository, monkeypatch, recover):
    service = JobService(repository, InMemoryTaskQueue(), build_registry())
    job = service.create_job("demo.algorithm", {"scene_name": "race", "values": [1]})
    fail = repository.fail_job

    def cancel_before_write(job_id, error):
        repository.cancel_job(job_id)
        assert repository.get_job(job_id).status.value == "cancelling"
        return fail(job_id, error)

    monkeypatch.setattr(repository, "fail_job", cancel_before_write)
    if recover:
        assert repository.start_job(job.id)
        service.recover_jobs()
    else:
        with patch.object(service.registry.get(job.plugin_id), "run", side_effect=ValueError("interrupted")):
            service.execute_job(job.id)
    result = repository.get_job(job.id)
    assert result.status.value == "cancelled"
    assert result.error is None
    assert "race" not in repository.active_scene_names()


def test_queue_wakeup_claims_oldest_persisted_job_and_skips_cancelled(repository):
    service = JobService(repository, InMemoryTaskQueue(), build_registry())
    first, cancelled = [repository.create_job(str(uuid4()), "demo.algorithm", "0", {"values": [1]}) for _ in range(2)]
    service.cancel_job(cancelled.id)
    last = service.create_job("demo.algorithm", {"values": [2]})
    assert service.execute_next_job(timeout=0).id == first.id
    assert service.execute_next_job(timeout=0).id == last.id
    assert service.execute_next_job(timeout=0) is None


def test_terminal_job_cannot_be_restarted_or_cancelled(repository):
    record = repository.create_job(str(uuid4()), "demo.algorithm", "0", {})
    assert repository.start_job(record.id)
    assert repository.succeed_job(record.id, {"data": {"complete": True}})
    before = repository.get_job(record.id)
    repository.cancel_job(record.id)
    repository.fail_job(record.id, {"message": "late failure"})
    assert not repository.start_job(record.id)
    assert repository.get_job(record.id) == before


def test_late_progress_cannot_overwrite_cancelling_or_terminal_stage(repository):
    record = repository.create_job(str(uuid4()), "demo.algorithm", "0", {})
    repository.start_job(record.id)
    repository.cancel_job(record.id)
    before = repository.get_job(record.id)
    repository.update_progress(record.id, .8, "late-stage", "late message")
    assert repository.get_job(record.id) == before
    repository.finish_cancel(record.id)
    before = repository.get_job(record.id)
    repository.update_progress(record.id, .9, "another-stage", "late message")
    assert repository.get_job(record.id) == before


def test_success_commits_custom_terminal_stage_with_the_result(repository):
    record = repository.create_job(str(uuid4()), "demo.algorithm", "0", {})
    repository.start_job(record.id)
    assert repository.succeed_job(record.id, {"data":{"terminal_stage":"ready","message":"scene ready"}})
    result = repository.get_job(record.id)
    assert result.stage == "ready" and result.message == "scene ready" and result.progress == 1
