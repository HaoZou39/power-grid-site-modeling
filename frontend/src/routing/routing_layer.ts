import type { Feature, FeatureCollection, Geometry, LineString, Polygon } from "geojson";
import type { Map, GeoJSONSource, ExpressionSpecification } from "maplibre-gl";
import type { LocalPoint, SiteFrame } from "../map/site_frame.js";
import type { RoutingRegion } from "./routing_edit.js";
import type { RoutingSolution } from "./routing_result.js";
import type { RoutingTool } from "./routing_interaction.js";
import { routingRegionKind } from "./routing_interaction.js";
import { routingCompareColor } from "./routing_compare.js";

const FORBIDDEN_REGION_COLOR = { no_tower: "#a96432", no_cross: "#ff5a6a" } as const;

export type RoutingInspection = {
  kind: "route" | "tower" | "endpoint";
  pointIndex?: number;
  spanIndex?: number;
  endpoint?: "start" | "end";
  anchor?: { x: number; y: number };
};

export type RoutingMapState = {
  active: boolean;
  picking: boolean;
  mode: RoutingTool | null;
  start: LocalPoint | null;
  end: LocalPoint | null;
  regions: (RoutingRegion & { index: number })[];
  draft: LocalPoint[];
  routes: RoutingSolution[];
  selectedId: string | null;
  compared?: readonly string[];
  routeNumbers?: Readonly<Record<string, number>>;
  towerRouteIds?: readonly string[];
  resultStale?: boolean;
  towerRadius: number;
  onPick: (point: LocalPoint) => void;
  onPreviewStroke: (points: LocalPoint[]) => void;
  onFinishStroke: (points: LocalPoint[]) => void;
  onBoxClick: (point: LocalPoint) => void;
  onBoxMove: (point: LocalPoint) => void;
  onMoveEndpoint: (which: "start" | "end", point: LocalPoint) => void;
  onEraseRegion: (index: number) => void;
  onSelect: (id: string, inspection?: RoutingInspection) => void;
};

const ringOffsets = Array.from({ length: 49 }, (_, i) => ({
  x: Math.cos(i * 2 * Math.PI / 48), y: Math.sin(i * 2 * Math.PI / 48),
}));

type ProjectedRoute = {
  line: LineString;
  footprints?: { radius: number; polygons: Polygon[] };
};
const projectedRoutes = new WeakMap<SiteFrame, WeakMap<RoutingSolution["points"], ProjectedRoute>>();

function projectPoint(frame: SiteFrame, point: LocalPoint): number[] {
  const { lng, lat } = frame.localToLngLat(point);
  return [lng, lat];
}

function projectRoute(frame: SiteFrame, points: RoutingSolution["points"]): ProjectedRoute {
  let scene = projectedRoutes.get(frame);
  if (!scene) {
    scene = new WeakMap();
    projectedRoutes.set(frame, scene);
  }
  let projected = scene.get(points);
  if (!projected) {
    projected = { line: { type: "LineString", coordinates: points.map((point) => projectPoint(frame, point)) } };
    scene.set(points, projected);
  }
  return projected;
}

function projectFootprints(frame: SiteFrame, points: RoutingSolution["points"], radius: number, projected: ProjectedRoute): Polygon[] {
  if (projected.footprints?.radius !== radius) {
    projected.footprints = { radius, polygons: points.filter((point) => point.role === "tower").map((point) => ({
      type: "Polygon", coordinates: [ringOffsets.map((offset) => projectPoint(frame, {
        x: point.x + radius * offset.x, y: point.y + radius * offset.y,
      }))],
    })) };
  }
  return projected.footprints.polygons;
}

function visibleTowerRoutes(state: RoutingMapState | null): Set<string> {
  const ids = new Set(state?.towerRouteIds);
  if (state?.selectedId) ids.add(state.selectedId);
  return ids;
}

export function routingFeatures(frame: SiteFrame, state: RoutingMapState | null): FeatureCollection {
  const features: Feature[] = [];
  if (!state?.active) return { type: "FeatureCollection", features };
  const xy = (point: LocalPoint) => projectPoint(frame, point);
  const add = (geometry: Geometry, properties: Record<string, unknown>) => features.push({ type: "Feature", geometry, properties });
  for (const [point, color, label, endpoint] of [[state.start, "#39d8b0", "起点", "start"], [state.end, "#ff8391", "终点", "end"]] as const) {
    if (point) add({ type: "Point", coordinates: xy(point) }, { kind: "endpoint", color, label, endpoint });
  }
  for (const region of state.regions) {
    if (region.points.length < 3) continue;
    add({ type: "Polygon", coordinates: [[...region.points, region.points[0]].map(xy)] },
      { kind: "zone", region_index: region.index, color: FORBIDDEN_REGION_COLOR[region.kind] });
  }
  if (state.draft.length > 1) add({ type: "LineString", coordinates: state.draft.map(xy) },
    { kind: "zone", color: FORBIDDEN_REGION_COLOR[routingRegionKind(state.mode) ?? "no_cross"] });
  const towerIds = visibleTowerRoutes(state);
  for (const route of state.routes) {
    const projected = projectRoute(frame, route.points);
    add(projected.line, { kind: "route", route_id: route.id });
    if (!towerIds.has(route.id)) continue;
    for (const [pointIndex, point] of route.points.entries()) {
      if (point.role !== "tower") continue;
      add({ type: "Point", coordinates: projected.line.coordinates[pointIndex] },
        { kind: "tower", color: "#ff8f7a", route_id: route.id, point_index: pointIndex });
    }
    if (state.towerRadius > 0) {
      for (const polygon of projectFootprints(frame, route.points, state.towerRadius, projected)) {
        add(polygon, { kind: "footprint", color: "#ffe1a2" });
      }
    }
  }
  return { type: "FeatureCollection", features };
}

function sameItems<T>(a: readonly T[], b: readonly T[], equal: (left: T, right: T) => boolean): boolean {
  return a === b || (a.length === b.length && a.every((item, i) => equal(item, b[i])));
}

function samePoint(a: LocalPoint | null, b: LocalPoint | null): boolean {
  return a === b || (a !== null && b !== null && a.x === b.x && a.y === b.y);
}

function sameGeometry(a: RoutingMapState | null, b: RoutingMapState | null): boolean {
  if (a === b) return true;
  if (!a || !b || !samePoint(a.start, b.start) || !samePoint(a.end, b.end) || a.towerRadius !== b.towerRadius) return false;
  if (!sameItems(a.regions, b.regions, (left, right) => left.index === right.index && left.kind === right.kind && left.points === right.points)) return false;
  if (!sameItems(a.draft, b.draft, samePoint) || (a.draft.length > 1 && routingRegionKind(a.mode) !== routingRegionKind(b.mode))) return false;
  const priorTowers = visibleTowerRoutes(a), nextTowers = visibleTowerRoutes(b);
  return sameItems(a.routes, b.routes, (left, right) => left.id === right.id && left.points === right.points)
    && b.routes.every(({ id }) => priorTowers.has(id) === nextTowers.has(id));
}

function syncRouteStyles(map: Map, selectedId: string | null, compared: readonly string[]): void {
  const routeId: ExpressionSpecification = ["get", "route_id"];
  const selected: ExpressionSpecification = ["==", routeId, selectedId ?? ""];
  const inComparison: ExpressionSpecification = ["in", routeId, ["literal", compared]];
  const priority: ExpressionSpecification = ["case", selected, 2, inComparison, 1, 0];
  let color: string | ExpressionSpecification = "#ba9cfa";
  if (compared.length) {
    color = ["match", routeId, ...compared.flatMap((id, index) => [id, routingCompareColor(index)]), color] as ExpressionSpecification;
  }
  map.setLayoutProperty("routing-lines", "line-sort-key", priority);
  map.setPaintProperty("routing-lines", "line-color", ["case", selected, "#49e4cf", color]);
  map.setPaintProperty("routing-lines", "line-width", ["case", selected, 4, inComparison, 3, 2]);
  map.setPaintProperty("routing-lines", "line-opacity", ["case", ["any", selected, inComparison], 1, .65]);
  const isTower: ExpressionSpecification = ["==", ["get", "kind"], "tower"];
  map.setLayoutProperty("routing-points", "circle-sort-key", ["case", isTower, priority, -1]);
  map.setPaintProperty("routing-points", "circle-color", ["case", ["all", isTower, selected], "#ffe1a2", ["get", "color"]]);
}

const renderedRouting = new WeakMap<GeoJSONSource, { frame: SiteFrame; state: RoutingMapState | null }>();

export function syncRoutingLayer(map: Map, frame: SiteFrame, state: RoutingMapState | null): void {
  if (!map.getSource("routing")) {
    map.addSource("routing", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    map.addLayer({ id: "routing-fill", source: "routing", type: "fill", filter: ["==", ["geometry-type"], "Polygon"],
      paint: { "fill-color": ["get", "color"], "fill-opacity": .18 } });
    map.addLayer({ id: "routing-boundaries", source: "routing", type: "line", filter: ["!=", ["get", "kind"], "route"],
      paint: { "line-color": ["get", "color"], "line-width": 1.5,
        "line-opacity": 1 } });
    map.addLayer({ id: "routing-zone-highlight", source: "routing", type: "line", filter: ["==", ["get", "region_index"], -1],
      paint: { "line-color": "#ffe08a", "line-width": 4 } });
    map.addLayer({ id: "routing-lines", source: "routing", type: "line", filter: ["==", ["get", "kind"], "route"],
      paint: { "line-color": "#ba9cfa", "line-width": 2, "line-opacity": .65 } });
    map.addLayer({ id: "routing-points", source: "routing", type: "circle", filter: ["==", ["geometry-type"], "Point"],
      paint: { "circle-color": ["get", "color"], "circle-opacity": 1,
        "circle-radius": ["case", ["==", ["get", "kind"], "endpoint"], 7, 4],
        "circle-stroke-color": "#102e37", "circle-stroke-width": 1.5,
        "circle-stroke-opacity": 1 } });
  }
  const source = map.getSource("routing") as GeoJSONSource;
  const previous = renderedRouting.get(source);
  state = state?.active ? state : null;
  if (!previous || previous.frame !== frame || !sameGeometry(previous.state, state)) {
    source.setData(routingFeatures(frame, state));
  }
  const selected = state?.selectedId ?? null, compared = state?.compared ?? [];
  if (!previous || selected !== (previous.state?.selectedId ?? null)
      || !sameItems(compared, previous.state?.compared ?? [], (a, b) => a === b)) {
    syncRouteStyles(map, selected, compared);
  }
  renderedRouting.set(source, { frame, state });
}
