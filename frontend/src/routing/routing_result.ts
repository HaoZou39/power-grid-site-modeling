import type { SceneFrameInfo } from "../map/site_frame.js";
import { sameSceneGrid } from "../map/site_frame.js";

export type RoutingObjectives = { tower_count: number; length_3d_m: number; bend_sum_rad: number; crossing_3d_m: number };

/** Filter, sort and corridor focus follow this workspace, not route-object identity. */
export function routingViewScope(resultLoad: number): number {
  return resultLoad;
}

export function routingRouteNumbers(routes: readonly { id: string; number?: number }[], originals: readonly { id: string; original_number: number }[] = []): Record<string, number> {
  const restored = new Map(originals.map((item) => [item.id, item.original_number]));
  return Object.fromEntries(routes.map((route, index) => [route.id, restored.get(route.id) ?? route.number ?? index + 1]));
}
export type RoutingSolution = {
  id: string;
  number?: number;
  objectives: RoutingObjectives;
  is_feasible: boolean;
  is_pareto: boolean;
  violations: Record<string, number>;
  points: { x: number; y: number; z: number | null; role: "start" | "tower" | "end" }[];
  spans: { horizontal_m: number | null; length_3d_m: number | null; crossing_3d_m: number | null }[];
  turns_deg: (number | null)[];
  tower_slopes_deg: (number | null)[];
  existing_line_crossing_length_m?: number;
  existing_line_crossing_count?: number;
  existing_line_crossings?: { x: number; y: number }[];
  tortuosity_k?: number | null;
  tortuosity_status?: "ok" | "invalid";
  manual_edit_pending_evaluation?: boolean;
  constraint_review_pending?: boolean;
  evaluation_error?: string;
};
export type RoutingBundle = { schema_version: number; problem_type: "routing"; scene_name: string; frame: SceneFrameInfo; data_version?: Record<string, unknown>; routes: RoutingSolution[] };

export type RoutingSortKey = keyof RoutingObjectives | "tortuosity_k";
export type RoutingSort = { objective: RoutingSortKey; direction: "ascending" | "descending" };

// Display order is shared by the table and comparison; optimizer objectives stay unchanged.
export const ROUTING_DISPLAY_FIELDS: readonly { key: Exclude<RoutingSortKey, "bend_sum_rad">; label: string }[] = [
  { key: "tortuosity_k", label: "绕行系数 K" },
  { key: "tower_count", label: "新增塔位" },
  { key: "length_3d_m", label: "线路长度 m" },
  { key: "crossing_3d_m", label: "跨越长度 m" },
];

export function routingEndpointNotice(summary: Record<string, unknown> | null): string {
  const names = summary?.unreachable_endpoints;
  if (summary?.stop_reason !== "endpoint_unreachable" || !Array.isArray(names)) return "";
  const endpoints = (["start", "end"] as const).filter(which => names.includes(which));
  const label = endpoints.map(which => which === "start" ? "起点" : "终点").join("和");
  return label ? `${label}在最大档距内无可落塔位置。本次选线已完成，线路结果为空。` : "";
}

export function routingFlowMatchingNotice(summary: Record<string, unknown> | null): string {
  const execution = summary?.execution_details as Record<string, unknown> | undefined;
  const flow = execution?.flow_matching as Record<string, unknown> | undefined;
  if (flow?.mode !== "auto" && flow?.mode !== "on") return "";
  switch (flow.reason) {
    case "manual": return "本次选线策略启用 FM · 手动开启";
    case "length_threshold_met": return "本次选线策略启用 FM · 达到长度阈值";
    case "below_length_threshold": return "本次沿用原选线策略 · 端点距离低于 FM 阈值";
    case "cuda_required_for_auto": return "本次沿用原选线策略 · 自动模式需要 CUDA";
    case "imagery_unavailable": return "本次沿用原选线策略 · 场景影像不可用";
    default: return "";
  }
}

export function retainedRoutingChoices(bundle: RoutingBundle | null, summary: Record<string, unknown> | null): RoutingSolution[] {
  if (summary?.is_case === true || summary?.algorithm === "routing_workspace") return bundle?.routes ?? [];
  return bundle?.routes.filter((route) => route.is_pareto && route.is_feasible) ?? [];
}

export function nextRoutingSort(current: RoutingSort | null, objective: RoutingSortKey): RoutingSort {
  return { objective, direction: current?.objective === objective && current.direction === "ascending" ? "descending" : "ascending" };
}

export function sortRoutingSolutions(routes: readonly RoutingSolution[], sort: RoutingSort | null) {
  const rows = routes.map((route, index) => ({ route, index }));
  if (sort) rows.sort((a, b) => {
    const left = sortValue(a.route, sort.objective);
    const right = sortValue(b.route, sort.objective);
    if (left == null || right == null) return left == null && right == null ? a.index - b.index : left == null ? 1 : -1;
    const difference = left - right;
    return (sort.direction === "ascending" ? difference : -difference) || a.index - b.index;
  });
  return rows;
}

function sortValue(route: RoutingSolution, key: RoutingSortKey): number | null {
  return routingMetricValue(route, key);
}

export function parseRoutingResult(text: string, sceneName: string, frame: SceneFrameInfo): RoutingBundle {
  const result = JSON.parse(text) as RoutingBundle;
  if (!result || result.problem_type !== "routing" || result.schema_version !== 1 || result.scene_name !== sceneName || !Array.isArray(result.routes)) {
    throw new Error("这份产物不是当前场景的有效选线结果。");
  }
  if (!sameSceneGrid(result.frame, frame)) throw new Error("历史结果的网格已变化，不能套用当前场景坐标。");
  const ids = new Set<string>();
  const numbers = new Set<number>();
  for (const route of result.routes) {
    if (!route || typeof route.id !== "string" || !route.id || ids.has(route.id)
      || typeof route.is_feasible !== "boolean" || typeof route.is_pareto !== "boolean"
      || !Array.isArray(route.points) || route.points.length < 2
      || route.points.some((point) => !point || !Number.isFinite(point.x) || !Number.isFinite(point.y))) throw new Error("线路接点数据无效。");
    ids.add(route.id);
    if (route.number !== undefined) {
      if (!Number.isSafeInteger(route.number) || route.number < 1 || numbers.has(route.number)) throw new Error("线路显示编号无效或重复。");
      numbers.add(route.number);
    }
    if (route.is_feasible && ["tower_count", "length_3d_m", "bend_sum_rad", "crossing_3d_m"].some(
      (key) => !Number.isFinite(route.objectives?.[key as keyof RoutingObjectives]))) throw new Error("可行线路的目标值无效。");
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
    if (route.existing_line_crossings != null && (!Array.isArray(route.existing_line_crossings)
      || route.existing_line_crossings.some((point) => !point || !Number.isFinite(point.x) || !Number.isFinite(point.y)))) {
      throw new Error("既有线路交叉位置无效。");
    }
    if (route.spans.some((span) => !span || !optionalFinite(span.horizontal_m) || !optionalFinite(span.length_3d_m) || !optionalFinite(span.crossing_3d_m))
      || !route.turns_deg.every(optionalFinite) || !route.tower_slopes_deg.every(optionalFinite)) {
      throw new Error("线路逐档或塔基报告无效。");
    }
  }
  return result;
}

function optionalFinite(value: unknown): boolean {
  return value == null || (typeof value === "number" && Number.isFinite(value));
}

function normalizeOptionalReport(route: RoutingSolution) {
  if (route.spans == null) route.spans = [];
  if (route.turns_deg == null) route.turns_deg = [];
  if (route.tower_slopes_deg == null) route.tower_slopes_deg = [];
  if (!Array.isArray(route.spans) || !Array.isArray(route.turns_deg) || !Array.isArray(route.tower_slopes_deg)) {
    throw new Error("线路逐档或塔基报告无效。");
  }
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

const ROUTING_EVALUATION_FIELDS = ["scene_name", "start", "end", "max_span_m", "tower_radius_m", "max_turn_deg",
  "road_setback_m", "highway_setback_m", "no_tower_zones", "no_cross_zones", "existing_power_lines",
  "existing_line_crossing_buffer_m"] as const;

function canonicalSaveValue(value: unknown): unknown {
  if (typeof value === "number") return Object.is(value, -0) ? 0 : Math.round(value * 1e9) / 1e9;
  if (Array.isArray(value)) return value.map(canonicalSaveValue);
  if (value && typeof value === "object") {
    const record = value as Record<string, unknown>;
    return Object.fromEntries(Object.keys(record).sort().map((key) => [key, canonicalSaveValue(record[key])]));
  }
  return value;
}

export function routeMetricsPending(route: { manual_edit_pending_evaluation?: boolean; constraint_review_pending?: boolean; evaluation_error?: string }): boolean {
  return route.manual_edit_pending_evaluation === true || route.constraint_review_pending === true || Boolean(route.evaluation_error);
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
  const value = route.objectives[key];
  return Number.isFinite(value) ? value : null;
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
      tower_count: routingMetricValue(route, "tower_count"),
      length_3d_m: routingMetricValue(route, "length_3d_m"),
      bend_sum_rad: bend == null ? null : bend * 180 / Math.PI,
      bend_sum_rad_raw: bend,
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

/** Search settings such as population, generations, threads and devices are ignored here. */
export function routingSaveNeedsReevaluation(
  task: Record<string, unknown> | null,
  resultTask: Record<string, unknown> | null,
  resultVersion: { frame_id?: unknown; scene_revision?: unknown } | null | undefined,
  sceneVersion: { frame_id?: unknown; scene_revision?: unknown } | null | undefined,
): boolean {
  if (!task || !resultTask) return true;
  const resultRevision = resultVersion?.scene_revision;
  const resultFrame = resultVersion?.frame_id;
  const sceneRevision = sceneVersion?.scene_revision;
  const sceneFrame = sceneVersion?.frame_id;
  if (typeof resultRevision !== "string" || !resultRevision || typeof resultFrame !== "string" || !resultFrame) return true;
  if (typeof sceneRevision !== "string" || !sceneRevision || typeof sceneFrame !== "string" || !sceneFrame) return true;
  if (resultRevision !== sceneRevision || resultFrame !== sceneFrame) return true;
  return ROUTING_EVALUATION_FIELDS.some((key) => JSON.stringify(canonicalSaveValue(task[key])) !== JSON.stringify(canonicalSaveValue(resultTask[key])));
}

export function routingOrdinarySaveStatus(
  task: Record<string, unknown> | null,
  resultTask: Record<string, unknown> | null,
  resultVersion: { frame_id?: unknown; scene_revision?: unknown } | null | undefined,
  sceneVersion: { frame_id?: unknown; scene_revision?: unknown } | null | undefined,
): string {
  return routingSaveNeedsReevaluation(task, resultTask, resultVersion, sceneVersion) ? ROUTING_REEVALUATE_STATUS : ROUTING_SAVE_STATUS;
}
