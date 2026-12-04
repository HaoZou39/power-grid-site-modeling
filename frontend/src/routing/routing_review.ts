import type { RoutingSolution } from "./routing_result.js";
import { routeMetricsPending } from "./routing_result.js";

const OBJECTIVE_KEYS = ["tower_count", "length_3d_m", "bend_sum_rad", "crossing_3d_m"] as const;

export function routeGeometryKey(route: { points: readonly { x: number; y: number; role: string }[] }): string {
  return JSON.stringify(route.points.map((point) => [point.x, point.y, point.role]));
}

function dominates(left: RoutingSolution, right: RoutingSolution): boolean {
  let better = false;
  for (const key of OBJECTIVE_KEYS) {
    if (left.objectives[key] > right.objectives[key]) return false;
    if (left.objectives[key] < right.objectives[key]) better = true;
  }
  return better;
}

/** Pareto is only within this already evaluated set. A pending route clears the claim. */
export function withPareto(routes: readonly RoutingSolution[]): RoutingSolution[] {
  if (routes.some((route) => routeMetricsPending(route))) return routes.map((route) => ({ ...route, is_pareto: false }));
  return routes.map((route, index) => ({ ...route, is_pareto: route.is_feasible && !routes.some((other, otherIndex) =>
    otherIndex !== index && other.is_feasible && dominates(other, route)) }));
}

export function mergeRouteReports(routes: readonly RoutingSolution[], reports: readonly RoutingSolution[], submittedKeys: Readonly<Record<string, string>>): RoutingSolution[] {
  const byId = new Map(reports.map((route) => [route.id, route]));
  return routes.map((route) => {
    const report = byId.get(route.id);
    if (!report || submittedKeys[route.id] !== routeGeometryKey(route) || submittedKeys[route.id] !== routeGeometryKey(report)) return route;
    return { ...route, ...report, number: route.number, manual_edit_pending_evaluation: false, constraint_review_pending: false, evaluation_error: undefined };
  });
}

export function markConstraintReview(routes: readonly RoutingSolution[], pending: boolean): RoutingSolution[] {
  return routes.map((route) => pending
    ? { ...route, constraint_review_pending: true, is_pareto: false }
    : { ...route, constraint_review_pending: false });
}
