import { siteFrameFromInfo } from "../map/site_frame.js";
import type { SceneFrameInfo } from "../map/site_frame.js";
import type { RoutingBundle, RoutingSolution } from "./routing_result.js";
import { investmentText, towerName, buildingClearanceText, formatFinite, lineCrossingText, routeMetricsPending, routingMetricValue, routingPointLocation, routingRouteNumbers, routingViolationSummary, showLineCrossings } from "./routing_result.js";
import { restoreCorridorMembership } from "./corridor_groups.js";
import { corridorColor } from "./corridor_colors.js";
import type { RoutingCorridorView } from "./routing_layer.js";

export function routingExportCorridors(grouping: unknown, candidates: readonly RoutingSolution[], retained: readonly RoutingSolution[]): RoutingCorridorView | null {
  const snapshot = restoreCorridorMembership(grouping, candidates);
  if (!snapshot) return null;
  const byId = new Map(retained.map(route => [route.id, route]));
  return {
    // Keep the original group indices even when a group has no retained routes.
    bands: snapshot.groups.map((group, index) => ({ id: group.id, color: corridorColor(index),
      routes: group.member_route_ids.flatMap(id => byId.has(id) ? [byId.get(id)!] : []) })),
    paddingM: 0, focusedGroupId: "export", showTowerDensity: false,
  };
}

const GEOGRAPHIC_CRS = "EPSG:4490 CGCS2000 (WGS84 values used without datum shift)";

/** Geographic export uses the archived position, with result-frame projection for legacy points. */
export function routingJson(bundle: RoutingBundle, task: Record<string, unknown>): string {
  const frame = routingExportFrame(bundle?.frame);
  const numbers = routingRouteNumbers(bundle.routes);
  return JSON.stringify({
    ...bundle,
    geographic_crs: GEOGRAPHIC_CRS,
    routes: bundle.routes.map((route) => {
      const k = routingMetricValue(route, "tortuosity_k");
      return { ...route, number: numbers[route.id], tortuosity_k: k, tortuosity_status: k === null ? "invalid" : "ok",
        is_pareto: false, pareto_origin: "historical",
        points: route.points.map((point) => geographicPoint(frame, point)),
        evaluation_state: routeMetricsPending(route) ? "pending" : route.is_feasible ? "feasible" : "infeasible" };
    }),
    task,
  }, null, 2);
}

function routingExportFrame(frame: SceneFrameInfo | null | undefined) {
  if (!frame?.crs || !Array.isArray(frame.transform) || frame.transform.length !== 6) {
    throw new Error("无法导出地理坐标：线路结果缺少合法的 CRS 或 transform。");
  }
  try {
    return siteFrameFromInfo(frame);
  } catch (reason) {
    const detail = reason instanceof Error ? reason.message : "线路结果的坐标网格无效。";
    throw new Error(`无法导出地理坐标：${detail}`);
  }
}

const CSV_ROLE = { start: "起点", tower: "塔位", end: "终点" } as const;

function geographicPoint(frame: ReturnType<typeof siteFrameFromInfo>, point: RoutingSolution["points"][number]) {
  const { lng, lat } = routingPointLocation(point, frame);
  return { longitude_deg: Number(lng.toFixed(6)), latitude_deg: Number(lat.toFixed(6)), z: point.z, role: point.role, ...(point.tower_type_override ? { tower_type_override: point.tower_type_override } : {}), ...(point.fixed_checkpoint ? { fixed_checkpoint: true } : {}) };
}

function csvGeographicPoint(frame: ReturnType<typeof siteFrameFromInfo>, point: RoutingSolution["points"][number]) {
  const { lng, lat } = routingPointLocation(point, frame);
  const elevation = typeof point.z === "number" && Number.isFinite(point.z) ? Number(point.z.toFixed(2)) : null;
  return { 经度: Number(lng.toFixed(6)), 纬度: Number(lat.toFixed(6)), 高程: elevation, 类型: CSV_ROLE[point.role] ?? point.role, ...(point.fixed_checkpoint ? { 卡口固定塔: true } : {}) };
}

function reviewedMeasure(pending: boolean, value: unknown, digits: number): string {
  return pending ? "待评价" : formatFinite(value, digits);
}

export function routingCsv(bundle: RoutingBundle, task?: Record<string, unknown>): string {
  const frame = routingExportFrame(bundle?.frame);
  const crossings = showLineCrossings(bundle.routes, task?.existing_power_lines, bundle.objective_names);
  const deficit = bundle.routes.some((route) => route.objectives && "building_clearance_deficit_m" in route.objectives);
  const engineering = task?.engineering_rules_version === 1;
  const rows: unknown[][] = [["线路编号", ...(engineering ? ["工程规则版本", "电压等级(kV)", "楼群退距(m)", "并行退距(m)", "覆冰重现期(年)", "边导线净距", "逐档楼群净距(JSON)"] : []), "可行性", "杆塔造价估算（万元，仅新增杆塔，不含导线、终端塔、跨越、征地及其他费用）", "线路三维长度(m)", "线路曲折系数 K", "最大水平转角(°)", "跨越长度(m)", "最小建筑净距(m)", ...(deficit ? ["建筑退距缺口(m)"] : []), ...(crossings ? ["既有线路交叉次数"] : []), "不可行原因", "线路点(CGCS2000经纬度JSON)"]];
  const numbers = routingRouteNumbers(bundle.routes);
  for (const route of bundle.routes) {
    const pending = routeMetricsPending(route);
    const tortuosity = routingMetricValue(route, "tortuosity_k");
    rows.push([
      numbers[route.id], ...(engineering ? [1, task.voltage_kv, task.highrise_clearance_m, task.parallel_line_clearance_m, task.icing_return_period_years, "待核", pending ? "待评价" : JSON.stringify(route.spans.map(span => span.highrise_clearance ?? null))] : []), pending ? "待评价" : route.is_feasible ? "可行" : "不可行",
      investmentText(route),
      reviewedMeasure(pending, route.objectives?.length_3d_m, 2),
      tortuosity == null ? "" : tortuosity.toFixed(3),
      reviewedMeasure(pending, route.max_turn_deg, 2),
      reviewedMeasure(pending, route.objectives?.crossing_3d_m, 2),
      buildingClearanceText(route),
      ...(deficit ? [reviewedMeasure(pending, route.objectives?.building_clearance_deficit_m, 2)] : []),
      ...(crossings ? [lineCrossingText(route)] : []),
      routingViolationSummary(route, task),
      JSON.stringify(route.points.map((point, i) => {
        const cost = !pending && point.role === "tower" ? route.tower_costs?.[i - 1] : null;
        return { ...csvGeographicPoint(frame, point), ...(cost ? {
          塔号: cost.tower_number, 塔型: towerName(cost), ...(typeof cost.icing_cost_multiplier === "number" ? {覆冰计价系数: cost.icing_cost_multiplier, 冰厚待核暂估: Boolean(cost.icing_cost_provisional)} : {}), 判型方式: point.tower_type_override ? "人工指定" : "自动判定", ...(engineering ? { 规划冰区: cost.icing_region ?? null, 分区状态: cost.icing_region_status ?? null, "冰厚档(mm)": cost.icing_thickness_mm ?? null, 重现期: cost.icing_return_period_years ?? null, 图版: cost.icing_map_version ?? null } : { 覆冰: cost.iced }), "水平转角（°）": cost.turn_deg,
          "最大坡度（°）": cost.max_slope_deg, "地面海拔（m）": cost.elevation_m, "基础单价（万元/基）": cost.base_wan, "计入造价（万元）": cost.investment_wan,
        } : {}) };
      })),
    ]);
  }
  return "\ufeff" + rows.map((row) => row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(",")).join("\r\n") + "\r\n";
}
