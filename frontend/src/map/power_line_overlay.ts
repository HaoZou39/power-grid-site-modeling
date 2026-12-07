import maplibregl from "maplibre-gl";

const SOURCE = "shared-power-lines";
const EDGE = "power-line-edge";
const LINE = "power-line-center";
const CABLE = "power-line-cable";
const TOUCH = "power-line-touch";
const empty: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };

const installed = new WeakMap<maplibregl.GeoJSONSource, GeoJSON.FeatureCollection>();

export function syncPowerOverlay(map: maplibregl.Map, features: GeoJSON.FeatureCollection | null) {
  const source = map.getSource(SOURCE) as maplibregl.GeoJSONSource | undefined;
  if (source) {
    const next = features ?? empty;
    if (installed.get(source) !== next) {
      source.setData(next);
      installed.set(source, next);
    }
    return;
  }
  if (!features?.features.length) return;
  map.addSource(SOURCE, { type: "geojson", data: features });
  installed.set(map.getSource(SOURCE) as maplibregl.GeoJSONSource, features);
  const before = map.getLayer("routing-lines") ? "routing-lines" : undefined;
  map.addLayer({ id: EDGE, source: SOURCE, type: "fill", filter: ["==", ["get", "kind"], "edge"],
    paint: { "fill-color": "#f29132", "fill-opacity": .28 } }, before);
  map.addLayer({ id: LINE, source: SOURCE, type: "line", filter: ["all", ["==", ["get", "kind"], "center"], ["==", ["get", "power"], "line"]],
    paint: { "line-color": "#f09531", "line-width": 3 } }, before);
  map.addLayer({ id: CABLE, source: SOURCE, type: "line", filter: ["all", ["==", ["get", "kind"], "center"], ["==", ["get", "power"], "cable"]],
    paint: { "line-color": "#82bde8", "line-width": 3, "line-dasharray": [2, 2] } }, before);
  map.addLayer({ id: TOUCH, source: SOURCE, type: "circle", filter: ["==", ["geometry-type"], "Point"],
    paint: { "circle-color": "#f09531", "circle-radius": 3 } }, before);
  map.addLayer({ id: "power-exclusion-area", source: SOURCE, type: "fill",
    filter: ["all", ["==", ["get", "kind"], "exclusion-preview"], ["==", ["geometry-type"], "Polygon"]],
    paint: { "fill-color": "#e23945", "fill-opacity": .48 } });
  map.addLayer({ id: "power-exclusion-line", source: SOURCE, type: "line", filter: ["==", ["get", "kind"], "exclusion-preview"],
    paint: { "line-color": "#e23945", "line-width": 7 } });
  map.addLayer({ id: "power-exclusion-point", source: SOURCE, type: "circle",
    filter: ["all", ["==", ["get", "kind"], "exclusion-preview"], ["==", ["geometry-type"], "Point"]],
    paint: { "circle-color": "#e23945", "circle-radius": 5 } });
}

export function powerFeatureAt(map: maplibregl.Map, point: maplibregl.Point) {
  if (!map.getLayer(LINE)) return null;
  const box: [maplibregl.PointLike, maplibregl.PointLike] = [[point.x - 3, point.y - 3], [point.x + 3, point.y + 3]];
  return map.queryRenderedFeatures(box, { layers: [LINE, CABLE, TOUCH, EDGE] })[0]?.properties;
}

export function showPowerDetails(map: maplibregl.Map, at: maplibregl.LngLat, props: Record<string, unknown>,
  actions?: { whole: () => void; section?: () => void }) {
  const crossing = props.kind === "existing-crossing";
  const title = crossing ? "既有线路交点" : props.kind === "edge" ? "界外架空线影响范围" :
    props.power === "cable" ? "既有电缆 · 仅展示" : "既有架空线 · 参与避让";
  const lines = [title, String(props.name), `版本 ${String(props.version).slice(0, 12)} · 来源记录 ${props.record_id}`];
  if (props.voltage_label) lines.push(`电压 ${props.voltage_label}`);
  const attributes = typeof props.attributes === "string" ? JSON.parse(props.attributes) : props.attributes;
  for (const [key, value] of Object.entries(attributes ?? {})) lines.push(`${key}　${value === "" || value == null ? "—" : value}`);
  const content = document.createElement("div");
  content.className = "power-line-details";
  content.textContent = lines.join("\n");
  const popup = new maplibregl.Popup({ maxWidth: "320px" }).setLngLat(at).setDOMContent(content).addTo(map);
  if (actions && !crossing) {
    const row = document.createElement("div");
    row.className = "hud-actions";
    for (const [label, run] of [["排除整条", actions.whole], ["从此处选区段", actions.section]] as const) {
      if (!run) continue;
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      button.onclick = () => { popup.remove(); run(); };
      row.append(button);
    }
    content.append(row);
  }
  return popup;
}
