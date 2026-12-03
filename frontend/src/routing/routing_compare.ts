import { routeTortuosity } from "./routing_result.js";
import type { RoutingSolution, RoutingSortKey } from "./routing_result.js";

export const ROUTING_COMPARE_AXES: readonly { key: RoutingSortKey; label: string }[] = [
  { key: "tortuosity_k", label: "绕行系数 K" },
  { key: "tower_count", label: "新增塔位" },
  { key: "length_3d_m", label: "线路长度 m" },
  { key: "crossing_3d_m", label: "跨越长度 m" },
];
const COLORS = ["#39f3ff", "#ff8b96", "#ffd166", "#3dd68c", "#d78bff", "#ffae5b", "#94a7ff", "#f1a0e7"];

function metricValue(route: RoutingSolution, key: RoutingSortKey): number {
  if (key === "tortuosity_k") return routeTortuosity(route).k ?? Number.NaN;
  return route.objectives[key];
}

export function routingCompareColor(index: number): string {
  return COLORS[index] ?? `hsl(${Math.round((index * 137.508) % 360)}, 85%, 65%)`;
}

/** Each axis uses the same full Pareto set, so selecting another route does not move existing lines. */
export function routingComparison(routes: readonly RoutingSolution[], compared: readonly string[]) {
  const bounds = ROUTING_COMPARE_AXES.map(({ key }) => routes.filter((route) => route.is_feasible && Number.isFinite(metricValue(route, key))).reduce(
    (range, route) => {
      const value = metricValue(route, key);
      return { min: Math.min(range.min, value), max: Math.max(range.max, value) };
    },
    { min: Infinity, max: -Infinity },
  ));
  return compared.flatMap((id, index) => {
    const route = routes.find((item) => item.id === id);
    if (!route) return [];
    const values = ROUTING_COMPARE_AXES.map(({ key }, axis) => {
      const value = metricValue(route, key);
      const { min, max } = bounds[axis];
      if (!Number.isFinite(value) || !Number.isFinite(min) || !Number.isFinite(max)) return Number.NaN;
      return max === min ? 0 : (value - min) / (max - min);
    });
    if (values.some((value) => !Number.isFinite(value))) return [];
    return [{ id, color: routingCompareColor(index), values }];
  });
}
