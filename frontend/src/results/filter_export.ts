import { solutionContext } from "../map/solution_context.js";
import type { SceneFrameInfo } from "../map/site_frame.js";
import { exportSolutionsCsv, exportSolutionsJson } from "../map/solution_export.js";
import type { ParetoChoice } from "../map/decision_run.js";
import { routingCsv, routingJson } from "../routing/routing_export.js";
import type { RoutingBundle, RoutingSolution } from "../routing/routing_result.js";
import type { FilterSnapshot } from "./filter_snapshot.js";
import { parseCsv } from "../solution_record.js";

export function retainedFilterData(snapshot: FilterSnapshot) {
  const byId = new Map(snapshot.candidates.map((item) => [item.id, item]));
  return snapshot.retained_ids.map((id) => byId.get(id)!.data);
}

/** Use the same domain documents as full exports, with the trace attached to JSON. */
export function exportFilterResult(snapshot: FilterSnapshot, format: "csv" | "json"): string {
  const allCandidates = format === "csv" && snapshot.scope.save_all_candidates === true;
  const retained = allCandidates ? snapshot.candidates.map(item => item.data) : retainedFilterData(snapshot);
  let content: string;
  if (snapshot.problem_type === "site") {
    const choices = retained as ParetoChoice[];
    const frame = snapshot.context.frame as SceneFrameInfo | undefined;
    if (!frame) throw new Error("筛选结果缺少原始坐标网格，不能导出选址坐标。");
    const context = solutionContext(snapshot.scene_name, frame);
    content = format === "csv" ? exportSolutionsCsv(context, choices)
      : exportSolutionsJson(context, Number(snapshot.context.widthM), Number(snapshot.context.heightM), choices, snapshot.captured_at);
  } else {
    const numbers = new Map(snapshot.candidates.map((item) => [item.id, item.original_number]));
    const bundle: RoutingBundle = { schema_version: 1, problem_type: "routing", scene_name: snapshot.scene_name,
      frame: snapshot.context.frame as RoutingBundle["frame"], data_version: snapshot.scene_version,
      objective_names: snapshot.context.objective_names as string[] | undefined,
      building_clearance_filter_m: (snapshot.context.task as { building_clearance_filter_m?: number | null }).building_clearance_filter_m,
      routes: (retained as RoutingSolution[]).map((route) => ({ ...route, number: numbers.get(route.id)! })) };
    content = format === "csv" ? routingCsv(bundle, snapshot.context.task as Record<string, unknown>) : routingJson(bundle, snapshot.context.task as Record<string, unknown>);
  }
  if (allCandidates) {
    const table = parseCsv(content);
    table[0].push("筛选状态", "保留顺序", "走廊", "筛选记录");
    const positions = new Map(snapshot.retained_ids.map((id, index) => [id, index + 1]));
    const scopes = Object.entries(snapshot.ranking_scopes ?? {});
    const groups = (snapshot.context.corridor_grouping as { groups?: { id: string }[] } | undefined)?.groups ?? [];
    snapshot.candidates.forEach((candidate, index) => {
      const scope = scopes.find(([, value]) => value.candidate_ids.includes(candidate.id));
      table[index + 1].push(positions.has(candidate.id) ? "保留" : "筛除", String(positions.get(candidate.id) ?? ""),
        scope && groups.some(group => group.id === scope[0]) ? `走廊 ${groups.findIndex(group => group.id === scope[0]) + 1}` : "",
        JSON.stringify({ stages: scope?.[1].stages ?? snapshot.stages, display_sort: scope?.[1].display_sort ?? snapshot.display_sort }));
    });
    return "\ufeff" + table.map(row => row.map(cell => `"${cell.replaceAll('"', '""')}"`).join(",")).join("\r\n") + "\r\n";
  }
  return format === "csv" ? content : JSON.stringify({ ...JSON.parse(content), filter_snapshot: snapshot }, null, 2);
}
