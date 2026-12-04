import type { RoutingSolution } from "./routing_result.js";
import { routeMetricsPending } from "./routing_result.js";

export function routeGeometryKey(route: { points: readonly { x: number; y: number; role: string }[] }): string {
  return JSON.stringify(route.points.map((point) => [point.x, point.y, point.role]));
}

type Objective = keyof RoutingSolution["objectives"];

function dominates(left: RoutingSolution, right: RoutingSolution, keys: Objective[]): boolean {
  let better = false;
  for (const key of keys) {
    const value = right.objectives[key], other = left.objectives[key];
    if (value === undefined || other === undefined || other > value) return false;
    if (other < value) better = true;
  }
  return better;
}

/** Pareto is only within this already evaluated set. A pending route clears the claim. */
export function withPareto(routes: readonly RoutingSolution[]): RoutingSolution[] {
  if (routes.some((route) => routeMetricsPending(route))) return routes.map((route) => ({ ...route, is_pareto: false }));
  const keys = Object.keys(routes[0]?.objectives ?? {}) as Objective[];
  return routes.map((route, index) => ({ ...route, is_pareto: route.is_feasible === true && !routes.some((other, otherIndex) =>
    otherIndex !== index && other.is_feasible && dominates(other, route, keys)) }));
}

export function mergeRouteReports(routes: readonly RoutingSolution[], reports: readonly RoutingSolution[], submittedKeys: Readonly<Record<string, string>>): RoutingSolution[] {
  const byId = new Map(reports.map((route) => [route.id, route]));
  return routes.map((route) => {
    const report = byId.get(route.id);
    if (!report || submittedKeys[route.id] !== routeGeometryKey(route) || submittedKeys[route.id] !== routeGeometryKey(report)) return route;
    return { ...report, ...(route.terrain_refinement ? { terrain_refinement: route.terrain_refinement } : {}), number: route.number,
      ...(route.baseline_points ? { baseline_points: route.baseline_points.map((point) => ({ ...point })) } : {}),
      manual_edit_pending_evaluation: false, constraint_review_pending: false, evaluation_error: undefined };
  });
}

export function markConstraintReview(routes: readonly RoutingSolution[], pending: boolean): RoutingSolution[] {
  return routes.map((route) => pending
    ? { ...route, constraint_review_pending: true, is_pareto: false }
    : { ...route, constraint_review_pending: false });
}

/** A raw route and its terrain-refined variant may share an ID but have different reports. */
export function reportGeometryId(route: RoutingSolution): string {
  return JSON.stringify([route.id, routeGeometryKey(route)]);
}

export function refreshConstraintStatus(routes: RoutingSolution[], live: string | null, archived: string | null, reviewed: ReadonlyMap<string, string>): RoutingSolution[] {
  let changed = false;
  const stamped = routes.map(route => {
    const context = reviewed.size ? reviewed.get(reportGeometryId(route)) ?? archived : archived;
    const pending = live === null || live !== context;
    if (pending === Boolean(route.constraint_review_pending)) return route;
    changed = true;
    return { ...route, constraint_review_pending: pending };
  });
  return changed ? stamped : routes;
}
