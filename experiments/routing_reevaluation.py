"""Evaluate submitted routing polylines. This does not search or move towers."""

import time

import numpy as np

from algorithms.routing.pareto import routing_front_indices
from algorithms.routing.three_mode import horizontal_tortuosity
from experiments.routing_output import evaluated_route_report
from modeling.routing.evaluator import RouteEvaluator
from modeling.routing.types import Route

# Population, generations, threads and devices do not change a stored evaluation.
EVALUATION_FIELDS = (
    "scene_name", "start", "end", "max_span_m", "tower_radius_m", "max_turn_deg",
    "road_setback_m", "highway_setback_m", "no_tower_zones", "no_cross_zones",
    "building_cluster_zones", "shared_power_lines", "existing_power_lines", "existing_line_crossing_buffer_m",
    "building_clearance_target_m", "building_clearance_filter_m",
)


def validate_submitted_routes(frame, task, routes) -> None:
    """Reject a malformed request. Constraint violations are evaluation results, not request errors."""
    if not isinstance(routes, list) or not routes:
        raise ValueError("没有可评价的线路。")
    start = np.asarray(frame.to_local(task.start.lng, task.start.lat), dtype=float)
    end = np.asarray(frame.to_local(task.end.lng, task.end.lat), dtype=float)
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
        try:
            coords = np.asarray([[float(point["x"]), float(point["y"])] for point in points], dtype=float)
            for point in coords:
                frame.validate_point(point)
        except (TypeError, ValueError, KeyError) as exc:
            raise ValueError("线路坐标无效或超出场景范围。") from exc
        if not np.allclose(coords[[0, -1]], [start, end], rtol=0, atol=1e-5):
            raise ValueError("线路起终点与当前设置不一致。")
        seen_ids.add(route_id)
        seen_numbers.add(number)


def evaluate_submitted_routes(problem, routes, *, reporter=None) -> tuple[list[dict], float]:
    """One RoutingProblem, then exact RouteEvaluator reports. Pareto is only within this set."""
    evaluator = RouteEvaluator(problem)
    saved, evaluations = [], []
    total = len(routes)
    for index, item in enumerate(routes):
        if reporter is not None:
            reporter(index, total)
        coords = np.asarray([[point["x"], point["y"]] for point in item["points"]], dtype=float)
        route = Route(coords[1:-1])
        evaluation = evaluator.evaluate(route, report=True)
        evaluations.append(evaluation)
        record = evaluated_route_report(problem, route, evaluation, item["id"], is_pareto=False)
        for point, (x, y) in zip(record["points"], coords, strict=True):
            point.update(x=float(x), y=float(y))
        tortuosity = horizontal_tortuosity(coords)
        record.update(number=item["number"], tortuosity_k=tortuosity, tortuosity_status="invalid" if tortuosity is None else "ok")
        if "terrain_refinement" in item and not item.get("manual_edit_pending_evaluation"):
            record["terrain_refinement"] = item["terrain_refinement"]
        saved.append(record)
    started = time.perf_counter()
    objectives = np.asarray([item.objectives for item in evaluations], dtype=float)
    feasible = np.asarray([item.is_feasible for item in evaluations])
    for index in routing_front_indices(objectives, feasible):
        saved[int(index)]["is_pareto"] = True
    pareto_s = time.perf_counter() - started
    if reporter is not None:
        reporter(total, total)
    return saved, pareto_s
