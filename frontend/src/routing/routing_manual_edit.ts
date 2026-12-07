import type { LocalPoint } from "../map/site_frame.js";
import type { RoutingSolution, TowerType } from "./routing_result.js";

export function setTowerType(route: RoutingSolution, index: number, type: TowerType | null): RoutingSolution {
  const point = route.points[index];
  if (point?.role !== "tower" || (point.tower_type_override ?? null) === type) return route;
  const points = route.points.map((p, i) => i === index ? { ...p, tower_type_override: type } : p);
  return { ...route, points, tower_costs: undefined, objectives: { ...route.objectives, tower_investment_wan: null },
    manual_edit_pending_evaluation: true, is_pareto: false, evaluation_error: undefined };
}

export function moveTower(route: RoutingSolution, index: number, point: LocalPoint): RoutingSolution {
  if (route.points[index]?.role !== "tower") return route;
  return edited(route, route.points.map((item, itemIndex) => itemIndex === index
    ? { role: item.role, x: point.x, y: point.y, z: null, ...(item.tower_type_override ? { tower_type_override: item.tower_type_override } : {}) } : item));
}

export function addTower(route: RoutingSolution, point: LocalPoint): RoutingSolution {
  let segment = 0, nearest = Infinity;
  for (let index = 1; index < route.points.length; index += 1) {
    const a = route.points[index - 1], b = route.points[index];
    const dx = b.x - a.x, dy = b.y - a.y, length2 = dx * dx + dy * dy;
    const t = length2 === 0 ? 0 : Math.max(0, Math.min(1, ((point.x - a.x) * dx + (point.y - a.y) * dy) / length2));
    const distance = Math.hypot(point.x - a.x - t * dx, point.y - a.y - t * dy);
    if (distance < nearest) { nearest = distance; segment = index; }
  }
  if (!segment) return route;
  return edited(route, [...route.points.slice(0, segment), { x: point.x, y: point.y, z: null, role: "tower" }, ...route.points.slice(segment)]);
}

export function deleteTower(route: RoutingSolution, pointIndex: number): RoutingSolution {
  if (route.points[pointIndex]?.role !== "tower") return route;
  return edited(route, route.points.filter((_, index) => index !== pointIndex));
}

export function restoreInitialGeometry(route: RoutingSolution): RoutingSolution {
  if (!route.baseline_points || route.baseline_points.length < 2) return route;
  return edited(route, route.baseline_points.map((point) => ({ ...point })));
}

function edited(route: RoutingSolution, points: RoutingSolution["points"]): RoutingSolution {
  const spans = points.slice(1).map((point, index) => {
    const previous = points[index];
    const horizontal = Math.hypot(point.x - previous.x, point.y - previous.y);
    const length3d = point.z == null || previous.z == null ? null : Math.hypot(horizontal, point.z - previous.z);
    return { horizontal_m: horizontal, length_3d_m: length3d, crossing_3d_m: null };
  });
  return { ...route, points, spans, tower_costs: undefined, objectives: { ...route.objectives,
    length_3d_m: NaN, crossing_3d_m: NaN,
    ...("bend_sum_rad" in route.objectives ? { bend_sum_rad: NaN } : {}),
    ...("existing_line_crossing_count" in route.objectives ? { existing_line_crossing_count: NaN } : {}),
    ...("building_clearance_deficit_m" in route.objectives ? { building_clearance_deficit_m: NaN } : {}),
    ...("tower_count" in route.objectives ? { tower_count: points.length - 2 } : {}), tower_investment_wan: null },
    is_feasible: null, is_pareto: false, violations: {}, min_building_clearance_m: undefined, building_clearance: undefined, terrain_refinement: undefined,
    existing_line_crossing_length_m: undefined, existing_line_crossing_count: undefined,
    max_turn_deg: undefined, max_turn_tower: undefined,
    turns_deg: points.slice(1, -1).map(() => null), tower_slopes_deg: points.slice(1, -1).map(() => null),
    tower_ranges_m: points.slice(1, -1).map(() => null),
    existing_line_crossings: [], tortuosity_k: null, tortuosity_status: undefined, manual_edit_pending_evaluation: true,
    violation_details: undefined };
}
