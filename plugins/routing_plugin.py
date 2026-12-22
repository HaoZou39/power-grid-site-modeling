"""Routing Jobs adapter; task schemas are independent of plugin execution."""

import json
import time

from algorithms.routing.types import EARLY_STOPS
from backend.app.domain.plugins import PluginResult, PluginSpec
from config.project_config import load_default_config
from config.routing_task import ConnectionPoint, RoutingParameters, RoutingRunConfig
from plugins.schema import plugin_schema


class RoutingPlugin:
    id = "routing.nsga2"
    version = "0.1.0"

    def describe(self) -> PluginSpec:
        schema = plugin_schema(RoutingRunConfig)
        schema["properties"].pop("shared_power_lines")  # Server-owned source/version reference.
        schema["properties"].pop("building_cluster_zones")
        for key in ("engineering_rules_version", "icing_thresholds_m", "icing_map_version", "icing_cost_multipliers", "terrain_classification_mode", "terrain_options"):
            schema["properties"].pop(key)
        schema["required"].append("voltage_kv")
        schema["properties"]["voltage_kv"] = {"type": "integer", "enum": [int(key) for key in load_default_config().routing_engineering.profiles], "title": "规划线路电压（kV）"}
        # Generic forms and the routing UI share the resolved schema defaults.
        algorithm = schema["properties"]["algorithm"]
        algorithm["default"] = RoutingParameters().model_dump()
        algorithm["x-quick-generations"] = load_default_config().routing_quick_generations
        schema["x-checkpoint-min-line-distance-m"] = load_default_config().routing_constraints.checkpoint_min_line_distance_m
        return PluginSpec(self.id, self.version, "algorithm", "杆塔多目标选线",
            "固定接入点，优化新增杆塔造价估算（万元）、DEM三维长度与等权跨越长度，可增加建筑退距缺口目标或在搜索后按逐塔净距筛选。手绘或导入架空线路时，同时最小化平面交叉次数。逐塔限制水平转角，净空未校核。", schema)

    def validate_config(self, config: dict) -> None:
        RoutingRunConfig.model_validate(config)

    def run(self, config: dict, reporter) -> PluginResult:
        from experiments.launch_routing_run import launch_routing_run
        started = time.perf_counter()
        # Persisted Jobs from before shared imports have no source pin.
        task = RoutingRunConfig.model_validate({"shared_power_lines": None, "building_cluster_zones": None, **config})
        directory = launch_routing_run(task, reporter)
        summary = json.loads((directory / "run_summary.json").read_text(encoding="utf-8"))
        return PluginResult("succeeded", {}, {"experiment_id": directory.name, "problem_type": "routing",
            "task_elapsed_s": time.perf_counter() - started,
            "optimizer_executed": summary["stop_reason"] not in EARLY_STOPS or summary.get("generation_count", 0) > 0,
            "expected_artifacts": ["routes.json", "run_summary.json", "solutions.csv", "pareto_solutions.csv"]})
