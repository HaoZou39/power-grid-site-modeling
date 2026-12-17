"""Evaluate submitted routing polylines. This does not search or move towers."""

from dataclasses import replace

from config.project_config import TowerPricing
import numpy as np

from experiments.launch_routing_run import resolve_checkpoint
from experiments.routing_output import evaluated_route_report
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.geometry import checkpoint_tower_indices
from modeling.routing.pricing import TOWER_TYPES
from modeling.routing.types import Route, routing_objective_names

# Population, generations, threads and devices do not change a stored evaluation.
EVALUATION_FIELDS = (
    "engineering_rules_version", "voltage_kv", "icing_map_version", "icing_thresholds_m", "icing_return_period_years",
    "icing_cost_multipliers", "terrain_classification_mode", "terrain_options", "scene_name", "start", "end", "checkpoint", "max_span_m", *TowerPricing.__dataclass_fields__, "tower_radius_m", "max_turn_deg",
    "road_setback_m", "highway_setback_m", "water_setback_m", "parallel_line_clearance_m", "parallel_line_angle_deg", "no_tower_zones", "no_cross_zones",
    "highrise_clearance_m", "building_cluster_zones", "shared_power_lines", "existing_power_lines", "existing_line_crossing_buffer_m",
    "building_clearance_target_m", "building_clearance_filter_m",
)


def evaluation_objective_names(task):
    return routing_objective_names(task.building_clearance_target_m,
                                   task.existing_power_lines or (task.shared_power_lines and task.shared_power_lines.line_source))


def validate_submitted_routes(frame, task, routes) -> None:
    """Reject a malformed request. Constraint violations are evaluation results, not request errors."""
    if not isinstance(routes, list) or not routes:
        raise ValueError("没有可评价的线路。")
    start = np.asarray(frame.to_local(task.start.lng, task.start.lat), dtype=float)
    end = np.asarray(frame.to_local(task.end.lng, task.end.lat), dtype=float)
    checkpoint = resolve_checkpoint(frame, start, end, task.checkpoint)
    seen_ids, seen_numbers = set(), set()
    for item in routes:
        route_id, number, points = item.get("id"), item.get("number"), item.get("points")
        if not isinstance(route_id, str) or not route_id or route_id in seen_ids:
            raise ValueError("线路编号无效或重复。")
        if type(number) is not int or number < 1 or number in seen_numbers:
            raise ValueError("线路显示编号无效或重复。")
        if not isinstance(points, list) or len(points) < 2:
            raise ValueError("线路接点顺序或角色无效。")
        roles = [point.get("role") if isinstance(point, dict) else None for point in points]
        if roles != ["start", *["tower"] * (len(points) - 2), "end"]:
            raise ValueError("线路接点顺序或角色无效。")
        for point in points:
            override = point.get("tower_type_override")
            if override is not None and (point["role"] != "tower" or override not in TOWER_TYPES):
                raise ValueError("只有新增塔可以指定普通直塔、转角塔或钢管塔。")
        try:
            coords = np.asarray([[float(point["x"]), float(point["y"])] for point in points], dtype=float)
            for point in coords:
                frame.validate_point(point)
        except (TypeError, ValueError, KeyError) as exc:
            raise ValueError("线路坐标无效或超出场景范围。") from exc
        if not np.allclose(coords[[0, -1]], [start, end], rtol=0, atol=1e-5):
            raise ValueError("线路起终点与当前设置不一致。")
        if checkpoint is not None and checkpoint_tower_indices(coords[1:-1], checkpoint) is None:
            raise ValueError("线路必须按顺序包含卡口固定两基塔。")
        seen_ids.add(route_id)
        seen_numbers.add(number)


def evaluate_submitted_routes(problem, routes, *, reporter=None) -> tuple[list[dict], float]:
    """One RoutingProblem, then exact RouteEvaluator reports. Manual review does not recompute Pareto."""
    evaluator = RouteEvaluator(problem)
    saved = []
    total = len(routes)
    for index, item in enumerate(routes):
        if reporter is not None:
            reporter(index, total)
        coords = np.asarray([[point["x"], point["y"]] for point in item["points"]], dtype=float)
        # A geographic round trip can move an endpoint by a few ulps. Evaluate the submitted coordinates exactly.
        if not (np.array_equal(coords[0], evaluator.problem.start) and np.array_equal(coords[-1], evaluator.problem.end)):
            evaluator = RouteEvaluator(replace(problem, start=coords[0], end=coords[-1]))
        route = Route(coords[1:-1])
        overrides = [p.get("tower_type_override") for p in item["points"][1:-1]]
        evaluation = evaluator.evaluate(route, report=True, tower_types=overrides if any(overrides) else None)
        record = evaluated_route_report(evaluator.problem, route, evaluation, item["id"], is_pareto=False)
        for point, override in zip(record["points"][1:-1], overrides, strict=True):
            if override is not None:
                point["tower_type_override"] = override
        record["number"] = item["number"]
        if "terrain_refinement" in item and not item.get("manual_edit_pending_evaluation"):
            record["terrain_refinement"] = item["terrain_refinement"]
        saved.append(record)
    if reporter is not None:
        reporter(total, total)
    return saved, 0.0
