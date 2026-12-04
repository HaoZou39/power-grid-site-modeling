import { siteFrameFromInfo } from "../map/site_frame.js";
import type { SceneFrameInfo } from "../map/site_frame.js";
import type { RoutingBundle, RoutingSolution } from "./routing_result.js";
import { lineCrossingText, routeMetricsPending, routingRouteNumbers, routingViolationSummary, showLineCrossings } from "./routing_result.js";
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

/** Exported line points use the result frame. Stored routes keep local metres. */
export function routingJson(bundle: RoutingBundle, task: Record<string, unknown>): string {
  const frame = routingExportFrame(bundle?.frame);
  const numbers = routingRouteNumbers(bundle.routes);
  return JSON.stringify({
    ...bundle,
    geographic_crs: GEOGRAPHIC_CRS,
    routes: bundle.routes.map((route) => ({
      number: numbers[route.id],
      ...route,
      is_pareto: false,
      pareto_origin: "historical",
      points: route.points.map((point) => geographicPoint(frame, point)),
      evaluation_state: routeMetricsPending(route) ? "pending" : route.is_feasible ? "feasible" : "infeasible",
    })),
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

function geographicPoint(frame: ReturnType<typeof siteFrameFromInfo>, point: RoutingSolution["points"][number]) {
  const { lng, lat } = frame.localToLngLat({ x: point.x, y: point.y });
  return { longitude_deg: Number(lng.toFixed(6)), latitude_deg: Number(lat.toFixed(6)), z: point.z, role: point.role };
}

export function routingCsv(bundle: RoutingBundle, task?: Record<string, unknown>): string {
  const frame = routingExportFrame(bundle?.frame);
  const legacy = bundle.routes.some(route => route.objectives && "bend_sum_rad" in route.objectives);
  const crossings = showLineCrossings(bundle.routes, task?.existing_power_lines, bundle.objective_names);
  const fourth = bundle.routes.some(route => "building_clearance_deficit_m" in route.objectives);
  const building = fourth || bundle.building_clearance_filter_m != null || bundle.routes.some(route => route.building_clearance);
  const rows: unknown[][] = [["线路编号", "可行性", "绕行系数 K", "不可行原因", "新增塔数", "三维长度(m)", ...(legacy ? ["转角总和(°)"] : ["最大单塔转角(°)", "最大转角塔号"]), "跨越长度(m)", ...(building ? [fourth ? "期望建筑退距(m)" : "筛选建筑净距(m)", ...(fourth ? ["最大退距缺口(m)"] : []), "退距状态", "最近塔号"] : []), ...(crossings ? ["既有线路交叉次数"] : []), "最小建筑净距(m)", "线路点(CGCS2000经纬度JSON)"]];
  const numbers = routingRouteNumbers(bundle.routes);
  for (const route of bundle.routes) {
    const pending = routeMetricsPending(route);
    const tortuosity = !pending && route.tortuosity_status === "ok" && typeof route.tortuosity_k === "number" ? route.tortuosity_k : "";
    rows.push([numbers[route.id], pending ? "待评价" : route.is_feasible ? "可行" : "不可行", tortuosity, routingViolationSummary(route),
      route.objectives?.tower_count ?? "", pending ? "待评价" : route.objectives?.length_3d_m ?? "",
      ...(legacy ? [pending ? "待评价" : typeof route.objectives?.bend_sum_rad === "number" ? route.objectives.bend_sum_rad * 180 / Math.PI : ""]
        : [pending ? "待评价" : route.max_turn_deg ?? "", pending ? "待评价" : route.max_turn_tower ?? ""]),
      pending ? "待评价" : route.objectives?.crossing_3d_m ?? "", ...(building ? [pending ? "待评价" : route.building_clearance?.target_m ?? "", ...(fourth ? [pending ? "待评价" : route.objectives?.building_clearance_deficit_m ?? ""] : []),
        pending ? "待评价" : route.building_clearance?.status ?? "", pending ? "待评价" : route.building_clearance?.nearest_tower ?? ""] : []),
      ...(crossings ? [lineCrossingText(route)] : []), pending ? "待评价" : route.min_building_clearance_m ?? "", JSON.stringify(route.points.map((point) => geographicPoint(frame, point)))]);
  }
  return "\ufeff" + rows.map((row) => row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(",")).join("\r\n") + "\r\n";
}
