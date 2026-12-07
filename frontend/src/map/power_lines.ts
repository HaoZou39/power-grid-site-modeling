import type { components } from "../generated/api";

export type PowerLineSelection = components["schemas"]["PowerLineSelection"];
export type PowerDataset = components["schemas"]["PowerDataset"];
export type PowerLayer = components["schemas"]["ScenePowerLayer"];
export type PowerPreview = components["schemas"]["PowerDatasetPreview"];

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
