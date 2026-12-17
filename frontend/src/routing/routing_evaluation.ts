import { PRICING_LABELS } from "./routing_edit.js";
import { FAVORITE_ROUTE_PREFIX } from "./route_favorites.js";

const FIELDS = ["engineering_rules_version", "icing_cost_multipliers", "icing_map_version", "icing_thresholds_m", "voltage_kv", "icing_return_period_years", "highrise_clearance_m", "terrain_classification_mode", "terrain_options", "scene_name", "start", "end", "checkpoint", "max_span_m", ...Object.keys(PRICING_LABELS), "tower_radius_m", "max_turn_deg",
  "road_setback_m", "highway_setback_m", "water_setback_m", "parallel_line_clearance_m", "parallel_line_angle_deg", "no_tower_zones", "no_cross_zones", "existing_power_lines",
  "existing_line_crossing_buffer_m", "shared_power_lines", "building_cluster_zones", "building_clearance_target_m", "building_clearance_filter_m"] as const;

function canonical(value: unknown): unknown {
  if (typeof value === "number") return Math.round(value * 1e9) / 1e9;
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object") {
    const record = value as Record<string, unknown>;
    return Object.fromEntries(Object.keys(record).sort().map(key => [key, canonical(record[key])]));
  }
  return value;
}

export function sameEvaluationValue(left: unknown, right: unknown): boolean {
  return JSON.stringify(canonical(left ?? null)) === JSON.stringify(canonical(right ?? null));
}

export type RoutingEvaluation = {
  settings: string;
  favorites: Map<string, [number, number][]>;
};

export function routingEvaluation(task: Record<string, unknown> | null, version: { frame_id?: unknown; scene_revision?: unknown } | null | undefined): RoutingEvaluation | null {
  if (!task || typeof version?.frame_id !== "string" || !version.frame_id || typeof version.scene_revision !== "string" || !version.scene_revision) return null;
  const favorites: RoutingEvaluation["favorites"] = new Map();
  const existing = task.existing_power_lines;
  const manual: unknown[] = [];
  if (Array.isArray(existing)) {
    for (const line of existing) {
      if (typeof line?.id === "string" && line.id.startsWith(FAVORITE_ROUTE_PREFIX)) {
        if (favorites.has(line.id) || !Array.isArray(line.points) || line.points.length < 2 ||
          !line.points.every((point: unknown) => Array.isArray(point) && point.length === 2 && point.every(Number.isFinite))) return null;
        favorites.set(line.id, line.points);
      } else manual.push(line);
    }
  }
  const fields = FIELDS.map(key => key === "engineering_rules_version" ? task[key] ?? 0 : key === "terrain_classification_mode" ? task[key] ?? "disk_max_slope" : (key in PRICING_LABELS || key === "parallel_line_clearance_m" || key === "parallel_line_angle_deg") ? task[key] ?? null : canonical(key === "existing_power_lines" && Array.isArray(existing) ? manual : task[key] ?? null));
  return { settings: JSON.stringify([version.frame_id, version.scene_revision, ...fields]), favorites };
}

/** A different scene, constraint or set of line IDs invalidates all reports. A moved favorite can spare its own report. */
export function changedFavoriteLines(left: RoutingEvaluation | null, right: RoutingEvaluation | null): Set<string> | null {
  if (!left || !right || left.settings !== right.settings || left.favorites.size !== right.favorites.size) return null;
  const changed = new Set<string>();
  for (const [id, points] of left.favorites) {
    const previous = right.favorites.get(id);
    if (!previous) return null;
    // Independent WGS84 → UTM projections can differ by nanometres; compare local metres directly.
    if (points.length !== previous.length || !points.every(([x, y], i) =>
      Math.abs(x - previous[i][0]) <= 1e-6 && Math.abs(y - previous[i][1]) <= 1e-6)) changed.add(id);
  }
  return changed;
}
