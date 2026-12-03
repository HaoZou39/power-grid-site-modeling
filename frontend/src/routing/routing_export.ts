import type { RoutingBundle } from "./routing_result.js";
import { routingRouteNumbers } from "./routing_result.js";

/** Preserve the saved geometry and task alongside the reported objectives. */
export function routingJson(bundle: RoutingBundle, task: Record<string, unknown>): string {
  const numbers = routingRouteNumbers(bundle.routes);
  return JSON.stringify({ ...bundle, routes: bundle.routes.map((route) => ({ number: numbers[route.id], ...route })), task }, null, 2);
}

export function routingCsv(bundle: RoutingBundle): string {
  const legacy = bundle.routes.some(route => route.objectives && "bend_sum_rad" in route.objectives);
  const building = bundle.routes.some(route => route.building_clearance);
  const rows: unknown[][] = [["线路编号", "可行性", "Pareto", "新增塔数", "三维长度(m)", ...(legacy ? ["水平曲折(°)"] : ["最大单塔转角(°)", "最大转角塔号"]), "跨越长度(m)", ...(building ? ["期望建筑退距(m)", "最大退距缺口(m)", "退距状态", "最近塔号"] : []), "线路点(局部米坐标JSON)"]];
  const numbers = routingRouteNumbers(bundle.routes);
  for (const route of bundle.routes) {
    rows.push([numbers[route.id], route.is_feasible ? "可行" : "不可行", route.is_pareto ? "是" : "否",
      route.objectives?.tower_count ?? "", route.objectives?.length_3d_m ?? "",
      ...(legacy ? [typeof route.objectives?.bend_sum_rad === "number" ? route.objectives.bend_sum_rad * 180 / Math.PI : ""]
        : [route.max_turn_deg ?? "", route.max_turn_tower ?? ""]),
      route.objectives?.crossing_3d_m ?? "", ...(building ? [route.building_clearance?.target_m ?? "", route.objectives?.building_clearance_deficit_m ?? "",
        route.building_clearance?.status ?? "", route.building_clearance?.nearest_tower ?? ""] : []), JSON.stringify(route.points)]);
  }
  return "\ufeff" + rows.map((row) => row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(",")).join("\r\n") + "\r\n";
}
