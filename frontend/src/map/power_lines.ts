import type { components } from "../generated/api";

export type PowerLineSelection = components["schemas"]["PowerLineSelection"];

type PowerLineTarget = Pick<PowerLineSelection, "dataset_id" | "version" | "record_id">;

export interface PowerSource {
  id: string;
  name: string;
  version: string;
}

export interface ScenePowerSource extends PowerSource {
  line_count: number;
  inside_count: number;
  cable_count: number;
}

export interface PowerDataset extends PowerSource {
  records: number;
  parts: number;
  types: Record<string, number>;
  unknown_voltage: number;
  source_crs: string;
}

export interface PowerLinePin {
  frame_id: string;
  versions: Record<string, string>;
  line_source: string | null;
  exclusions?: (PowerLineTarget & { publication_order: number; part?: number | null; interval?: [number, number] | null })[];
}

export interface PowerLayer {
  status: "empty_catalog" | "ready" | "cable_only" | "no_hits";
  selected: string | null;
  sources: ScenePowerSource[];
  pin?: PowerLinePin | null;
  exclusion_revision?: string;
  active_exclusions?: number;
  stale_exclusions?: number;
  features: GeoJSON.FeatureCollection;
}

export interface PowerPreview {
  token: string;
  dataset: PowerDataset;
  counts: Pick<ScenePowerSource, "line_count" | "inside_count" | "cable_count">;
  features: GeoJSON.FeatureCollection;
}

export function powerLayerLabel(layer?: PowerLayer | null) {
  if (!layer) return "正在读取共享电力线…";
  if (layer.status === "empty_catalog") return "尚未导入共享电力线数据集。";
  if (layer.status === "no_hits") return "场景及边界附近均无既有电力线。";
  const cables = layer.sources.filter(s => !s.line_count || s.id === layer.selected).reduce((sum, s) => sum + s.cable_count, 0);
  const source = layer.sources.find(s => s.id === layer.selected);
  if (!source) return `仅有电缆 ${cables} 条，供地图参考。`;
  const nearby = source.line_count - source.inside_count;
  const coverage = nearby ? `（含界外邻线 ${nearby} 条）` : "";
  return `${source.name} · 架空线 ${source.line_count} 条${coverage}${cables ? ` · 电缆 ${cables} 条` : ""}`;
}
