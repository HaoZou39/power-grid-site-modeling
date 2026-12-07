import type { RoutingObjectives } from "../routing/routing_result.js";

export type RoutingPreference = Record<keyof RoutingObjectives, number> & { building_clearance_deficit_m?: number; existing_line_crossing_count?: number };
export const ROUTING_PREFERENCE_KEY = "power-grid.routing-preference.v2";
export const ROUTING_PREFERENCE_OBJECTIVES: readonly { key: keyof RoutingObjectives; label: string }[] = [
  { key: "tower_investment_wan", label: "投资预算" },
  { key: "length_3d_m", label: "三维长度" },
  { key: "crossing_3d_m", label: "跨越长度" },
];

export function routingPreferenceObjectives(building: boolean, crossings = false): readonly { key: keyof RoutingPreference; label: string }[] {
  return [...ROUTING_PREFERENCE_OBJECTIVES,
    ...(building ? [{ key: "building_clearance_deficit_m" as const, label: "建筑退距缺口" }] : []),
    ...(crossings ? [{ key: "existing_line_crossing_count" as const, label: "既有线路交叉次数" }] : [])];
}

export function defaultRoutingPreference(): RoutingPreference {
  return { tower_investment_wan: 1, length_3d_m: 1, crossing_3d_m: 1 };
}

export function readRoutingPreference(storage: Pick<Storage, "getItem">): RoutingPreference | null {
  const saved = storage.getItem(ROUTING_PREFERENCE_KEY);
  if (saved === null) return null;
  const value: unknown = JSON.parse(saved);
  const record = value && typeof value === "object" ? value : {};
  const fields = routingPreferenceObjectives("building_clearance_deficit_m" in record, "existing_line_crossing_count" in record);
  if (!value || typeof value !== "object" || fields.some(({ key }) => {
    const score = (value as Record<string, unknown>)[key];
    return typeof score !== "number" || !Number.isInteger(score) || score < 0 || score > 5;
  })) throw new Error("保存的选线偏好格式无效，请重新设置并保存。");
  return Object.fromEntries(fields.map(({ key }) => [key, (value as RoutingPreference)[key]])) as RoutingPreference;
}

export function writeRoutingPreference(storage: Pick<Storage, "setItem">, preference: RoutingPreference) {
  storage.setItem(ROUTING_PREFERENCE_KEY, JSON.stringify(preference));
}
