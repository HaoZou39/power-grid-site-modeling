"""Save a complete site or routing case from a retained workspace."""

from time import perf_counter
from typing import Any

from backend.app.infrastructure.experiment_catalog import ExperimentCatalog
from backend.app.infrastructure.repository import JobRepository
from experiments.auto_result_retention import pin_auto_result
from experiments.scene_lock import SceneBusyError, scene_compute_lock


class ActiveSceneJobs(Exception):
    def __init__(self, job_ids: list[str]) -> None:
        super().__init__("该场景有排队、运行或取消中的任务，退出后才能更改场景数据。")
        self.job_ids = job_ids


class InvalidSaveScene(Exception):
    """A scene name does not resolve inside the scene root."""


def require_idle_scene(repository: JobRepository, scene_name: str) -> None:
    if scene_name in repository.active_scene_names():
        raise ActiveSceneJobs([
            record.id for record in repository.list_active_jobs()
            if scene_name in (record.config.get("scene_name"), record.config.get("scene_id"))
        ])


def save_site_case(
    catalog: ExperimentCatalog,
    repository: JobRepository,
    name: str,
    form: dict[str, Any],
    poses: list[dict[str, Any]],
    source_id: str | None,
    fast_source_id: str | None,
) -> str:
    from experiments.fast_save import log_save_path, try_fast_save
    from experiments.save_workspace import save_workspace
    from experiments.scene_store import scene_directory, scenes_root

    scene_name = form["scene_name"]
    require_idle_scene(repository, scene_name)
    started = perf_counter()
    fast_id = (fast_source_id or "").strip() or None
    mode = "not_requested"
    reason = ""
    validation_s = write_s = 0.0
    experiment_id = None
    timings: dict[str, float] = {}
    try:
        with pin_auto_result(catalog.root, source_id):
            if fast_id:
                mode = "fallback"
                attempt = try_fast_save(catalog, name, form, poses, source_id, fast_id)
                validation_s = attempt.validation_s
                reason = attempt.reason
                if attempt.experiment_id:
                    mode = "hit"
                    experiment_id = attempt.experiment_id
                    write_s = attempt.write_s
            if experiment_id is None:
                try:
                    directory = scene_directory(scenes_root(), scene_name)
                except ValueError as exc:
                    raise InvalidSaveScene(str(exc)) from exc
                with scene_compute_lock(scene_name, directory.parent):
                    require_idle_scene(repository, scene_name)
                    experiment_id = save_workspace(catalog.root, name, form, poses, source_id, timings)
                write_s = timings.get("write_s", 0.0)
    except SceneBusyError:
        raise
    except (FileNotFoundError, ValueError):
        reason = reason or "rejected"
        raise
    except OSError:
        reason = reason or "write_failed"
        raise
    finally:
        log_save_path(mode, fast_id or source_id, experiment_id, len(poses), reason,
                      validation_s, timings.get("evaluate_s", 0.0), timings.get("pareto_s", 0.0),
                      write_s, perf_counter() - started)
    return experiment_id


def _review_payload(repository: JobRepository, job_id: str | None) -> dict[str, Any] | None:
    if not job_id:
        return None
    record = repository.get_job(job_id)
    if record is None or record.plugin_id != "routing.reevaluate_routes" or record.status.value != "succeeded" or not isinstance(record.result, dict):
        return None
    data = record.result.get("data")
    return data if isinstance(data, dict) else None


def _review_payloads(repository: JobRepository, job_ids: list[str]) -> list[dict[str, Any]]:
    payloads = []
    for job_id in job_ids:
        payload = _review_payload(repository, job_id)
        if payload is not None:
            payloads.append(payload)
    return payloads


def save_routing_case(
    catalog: ExperimentCatalog,
    repository: JobRepository,
    name: str,
    task_config: dict[str, Any],
    source_id: str,
    edited_towers: dict[str, list[tuple[float, float]]] | None = None,
    retained_route_ids: list[str] | None = None,
    routes: list[dict[str, Any]] | None = None,
    evaluation_job_id: str | None = None,
    evaluation_job_ids: list[str] | None = None,
    *, scene_regions=None, favorites=None,
) -> tuple[str, int]:
    from config.routing_task import RoutingRunConfig
    from experiments.save_routing_workspace import save_routing_workspace, save_submitted_routes

    from backend.app.application.routing_workspace import bind_workspace_geometry
    from experiments.scene_lock import scene_write_lock
    from experiments.scene_store import scene_directory, scenes_root

    task_config = {**task_config, "experiment_name": "routing-workspace"}
    scene = scene_directory(scenes_root(), task_config.get("scene_name", RoutingRunConfig.model_fields["scene_name"].default))
    with pin_auto_result(catalog.root, source_id), scene_write_lock(scene.name, scene.parent, blocking=True):
        require_idle_scene(repository, scene.name)
        record = catalog.get_experiment(source_id)
        source_name = "filter_snapshot.json" if record.summary.get("case_kind") == "filter_result" else "routes.json"
        source, _ = catalog.resolve_artifact(source_id, source_name)
        from experiments.routing_edited_store import inherit_engineering_snapshot
        task_config = inherit_engineering_snapshot(source.parent, task_config)
        task = RoutingRunConfig.model_validate(bind_workspace_geometry(scene.name, task_config, scene_regions, favorites))
        if routes is None:
            return save_routing_workspace(catalog.root, name, task, source, edited_towers, retained_route_ids)
        job_ids = []
        for job_id in [*(evaluation_job_ids or []), evaluation_job_id]:
            if job_id and job_id not in job_ids:
                job_ids.append(job_id)
        return save_submitted_routes(catalog.root, name, task, source, routes, _review_payloads(repository, job_ids))
