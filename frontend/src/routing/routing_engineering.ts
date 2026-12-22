import type { components } from "../generated/api.js";
import type { RoutingEdit } from "./routing_edit.js";

export type ProfileUpdate = components["schemas"]["SceneEngineeringUpdate"];
export type TerrainOptions = components["schemas"]["TerrainOptions"];
export type SceneTerrain = components["schemas"]["SceneTerrainSettings"];
export function isTerrainOptions(value: unknown): value is TerrainOptions {
  if (!value || typeof value !== "object") return false;
  const o = value as Partial<TerrainOptions>;
  return typeof o.relief_factor === "number" && Number.isFinite(o.relief_factor) && o.relief_factor >= 1
    && (o.method === undefined || o.method === "legacy" || o.method === "slope_support")
    && (o.valley_strength === "off" || o.valley_strength === "conservative" ||
        o.valley_strength === "standard" || o.valley_strength === "enhanced");
}

export function currentTerrain(edit: RoutingEdit, scene?: SceneTerrain): RoutingEdit {
  if (!scene) return edit;
  if (!edit.terrainOptions) return edit.withTerrain(scene);
  const method = scene.terrain_options.method;
  return !method || method === edit.terrainOptions.method ? edit :
    edit.copy({terrainOptions: {...edit.terrainOptions, method}});
}

export function terrainMethodChanged(original: unknown, edited: TerrainOptions | undefined | null) {
  return isTerrainOptions(original) && !!edited && (original.method ?? "legacy") !== (edited.method ?? "legacy");
}

export function terrainSettings(edit: RoutingEdit): SceneTerrain {
  const slope = edit.values.mountain_slope_deg.trim();
  if (!slope || !Number.isFinite(+slope) || +slope < 0 || +slope > 90 || !edit.terrainOptions)
    throw new Error("请检查地形参数和山地坡度分界（0–90°）。");
  return {mountain_slope_deg: +slope, terrain_options: edit.terrainOptions};
}

export type SceneEngineering = components["schemas"]["SceneEngineeringSettings"];
export type EngineeringProfile = ProfileUpdate["profile"];
export type Voltage = ProfileUpdate["voltage_kv"];
export const DEFAULT_ROUTING_VOLTAGE: Voltage = 110;
export type IcingThresholds = Record<string, Record<string, number[]>>;
export function isIcingThresholds(value: unknown): value is IcingThresholds {
  return value !== null && typeof value === "object" && ["south", "central"].every(region => {
    const entry = (value as Record<string, unknown>)[region];
    return entry && typeof entry === "object" && ["30","50","100"].every(period => {
      const limits = (entry as Record<string, unknown>)[period];
      return Array.isArray(limits) && limits.length === 6 && limits.every(Number.isFinite);
    });
  });
}
export type IcingPeriod = ProfileUpdate["icing_return_period_years"];
export const DEFAULT_ICING_PERIOD: IcingPeriod = 30;
export const profileFields = ["flat_straight_wan", "flat_turn_wan", "mountain_straight_wan", "mountain_turn_wan", "steel_pipe_wan", "parallel_line_clearance_m"] as const;

export function validVoltage(value: unknown): value is Voltage {
  return value === 110 || value === 220;
}
export function validIcingPeriod(value: unknown): value is IcingPeriod {
  return value === 30 || value === 50 || value === 100;
}
export function sceneIcingPeriod(saved: unknown): IcingPeriod {
  return validIcingPeriod(saved) ? saved : DEFAULT_ICING_PERIOD;
}
export function sceneVoltage(saved: unknown): Voltage {
  return validVoltage(saved) ? saved : DEFAULT_ROUTING_VOLTAGE;
}
export function applyProfile(edit: RoutingEdit, voltage: Voltage, period: IcingPeriod | null, profile: EngineeringProfile): RoutingEdit {
  const values = { ...edit.values };
  for (const key of profileFields) values[key] = String(profile[key]);
  return edit.copy({ voltage, icingSnapshot: voltage === edit.voltage ? edit.icingSnapshot : null,
    icingMultipliers: voltage === edit.voltage ? edit.icingMultipliers : null, icingPeriod: period, highriseClearance: String(profile.highrise_clearance_m), values });
}

export function profileUpdate(edit: RoutingEdit): ProfileUpdate {
  if (!validVoltage(edit.voltage)) throw new Error("请明确选择本次选线的电压等级。");
  if (!validIcingPeriod(edit.icingPeriod)) throw new Error("请选择本场景覆冰重现期。");
  const profile = {} as EngineeringProfile;
  for (const key of [...profileFields, "highrise_clearance_m"] as const) {
    const value = key === "highrise_clearance_m" ? edit.highriseClearance : edit.values[key];
    if (!value.trim() || !Number.isFinite(Number(value)) || Number(value) < 0) throw new Error("塔型单价与退距须填写非负有限数值。");
    profile[key] = Number(value);
  }
  if (profile.flat_straight_wan >= profile.flat_turn_wan || profile.mountain_straight_wan >= profile.mountain_turn_wan)
    throw new Error("同地形的转角塔单价须高于直线塔。");
  return { voltage_kv: edit.voltage, icing_return_period_years: edit.icingPeriod, profile,
    ...(edit.terrainOptions && {terrain: terrainSettings(edit)}) };
}
