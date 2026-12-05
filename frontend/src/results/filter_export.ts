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
  const numbers = new Map(snapshot.candidates.map((item) => [item.id, item.original_number]));
  let content: string;
  if (snapshot.problem_type === "site") {
    const choices = retained as ParetoChoice[];
    const frame = snapshot.context.frame as SceneFrameInfo | undefined;
    if (!frame) throw new Error("筛选结果缺少原始坐标网格，不能导出选址坐标。");
    const context = solutionContext(snapshot.scene_name, frame);
    content = format === "csv" ? exportSolutionsCsv(context, choices, { includeRoadHaul: siteRoadHaulEnabled(snapshot), numbers })
      : exportSolutionsJson(context, Number(snapshot.context.widthM), Number(snapshot.context.heightM), choices, snapshot.captured_at);
  } else {
    const bundle: RoutingBundle = { schema_version: 1, problem_type: "routing", scene_name: snapshot.scene_name,
      frame: snapshot.context.frame as RoutingBundle["frame"], data_version: snapshot.scene_version,
      objective_names: snapshot.context.objective_names as string[] | undefined,
      building_clearance_filter_m: (snapshot.context.task as { building_clearance_filter_m?: number | null }).building_clearance_filter_m,
      routes: (retained as RoutingSolution[]).map((route) => ({ ...route, number: numbers.get(route.id)! })) };
    content = format === "csv" ? routingCsv(bundle, snapshot.context.task as Record<string, unknown>) : routingJson(bundle, snapshot.context.task as Record<string, unknown>);
  }
  if (allCandidates) {
    const table = parseCsv(content);
    const retained = new Set(snapshot.retained_ids);
    const routing = snapshot.problem_type === "routing";
    if (routing) table[0].splice(1, 0, "所属走廊", "筛选状态");
    else table[0].push("筛选状态");
    snapshot.candidates.forEach((candidate, index) => {
      const status = retained.has(candidate.id) ? "保留" : "筛除";
      if (routing) table[index + 1].splice(1, 0, corridorName(snapshot, candidate.id), status);
      else table[index + 1].push(status);
    });
    return "\ufeff" + table.map(row => row.map(cell => `"${cell.replaceAll('"', '""')}"`).join(",")).join("\r\n") + "\r\n";
  }
  return format === "csv" ? content : JSON.stringify({ ...JSON.parse(content), filter_snapshot: snapshot }, null, 2);
}

function siteRoadHaulEnabled(snapshot: FilterSnapshot): boolean {
  const form = snapshot.context.form;
  if (!form || typeof form !== "object") return false;
  const origin = form as { origin_x?: unknown; origin_y?: unknown };
  return typeof origin.origin_x === "number" && Number.isFinite(origin.origin_x)
    && typeof origin.origin_y === "number" && Number.isFinite(origin.origin_y);
}

function corridorName(snapshot: FilterSnapshot, id: string): string {
  const groups = (snapshot.context.corridor_grouping as { groups?: { member_route_ids?: string[] }[] } | undefined)?.groups ?? [];
  const index = groups.findIndex((group) => group.member_route_ids?.includes(id));
  return index < 0 ? "" : `走廊${index + 1}`;
}
