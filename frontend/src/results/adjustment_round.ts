import type { ParetoChoice } from "../map/decision_run.js";
import type { RoutingSolution } from "../routing/routing_result.js";
import { routeMetricsPending } from "../routing/routing_result.js";
import { towerIdentities } from "../routing/routing_manual_edit.js";

type Pose = { x: number; y: number; theta: number };
type Line = { points: { id: string; role: string; x: number; y: number }[] };
type Evaluation = { metrics: Record<string, number | null>; feasible: boolean };
export type AdjustmentSide = {
  geometry: Pose | Line; scene_revision: string; conditions: Record<string, unknown>; evaluation: Evaluation | null;
};
export type AdjustmentIdentity = {
  grid: import("../map/site_frame.js").SceneFrameInfo; scene_name: string; frame_id: string; workspace_id: string; source_experiment_id: string | null;
  problem_type: "site" | "routing"; candidate_id: string;
};
export type AdjustmentRound = AdjustmentIdentity & { before: AdjustmentSide; after: AdjustmentSide };
export type SaveAdjustment = AdjustmentRound & { id: string; reason: string };
export type Change = { kind: string; distance_m?: number; rotation_deg?: number; direction?: string; before_number?: number; after_number?: number };
export type AdjustmentRecord = SaveAdjustment & { changes: Change[]; created_at: string; metric_changes: Record<string, number> | null };

export { operationId as adjustmentId } from "../operation_id.js";

export function geometryEqual(left: AdjustmentSide, right: AdjustmentSide) {
  if ("points" in left.geometry && "points" in right.geometry) {
    const points = right.geometry.points;
    return left.geometry.points.length === points.length && left.geometry.points.every((p, i) =>
      p.x === points[i].x && p.y === points[i].y && p.role === points[i].role);
  }
  return JSON.stringify(left.geometry) === JSON.stringify(right.geometry);
}

const siteKeys: Record<string, string> = { demSoft: "dem_soft", roadDistance: "road_distance", demandDistance: "demand_distance",
  roadHaul: "road_haul_m", offroadHaul: "offroad_haul_m", haulRise: "haul_rise_m", obstacleHardCount: "obstacle_hard_count" };

export function siteSide(pose: ParetoChoice, revision: string, form: Record<string, unknown>, current: boolean): AdjustmentSide {
  const { x, y, theta } = pose;
  const metrics = Object.fromEntries(Object.entries(pose.rawMetrics ?? {}).filter(([k]) => k in siteKeys).map(([k, v]) => [siteKeys[k], v]));
  return { geometry: { x, y, theta }, scene_revision: revision, conditions: form,
    evaluation: current && pose.rawMetrics && ["可行", "不可行"].includes(pose.feasible) ? { metrics, feasible: pose.feasible === "可行" } : null };
}

export function routeSide(route: RoutingSolution, revision: string, form: Record<string, unknown>, current: boolean, excluded?: string): AdjustmentSide {
  const ids = towerIdentities(route);
  const points = route.points.map(({ x, y, role }, i) => ({ id: ids[i], role, x, y }));
  const lines = form.existing_power_lines;
  const tower_overrides = route.points.flatMap((p, i) =>
    "tower_type_override" in p && typeof p.tower_type_override === "string" ? [[i, p.tower_type_override]] : []);
  const conditions = { ...form, tower_overrides, existing_power_lines: Array.isArray(lines) ? lines.filter(line => line.id !== excluded) : [] };
  const { max_turn_deg, min_building_clearance_m, tortuosity_k, existing_line_crossing_count } = route;
  const values = { max_turn_deg, min_building_clearance_m, tortuosity_k, existing_line_crossing_count, ...route.objectives };
  const metrics = Object.fromEntries(Object.entries(values).filter((v): v is [string, number] => Number.isFinite(v[1])));
  return { geometry: { points }, scene_revision: revision, conditions, evaluation: current && !routeMetricsPending(route)
    && typeof route.is_feasible === "boolean" ? { metrics, feasible: route.is_feasible } : null };
}

export type RoundDraft = { before: AdjustmentSide; reason: string; submission?: SaveAdjustment; saving?: boolean };

export class AdjustmentBook {
  readonly drafts = new Map<string, RoundDraft>();
  begin(key: string, before: AdjustmentSide) {
    const draft = this.drafts.get(key);
    if (!draft || (!draft.submission && geometryEqual(draft.before, before))) {
      this.drafts.set(key, { before, reason: draft?.reason ?? "" });
    }
  }
}
