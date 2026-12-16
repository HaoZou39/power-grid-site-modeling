import { captureFilterSnapshot, type FilterCaseContext, type FilterSnapshot } from "../results/filter_snapshot.js";
import { type RankingRow, rankThroughThresholds, sortRankingRows, type RankingDisplaySort, type RankingStage } from "../results/ranking_pipeline.js";
import { routeGeometryKey } from "./routing_review.js";
import { routeMetricsPending, routeRankingValue, routingCandidateRecord, type RoutingSolution, type RoutingSortKey } from "./routing_result.js";

export type CorridorRanking = {
  id: string; routes: RoutingSolution[]; stages: RankingStage<RoutingSortKey>[];
  sort: RankingDisplaySort<RoutingSortKey>;
};

export function withinGlobalLimit(route: RoutingSolution, limit: unknown) {
  if (typeof limit !== "number") return true;
  const k = routeRankingValue(route, "tortuosity_k");
  return k !== null && k <= limit;
}

export function applyGlobalLimit(rows: RankingRow<RoutingSolution>[], limit: unknown) {
  if (typeof limit !== "number") return rows;
  return rows.map(row => row.state !== "active" || withinGlobalLimit(row.item, limit)
    ? row : { ...row, state: "filtered" as const, filteredAt: null });
}

/** Save the whole workspace; each corridor owns its rules and ordering. */
export function captureRoutingWorkspace(context: FilterCaseContext, routes: RoutingSolution[],
  numbers: Record<string, number>, scopes: CorridorRanking[]): FilterSnapshot {
  const snapshot = captureFilterSnapshot(context, routes.map(route => ({ id: route.id,
    original_number: numbers[route.id], ...routingCandidateRecord(route, numbers[route.id]) })),
    [], route => String(route), [], [], null);
  snapshot.ranking_scopes = Object.fromEntries(scopes.map(scope => {
    const result = rankThroughThresholds(scope.routes, scope.stages, routeRankingValue);
    const rows = sortRankingRows(result.rows, scope.sort?.key ?? null, scope.sort?.direction ?? "ascending", routeRankingValue);
    return [scope.id, { candidate_ids: scope.routes.map(route => route.id),
      retained_ids: applyGlobalLimit(rows, context.scope.max_tortuosity).filter(row => row.state === "active").map(row => row.item.id),
      stages: scope.stages.map((stage, index) => ({ ...stage, retained_count: result.retainedByStage[index] })),
      display_sort: scope.sort ? { ...scope.sort } : null }];
  }));
  snapshot.retained_ids = Object.values(snapshot.ranking_scopes).flatMap(scope => scope.retained_ids);
  return snapshot;
}

/** Apply verified reports to the candidates and corridor rules captured at the click. */
export function reviewedRoutingSnapshot(captured: FilterSnapshot, current: FilterSnapshot | undefined): FilterSnapshot {
  if (!current || current.problem_type !== "routing" || captured.scene_name !== current.scene_name
    || captured.source_experiment_id !== current.source_experiment_id || !captured.ranking_scopes) {
    throw new Error("选线工作区已变化，请重新操作。");
  }
  const byId = new Map(current.candidates.map(row => [row.id, row.data as RoutingSolution]));
  const routes = captured.candidates.map(item => {
    const route = byId.get(item.id);
    if (!route || routeMetricsPending(route) || routeGeometryKey(route) !== routeGeometryKey(item.data as RoutingSolution)) {
      throw new Error("线路已变化或评价尚未完成，请重新操作。");
    }
    return route;
  });
  const scopes = Object.entries(captured.ranking_scopes).map(([id, scope]) => ({
    id, routes: scope.candidate_ids.map(key => byId.get(key)!),
    stages: scope.stages as RankingStage<RoutingSortKey>[], sort: scope.display_sort as RankingDisplaySort<RoutingSortKey>,
  }));
  const numbers = Object.fromEntries(captured.candidates.map(item => [item.id, item.original_number]));
  const updated = captureRoutingWorkspace({ problem_type: "routing", scene_name: captured.scene_name,
    source_experiment_id: captured.source_experiment_id, scope: captured.scope, scene_version: current.scene_version,
    context: { ...captured.context, task: current.context.task, objective_names: current.context.objective_names } }, routes, numbers, scopes);
  for (const [i, candidate] of updated.candidates.entries()) {
    if (captured.candidates[i].adjustments) candidate.adjustments = captured.candidates[i].adjustments;
  }
  updated.captured_at = captured.captured_at;
  return updated;
}
