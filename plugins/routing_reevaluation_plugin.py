"""Evaluate existing routing polylines. No search, and no partial publication."""

import json
import os
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.domain.plugins import PluginResult, PluginSpec
from config.routing_task import RoutingRunConfig
from plugins.schema import plugin_schema


class SubmittedPoint(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    x: float
    y: float
    z: float | None = None
    longitude_deg: float | None = Field(default=None, ge=-180, le=180)
    latitude_deg: float | None = Field(default=None, ge=-90, le=90)
    role: Literal["start", "tower", "end"]


class SubmittedRoute(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: str = Field(min_length=1)
    number: int = Field(ge=1, strict=True)
    points: list[SubmittedPoint] = Field(min_length=2)


class ReevaluateRoutesConfig(RoutingRunConfig):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    experiment_name: str = "reevaluation"
    expected_revision: str = Field(min_length=1)
    expected_frame_id: str = Field(min_length=1)
    source_experiment_id: str | None = None
    expected_edit_revision: int | None = Field(default=None, ge=0)
    favorite_line_by_route: dict[str, str] | None = None
    routes: list[SubmittedRoute] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_routes(self):
        if len({route.id for route in self.routes}) != len(self.routes):
            raise ValueError("线路编号无效或重复。")
        if len({route.number for route in self.routes}) != len(self.routes):
            raise ValueError("线路显示编号无效或重复。")
        return self


class ReevaluateRoutesPlugin:
    def __init__(self, favorites=None):
        self.favorites = favorites

    def _favorite_repository(self):
        from backend.app.infrastructure.route_favorites import RouteFavoriteRepository, favorites_db_path
        return self.favorites or RouteFavoriteRepository(favorites_db_path())

    id = "routing.reevaluate_routes"
    version = "0.1.0"

    def describe(self):
        schema = plugin_schema(ReevaluateRoutesConfig)
        for key in ("building_cluster_zones", "shared_power_lines", "favorite_line_by_route"):
            schema["properties"].pop(key)
        return PluginSpec(self.id, self.version, "evaluation", "重新评价已有线路",
                          "固定已有杆塔坐标，按当前工程约束重新评价，不搜索。", schema)

    def validate_config(self, config):
        ReevaluateRoutesConfig.model_validate(config)

    def run(self, config, reporter):
        from dataclasses import asdict
        from backend.app.infrastructure.route_favorites import PREFIX
        from experiments.launch_routing_run import evaluation_metadata, problem_from_snapshot
        from experiments.scene_lock import scene_write_lock
        from experiments.scene_version import same_frame_ids
        from experiments.scene_store import ensure_scene_readable, scene_directory, scenes_root
        from experiments.routing_reevaluation import EVALUATION_FIELDS, evaluate_submitted_routes, validate_submitted_routes

        from modeling.routing.types import RoutingFrame

        parsed = ReevaluateRoutesConfig.model_validate(config)
        task = RoutingRunConfig.model_validate(parsed.model_dump(exclude={"expected_revision", "expected_frame_id", "routes", "source_experiment_id", "expected_edit_revision", "favorite_line_by_route"}))
        routes = [route.model_dump() for route in parsed.routes]
        reporter(0.02, "snapshot", "正在读取本轮评价的场景快照")
        started = time.perf_counter()
        cache_report = {}
        scene = scene_directory(scenes_root(), task.scene_name)
        with scene_write_lock(task.scene_name, scene.parent, blocking=True):
            ensure_scene_readable(scene)
            metadata = evaluation_metadata(scene, json.loads((scene / "data_metadata.json").read_text(encoding="utf-8")), task)
            version = metadata["data_version"]
            if version.get("scene_revision") != parsed.expected_revision or not same_frame_ids(version.get("frame_id"), parsed.expected_frame_id, metadata):
                raise ValueError("场景版本或坐标网格已变化，请刷新后重新评价。")
            routing_frame = RoutingFrame.from_metadata(metadata)
            validate_submitted_routes(routing_frame, task, routes)
            reporter(0.12, "context", "正在准备选线评价上下文")
            own_lines = parsed.favorite_line_by_route
            if own_lines is None:  # Tasks queued before favorite ownership was frozen.
                own_lines = {}
                if parsed.source_experiment_id:
                    repository = self._favorite_repository()
                    for route in routes:
                        row = repository.find_binding(task.scene_name, parsed.source_experiment_id, route["id"])
                        if row:
                            own_lines[route["id"]] = PREFIX + row["id"]
            if own_lines:
                route_problems = [problem_from_snapshot(scene, task, metadata, line_records=[
                    line for line in task.existing_power_lines if line.id != own_lines.get(item["id"])]) for item in routes]
                problem = route_problems[-1]
            else:
                route_problems = None
                problem = problem_from_snapshot(scene, task, metadata, cache_report=cache_report)
        context_s = time.perf_counter() - started
        evaluate_started = time.perf_counter()

        def progress(done, total):
            reporter(0.15 + 0.8 * done / total, "evaluating", f"正在评价 {done}/{total} 条线路")

        if route_problems is None:
            saved, pareto_s = evaluate_submitted_routes(problem, routes, reporter=progress)
        else:
            saved, pareto_s = [], 0.0
            for index, (item, route_problem) in enumerate(zip(routes, route_problems, strict=True)):
                part, _ = evaluate_submitted_routes(route_problem, [item])
                saved.extend(part)
                progress(index + 1, len(routes))
        evaluate_s = time.perf_counter() - evaluate_started - pareto_s
        frame = asdict(problem.frame)
        evaluation = task.model_dump(include=set(EVALUATION_FIELDS))
        reporter(0.96, "publishing", "正在保存评价结果")
        workspace_revision = None
        edit_committed = False
        synced_favorites = []
        if parsed.source_experiment_id is not None:
            if parsed.expected_edit_revision is None:
                raise ValueError("缺少工作区修订，评价结果未保存。")
            from experiments.routing_edited_store import EditedRoutesError, commit_route_reports, geometry_hash
            from experiments.route_favorite_snapshot import favorite_snapshot

            def sync(reports):
                repository = self._favorite_repository()
                for route in reports:
                    if route["id"] not in own_lines:
                        continue
                    points = [{"lng": lng, "lat": lat} for point in route["points"] for lng, lat in [routing_frame.to_wgs84((point["x"], point["y"]))]]
                    digest = geometry_hash(route["points"])
                    if repository.sync_bound(task.scene_name, parsed.source_experiment_id, route["id"], points, digest,
                                             favorite_id=own_lines[route["id"]].removeprefix(PREFIX),
                                             snapshot=favorite_snapshot(route, evaluation, version)):
                        synced_favorites.append({"route_id": route["id"], "geometry_hash": digest})

            try:
                persisted = commit_route_reports(
                    Path(os.environ.get("EXPERIMENT_OUTPUT_ROOT", "outputs")), parsed.source_experiment_id,
                    scene_name=task.scene_name, frame_id=parsed.expected_frame_id, scene_revision=parsed.expected_revision,
                    evaluation=evaluation, routes=saved, expected_revision=parsed.expected_edit_revision, sync=sync if own_lines else None)
            except EditedRoutesError as exc:
                raise ValueError(str(exc)) from exc
            workspace_revision = persisted["workspace_revision"]
            edit_committed = True
        feasible = sum(bool(route["is_feasible"]) for route in saved)
        return PluginResult("succeeded", {"route_count": len(saved), "feasible_count": feasible}, {
            "clearance_status": "净空未校核", "pareto_scope": "not_recomputed", "edit_committed": edit_committed,
            "workspace_revision": workspace_revision, "source_experiment_id": parsed.source_experiment_id,
            "synced_favorites": synced_favorites,
            "data_version": version, "frame": frame, "routes": saved,
            **({"shared_power_layer": metadata["shared_power_snapshot"]["layer"]} if task.shared_power_lines else {}),
            "objective_names": list(problem.objective_names), "evaluation": evaluation,
            "timings": {"context_s": context_s, "evaluate_s": evaluate_s, "pareto_s": pareto_s,
                        "cache_hit": bool(cache_report.get("hit")), "cache_level": cache_report.get("level")}})
