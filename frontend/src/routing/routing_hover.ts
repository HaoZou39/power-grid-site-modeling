import type { LocalPoint, SiteFrame } from "../map/site_frame.js";
import type { Map as MapLibreMap } from "maplibre-gl";
import type { RoutingMapState } from "./routing_layer.js";
import { investmentText, provisionalBudgetNote, towerName, lineCrossingText, routeMetricsPending, finiteNumber, formatFinite, routingMetricValue, routingPointLocation, routeTortuosity } from "./routing_result.js";
import type { RoutingSolution } from "./routing_result.js";

type ScreenPoint = { x: number; y: number };
const metric = (label: string, value: unknown, unit: string) => {
  const text = formatFinite(value);
  return text === "" ? "" : `${label} ${text}${unit}`;
};

function pointReadings(point: RoutingSolution["points"][number], frame: SiteFrame) {
  const { lng, lat } = routingPointLocation(point, frame);
  const z = formatFinite(point.z, 2);
  return { longitude: `${lng.toFixed(7)}°`, latitude: `${lat.toFixed(7)}°`, elevation: z ? `${z} m` : null };
}

function pointText(point: ReturnType<typeof pointReadings>, pending: boolean) {
  const elevation = point.elevation ? point.elevation + (pending ? "（上次评价）" : "") : pending ? "待重新评价" : "无高程数据";
  return `经度 ${point.longitude} · 纬度 ${point.latitude}\n地面海拔 ${elevation}`;
}

export function worstTowerRelief(route: RoutingSolution) {
  if (routeMetricsPending(route) || !route.tower_ranges_m) return null;
  let worst: { number: number; rangeM: number } | null = null;
  let partial = false;
  for (const [i, value] of route.tower_ranges_m.entries()) {
    if (value === null) partial = true;
    else if (!worst || value > worst.rangeM) worst = { number: i + 1, rangeM: value };
  }
  return worst ? { ...worst, partial } : null;
}

export function towerReadings(route: RoutingSolution, pointIndex: number, frame: SiteFrame) {
  const point = route.points[pointIndex];
  if (point?.role !== "tower") return null;
  const index = pointIndex - 1;
  const pending = routeMetricsPending(route);
  const relief = pending ? "" : formatFinite(route.tower_ranges_m?.[index], 2);
  const slope = pending ? "" : formatFinite(route.tower_slopes_deg[index], 1);
  const terrain = pending ? undefined : route.terrain_refinement;
  const generation = terrain ? { before: terrain.tower_ranges_before_m[index], after: terrain.tower_ranges_after_m[index],
    displacement: terrain.tower_displacements_m?.[index] ?? (terrain.moved_towers === 0 ? 0 : null) } : null;
  const cost = pending ? undefined : route.tower_costs?.[index];
  return { ...pointReadings(point, frame), cost, name: cost ? `${pointIndex} 号塔 · ${towerName(cost)}` : `塔位 ${pointIndex}`, number: pointIndex, generation, relief: relief ? `${relief} m` : null, slope: slope ? `${slope}°` : null };
}

export function towerEngineeringDetails(route: RoutingSolution, index: number): string[] {
  if (routeMetricsPending(route)) return [];
  const turn = metric("水平转角", route.turns_deg[index], "°");
  const report = route.building_clearance;
  const gap = report?.capped_tower_gaps_m[index];
  const setback = gap === undefined || !report ? "" : report.status === "no_buildings" ? "无已识别建筑" :
    gap >= report.target_m ? `距建筑 ≥ ${report.target_m} m` : metric("距建筑", gap, " m");
  return [turn, setback, ...icingDetails(route.tower_costs?.[index])].filter(Boolean);
}

export function icingDetails(cost: NonNullable<RoutingSolution["tower_costs"]>[number] | undefined): string[] {
  return cost?.icing_region_status ? [
    cost.icing_region_status === "needs_review" ? "冰区待核" : `规划推定冰区：${cost.icing_region === "south" ? "南部" : "中部"}`,
    cost.icing_thickness_mm ? `冰厚 ${cost.icing_thickness_mm.join("–")} mm` : "冰厚待核",
    ...(typeof cost.icing_cost_multiplier === "number" ? [`计价系数 ×${cost.icing_cost_multiplier}${cost.icing_cost_provisional ? "（暂估）" : ""}`] : []),
    `重现期 ${cost.icing_return_period_years} 年`, `图版 ${cost.icing_map_version ?? "待核"}`,
  ] : [];
}

/** When markers overlap, inspect the nearest screen pixel, preferring the selected route on a tie. */
export function routingPointAt(map: MapLibreMap, cursor: ScreenPoint, selectedId: string | null) {
  if (!map.getLayer("routing-points")) return;
  const hits = map.queryRenderedFeatures([[cursor.x - 7, cursor.y - 7], [cursor.x + 7, cursor.y + 7]], { layers: ["routing-points"] });
  if (hits.length <= 1) return hits[0];
  let best = hits[0], distance = Infinity;
  for (const hit of hits) {
    if (hit.geometry.type !== "Point") continue;
    const [lng, lat] = hit.geometry.coordinates;
    const point = map.project([lng, lat]);
    const pixels = Math.round(Math.hypot(point.x - cursor.x, point.y - cursor.y));
    if (pixels < distance || (pixels === distance && hit.properties?.route_id === selectedId && best.properties?.route_id !== selectedId)) {
      best = hit;
      distance = pixels;
    }
  }
  return best;
}

/** Match the closest displayed segment in screen pixels; the report keeps the saved values. */
export function nearestRoutingSpan(route: RoutingSolution, cursor: ScreenPoint, project: (point: LocalPoint) => ScreenPoint): number | null {
  if (route.spans.length !== route.points.length - 1) return null;
  let nearest = -1, distance = Infinity;
  for (let i = 0; i < route.points.length - 1; i += 1) {
    const a = project(route.points[i]), b = project(route.points[i + 1]);
    const dx = b.x - a.x, dy = b.y - a.y, length = dx * dx + dy * dy;
    const t = length ? Math.max(0, Math.min(1, ((cursor.x - a.x) * dx + (cursor.y - a.y) * dy) / length)) : 0;
    const gap = (cursor.x - a.x - t * dx) ** 2 + (cursor.y - a.y - t * dy) ** 2;
    if (gap < distance) { nearest = i; distance = gap; }
  }
  return nearest < 0 ? null : nearest;
}

export function routingHoverText(properties: Record<string, unknown>, state: RoutingMapState, frame: SiteFrame, spanIndex: number | null = null): string | null {
  const route = state.routes.find((item) => item.id === properties.route_id);
  const label = route && state.routeNumbers?.[route.id] ? `线路 ${state.routeNumbers[route.id]}` : "线路";
  const stale = state.resultStale ? "\n线路指标属于修改前的配置" : "";
  if (properties.kind === "route" && route && routeMetricsPending(route)) {
    const k = formatFinite(routingMetricValue(route, "tortuosity_k"), 3) || "不可用";
    return `${label}\n线路曲折系数 K ${k} · 投资预算待评价\n工程指标待重新评价${stale}`;
  }
  if (properties.kind === "route" && route) {
    const o = route.objectives;
    const span = spanIndex !== null ? route.spans[spanIndex] : undefined;
    const spanParts = span ? [metric("水平长度", span.horizontal_m, " m"), metric("线路长度", span.length_3d_m, " m"), metric("跨越长度", span.crossing_3d_m, " m")].filter(Boolean) : [];
    const detail = spanParts.length ? `\n第 ${spanIndex! + 1} 档：${spanParts.join("，")}` : "";
    const tortuosity = routeTortuosity(route);
    const objectives = [
      `线路曲折系数 K ${tortuosity.status === "ok" && tortuosity.k !== null ? formatFinite(tortuosity.k, 3) : "不可用"}`,
      `投资预算（万元） ${investmentText(route)}${provisionalBudgetNote(route)}`,
      metric("线路长度", o.length_3d_m, " m") || "线路长度不可用",
      metric("跨越长度", o.crossing_3d_m, " m") || "跨越长度不可用",
      ...(o.building_clearance_deficit_m === undefined ? [] : [metric("建筑退距缺口", o.building_clearance_deficit_m, " m")]),
    ];
    const { existing_line_crossing_length_m: existingLength, existing_line_crossing_count: existingCount } = route;
    const existing = state.existingLines?.length || existingLength || existingCount
      ? [metric("既有线路影响带", existingLength, " m"), existingCount == null ? `既有线路平面交叉 ${lineCrossingText(route)}` : `既有线路平面交叉 ${existingCount} 次`]
        .filter(Boolean).join(" · ")
      : "";
    return `${label}${route.is_feasible ? "" : " · 不可行"}\n${objectives[0]} · ${objectives[1]}\n${objectives.slice(2).filter(Boolean).join(" · ")}${existing ? `\n${existing}` : ""}${detail}${stale}`;
  }
  if (properties.kind === "endpoint" && (properties.endpoint === "start" || properties.endpoint === "end")) {
    const point = state[properties.endpoint];
    if (!point) return null;
    const owner = route ?? state.routes.find((item) => item.id === state.selectedId);
    const saved = owner?.points.at(properties.endpoint === "start" ? 0 : -1);
    const title = `${properties.endpoint === "start" ? "起点" : "终点"}（当前接入点）`;
    if (owner && saved && Math.hypot(saved.x - point.x, saved.y - point.y) <= 1e-5) {
      return `${title}\n${pointText(pointReadings(saved, frame), routeMetricsPending(owner))}`;
    }
    const location = frame.localToLngLat(point);
    return `${title}\n经度 ${location.lng.toFixed(7)}° · 纬度 ${location.lat.toFixed(7)}°`;
  }
  if (properties.kind === "checkpoint" && (properties.checkpoint_role === "entry" || properties.checkpoint_role === "exit")) {
    const point = state.checkpoint?.[properties.checkpoint_role];
    if (!point) return null;
    const title = properties.checkpoint_role === "entry" ? "卡口入口塔（固定塔位）" : "卡口出口塔（固定塔位）";
    const location = frame.localToLngLat(point);
    return `${title}\n经度 ${location.lng.toFixed(7)}° · 纬度 ${location.lat.toFixed(7)}°\n豁免落塔与卡口档常规约束`;
  }
  if (properties.kind !== "tower" || !route || typeof properties.point_index !== "number") return null;
  const tower = towerReadings(route, properties.point_index, frame);
  if (!tower) return null;
  const fixedNote = route.points[properties.point_index]?.fixed_checkpoint ? "\n卡口固定塔（豁免落塔/档段常规约束）" : "";
  const pending = routeMetricsPending(route);
  const detail = `${label} · ${tower.name}\n${pointText(tower, pending)}${fixedNote}`;
  if (pending) return `${detail}\n工程指标待重新评价`;
  return `${detail}\n塔基高差 ${tower.relief ?? "—"} · 最大坡度 ${tower.slope ?? "—"}${stale}`;
}
