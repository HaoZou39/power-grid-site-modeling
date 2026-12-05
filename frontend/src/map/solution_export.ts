import { NOT_PROVIDED } from "../solution_record.js";
import type { ParetoChoice } from "./decision_run.js";
import { STALE } from "./decision_run.js";
import { siteFrameFromInfo } from "./site_frame.js";
import {requireSolutionContext} from "./solution_context.js";
import type {SolutionContext} from "./solution_context.js";

// WGS84 from the EPSG:3857 grid is used as CGCS2000 directly: the datums differ by
// centimeters to decimeters, far below the 10 m DEM and OSM road accuracy.
const GEOGRAPHIC_CRS = "EPSG:4490 CGCS2000 (WGS84 values used without datum shift)";

type ExportedSolution = {
  solution_id: string;
  x_m: number;
  y_m: number;
  longitude_deg: number;
  latitude_deg: number;
  theta_rad: number;
  azimuth_deg: number;
  dem_soft: number | null;
  road_distance_m: number | null;
  demand_distance_m: number | null;
  road_haul_m: number | null;
  offroad_haul_m: number | null;
  haul_rise_m: number | null;
  obstacle_hard_count: number | null;
  is_feasible: boolean | null;
  derived_from?: string;
};

export function exportSolutionsCsv(
  context: SolutionContext,
  choices: readonly ParetoChoice[],
  options?: { includeRoadHaul?: boolean; numbers?: ReadonlyMap<string, number> },
): string {
  requireSolutionContext(context, context.scene_id);
  const includeRoadHaul = options?.includeRoadHaul === true;
  const labels = ["方案编号", "经度（CGCS2000，度）", "纬度（CGCS2000，度）", "方位角（宽边，度）", "地形平整度", "道路距离（米）", "进站长度（米）", "进站累计高差（米）", ...(includeRoadHaul ? ["沿路运输长度（米）"] : []), "可行性"];
  const rows = [
    labels.map((label) => csvCell(label)).join(","),
    ...choices.map((choice) => {
      const number = options?.numbers?.get(choice.id) ?? choice.id;
      return csvSiteRow(context, choice, String(number), includeRoadHaul).map(csvCell).join(",");
    }),
  ];
  return `\uFEFF${rows.join("\r\n")}\r\n`;
}

export function exportSolutionsJson(
  context: SolutionContext,
  rectWidthM: number,
  rectHeightM: number,
  choices: readonly ParetoChoice[],
  exportedAt = new Date().toISOString(),
): string {
  requireSolutionContext(context, context.scene_id);
  return JSON.stringify({
    format: "power-grid-site-modeling/solutions-v1",
    exported_at: exportedAt,
    scene_id: context.scene_id,
    coordinate_context: context,
    coordinate_system: "scene-local meters; x east, y south",
    geographic_crs: GEOGRAPHIC_CRS,
    building_size_m: { length: rectWidthM, width: rectHeightM },
    angle_units: { theta: "radians", azimuth_deg: "degrees clockwise from north" },
    solution_count: choices.length,
    solutions: choices.map(choice => exportSolution(context, choice)),
  }, null, 2);
}

function csvSiteRow(context: SolutionContext, choice: ParetoChoice, number: string, includeRoadHaul: boolean): string[] {
  const frame = siteFrameFromInfo(context.frame);
  const { lng, lat } = frame.localToLngLat({ x: choice.x, y: choice.y });
  const row = [
    number,
    lng.toFixed(6),
    lat.toFixed(6),
    frame.widthBearing(choice.theta, choice).toFixed(2),
    csvFixed(metricCell(choice, "demSoft"), 2),
    csvFixed(metricCell(choice, "roadDistance"), 2),
    csvFixed(metricCell(choice, "offroadHaul"), 2),
    csvFixed(metricCell(choice, "haulRise"), 2),
  ];
  if (includeRoadHaul) row.push(csvFixed(metricCell(choice, "roadHaul"), 2));
  row.push(choice.feasible === "可行" ? "可行" : choice.feasible === "不可行" ? "不可行" : "待评价");
  return row;
}

function csvFixed(value: number | null, digits: number): string {
  return value == null ? "" : value.toFixed(digits);
}

function exportSolution(context: SolutionContext, choice: ParetoChoice): ExportedSolution {
  const frame = siteFrameFromInfo(context.frame);
  const { lng, lat } = frame.localToLngLat({ x: choice.x, y: choice.y });
  return {
    solution_id: choice.id,
    x_m: choice.x,
    y_m: choice.y,
    longitude_deg: Number(lng.toFixed(6)),
    latitude_deg: Number(lat.toFixed(6)),
    theta_rad: choice.theta,
    azimuth_deg: Number(frame.widthBearing(choice.theta, choice).toFixed(3)),
    dem_soft: metricCell(choice, "demSoft"),
    road_distance_m: metricCell(choice, "roadDistance"),
    demand_distance_m: metricCell(choice, "demandDistance"),
    road_haul_m: metricCell(choice, "roadHaul"),
    offroad_haul_m: metricCell(choice, "offroadHaul"),
    haul_rise_m: metricCell(choice, "haulRise"),
    obstacle_hard_count: metricCell(choice, "obstacleHardCount"),
    is_feasible: feasibilityCell(choice.feasible),
    ...(choice.derivedFrom ? { derived_from: choice.derivedFrom } : {}),
  };
}

function metricCell(choice: ParetoChoice, key: "demSoft" | "roadDistance" | "demandDistance" | "roadHaul" | "offroadHaul" | "haulRise" | "obstacleHardCount"): number | null {
  const displayed = numericCell(choice[key]);
  return displayed === null ? null : choice.rawMetrics?.[key] ?? displayed;
}

function numericCell(value: string): number | null {
  if (!value.trim() || value === NOT_PROVIDED || value === "重算中" || value === STALE) return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function feasibilityCell(value: string): boolean | null {
  if (value === "可行") return true;
  if (value === "不可行") return false;
  return null;
}

function csvCell(value: ExportedSolution[keyof ExportedSolution] | undefined): string {
  const text = value == null ? "" : String(value);
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}
