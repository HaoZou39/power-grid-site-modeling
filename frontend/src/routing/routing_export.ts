import { siteFrameFromInfo } from "../map/site_frame.js";
import type { SceneFrameInfo } from "../map/site_frame.js";
import type { RoutingBundle, RoutingSolution } from "./routing_result.js";
import { routeMetricsPending, routingRouteNumbers } from "./routing_result.js";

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
      points: route.points.map((point) => geographicPoint(frame, point)),
      evaluation_state: routeMetricsPending(route) ? "pending" : "evaluated",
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

export function routingCsv(bundle: RoutingBundle): string {
  const frame = routingExportFrame(bundle?.frame);
  const rows: unknown[][] = [["线路编号", "可行性", "Pareto", "新增塔数", "三维长度(m)", "水平曲折(°)", "跨越长度(m)", "线路点(CGCS2000经纬度JSON)"]];
  const numbers = routingRouteNumbers(bundle.routes);
  for (const route of bundle.routes) {
    const pending = routeMetricsPending(route);
    rows.push([numbers[route.id], pending ? "待评价" : route.is_feasible ? "可行" : "不可行", pending ? "待评价" : route.is_pareto ? "是" : "否",
      route.objectives?.tower_count ?? "", pending ? "待评价" : route.objectives?.length_3d_m ?? "",
      pending ? "待评价" : Number.isFinite(route.objectives?.bend_sum_rad) ? route.objectives.bend_sum_rad * 180 / Math.PI : "",
      pending ? "待评价" : route.objectives?.crossing_3d_m ?? "",
      JSON.stringify(route.points.map((point) => geographicPoint(frame, point)))]);
  }
  return "\ufeff" + rows.map((row) => row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(",")).join("\r\n") + "\r\n";
}
