import { showLineCrossings } from "./routing_result.js";
import type { RoutingSolution } from "./routing_result.js";

export const ROUTING_COMPARE_AXES: readonly { key: keyof RoutingSolution["objectives"]; label: string }[] = [
  { key: "tower_count", label: "新增塔位" },
  { key: "length_3d_m", label: "线路长度" },
  { key: "bend_sum_rad", label: "转角总和" },
  { key: "crossing_3d_m", label: "跨越长度" },
];
function axisValue(route: RoutingSolution, key: keyof RoutingSolution["objectives"]) {
  if (route.manual_edit_pending_evaluation) return NaN;
  const value = route.objectives[key] ?? (key === "existing_line_crossing_count" ? route.existing_line_crossing_count : undefined);
  return value ?? NaN;
}

const ENGINEERING_AXES = ROUTING_COMPARE_AXES.filter(axis => axis.key !== "bend_sum_rad");
export function routingCompareAxes(routes: readonly RoutingSolution[], existingLines?: unknown) {
  const legacy = routes.some(route => route.objectives && "bend_sum_rad" in route.objectives);
  const axes = [...(legacy ? ROUTING_COMPARE_AXES : ENGINEERING_AXES)];
  if (routes.some(route => route.objectives?.building_clearance_deficit_m !== undefined)) {
    axes.push({ key: "building_clearance_deficit_m", label: "建筑退距缺口" });
  }
  if (showLineCrossings(routes, existingLines) && routes.some(route => Number.isFinite(axisValue(route, "existing_line_crossing_count")))) {
    axes.push({ key: "existing_line_crossing_count", label: "既有线路交叉次数" });
  }
  return axes;
}
const COLORS = ["#39f3ff", "#ff8b96", "#ffd166", "#3dd68c", "#d78bff", "#ffae5b", "#94a7ff", "#f1a0e7"];

export function routingCompareColor(index: number): string {
  return COLORS[index] ?? `hsl(${Math.round((index * 137.508) % 360)}, 85%, 65%)`;
}

/** Each axis uses the same full Pareto set, so selecting another route does not move existing lines. */
export function routingComparison(routes: readonly RoutingSolution[], compared: readonly string[], axes = routingCompareAxes(routes)) {
  const bounds = axes.map(({ key }) => {
    let min = Infinity, max = -Infinity;
    for (const route of routes) {
      const value = axisValue(route, key);
      if (route.is_feasible && Number.isFinite(value)) {
        min = Math.min(min, value);
        max = Math.max(max, value);
      }
    }
    return { min, max };
  });
  return compared.flatMap((id, index) => {
    const route = routes.find((item) => item.id === id);
    if (!route) return [];
    const values = axes.map(({ key }, axis) => {
      const value = axisValue(route, key);
      const { min, max } = bounds[axis];
      if (!Number.isFinite(value) || !Number.isFinite(min) || !Number.isFinite(max)) return Number.NaN;
      return max === min ? 0 : (value - min) / (max - min);
    });
    if (values.some((value) => !Number.isFinite(value))) return [];
    return [{ id, color: routingCompareColor(index), values }];
  });
}
