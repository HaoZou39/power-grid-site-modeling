import { captureFilterSnapshot, type FilterCaseContext, type FilterSnapshot } from "../results/filter_snapshot.js";
import { rankThroughThresholds, sortRankingRows, type RankingDisplaySort, type RankingStage } from "../results/ranking_pipeline.js";
import { routeRankingValue, routingCandidateRecord, type RoutingSolution, type RoutingSortKey } from "./routing_result.js";

export type CorridorRanking = {
  id: string; routes: RoutingSolution[]; stages: RankingStage<RoutingSortKey>[];
  sort: RankingDisplaySort<RoutingSortKey>;
};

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
      retained_ids: rows.filter(row => row.state === "active").map(row => row.item.id),
      stages: scope.stages.map((stage, index) => ({ ...stage, retained_count: result.retainedByStage[index] })),
      display_sort: scope.sort ? { ...scope.sort } : null }];
  }));
  snapshot.retained_ids = Object.values(snapshot.ranking_scopes).flatMap(scope => scope.retained_ids);
  return snapshot;
}
