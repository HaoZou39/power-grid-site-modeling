import type { Voltage } from "./routing_engineering.js";

export const towerColumns = [
  ["mountain_turn", "山地转角塔"], ["mountain_straight", "山地直线塔"],
  ["flat_turn", "平地转角塔"], ["flat_straight", "平地直线塔"], ["steel_pipe", "钢管杆"],
] as const;

export const icingRows = ["0–5", "5–10", "10–15", "15–20", "20–30", "30–40", "40–50", "冰厚待核（暂估）"] as const;
export type TowerColumn = typeof towerColumns[number][0];
export type IcingMultipliers = Record<TowerColumn, number[]>;
export type PricingUnit = "multiplier" | "amount";
type BasePrices = Record<TowerColumn, number>;
export type IcingPricingSettings = {
  tables: Record<Voltage, IcingMultipliers>;
  base_prices_wan: Record<Voltage, BasePrices>;
};

export function isIcingMultipliers(value: unknown): value is IcingMultipliers {
  if (!value || typeof value !== "object" || Object.keys(value).length !== towerColumns.length) return false;
  return towerColumns.every(([key]) => {
    const column = (value as Record<string, unknown>)[key];
    return Array.isArray(column) && column.length === icingRows.length &&
      column.every(n => typeof n === "number" && Number.isFinite(n) && n >= 0);
  });
}

export type PriceEdits = Partial<Record<string, { text: string; unit: PricingUnit }>>;

export function editedMultipliers(original: IcingMultipliers, base: BasePrices, edits: PriceEdits): IcingMultipliers | null {
  const result = { ...original };
  for (const [key] of towerColumns) {
    const values = [...original[key]];
    for (let row = 0; row < icingRows.length; row++) {
      const entry = edits[`${key}-${row}`];
      if (!entry) continue;
      const number = entry.text.trim() === "" ? NaN : Number(entry.text);
      const factor = entry.unit === "amount" ? number / base[key] : number;
      if (!Number.isFinite(factor) || factor < 0 || !Number.isFinite(factor * base[key])) return null;
      values[row] = factor;
    }
    result[key] = values;
  }
  return result;
}
