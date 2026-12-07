import { ROUTING_DISPLAY_FIELDS, routeRankingValue, routeMetricsPending, showLineCrossings } from "./routing_result.js";
import type { RoutingSolution, RoutingSortKey } from "./routing_result.js";

export { ROUTING_DISPLAY_FIELDS as ROUTING_COMPARE_AXES };

export function routingCompareAxes(routes: readonly RoutingSolution[], existingLines?: unknown) {
  const legacy = routes.length > 0 && routes.every(route => !("tower_investment_wan" in route.objectives) && "tower_count" in route.objectives);
  const axes: { key: RoutingSortKey; label: string }[] = ROUTING_DISPLAY_FIELDS.map(axis =>
    legacy && axis.key === "tower_investment_wan" ? { key: "tower_count", label: "新增塔数（历史评价）" } : axis);
  if (routes.some(route => route.objectives?.building_clearance_deficit_m !== undefined)) {
    axes.push({ key: "building_clearance_deficit_m", label: "建筑退距缺口" });
  }
  if (showLineCrossings(routes, existingLines) && routes.some(route => routeRankingValue(route, "existing_line_crossing_count") !== null)) {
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
      const value = routeRankingValue(route, key) ?? NaN;
      if (route.is_feasible && !routeMetricsPending(route) && Number.isFinite(value)) {
        min = Math.min(min, value);
        max = Math.max(max, value);
      }
    }
    return { min, max };
  });
  return compared.flatMap((id, index) => {
    const route = routes.find((item) => item.id === id);
    if (!route || !route.is_feasible || routeMetricsPending(route)) return [];
    const values = axes.map(({ key }, axis) => {
      const value = routeRankingValue(route, key) ?? NaN;
      const { min, max } = bounds[axis];
      if (!Number.isFinite(value) || !Number.isFinite(min) || !Number.isFinite(max)) return Number.NaN;
      return max === min ? 0 : (value - min) / (max - min);
    });
    if (values.some((value) => !Number.isFinite(value))) return [];
    return [{ id, color: routingCompareColor(index), values }];
  });
}
