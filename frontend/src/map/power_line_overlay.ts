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
}

export function powerFeatureAt(map: maplibregl.Map, point: maplibregl.Point) {
  if (!map.getLayer(LINE)) return null;
  const box: [maplibregl.PointLike, maplibregl.PointLike] = [[point.x - 3, point.y - 3], [point.x + 3, point.y + 3]];
  return map.queryRenderedFeatures(box, { layers: [LINE, CABLE, TOUCH, EDGE] })[0]?.properties;
}

export function showPowerDetails(map: maplibregl.Map, at: maplibregl.LngLat, props: Record<string, unknown>) {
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
  return new maplibregl.Popup({ maxWidth: "320px" }).setLngLat(at).setDOMContent(content).addTo(map);
}
