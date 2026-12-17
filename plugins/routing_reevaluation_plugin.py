"""Evaluate existing routing polylines. No search, and no partial publication."""

import json
import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.domain.plugins import PluginResult, PluginSpec
from config.routing_task import RoutingRunConfig
from plugins.schema import plugin_schema
from modeling.routing.pricing import TowerType


class SubmittedPoint(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    x: float
    y: float
    z: float | None = None
    longitude_deg: float | None = Field(default=None, ge=-180, le=180)
    latitude_deg: float | None = Field(default=None, ge=-90, le=90)
    role: Literal["start", "tower", "end"]
    tower_type_override: TowerType | None = None
    fixed_checkpoint: bool | None = None

    @model_validator(mode="after")
    def valid_tower_type(self):
        if self.tower_type_override is not None and self.role != "tower":
            raise ValueError("只有新增塔可以指定塔型。")
        return self


class SubmittedRoute(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: str = Field(min_length=1)
    number: int = Field(ge=1, strict=True)
    points: list[SubmittedPoint] = Field(min_length=2)
    adjustment_point_ids: list[str] | None = None

    @model_validator(mode="after")
    def point_identities(self):
        ids = self.adjustment_point_ids
        if ids is not None and (len(ids) != len(self.points) or len(set(ids)) != len(ids) or not all(ids)):
            raise ValueError("塔位身份与线路点不一致")
        return self


class ReevaluateRoutesConfig(RoutingRunConfig):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    experiment_name: str = "reevaluation"
    expected_revision: str = Field(min_length=1)
    expected_frame_id: str = Field(min_length=1)
    source_experiment_id: str | None = None
    fork_engineering_version: bool = False
    expected_edit_revision: int | None = Field(default=None, ge=0)
    favorite_line_by_route: dict[str, str] | None = None
    routes: list[SubmittedRoute] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_routes(self):
        if self.fork_engineering_version and (self.engineering_rules_version != 1 or not self.source_experiment_id or self.expected_edit_revision is None):
            raise ValueError("按新版重评需要来源案例、修订号和明确的规划电压。")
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
        for key in ("building_cluster_zones", "shared_power_lines", "favorite_line_by_route", "terrain_classification_mode", "terrain_options"):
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
        from experiments.routing_reevaluation import EVALUATION_FIELDS, evaluate_submitted_routes, evaluation_objective_names, validate_submitted_routes

        from modeling.routing.types import EXISTING_LINE_CROSSINGS, RoutingFrame

        if config.get("source_experiment_id"):
            from experiments.routing_edited_store import inherit_source_engineering
            config = inherit_source_engineering(self._favorite_repository().edits.root, config["source_experiment_id"], config)
        parsed = ReevaluateRoutesConfig.model_validate(config)
        task = RoutingRunConfig.model_validate(parsed.model_dump(include=set(RoutingRunConfig.model_fields)))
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
            own_lines = {} if parsed.fork_engineering_version else parsed.favorite_line_by_route
            if own_lines is None:  # Tasks queued before favorite ownership was frozen.
                own_lines = {}
                if parsed.source_experiment_id:
                    repository = self._favorite_repository()
                    for route in routes:
                        row = repository.find_binding(task.scene_name, parsed.source_experiment_id, route["id"])
                        if row:
                            own_lines[route["id"]] = PREFIX + row["id"]
            line_ids = {line.id for line in task.existing_power_lines}
            excluded = {route: line for route, line in own_lines.items() if line in line_ids}
            problems = {}
            cached_pricing_terrain = None
            for line_id in dict.fromkeys(excluded.get(item["id"]) for item in routes):
                records = None if line_id is None else [line for line in task.existing_power_lines if line.id != line_id]
                problem = problem_from_snapshot(scene, task, metadata, line_records=records, cache_report=cache_report)
                if cached_pricing_terrain is None:
                    _ = problem.pricing_terrain
                    cached_pricing_terrain = problem._cached_pricing_terrain
                else:
                    object.__setattr__(problem, "_cached_pricing_terrain", cached_pricing_terrain)
                problems[line_id] = problem
        context_s = time.perf_counter() - started
        evaluate_started = time.perf_counter()

        def progress(done, total):
            reporter(0.15 + 0.8 * done / total, "evaluating", f"正在评价 {done}/{total} 条线路")

        if not excluded:
            saved, pareto_s = evaluate_submitted_routes(problems[None], routes, reporter=progress)
        else:
            saved, pareto_s = [], 0.0
            for index, item in enumerate(routes):
                line_id = excluded.get(item["id"])
                (report,), _ = evaluate_submitted_routes(problems[line_id], [item])
                saved.append(report)
                progress(index + 1, len(routes))
        for route, report in zip(routes, saved, strict=True):
            if route["adjustment_point_ids"] is not None:
                report["adjustment_point_ids"] = route["adjustment_point_ids"]
        if any(line_id.startswith(PREFIX) for line_id in line_ids):
            for report in saved:
                report["excluded_favorite_line_id"] = excluded.get(report["id"])
                report["objectives"][EXISTING_LINE_CROSSINGS] = report[EXISTING_LINE_CROSSINGS]
        evaluate_s = time.perf_counter() - evaluate_started - pareto_s
        frame = asdict(routing_frame)
        evaluation = task.model_dump(include=set(EVALUATION_FIELDS))
        reporter(0.96, "publishing", "正在保存评价结果")
        workspace_revision = None
        edit_committed = False
        synced_favorites = []
        fork_id = None
        if parsed.fork_engineering_version:
            from experiments.experiment_identity import experiment_directory
            from experiments.routing_edited_store import route_edit_lock, validate_fork_source
            from experiments.save_routing_workspace import publish_engineering_review
            root = self._favorite_repository().edits.root
            directory = experiment_directory(root, parsed.source_experiment_id)
            with scene_write_lock(task.scene_name, scene.parent, blocking=True), route_edit_lock(directory, blocking=True):
                from experiments.scene_version import read_scene_version
                if read_scene_version(scene)[0]["scene_revision"] != parsed.expected_revision:
                    raise ValueError("场景已变化，请刷新后重评。")
                validate_fork_source(directory, task.scene_name, saved, parsed.expected_edit_revision, routing_frame,
                                     checkpoint=evaluation.get("checkpoint"))
                fork_id = publish_engineering_review(root, directory, task, routing_frame, saved, metadata)
        elif parsed.source_experiment_id is not None:
            if parsed.expected_edit_revision is None:
                raise ValueError("缺少工作区修订，评价结果未保存。")
            from experiments.routing_edited_store import EditedRoutesError, commit_route_reports

            favorite_edits = self._favorite_repository().edits
            bindings = {}
            for route in saved:
                if route["id"] in own_lines:
                    points = [dict(zip(("lng", "lat"), routing_frame.to_wgs84((p["x"], p["y"])))) for p in route["points"]]
                    bindings[route["id"]] = {"favorite_id": own_lines[route["id"]].removeprefix(PREFIX), "points": points}
            try:
                persisted = commit_route_reports(
                    favorite_edits.root, parsed.source_experiment_id,
                    scene_name=task.scene_name, frame_id=parsed.expected_frame_id, scene_revision=parsed.expected_revision,
                    evaluation=evaluation, routes=saved, expected_revision=parsed.expected_edit_revision,
                    favorite_edits=favorite_edits, favorite_bindings=bindings, data_version=version, frame=routing_frame)
                synced_favorites = persisted.get("synced_favorites", [])
            except EditedRoutesError as exc:
                raise ValueError(str(exc)) from exc
            workspace_revision = persisted["workspace_revision"]
            edit_committed = True
        feasible = sum(bool(route["is_feasible"]) for route in saved)
        return PluginResult("succeeded", {"route_count": len(saved), "feasible_count": feasible}, {
            "clearance_status": "净空未校核", "pareto_scope": "not_recomputed", "edit_committed": edit_committed,
            "workspace_revision": workspace_revision, "source_experiment_id": parsed.source_experiment_id,
            "synced_favorites": synced_favorites, **({"experiment_id": fork_id} if fork_id else {}),
            "data_version": version, "frame": frame, "routes": saved,
            **({"shared_power_layer": metadata["shared_power_snapshot"]["layer"]} if task.shared_power_lines else {}),
            "objective_names": list(evaluation_objective_names(task)), "evaluation": evaluation,
            "timings": {"context_s": context_s, "evaluate_s": evaluate_s, "pareto_s": pareto_s,
                        "cache_hit": bool(cache_report.get("hit")), "cache_level": cache_report.get("level")}})
