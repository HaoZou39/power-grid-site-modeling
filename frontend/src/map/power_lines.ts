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
}

export interface PowerLayer {
  status: "empty_catalog" | "ready" | "choose" | "cable_only" | "no_hits";
  selected: string | null;
  shown?: string | null;
  sources: ScenePowerSource[];
  pin?: PowerLinePin | null;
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
  if (layer.status === "choose") return "多个架空线来源覆盖本场景，请在 GIS 图层中预览并选择来源。";
  if (layer.status === "no_hits") return "已加载，场景内 0 条，边界附近也没有参与评价的架空线。";
  const cables = layer.sources.filter(s => !s.line_count || s.id === layer.selected).reduce((sum, s) => sum + s.cable_count, 0);
  const source = layer.sources.find(s => s.id === layer.selected);
  if (!source) return `架空线 0 条，电缆 ${cables} 条供参考。`;
  return `${source.name} · 版本 ${source.version.slice(0, 8)} · 架空线 ${source.line_count} 条参与避让（场景内 ${source.inside_count}，界外邻线 ${source.line_count - source.inside_count}），电缆 ${cables} 条供参考。`;
}
