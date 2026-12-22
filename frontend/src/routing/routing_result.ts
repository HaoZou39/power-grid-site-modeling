import type { SceneFrameInfo, SiteFrame } from "../map/site_frame.js";
import { sameSceneGrid } from "../map/site_frame.js";
import { changedFavoriteLines, routingEvaluation } from "./routing_evaluation.js";
export { sameEvaluationValue } from "./routing_evaluation.js";

export type RoutingObjectives = { tower_investment_wan?: number | null; length_3d_m: number; crossing_3d_m: number };

/** Filter, sort and corridor focus follow this workspace, not route-object identity. */
export function routingViewScope(resultLoad: number): number {
  return resultLoad;
}

export function routingRouteNumbers(routes: readonly { id: string; number?: number }[], originals: readonly { id: string; original_number: number }[] = []): Record<string, number> {
  const restored = new Map(originals.map((item) => [item.id, item.original_number]));
  return Object.fromEntries(routes.map((route, index) => [route.id, restored.get(route.id) ?? route.number ?? index + 1]));
}
export type TowerType = "straight" | "turn" | "steel_pipe";
export type TowerCost = {
  tower_number: number; terrain: "mountain" | "flat" | null; tower_type: TowerType;
  icing_region?: "south" | "central" | null; icing_region_status?: "inferred" | "needs_review";
  icing_return_period_years?: number | null; icing_map_version?: string | null; icing_thickness_mm?: [number, number] | null;
  icing_cost_multiplier?: number | null; icing_cost_provisional?: boolean;
  iced: boolean | null; turn_deg: number; max_slope_deg: number | null; elevation_m: number | null;
  base_wan: number | null; investment_wan: number | null;
};

export function towerName(cost: TowerCost): string {
  const terrain = cost.terrain === "mountain" ? "山地" : cost.terrain === "flat" ? "平地" : "地形未知";
  const name = cost.tower_type === "steel_pipe" ? "钢管塔" : terrain + (cost.tower_type === "turn" ? "转角塔" : "直线塔");
  return name + (cost.iced ? " · 覆冰" : "");
}

export const TOWER_COST_SCOPE = "杆塔造价估算只计新增杆塔综合塔价，不含导线地线、两端接入点的终端塔或构架、跨越措施、征地拆迁、施工运输及其他费用；线路长度单列，不折算费用。";

export function provisionalBudgetNote(route: RoutingSolution): string {
  if (routeMetricsPending(route)) return "";
  const count = route.tower_costs?.filter(tower => tower.icing_cost_provisional === true).length ?? 0;
  return count ? `（含 ${count} 基覆冰暂估）` : "";
}

export function investmentText(route: RoutingSolution): string {
  if (!("tower_investment_wan" in route.objectives) && "tower_count" in route.objectives) return "未按塔型计价";
  if (routeMetricsPending(route)) return "待评价";
  return finiteNumber(route.objectives.tower_investment_wan)?.toString() ?? "无法计价";
}

export type RoutingSolution = {
  id: string;
  number?: number;
  objectives: RoutingObjectives & { tower_count?: number; bend_sum_rad?: number; building_clearance_deficit_m?: number; existing_line_crossing_count?: number };
  is_feasible: boolean | null;
  is_pareto: boolean;
  pareto_origin?: "historical";
  violations: Record<string, number>;
  points: { x: number; y: number; z: number | null; role: "start" | "tower" | "end"; tower_type_override?: TowerType | null; fixed_checkpoint?: boolean; longitude_deg?: number; latitude_deg?: number }[];
  baseline_points?: RoutingSolution["points"];
  adjustment_point_ids?: string[];
  // Relaxed runs only: this geometry judged by the source task's setbacks. Cleared once towers move.
  original_issues?: RoutingOriginalIssues;
  spans: { highrise_clearance?: { gap_m: number | null; limit_m: number; cluster_id: string | null }; checkpoint_exempt?: boolean; horizontal_m: number | null; length_3d_m: number | null; crossing_3d_m: number | null }[];
  max_turn_deg?: number;
  max_turn_tower?: number | null;
  turns_deg: (number | null)[];
  tower_slopes_deg: (number | null)[];
  tower_costs?: TowerCost[];
  tower_ranges_m?: (number | null)[];
  min_building_clearance_m?: number | null;
  building_clearance?: {
    target_m: number; capped_tower_gaps_m: number[]; nearest_tower: number | null;
    status: "no_towers" | "no_buildings" | "met" | "below_target";
  };
  terrain_refinement?: {
    moved_towers: number;
    max_slope_before_deg: number | null; max_slope_after_deg: number | null;
    mean_range_before_m: number | null; mean_range_after_m: number | null;
    length_3d_m_delta: number; crossing_3d_m_delta: number;
    tower_ranges_before_m: number[]; tower_ranges_after_m: number[]; tower_displacements_m?: number[];
  };
  existing_line_crossing_length_m?: number;
  excluded_favorite_line_id?: string | null;
  existing_line_crossing_count?: number;
  existing_line_crossings?: { x: number; y: number; dataset_id?: string; version?: string; name?: string; record_id?: number }[];
  tortuosity_k?: number | null;
  tortuosity_status?: "ok" | "invalid";
  manual_edit_pending_evaluation?: boolean;
  constraint_review_pending?: boolean;
  evaluation_error?: string;
  violation_details?: RoutingViolationDetail[];
};

export type RoutingViolationDetail = {
  kind: "blocked" | "highrise_clearance" | "parallel_clearance" | "forbidden_crossing" | "span_excess" | "turn_excess" | "tower_overlap" | "outside" | "invalid_dem" | "invalid_geometry" | "self_intersection";
  tower?: number;
  towers?: number[];
  span?: number;
  endpoint?: "start" | "end";
  length_m?: number;
  limit_m?: number;
  angle_deg?: number;
  limit_deg?: number;
  overlap_m?: number;
  gap_m?: number;
  water_gap_m?: number;
  severe?: boolean;
  shortfall_m?: number;
  shortfall_deg?: number;
  blocked_by?: string[];
  cluster_id?: string;
};
export type RoutingReference = {
  route: RoutingSolution;
  locations: number;
  severe_count: number;
} & ({ kind: "near" } | {
  kind: "relocated";
  endpoint: "start" | "end";
  original: { x: number; y: number; longitude_deg: number; latitude_deg: number };
  distance_m: number;
});

export type RoutingRelaxationLevel = { cap_m: number; highrise_clearance_m: number; road_setback_m: number; outcome: string };
export type RoutingRelaxation = {
  original_highrise_clearance_m: number; original_road_setback_m: number; step_m: number;
  cap_m: number | null; highrise_clearance_m?: number; road_setback_m?: number;
  stricter: RoutingRelaxationLevel | null; levels: RoutingRelaxationLevel[];
};
export type RoutingOriginalIssues = { feasible: boolean; locations: number; severe_count: number; details: RoutingViolationDetail[] };

export type RoutingBundle = { relaxation?: RoutingRelaxation; references?: RoutingReference[]; objective_names?: string[]; screened_routes?: RoutingSolution[]; building_clearance_filter_m?: number | null; checkpoint?: { entry: { x: number; y: number; longitude_deg?: number; latitude_deg?: number }; exit: { x: number; y: number; longitude_deg?: number; latitude_deg?: number } }; schema_version: number; problem_type: "routing"; scene_name: string; frame: SceneFrameInfo; data_version?: Record<string, unknown>; routes: RoutingSolution[]; edited?: boolean };

export type RoutingSortKey = keyof RoutingObjectives | "tower_count" | "bend_sum_rad" | "building_clearance_deficit_m" | "tortuosity_k" | "min_building_clearance_m" | "existing_line_crossing_count";
export type RoutingSort = { objective: RoutingSortKey; direction: "ascending" | "descending" };

// Display order is shared by the table and comparison; optimizer objectives stay unchanged.
export const ROUTING_DISPLAY_FIELDS: readonly { key: Exclude<RoutingSortKey, "bend_sum_rad">; label: string }[] = [
  { key: "tortuosity_k", label: "线路曲折系数 K" },
  { key: "tower_investment_wan", label: "杆塔造价估算（万元）" },
  { key: "length_3d_m", label: "线路长度 m" },
  { key: "crossing_3d_m", label: "跨越长度 m" },
];

export function routingEndpointNotice(summary: Record<string, unknown> | null): string {
  if (summary?.stop_reason === "engineering_disconnected") {
    const execution = summary.execution_details as {
      initialization_recovery?: { feasibility_check?: { reason?: string } };
      checkpoint?: { disconnected_segment?: "prefix" | "suffix" };
    } | undefined;
    const segment = execution?.checkpoint?.disconnected_segment;
    const start = segment === "suffix" ? "卡口出口塔" : "起点";
    const end = segment === "prefix" ? "卡口入口塔" : "终点";
    const scope = segment ? `当前卡口与工程约束下，${start}到${end}无法连通。` : "";
    const ending = "全场景检查已确认无法连通，已提前结束选线。";
    switch (execution?.initialization_recovery?.feasibility_check?.reason) {
      case "start_span": return scope + `从${start}出发，第一档无法在规定档距和楼群退距内接到可立塔位置或${end}。` + ending;
      case "end_span": return scope + `到达${end}的最后一档无法同时满足档距、楼群退距和落塔要求。` + ending;
      case "tower_cut": return scope + "两侧可立塔区域之间，找不到同时满足最大档距和楼群退距的直线档段。" + ending;
      case "span_barrier": return scope + `禁跨区或楼群退距带隔开了${start}和${end}。` + ending;
      default: return (scope || "当前工程约束下起终点无法连通。") + "全场景放宽检查仍不连通，已提前结束选线。";
    }
  }
  const checkpoint = (summary?.execution_details as {checkpoint?: {no_route_message?: unknown}} | undefined)?.checkpoint;
  if (typeof checkpoint?.no_route_message === "string") return checkpoint.no_route_message;
  const names = summary?.unreachable_endpoints;
  if (summary?.stop_reason !== "endpoint_unreachable" || !Array.isArray(names)) return "";
  const labels: Record<string, string> = {
    start: "起点",
    checkpoint_entry: "卡口入口塔",
    checkpoint_exit: "卡口出口塔",
    end: "终点",
  };
  const endpoints = (["start", "checkpoint_entry", "checkpoint_exit", "end"] as const).filter(which => names.includes(which));
  const label = endpoints.map(which => labels[which]).join("和");
  return label ? `${label}在最大档距内无可落塔位置。本次选线已完成，线路结果为空。` : "";
}

export function routingOutcomeNotice(summary: Record<string, unknown> | null): string {
  const early = routingEndpointNotice(summary);
  const diagnostics = (summary?.execution_details as { reference_search?: { near_count: number; relocated_count: number } })?.reference_search;
  if (diagnostics && (diagnostics.near_count || diagnostics.relocated_count)) {
    return (early || "本次搜索预算内没有找到可行线路，尚不能判断整个场景无解。") + "可在选线结果中查看参考线。";
  }
  if (early) return early;
  if (!summary || summary.three_mode_status !== "complete") return "";
  if (summary.n_feasible === 0) return "本次搜索预算内没有找到可行线路，尚不能判断整个场景无解。";
  const counts = summary.three_mode_counts as Record<string, unknown> | undefined;
  if (counts?.qualified === 0 && typeof summary.building_clearance_filter_m === "number")
    return `已找到工程可行线路，但没有达到本次 ${summary.building_clearance_filter_m} m 建筑净距筛选条件的方案。`;
  const k = summary.min_display_k;
  if (typeof k === "number" && typeof summary.search_preferred_k === "number" && k > summary.search_preferred_k)
    return `本次找到的代表线路需要绕行，最小曲折系数 K 为 ${k.toFixed(3)}，可在走廊总览调整上限。`;
  return "";
}

export function routingFlowMatchingNotice(summary: Record<string, unknown> | null): string {
  const execution = summary?.execution_details as Record<string, unknown> | undefined;
  const flow = execution?.flow_matching as Record<string, unknown> | undefined;
  if (flow?.mode !== "auto" && flow?.mode !== "on") return "";
  switch (flow.reason) {
    case "manual": return "本次选线策略启用 FM · 手动开启";
    case "length_threshold_met": return "本次选线策略启用 FM · 达到长度阈值";
    case "cluster_conflict": {
      const stats = flow.stats as Record<string, unknown> | undefined;
      const proposed = stats?.fm_zone_candidates;
      const qualified = stats?.fm_zone_qualified;
      const summary = "本次选线策略启用 FM · 局部绕开楼群";
      return typeof proposed === "number" && typeof qualified === "number"
        ? `${summary}，生成 ${proposed} 条，${qualified} 条通过整线复核并成为新候选` : summary;
    }
    case "no_cluster_conflict": return "本次搜索未遇到需要 FM 修复的楼群冲突";
    case "no_supported_cluster_window": return "遇到楼群冲突，未找到适合 FM 修复的局部线路";
    case "below_length_threshold": return "本次沿用原选线策略 · 端点距离低于 FM 阈值";
    case "cuda_required_for_auto": return "本次沿用原选线策略 · 自动模式需要 CUDA";
    case "imagery_unavailable": return "本次沿用原选线策略 · 场景影像不可用";
    default: return "";
  }
}

export function retainedRoutingChoices(bundle: RoutingBundle | null, summary: Record<string, unknown> | null): RoutingSolution[] {
  if (summary?.is_case === true || summary?.algorithm === "routing_workspace" || bundle?.edited) return bundle?.routes ?? [];
  return bundle?.routes.filter((route) => routeMetricsPending(route) || (route.is_pareto && route.is_feasible)) ?? [];
}

export function nextRoutingSort(current: RoutingSort | null, objective: RoutingSortKey): RoutingSort {
  return { objective, direction: current?.objective === objective && current.direction === "ascending" ? "descending" : "ascending" };
}

export function sortRoutingSolutions(routes: readonly RoutingSolution[], sort: RoutingSort | null) {
  const rows = routes.map((route, index) => ({ route, index }));
  if (sort) rows.sort((a, b) => {
    const left = routeRankingValue(a.route, sort.objective);
    const right = routeRankingValue(b.route, sort.objective);
    if (left == null || right == null) return left == null && right == null ? a.index - b.index : left == null ? 1 : -1;
    const difference = left - right;
    return (sort.direction === "ascending" ? difference : -difference) || a.index - b.index;
  });
  return rows;
}

export function routeRankingValue(route: RoutingSolution, key: RoutingSortKey): number | null {
  const value = routingMetricValue(route, key);
  return key === "bend_sum_rad" && value !== null ? value * 180 / Math.PI : value;
}

export function showLineCrossings(routes: readonly RoutingSolution[], lines?: unknown, names?: readonly string[]) {
  if (names?.includes("existing_line_crossing_count") || routes.some(r => r.objectives && "existing_line_crossing_count" in r.objectives)) return true;
  if (Array.isArray(lines)) return lines.length > 0;
  return routes.some(r => r.existing_line_crossing_count !== undefined);
}

export function lineCrossingText(route: RoutingSolution): string {
  if (routeMetricsPending(route)) return "待评价";
  return String(routeRankingValue(route, "existing_line_crossing_count") ?? "未评价");
}

export function buildingClearanceText(route: RoutingSolution): string {
  if (routeMetricsPending(route)) return "待评价";
  if (route.points.length === 2) return "无新增塔";
  if (route.min_building_clearance_m === null) return "无已识别建筑";
  if (route.min_building_clearance_m === undefined) return "未评价";
  return formatFinite(route.min_building_clearance_m, 2);
}

export function parseRoutingResult(text: string | RoutingBundle, sceneName: string, frame: SceneFrameInfo): RoutingBundle {
  const result = typeof text === "string" ? JSON.parse(text) as RoutingBundle : text;
  if (!result || result.problem_type !== "routing" || result.schema_version !== 1 || result.scene_name !== sceneName || !Array.isArray(result.routes)) {
    throw new Error("这份产物不是当前场景的有效选线结果。");
  }
  if (!sameSceneGrid(result.frame, frame)) throw new Error("历史结果的网格已变化，不能套用当前场景坐标。");
  const ids = new Set<string>();
  const numbers = new Set<number>();
  for (const [index, route] of result.routes.entries()) {
    if (!route || typeof route.id !== "string" || !route.id || ids.has(route.id)
      || (typeof route.is_feasible !== "boolean" && !(route.is_feasible === null && route.manual_edit_pending_evaluation === true))
      || typeof route.is_pareto !== "boolean"
      || !Array.isArray(route.points) || route.points.length < 2
      || route.points.some((point) => !point || !Number.isFinite(point.x) || !Number.isFinite(point.y))) throw new Error("线路接点数据无效。");
    ids.add(route.id);
    if (route.number === undefined) route.number = index + 1;
    if (!Number.isSafeInteger(route.number) || route.number < 1 || numbers.has(route.number)) throw new Error("线路显示编号无效或重复。");
    numbers.add(route.number);
    if (route.is_feasible && !route.manual_edit_pending_evaluation && ["tower_investment_wan" in (route.objectives ?? {})
      ? "tower_investment_wan" : "tower_count", "length_3d_m", "crossing_3d_m"].some(
      (key) => !Number.isFinite(route.objectives?.[key as keyof RoutingObjectives]))) throw new Error("可行线路的目标值无效。");
    if (route.is_feasible && !route.manual_edit_pending_evaluation && "bend_sum_rad" in route.objectives && !Number.isFinite(route.objectives.bend_sum_rad)) throw new Error("可行线路的目标值无效。");
    if (route.max_turn_deg !== undefined || route.max_turn_tower !== undefined) {
      const angle = route.max_turn_deg, tower = route.max_turn_tower;
      const count = route.points.length - 2;
      if (typeof angle !== "number" || !Number.isFinite(angle) || angle < 0 || angle > 180
        || (count === 0 ? angle !== 0 || tower !== null : typeof tower !== "number" || !Number.isInteger(tower) || tower < 1 || tower > count)) {
        throw new Error("线路最大转角或塔号无效。");
      }
    }
    const clearance = route.min_building_clearance_m;
    if (clearance != null && (!Number.isFinite(clearance) || clearance < 0 || route.points.length === 2)) {
      throw new Error("线路最小建筑净距无效。");
    }
    const report = route.building_clearance;
    const deficit = route.objectives?.building_clearance_deficit_m;
    if (!route.manual_edit_pending_evaluation && (report !== undefined || deficit !== undefined)) {
      if (!report || (result.building_clearance_filter_m != null
        ? report.target_m !== result.building_clearance_filter_m || deficit !== undefined
        : typeof deficit !== "number" || !Number.isFinite(deficit) || deficit < 0 || deficit > report.target_m)
        || !Number.isFinite(report.target_m) || report.target_m <= 0
        || !Array.isArray(report.capped_tower_gaps_m) || report.capped_tower_gaps_m.length !== route.points.length - 2
        || report.capped_tower_gaps_m.some(v => !Number.isFinite(v) || v < 0 || v > report.target_m)
        || !["no_towers", "no_buildings", "met", "below_target"].includes(report.status)
        || (report.status === "below_target" ? !(Number.isInteger(report.nearest_tower)
          && report.nearest_tower! >= 1 && report.nearest_tower! <= route.points.length - 2) : report.nearest_tower !== null)) {
        throw new Error("线路建筑退距报告无效。");
      }
      const minimum = report.capped_tower_gaps_m.reduce((a, b) => Math.min(a, b), report.target_m);
      if ((report.status === "below_target") !== (minimum < report.target_m)
        || (deficit !== undefined && Math.abs(report.target_m - minimum - deficit) > 1e-8)
        || (report.status === "no_towers") !== (route.points.length === 2)
        || (report.nearest_tower !== null && report.capped_tower_gaps_m[report.nearest_tower - 1] !== minimum)) {
        throw new Error("线路建筑退距与逐塔数据不一致。");
      }
    }
    const terrain = route.terrain_refinement;
    if (terrain !== undefined && (!terrain || !Number.isSafeInteger(terrain.moved_towers)
      || terrain.moved_towers < 0 || terrain.moved_towers > route.points.length - 2
      || ![terrain.tower_ranges_before_m, terrain.tower_ranges_after_m,
        ...(terrain.tower_displacements_m === undefined ? [] : [terrain.tower_displacements_m])].every(values => Array.isArray(values)
        && values.length === route.points.length - 2 && values.every(v => Number.isFinite(v) && v >= 0))
      || (terrain.tower_displacements_m !== undefined && terrain.tower_displacements_m.filter(v => v > 0).length !== terrain.moved_towers)
      || ![terrain.length_3d_m_delta, terrain.crossing_3d_m_delta].every(Number.isFinite)
      || ![terrain.max_slope_before_deg, terrain.max_slope_after_deg, terrain.mean_range_before_m, terrain.mean_range_after_m]
        .every(value => value === null || (Number.isFinite(value) && value >= 0)))) throw new Error("塔基微调报告无效。");
    normalizeOptionalReport(route);
    if (route.tortuosity_status != null && route.tortuosity_status !== "ok" && route.tortuosity_status !== "invalid") {
      throw new Error("线路曲折系数无效。");
    }
    if (route.tortuosity_status === "invalid" && route.tortuosity_k != null) throw new Error("线路曲折系数无效。");
    if (route.tortuosity_status === "ok" && !Number.isFinite(route.tortuosity_k)) throw new Error("线路曲折系数无效。");
    if (route.tortuosity_k != null && !Number.isFinite(route.tortuosity_k)) throw new Error("线路曲折系数无效。");
    if (route.existing_line_crossing_length_m != null && (!Number.isFinite(route.existing_line_crossing_length_m) || route.existing_line_crossing_length_m < 0)) {
      throw new Error("既有线路跨越长度无效。");
    }
    if (route.existing_line_crossing_count != null && (!Number.isSafeInteger(route.existing_line_crossing_count) || route.existing_line_crossing_count < 0)) {
      throw new Error("既有线路交叉次数无效。");
    }
    const count = route.objectives?.existing_line_crossing_count;
    if (!route.manual_edit_pending_evaluation && (count !== undefined || result.objective_names?.includes("existing_line_crossing_count"))
      && (typeof count !== "number" || !Number.isSafeInteger(count) || count < 0 || count !== route.existing_line_crossing_count)) {
      throw new Error("既有线路交叉次数与目标值不一致。");
    }
    if (route.existing_line_crossings != null && (!Array.isArray(route.existing_line_crossings)
      || route.existing_line_crossings.some((point) => !point || !Number.isFinite(point.x) || !Number.isFinite(point.y)))) {
      throw new Error("既有线路交叉位置无效。");
    }
    if (route.spans.some((span) => !span || !optionalFinite(span.horizontal_m) || !optionalFinite(span.length_3d_m) || !optionalFinite(span.crossing_3d_m))
      || !route.turns_deg.every(optionalFinite) || !route.tower_slopes_deg.every(optionalFinite)
      || (route.tower_ranges_m !== undefined && (!Array.isArray(route.tower_ranges_m) || route.tower_ranges_m.length !== route.points.length - 2
        || !route.tower_ranges_m.every(value => value === null || (Number.isFinite(value) && value >= 0))))) {
      throw new Error("线路逐档或塔基报告无效。");
    }
    readViolationDetails(route);
  }
  if (result.references !== undefined) {
    if (!Array.isArray(result.references) || result.routes.length) throw new Error("参考线路与正式结果混合。");
    for (const item of result.references) {
      const route = item?.route;
      if (!route || route.is_pareto !== false || route.manual_edit_pending_evaluation) throw new Error("参考线状态无效。");
      if (item.kind === "relocated") {
        const from = item.original;
        const to = route.points?.at(item.endpoint === "start" ? 0 : -1);
        if (route.is_feasible !== true || route.violation_details?.length || item.locations !== 0 || item.severe_count !== 0
          || !["start", "end"].includes(item.endpoint) || !from || !to || item.distance_m <= 0
          || ![item.distance_m, from.x, from.y, from.longitude_deg, from.latitude_deg, to.longitude_deg, to.latitude_deg].every(Number.isFinite)
          || Math.abs(Math.hypot(to.x - from.x, to.y - from.y) - item.distance_m) > 1e-5) {
          throw new Error("试移参考线的复核状态或位置无效。");
        }
        continue;
      }
      if (item.kind !== "near" || route.is_feasible !== false || !Array.isArray(route.violation_details)
        || !route.violation_details.length || !Number.isSafeInteger(item.locations) || item.locations <= 0
        || route.violation_details.some(d => typeof d?.severe !== "boolean" ||
          (d.blocked_by !== undefined && !Array.isArray(d.blocked_by)))
        || !Number.isSafeInteger(item.severe_count) || item.severe_count < 0 || item.severe_count > item.locations) {
        throw new Error("不可行参考线的状态或冲突位置无效。");
      }
    }
    parseRoutingResult({ ...result, references: undefined, routes: result.references.map(item => item.route) }, sceneName, frame);
  }
  const relax = result.relaxation;
  if (relax !== undefined) {
    const values = [relax?.original_highrise_clearance_m, relax?.original_road_setback_m, relax?.step_m];
    if (!relax || !values.every(v => Number.isFinite(v)) || !Array.isArray(relax.levels)
      || (relax.cap_m === null && (result.routes.length > 0 || relax.stricter !== null))
      || (relax.cap_m !== null && ![relax.cap_m, relax.highrise_clearance_m, relax.road_setback_m].every(v => Number.isFinite(v)))) {
      throw new Error("放宽探索记录无效。");
    }
  }
  return result;
}

function optionalFinite(value: unknown): boolean {
  return value == null || (typeof value === "number" && Number.isFinite(value));
}

function readViolationDetails(route: RoutingSolution) {
  const details = route.violation_details;
  if (details == null) return;
  const towerCount = Math.max(0, route.points.length - 2);
  const spanCount = route.points.length - 1;
  const towerOk = (value: unknown) => Number.isInteger(value) && (value as number) >= 1 && (value as number) <= towerCount;
  const spanOk = (value: unknown) => Number.isInteger(value) && (value as number) >= 1 && (value as number) <= spanCount;
  if (!Array.isArray(details)) throw new Error("线路约束违反明细无效。");
  for (const item of details) {
    if (!item || typeof item !== "object") throw new Error("线路约束违反明细无效。");
    const towers = item.towers;
    const located = item.kind === "invalid_dem"
      ? (item.endpoint == null || item.endpoint === "start" || item.endpoint === "end") && (item.tower == null || towerOk(item.tower)) && (item.endpoint != null || item.tower != null)
      : item.kind === "tower_overlap" ? Array.isArray(towers) && towers.length === 2 && towers.every(towerOk)
      : item.kind === "blocked" || item.kind === "outside" ? towerOk(item.tower)
      : item.kind === "turn_excess" ? towerOk(item.tower) && Number.isFinite(item.angle_deg) && Number.isFinite(item.limit_deg)
      : item.kind === "highrise_clearance" ? spanOk(item.span) && [item.gap_m, item.limit_m].every(Number.isFinite) && typeof item.cluster_id === "string"
      : item.kind === "parallel_clearance" ? spanOk(item.span) && [item.gap_m, item.limit_m, item.angle_deg, item.limit_deg].every(Number.isFinite)
      : item.kind === "span_excess" ? spanOk(item.span) && Number.isFinite(item.length_m) && Number.isFinite(item.limit_m)
      : item.kind === "self_intersection" || ((item.kind === "forbidden_crossing" || item.kind === "invalid_geometry") && spanOk(item.span));
    if (!located) throw new Error("线路约束违反明细无效。");
  }
}

function normalizeOptionalReport(route: RoutingSolution) {
  if (route.spans == null) route.spans = [];
  if (route.turns_deg == null) route.turns_deg = [];
  if (route.tower_slopes_deg == null) route.tower_slopes_deg = [];
  if (!Array.isArray(route.spans) || !Array.isArray(route.turns_deg) || !Array.isArray(route.tower_slopes_deg)) {
    throw new Error("线路逐档或塔基报告无效。");
  }
}

export function routingPointLocation(point: RoutingSolution["points"][number], frame: SiteFrame) {
  const { longitude_deg: lng, latitude_deg: lat } = point;
  if (typeof lng === "number" && Math.abs(lng) <= 180 && typeof lat === "number" && Math.abs(lat) <= 90) return { lng, lat };
  return frame.localToLngLat(point);
}

export function horizontalTortuosity(points: readonly { x: number; y: number }[]): number | null {
  if (points.length < 2 || points.some((point) => !Number.isFinite(point.x) || !Number.isFinite(point.y))) return null;
  let length = 0;
  for (let index = 1; index < points.length; index += 1) {
    length += Math.hypot(points[index].x - points[index - 1].x, points[index].y - points[index - 1].y);
  }
  const straight = Math.hypot(points[points.length - 1].x - points[0].x, points[points.length - 1].y - points[0].y);
  if (!Number.isFinite(length) || !Number.isFinite(straight) || straight <= 0) return null;
  return length / straight;
}

export function routeTortuosity(route: RoutingSolution): { status: "ok" | "invalid"; k: number | null } {
  if (route.tortuosity_status === "invalid") return { status: "invalid", k: null };
  if (route.tortuosity_status === "ok" && Number.isFinite(route.tortuosity_k)) return { status: "ok", k: route.tortuosity_k ?? null };
  const computed = horizontalTortuosity(route.points);
  return computed == null ? { status: "invalid", k: null } : { status: "ok", k: computed };
}

export function finiteNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function formatFinite(value: unknown, digits = 1): string {
  const number = finiteNumber(value);
  return number === null ? "" : number.toFixed(digits);
}

export function maxTurnText(route: RoutingSolution): string {
  if (routeMetricsPending(route)) return "";
  if (route.max_turn_tower == null) return route.max_turn_deg === 0 ? "最大水平转角 0°（无新增塔）" : "";
  return `最大水平转角 ${formatFinite(route.max_turn_deg)}°（第 ${route.max_turn_tower} 基塔）`;
}

export function finiteEntries(values: readonly unknown[]): { index: number; text: string }[] {
  return values.flatMap((value, index) => {
    const text = formatFinite(value);
    return text === "" ? [] : [{ index: index + 1, text }];
  });
}

export const SPAN_COLUMNS = [
  { key: "horizontal_m", label: "水平长度 m" },
  { key: "length_3d_m", label: "线路长度 m" },
  { key: "crossing_3d_m", label: "跨越长度 m" },
] as const;

export function visibleSpanColumns(spans: readonly { horizontal_m?: unknown; length_3d_m?: unknown; crossing_3d_m?: unknown }[]) {
  return SPAN_COLUMNS.filter((column) => spans.some((span) => finiteNumber(span?.[column.key]) !== null));
}

export const ROUTING_SAVE_STATUS = "正在保存方案，请稍候…";
export const ROUTING_REEVALUATE_STATUS = "正在评价并保存方案，请稍候…";

export function routeMetricsPending(route: { manual_edit_pending_evaluation?: boolean; constraint_review_pending?: boolean; evaluation_error?: string }): boolean {
  return route.manual_edit_pending_evaluation === true || route.constraint_review_pending === true || Boolean(route.evaluation_error);
}

function formatMeasure(value: number): string {
  const text = value.toFixed(1);
  return text.endsWith(".0") ? text.slice(0, -2) : text;
}

function sortedNumbers(values: readonly number[]): number[] {
  return [...new Set(values)].sort((left, right) => left - right);
}

function detailNumbers(details: readonly RoutingViolationDetail[], key: "tower" | "span"): number[] {
  return sortedNumbers(details.flatMap((item) => typeof item[key] === "number" ? [item[key]] : []));
}

/** Report rows name towers and spans. Older reports without that list keep the cumulative summary. */
export function routingViolationLines(route: RoutingSolution, task?: Record<string, unknown> | null): string[] {
  if (routeMetricsPending(route) || route.is_feasible !== false) return [];
  const details = route.violation_details;
  if (Array.isArray(details) && details.length > 0) {
    const lines = formatViolationDetails(details, (route.points?.length ?? 0) - 1);
    if (lines.length) return lines;
  }
  return legacyViolationLines(route, task);
}

function formatViolationDetails(details: readonly RoutingViolationDetail[], spanCount: number): string[] {
  const grouped = new Map<RoutingViolationDetail["kind"], RoutingViolationDetail[]>();
  for (const item of details) {
    const rows = grouped.get(item.kind) ?? [];
    rows.push(item);
    grouped.set(item.kind, rows);
  }
  const lines: string[] = [];
  const barred = grouped.get("blocked") ?? [];
  for (const item of barred) {
    if (item.water_gap_m != null && item.limit_m != null) {
      const rounded = formatFinite(item.water_gap_m, 3);
      const gap = Number(rounded) < item.limit_m ? `${rounded} m，低于要求的` : "略低于";
      lines.push(`第${item.tower}基塔的外缘距水体 ${gap} ${item.limit_m} m。`);
    }
  }
  const blocked = detailNumbers(barred.filter(item => item.water_gap_m == null || item.limit_m == null), "tower");
  if (blocked.length) lines.push(`禁止落塔：第${blocked.join("、")}基塔的塔基与不可建区域冲突。`);
  for (const item of grouped.get("parallel_clearance") ?? []) {
    const gap = formatFinite(item.gap_m!, 3);
    const distance = Number(gap) < item.limit_m! ? `水平间距 ${gap} m，小于要求的 ${item.limit_m} m` : `水平间距略低于要求的 ${item.limit_m} m`;
    lines.push(`第${item.span}档与既有线路夹角 ${formatFinite(item.angle_deg!, 2)}°，${distance}。`);
  }
  for (const item of grouped.get("highrise_clearance") ?? []) {
    if (item.gap_m === 0) { lines.push(`第${item.span}档接触已确认高层楼群 ${item.cluster_id}，实测净距 0 m，要求避开楼群并满足 ${item.limit_m} m 退距。`); continue; }
    const distance = formatFinite(item.gap_m!, 3);
    const measured = Number(distance) < item.limit_m! ? `实测 ${distance} m` : "实测略低于要求";
    lines.push(`第${item.span}档距已确认高层楼群 ${item.cluster_id} 退距不足，${measured}，要求 ${item.limit_m} m。`);
  }
  const crossings = detailNumbers(grouped.get("forbidden_crossing") ?? [], "span");
  if (crossings.length === 1 && crossings[0] >= 1 && crossings[0] <= spanCount) {
    const span = crossings[0];
    const from = span === 1 ? "起点" : `${span - 1}号塔`;
    const to = span === spanCount ? "终点" : `${span}号塔`;
    lines.push(`第${span}档（${from}到${to}）的线路触及禁跨区。`);
  } else if (crossings.length) {
    lines.push(`第${crossings.join("、")}档线路触及禁跨区。`);
  }
  for (const item of [...(grouped.get("span_excess") ?? [])].sort((left, right) => (left.span ?? 0) - (right.span ?? 0))) {
    lines.push(`档距超限：第${item.span}档档距${formatMeasure(item.length_m ?? 0)} m，超过上限${formatMeasure(item.limit_m ?? 0)} m。`);
  }
  for (const item of [...(grouped.get("turn_excess") ?? [])].sort((left, right) => (left.tower ?? 0) - (right.tower ?? 0))) {
    lines.push(`转角超限：第${item.tower}基塔转角${formatMeasure(item.angle_deg ?? 0)}°，超过上限${formatMeasure(item.limit_deg ?? 0)}°。`);
  }
  const overlaps = [...(grouped.get("tower_overlap") ?? [])].filter((item) => item.towers?.length === 2)
    .sort((left, right) => (left.towers![0] - right.towers![0]) || (left.towers![1] - right.towers![1]));
  if (overlaps.length) lines.push(`塔基重叠：${overlaps.map((item) => `第${item.towers![0]}基塔与第${item.towers![1]}基塔`).join("、")}的塔基重叠。`);
  const outside = detailNumbers(grouped.get("outside") ?? [], "tower");
  if (outside.length) lines.push(`场景越界：第${outside.join("、")}基塔的塔基超出场景边界。`);
  const dem = grouped.get("invalid_dem") ?? [];
  if (dem.length) {
    const towers = detailNumbers(dem, "tower");
    const places = [
      ...(dem.some((item) => item.endpoint === "start") ? ["起点"] : []),
      ...(towers.length ? [`第${towers.join("、")}基塔`] : []),
      ...(dem.some((item) => item.endpoint === "end") ? ["终点"] : []),
    ];
    lines.push(`高程无效：${places.join("、")}高程数据缺失或无效。`);
  }
  if (grouped.has("self_intersection")) lines.push("卡口线路自身相交或重叠，请检查卡口顺序和塔位。");
  const broken = detailNumbers(grouped.get("invalid_geometry") ?? [], "span");
  if (broken.length) lines.push(`无效几何：第${broken.join("、")}档长度为0。`);
  return lines;
}

function legacyViolationLines(route: RoutingSolution, task?: Record<string, unknown> | null): string[] {
  const lines: string[] = [];
  const maxSpan = Number(task?.max_span_m);
  const locatedSpans = Number.isFinite(maxSpan) ? route.spans?.flatMap((span, index) =>
    span.horizontal_m != null && span.horizontal_m > maxSpan ? [`第${index + 1}档水平档距 ${span.horizontal_m.toFixed(1)} m，超过最大档距 ${maxSpan} m。`] : []) ?? [] : [];
  const maxTurn = Number(task?.max_turn_deg);
  const locatedTurns = Number.isFinite(maxTurn) ? route.turns_deg?.flatMap((turn, index) =>
    turn != null && turn > maxTurn ? [`第${index + 1}个塔位转角 ${turn.toFixed(1)}°，超过最大允许转角 ${maxTurn}°。`] : []) ?? [] : [];
  lines.push(...locatedSpans, ...locatedTurns);
  const violations = route.violations ?? {};
  const summary: Record<string, (value: number) => string> = {
    invalid_geometry: () => "存在无效线路几何或零长度档段。",
    outside_tower_count: (value) => `存在 ${value} 处超出场景范围的塔位。`,
    blocked_tower_count: (value) => `存在 ${value} 处违反禁止落塔条件的塔位。`,
    invalid_dem_count: (value) => `存在 ${value} 处高程数据缺失或无效的塔位。`,
    tower_overlap_m: (value) => `塔基范围重叠累计 ${value.toFixed(1)} m。`,
    span_excess_m: (value) => `档距累计超出 ${value.toFixed(1)} m。`,
    turn_excess_rad: (value) => `转角累计超出 ${(value * 180 / Math.PI).toFixed(1)}°。`,
    forbidden_crossing_count: (value) => `存在 ${value} 处禁止跨越区域冲突。`,
  };
  for (const [key, value] of Object.entries(violations)) {
    if (typeof value !== "number" || value === 0) continue;
    if ((key === "span_excess_m" && locatedSpans.length) || (key === "turn_excess_rad" && locatedTurns.length)) continue;
    lines.push(summary[key]?.(value) ?? `${key}：${value}`);
  }
  return lines;
}

export function violationHighlight(route: RoutingSolution): { towers: number[]; spans: number[]; endpoints: ("start" | "end")[] } {
  const empty = { towers: [] as number[], spans: [] as number[], endpoints: [] as ("start" | "end")[] };
  if (routeMetricsPending(route) || route.is_feasible !== false || !Array.isArray(route.violation_details)) return empty;
  const towers = new Set<number>();
  const spans = new Set<number>();
  const endpoints = new Set<"start" | "end">();
  for (const item of route.violation_details) {
    if (item.kind === "blocked" || item.kind === "outside" || item.kind === "turn_excess") {
      if (typeof item.tower === "number") towers.add(item.tower);
    } else if (item.kind === "invalid_dem") {
      if (item.endpoint === "start" || item.endpoint === "end") endpoints.add(item.endpoint);
      if (typeof item.tower === "number") towers.add(item.tower);
    } else if (item.kind === "tower_overlap") {
      for (const tower of item.towers ?? []) if (typeof tower === "number") towers.add(tower);
    } else if (item.kind === "span_excess" || item.kind === "highrise_clearance" || item.kind === "parallel_clearance" || item.kind === "forbidden_crossing" || item.kind === "invalid_geometry") {
      if (typeof item.span === "number") spans.add(item.span);
    }
  }
  return { towers: [...towers].sort((left, right) => left - right), spans: [...spans].sort((left, right) => left - right), endpoints: [...endpoints] };
}

/** Same sentences as the detail card, joined for one CSV cell. Pending and feasible routes stay blank. */
export function routingViolationSummary(route: RoutingSolution, task?: Record<string, unknown> | null): string {
  return routingViolationLines(route, task).join("；");
}

const LIVE_ROUTING_METRICS = new Set<RoutingSortKey>(["tower_count", "tortuosity_k"]);

/** Tower count and horizontal tortuosity follow the current geometry. Engineering metrics do not survive a pending review. */
export function routingMetricValue(route: RoutingSolution, key: RoutingSortKey): number | null {
  if (routeMetricsPending(route) && !LIVE_ROUTING_METRICS.has(key)) return null;
  if (key === "tortuosity_k") {
    if (routeMetricsPending(route)) return horizontalTortuosity(route.points);
    const tortuosity = routeTortuosity(route);
    return tortuosity.status === "ok" ? tortuosity.k : null;
  }
  if (key === "min_building_clearance_m") return finiteNumber(route.min_building_clearance_m);
  if (key === "existing_line_crossing_count") return finiteNumber(route.objectives?.existing_line_crossing_count ?? route.existing_line_crossing_count);
  return finiteNumber(route.objectives[key]);
}

/** Geometry, report and ranking metrics for one route. Pending engineering values stay empty. */
export function routingCandidateRecord(route: RoutingSolution, originalNumber: number): {
  data: RoutingSolution; geometry: { points: RoutingSolution["points"] }; metrics: Record<string, number | null>;
} {
  const bend = routingMetricValue(route, "bend_sum_rad");
  return {
    data: { ...route, number: originalNumber },
    geometry: { points: route.points.map((point) => ({ ...point })) },
    metrics: {
      ...(route.objectives.tower_count === undefined ? {} : { tower_count: routingMetricValue(route, "tower_count") }),
      tower_investment_wan: routingMetricValue(route, "tower_investment_wan"),
      length_3d_m: routingMetricValue(route, "length_3d_m"),
      ...("bend_sum_rad" in route.objectives ? { bend_sum_rad: bend == null ? null : bend * 180 / Math.PI, bend_sum_rad_raw: bend }
        : { max_turn_deg: routeMetricsPending(route) ? null : route.max_turn_deg ?? null }),
      min_building_clearance_m: routingMetricValue(route, "min_building_clearance_m"),
      ...(route.objectives.building_clearance_deficit_m !== undefined ? { building_clearance_deficit_m: routingMetricValue(route, "building_clearance_deficit_m") } : {}),
      ...(route.existing_line_crossing_count !== undefined || route.objectives.existing_line_crossing_count !== undefined
        ? { existing_line_crossing_count: routingMetricValue(route, "existing_line_crossing_count") } : {}),
      crossing_3d_m: routingMetricValue(route, "crossing_3d_m"),
      tortuosity_k: routingMetricValue(route, "tortuosity_k"),
    },
  };
}

export function routingFilterCaseBlocked(routes: readonly { manual_edit_pending_evaluation?: boolean; constraint_review_pending?: boolean; evaluation_error?: string }[]): boolean {
  return routes.some((route) => routeMetricsPending(route));
}

export type TrustedRouteReview = { jobId: string; routeIds: string[] };

export function rememberRouteReviews(current: readonly TrustedRouteReview[], jobId: string, routeIds: readonly string[]): TrustedRouteReview[] {
  const covered = new Set(routeIds);
  const kept = current.flatMap((item) => {
    const ids = item.routeIds.filter((id) => !covered.has(id));
    return ids.length ? [{ jobId: item.jobId, routeIds: ids }] : [];
  });
  return routeIds.length ? [...kept, { jobId, routeIds: [...routeIds] }] : kept;
}

export function dropRouteReview(current: readonly TrustedRouteReview[], routeId: string): TrustedRouteReview[] {
  return current.flatMap((item) => {
    const routeIds = item.routeIds.filter((id) => id !== routeId);
    return routeIds.length ? [{ jobId: item.jobId, routeIds }] : [];
  });
}

/** Keep the edited line on the map without treating it as a filter pass. */
export function protectDisplayedRoutes(computedIds: readonly string[], input: {
  holding: boolean; selectedId: string | null; retainedIds: readonly string[]; frozenVisibleIds: readonly string[] | null;
}): { ids: string[]; outsideFilter: boolean } {
  if (input.holding) {
    const ids = [...(input.frozenVisibleIds ?? computedIds)];
    if (input.selectedId && !ids.includes(input.selectedId)) ids.push(input.selectedId);
    return { ids, outsideFilter: false };
  }
  const outsideFilter = input.selectedId != null && !input.retainedIds.includes(input.selectedId);
  const ids = [...computedIds];
  if (outsideFilter && input.selectedId && !ids.includes(input.selectedId)) ids.push(input.selectedId);
  return { ids, outsideFilter };
}

export function routingGeometryPending(routes: readonly { manual_edit_pending_evaluation?: boolean; constraint_review_pending?: boolean; evaluation_error?: string }[]): boolean {
  return routes.some((route) => routeMetricsPending(route));
}

export function routingSaveNeedsReevaluation(
  task: Record<string, unknown> | null,
  resultTask: Record<string, unknown> | null,
  resultVersion: { frame_id?: unknown; scene_revision?: unknown } | null | undefined,
  sceneVersion: { frame_id?: unknown; scene_revision?: unknown } | null | undefined,
): boolean {
  return changedFavoriteLines(routingEvaluation(task, sceneVersion), routingEvaluation(resultTask, resultVersion))?.size !== 0;
}

export function routingOrdinarySaveStatus(
  task: Record<string, unknown> | null,
  resultTask: Record<string, unknown> | null,
  resultVersion: { frame_id?: unknown; scene_revision?: unknown } | null | undefined,
  sceneVersion: { frame_id?: unknown; scene_revision?: unknown } | null | undefined,
): string {
  return routingSaveNeedsReevaluation(task, resultTask, resultVersion, sceneVersion) ? ROUTING_REEVALUATE_STATUS : ROUTING_SAVE_STATUS;
}
