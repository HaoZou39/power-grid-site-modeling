import { PRICING_LABELS } from "./routing_edit.js";
import type { LngLat, SiteFrame } from "../map/site_frame.js";
import type { RoutingSolution } from "./routing_result.js";

import { isIcingMultipliers, type IcingMultipliers } from "./icing_pricing.js";
import { isIcingThresholds, isTerrainOptions, type TerrainOptions, type IcingThresholds } from "./routing_engineering.js";

export const FAVORITE_ROUTE_PREFIX = "favorite-route:";
export type RouteFavorite = { id: string; scene_id: string; points: LngLat[]; created_at: string; experiment_id?: string | null; route_id?: string | null; geometry_hash?: string | null; updated_at?: string | null; as_existing_line: boolean };
type Checkpoint = {entry: LngLat; exit: LngLat};
// Setbacks the source task used before the worker capped them.
export type RelaxationRecord = {source_experiment_id: string; original_highrise_clearance_m: number; original_road_setback_m: number};
const isRelaxation = (value: unknown): value is RelaxationRecord => {
  const r = value as RelaxationRecord | undefined;
  return typeof r?.source_experiment_id === "string" && Number.isFinite(r.original_highrise_clearance_m) && Number.isFinite(r.original_road_setback_m);
};
export type FavoriteSnapshot = {
  report: RoutingSolution;
  parameters: Record<string, number | null | string | IcingThresholds | IcingMultipliers | Checkpoint | TerrainOptions | RelaxationRecord>;
  data_version: Record<string, string>;
};
export type RouteFavoriteDetail = RouteFavorite & {snapshot: FavoriteSnapshot | null};

export function snapshotRoute(route: RoutingSolution, task?: Record<string, unknown> | null, version?: Record<string, unknown> | null): FavoriteSnapshot {
  const {baseline_points: _original, terrain_variant: _variant, ...report} = route as RoutingSolution & {terrain_variant?: unknown};
  const parameters: FavoriteSnapshot["parameters"] = {};
  for (const key of [...Object.keys(PRICING_LABELS), "engineering_rules_version", "voltage_kv", "highrise_clearance_m", "icing_return_period_years", "tower_radius_m", "max_span_m", "max_turn_deg", "road_setback_m", "highway_setback_m", "water_setback_m", "parallel_line_clearance_m", "parallel_line_angle_deg",
    "existing_line_crossing_buffer_m", "building_clearance_filter_m", "building_clearance_target_m"]) {
    const value = task?.[key];
    if (value === null || typeof value === "number") parameters[key] = value;
  }
  const pair = task?.checkpoint as Checkpoint | undefined;
  if (pair && [pair.entry, pair.exit].every(p => Number.isFinite(p?.lng) && Number.isFinite(p?.lat))) {
    parameters.checkpoint = pair;
  }
  if (isRelaxation(task?.relaxation)) parameters.relaxation = task.relaxation;
  if (task?.terrain_classification_mode === "disk_max_slope" || task?.terrain_classification_mode === "dem_semantic_fusion") {
    parameters.terrain_classification_mode = task.terrain_classification_mode;
    if (isTerrainOptions(task.terrain_options)) parameters.terrain_options = task.terrain_options;
  }
  if (task?.engineering_rules_version === 1) {
    if (typeof task.icing_map_version === "string") parameters.icing_map_version = task.icing_map_version;
    if (isIcingMultipliers(task.icing_cost_multipliers)) parameters.icing_cost_multipliers = task.icing_cost_multipliers;
    if (isIcingThresholds(task.icing_thresholds_m)) parameters.icing_thresholds_m = task.icing_thresholds_m;
  }
  const data_version: FavoriteSnapshot["data_version"] = {};
  for (const key of ["frame_id", "scene_revision"]) if (typeof version?.[key] === "string") data_version[key] = version[key];
  return {report, parameters, data_version};
}

export function favoriteGeometry(route: RoutingSolution, frame: SiteFrame): LngLat[] {
  return route.points.map((point) => frame.localToLngLat(point));
}
export function sameFavoriteGeometry(a: readonly LngLat[], b: readonly LngLat[]): boolean {
  return a.length === b.length && a.every((point, i) => Math.abs(point.lng - b[i].lng) < 1e-9 && Math.abs(point.lat - b[i].lat) < 1e-9);
}
export function localFavorite(favorite: RouteFavorite, frame: SiteFrame) {
  const points = favorite.points.map((point) => frame.lngLatToLocal(point));
  return { id: FAVORITE_ROUTE_PREFIX + favorite.id, points, outside: points.some((point) => !frame.inside(point)), asExistingLine: favorite.as_existing_line };
}
