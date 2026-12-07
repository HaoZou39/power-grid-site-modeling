import type { RoutingSolution } from "./routing_result.js";
import { routeMetricsPending } from "./routing_result.js";
import { changedFavoriteLines, type RoutingEvaluation } from "./routing_evaluation.js";

export function routeGeometryKey(route: { points: readonly { x: number; y: number; role: string; tower_type_override?: string | null }[] }): string {
  return JSON.stringify(route.points.map((point) => [point.x, point.y, point.role, point.tower_type_override ?? null]));
}

type Objective = keyof RoutingSolution["objectives"];

function dominates(left: RoutingSolution, right: RoutingSolution, keys: Objective[]): boolean {
  let better = false;
  for (const key of keys) {
    const value = right.objectives[key], other = left.objectives[key];
    if (value == null || other == null || other > value) return false;
    if (other < value) better = true;
  }
  return better;
}

/** Pareto is only within this already evaluated set. A pending route clears the claim. */
export function withPareto(routes: readonly RoutingSolution[]): RoutingSolution[] {
  if (routes.some((route) => routeMetricsPending(route))) return routes.map((route) => ({ ...route, is_pareto: false }));
  const keys = Object.keys(routes[0]?.objectives ?? {}) as Objective[];
  if (routes.some(route => keys.length !== Object.keys(route.objectives).length || keys.some(key => !(key in route.objectives)))) {
    return routes.map(route => ({ ...route, is_pareto: false }));
  }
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

export function refreshConstraintStatus(routes: RoutingSolution[], live: RoutingEvaluation | null, archived: RoutingEvaluation | null,
  reviewed: ReadonlyMap<string, RoutingEvaluation | null>, ownFavorites: ReadonlyMap<string, string>): RoutingSolution[] {
  let changed = false;
  const differences = new Map<RoutingEvaluation | null, Set<string> | null>();
  const stamped = routes.map(route => {
    const reviewedContext = reviewed.size ? reviewed.get(reportGeometryId(route)) : undefined;
    const context = reviewedContext === undefined ? archived : reviewedContext;
    if (!differences.has(context)) differences.set(context, changedFavoriteLines(live, context));
    const moved = differences.get(context);
    const excluded = route.excluded_favorite_line_id ?? undefined;
    const pending = !moved || excluded !== ownFavorites.get(route.id)
      || (moved.size > 0 && !(moved.size === 1 && excluded && moved.has(excluded)));
    if (pending === Boolean(route.constraint_review_pending)) return route;
    changed = true;
    return { ...route, constraint_review_pending: pending };
  });
  return changed ? stamped : routes;
}
