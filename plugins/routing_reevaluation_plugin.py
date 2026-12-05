"""Evaluate existing routing polylines. No search, and no partial publication."""

import json
import time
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
    routes: list[SubmittedRoute] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_routes(self):
        if len({route.id for route in self.routes}) != len(self.routes):
            raise ValueError("线路编号无效或重复。")
        if len({route.number for route in self.routes}) != len(self.routes):
            raise ValueError("线路显示编号无效或重复。")
        return self


class ReevaluateRoutesPlugin:
    id = "routing.reevaluate_routes"
    version = "0.1.0"

    def describe(self):
        schema = plugin_schema(ReevaluateRoutesConfig)
        for key in ("building_cluster_zones", "shared_power_lines"):
            schema["properties"].pop(key)
        return PluginSpec(self.id, self.version, "evaluation", "重新评价已有线路",
                          "固定已有杆塔坐标，按当前工程约束重新评价，不搜索。", schema)

    def validate_config(self, config):
        ReevaluateRoutesConfig.model_validate(config)

    def run(self, config, reporter):
        from dataclasses import asdict
        from experiments.launch_routing_run import evaluation_metadata, problem_from_snapshot
        from experiments.scene_lock import scene_write_lock
        from experiments.scene_store import ensure_scene_readable, scene_directory, scenes_root
        from experiments.routing_reevaluation import EVALUATION_FIELDS, evaluate_submitted_routes, validate_submitted_routes

        from modeling.routing.types import RoutingFrame

        parsed = ReevaluateRoutesConfig.model_validate(config)
        task = RoutingRunConfig.model_validate(parsed.model_dump(exclude={"expected_revision", "expected_frame_id", "routes"}))
        routes = [route.model_dump() for route in parsed.routes]
        reporter(0.02, "snapshot", "正在读取本轮评价的场景快照")
        started = time.perf_counter()
        cache_report = {}
        scene = scene_directory(scenes_root(), task.scene_name)
        with scene_write_lock(task.scene_name, scene.parent, blocking=True):
            ensure_scene_readable(scene)
            metadata = evaluation_metadata(scene, json.loads((scene / "data_metadata.json").read_text(encoding="utf-8")), task)
            version = metadata["data_version"]
            if version.get("scene_revision") != parsed.expected_revision or version.get("frame_id") != parsed.expected_frame_id:
                raise ValueError("场景版本或坐标网格已变化，请刷新后重新评价。")
            frame = RoutingFrame.from_metadata(metadata)
            validate_submitted_routes(frame, task, routes)
            reporter(0.12, "context", "正在准备选线评价上下文")
            problem = problem_from_snapshot(scene, task, metadata, cache_report=cache_report)
        context_s = time.perf_counter() - started
        evaluate_started = time.perf_counter()

        def progress(done, total):
            reporter(0.15 + 0.8 * done / total, "evaluating", f"正在评价 {done}/{total} 条线路")

        saved, pareto_s = evaluate_submitted_routes(problem, routes, reporter=progress)
        evaluate_s = time.perf_counter() - evaluate_started - pareto_s
        frame = asdict(problem.frame)
        reporter(1, "publishing", "评价完成，正在发布整轮结果")
        feasible = sum(bool(route["is_feasible"]) for route in saved)
        return PluginResult("succeeded", {"route_count": len(saved), "feasible_count": feasible}, {
            "clearance_status": "净空未校核", "pareto_scope": "submitted_candidates",
            "data_version": version, "frame": frame, "routes": saved,
            **({"shared_power_layer": metadata["shared_power_snapshot"]["layer"]} if task.shared_power_lines else {}),
            "objective_names": list(problem.objective_names), "evaluation": task.model_dump(include=set(EVALUATION_FIELDS)),
            "timings": {"context_s": context_s, "evaluate_s": evaluate_s, "pareto_s": pareto_s,
                        "cache_hit": bool(cache_report.get("hit")), "cache_level": cache_report.get("level")}})
