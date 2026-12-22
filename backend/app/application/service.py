"""Task use cases: validate, enqueue, execute, and read plugin jobs."""

from __future__ import annotations

import sys
import uuid
import os
from pathlib import Path
from contextlib import nullcontext
from experiments.scene_lock import scene_write_lock, scene_compute_lock, SceneBusyError
import logging
import time
from typing import Any

from backend.app.domain.jobs import TERMINAL_JOB_STATUSES, JobCancelled, JobRecord, JobStatus
from backend.app.domain.plugins import PluginError, PluginRegistry, PluginResult
from backend.app.application.routing_workspace import bind_workspace_geometry
from backend.app.infrastructure.route_favorites import RouteFavoriteRepository
from backend.app.infrastructure.queue import TaskQueue
from backend.app.infrastructure.repository import JobRepository
from backend.app.infrastructure.scene_regions import SceneRegionRepository


logger = logging.getLogger("site-modeling-job-service")

# A re-evaluation or report may be reading the scene snapshot. Wait for it instead of failing at once.
SUBMIT_SCENE_LOCK_WAIT_SECONDS = 30.0
SUBMIT_PREVIEW_WAIT_SECONDS = 2.0


def release_cuda_cache() -> None:
    """Return unused CUDA blocks. Tensors that are still referenced stay."""

    # 调用返回后临时张量已无引用，缓存分配器仍占着峰值。方案重算的场景缓存另有引用，不会被清掉。
    torch = sys.modules.get("torch")
    if torch is None or not torch.cuda.is_initialized():
        return
    reserved_before = torch.cuda.memory_reserved()
    torch.cuda.empty_cache()
    reserved_after = torch.cuda.memory_reserved()
    if reserved_after < reserved_before:
        logger.info(
            "released unused CUDA cache reserved_mib %.0f -> %.0f",
            reserved_before / 2**20,
            reserved_after / 2**20,
        )


class JobService:
    def __init__(self, repository: JobRepository, queue: TaskQueue, registry: PluginRegistry,
                 scene_regions: SceneRegionRepository | None = None, route_favorites: RouteFavoriteRepository | None = None,
                 adjustments=None, routing_engineering=None) -> None:
        self.repository = repository
        self.queue = queue
        self.registry = registry
        self.scene_regions = scene_regions
        self.route_favorites = route_favorites
        self.adjustments = adjustments
        self.routing_engineering = routing_engineering

    def list_plugins(self) -> list[dict[str, Any]]:
        return [spec.to_dict() for spec in self.registry.list_specs()]

    def create_job(self, plugin_id: str, config: dict[str, Any], *, refine_within_scene: bool = False) -> JobRecord:
        plugin = self.registry.get(plugin_id)
        if refine_within_scene and plugin_id != "site.guided_search":
            raise ValueError("局部搜索窗口仅适用于引导式选址。")
        if plugin_id == "routing.nsga2" or (plugin_id == "routing.reevaluate_routes" and config.get("fork_engineering_version")):
            from config.project_config import load_default_config
            from config.routing_task import resolve_new_engineering
            scene = config.get("scene_name", load_default_config().default_scene)
            config = resolve_new_engineering(config, self.routing_engineering.for_submission(scene) if self.routing_engineering else None)
        plugin.validate_config(config)
        job_id = str(uuid.uuid4())
        defaults = plugin.describe().config_schema.get("properties", {})
        if "scene_name" not in config and defaults.get("scene_name", {}).get("default"):
            config = {**config, "scene_name": defaults["scene_name"]["default"]}
        scene_name = config.get("scene_name") or config.get("scene_id")
        lock = scene_write_lock(
            str(scene_name),
            Path(os.getenv("SCENE_ROOT", "scenes")),
            timeout=SUBMIT_SCENE_LOCK_WAIT_SECONDS,
        ) if scene_name else nullcontext()
        if scene_name and str(scene_name) in self.repository.active_scene_names():
            raise SceneBusyError("该场景已有排队、运行或取消中的任务。")
        # A map preview may briefly hold the compute lock before a job is submitted.
        compute = scene_compute_lock(
            str(scene_name), Path(os.getenv("SCENE_ROOT", "scenes")), timeout=SUBMIT_PREVIEW_WAIT_SECONDS,
        ) if scene_name else nullcontext()
        with compute, lock:
            if scene_name:
                if str(scene_name) in self.repository.active_scene_names():
                    raise SceneBusyError("该场景已有排队、运行或取消中的任务。")
                from experiments.scene_store import ensure_scene_writable, scene_directory, scenes_root
                scene = scene_directory(scenes_root(), str(scene_name))
                ensure_scene_writable(scene)
                if plugin_id in {"routing.nsga2", "routing.reevaluate_routes"}:
                    from config.routing_task import RoutingRunConfig
                    from experiments.routing_constraints import bind_routing_sources
                    if plugin_id == "routing.reevaluate_routes":
                        from experiments.routing_edited_store import inherit_source_engineering
                        root = self.route_favorites.edits.root if self.route_favorites else Path(os.getenv("EXPERIMENT_OUTPUT_ROOT", "outputs"))
                        config = inherit_source_engineering(root, config.get("source_experiment_id"), config)
                    config = bind_workspace_geometry(scene.name, config, self.scene_regions, self.route_favorites,
                                                     review=plugin_id == "routing.reevaluate_routes")
                    routing_config = {key: value for key, value in config.items() if key in RoutingRunConfig.model_fields}
                    routing_config.setdefault("experiment_name", "reevaluation")
                    task = bind_routing_sources(scene, RoutingRunConfig.model_validate(routing_config), replay=False,
                                                validate_endpoints=plugin_id == "routing.nsga2")
                    config = {**config, **task.model_dump(include={"shared_power_lines", "building_cluster_zones"})}
                elif self.scene_regions is not None and "feasible_zones" in defaults:
                    config = self.scene_regions.bind(scene.name, "site", config, refine=refine_within_scene)
                if plugin_id in {"site.reevaluate_poses", "routing.reevaluate_routes"}:
                    from experiments.scene_version import read_scene_version, same_frame_ids
                    version, metadata = read_scene_version(scene)
                    if version["scene_revision"] != config["expected_revision"]:
                        raise SceneBusyError("场景版本已变化，请刷新后重新评价。")
                    if plugin_id == "routing.reevaluate_routes" and not same_frame_ids(version.get("frame_id"), config.get("expected_frame_id"), metadata):
                        raise SceneBusyError("坐标网格已变化，请刷新后重新评价。")
            record = self.repository.create_job(job_id, plugin.id, plugin.version, config)
        self._notify_worker(job_id)
        return record

    def _notify_worker(self, job_id: str) -> None:
        try:
            self.queue.enqueue(job_id)
        except Exception:
            logger.exception("job %s is queued in the database; worker notification failed", job_id)

    def execute_next_job(self, timeout: int) -> JobRecord | None:
        # Queue messages wake the worker. The database also covers a crash before enqueue.
        try:
            self.queue.dequeue(timeout=timeout)
        except Exception:
            logger.warning("queue unavailable; polling the jobs database", exc_info=True)
            time.sleep(timeout)
        job_id = self.repository.oldest_queued_id()
        return self.execute_job(job_id) if job_id else None

    def recover_jobs(self) -> None:
        """Called only after acquiring the deployment's exclusive worker lock."""
        for record in self.repository.list_active_jobs():
            if record.status == JobStatus.CANCELLING:
                self.repository.finish_cancel(record.id)
            elif record.status == JobStatus.RUNNING:
                self._fail_or_finish_cancel(record.id, {"type": "WorkerInterrupted", "job_id": record.id,
                    "stage": record.stage, "message": "Worker 已中断；未自动重跑，请检查后重新提交。"})

    def _fail_or_finish_cancel(self, job_id: str, error: dict[str, Any]) -> None:
        self.repository.fail_job(job_id, error)
        # A concurrent cancel can win the conditional failure write after our last read.
        self.repository.finish_cancel(job_id)

    def get_job(self, job_id: str) -> JobRecord | None:
        return self.repository.get_job(job_id)

    def cancel_job(self, job_id: str) -> JobRecord:
        record = self.repository.get_job(job_id)
        if record is None:
            raise PluginError(f"unknown job: {job_id}")
        if record.status not in {JobStatus.QUEUED, JobStatus.RUNNING}:
            return record
        self.repository.cancel_job(job_id)
        cancelled = self.repository.get_job(job_id)
        if cancelled is None:
            raise PluginError(f"unknown job: {job_id}")
        return cancelled

    def execute_job(self, job_id: str) -> JobRecord:
        record = self.repository.get_job(job_id)
        if record is None:
            raise PluginError(f"unknown job: {job_id}")
        if not self.repository.start_job(job_id):
            return self.repository.get_job(job_id)
        try:
            plugin = self.registry.get(record.plugin_id)

            def report(progress: float, stage: str, message: str) -> None:
                # The conditional write checks RUNNING without decoding the full scene configuration.
                if not self.repository.update_progress(job_id, progress, stage, message):
                    current = self.repository.get_job(job_id)
                    if current and current.status in {JobStatus.CANCELLING, JobStatus.CANCELLED}:
                        raise JobCancelled("构建已终止")

            scene_name = record.config.get("scene_name") or record.config.get("scene_id")
            compute = scene_compute_lock(str(scene_name), Path(os.getenv("SCENE_ROOT", "scenes")), blocking=True) if scene_name else nullcontext()
            with compute:
                result: PluginResult = plugin.run(record.config, report)
            if result.status != JobStatus.SUCCEEDED.value:
                raise PluginError(
                    f"plugin returned non-success status: {result.status!r}"
                )
            committed = bool(result.data.get("edit_committed"))
            finished = self.repository.get_job(job_id)
            if finished is not None and finished.status in {JobStatus.CANCELLING, JobStatus.CANCELLED} and not committed:
                self.repository.finish_cancel(job_id)
                return self.repository.get_job(job_id)
            if self.adjustments is not None:
                self.adjustments.job_result(record.plugin_id, record.config, result.data)
            payload = result.to_dict()
            if not self.repository.succeed_job(job_id, payload):
                if committed and self.repository.complete_committed_job(job_id, payload):
                    return self.repository.get_job(job_id)
                self.repository.finish_cancel(job_id)
                return self.repository.get_job(job_id)
        except JobCancelled:
            self.repository.finish_cancel(job_id)
            cancelled = self.repository.get_job(job_id)
            if cancelled is None:
                raise PluginError(f"unknown job: {job_id}")
            return cancelled
        except Exception as exc:  # task boundary: preserve failure for the UI
            current = self.repository.get_job(job_id)
            if current is not None and current.status == JobStatus.CANCELLING:
                self.repository.finish_cancel(job_id)
                return self.repository.get_job(job_id)
            if current is not None and current.status in TERMINAL_JOB_STATUSES:
                return current
            stage = current.stage if current is not None else "failed"
            error = {
                "type": type(exc).__name__,
                "message": str(exc),
                "stage": stage,
                "job_id": job_id,
            }
            logger.exception("job %s failed during stage %s", job_id, stage)
            try:
                self._fail_or_finish_cancel(job_id, error)
            except Exception:
                logger.exception("could not persist failure for job %s", job_id)
                raise
        finally:
            try:
                release_cuda_cache()
            except Exception:
                logger.exception("could not release CUDA cache after job %s", job_id)
        final = self.repository.get_job(job_id)
        if final is None:  # pragma: no cover - protects a broken repository adapter
            raise RuntimeError(f"job disappeared after execution: {job_id}")
        return final
