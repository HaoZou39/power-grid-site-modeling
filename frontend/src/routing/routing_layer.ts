import type { Feature, FeatureCollection, Geometry, LineString, Polygon } from "geojson";
import maplibregl, { type Map, type GeoJSONSource, type ExpressionSpecification, type LineLayerSpecification, type FilterSpecification } from "maplibre-gl";
import type { BuildingCluster, ClusterOverlay } from "./building_cluster_types.js";
import type { LocalPoint, SiteFrame } from "../map/site_frame.js";
import type { ExistingPowerLine, RoutingRegion } from "./routing_edit.js";
import { EXISTING_LINE_COLOR } from "./routing_edit.js";
import { routeMetricsPending, violationHighlight } from "./routing_result.js";
import type { RoutingReference, RoutingSolution } from "./routing_result.js";
import type { RoutingTool } from "./routing_interaction.js";
import { routingRegionKind } from "./routing_interaction.js";
import { routingCompareColor } from "./routing_compare.js";

const FORBIDDEN_REGION_COLOR = { no_tower: "#a96432", no_cross: "#ff5a6a" } as const;
export const ROUTING_CORRIDOR_COLOR = "#7dfff1";
const VIOLATION_COLOR = "#ff3b30";
const POINT_FILTER: FilterSpecification = ["all", ["==", ["geometry-type"], "Point"], ["!=", ["get", "kind"], "corridor-tower-density"]];
const BOUNDARY_FILTER: FilterSpecification = ["all", ["!=", ["get", "kind"], "route"], ["!=", ["get", "kind"], "corridor-density"], ["!=", ["get", "kind"], "violation-span"], ["!=", ["get", "kind"], "trial-displacement"]];

export type RoutingInspection = {
  kind: "route" | "tower" | "endpoint";
  pointIndex?: number;
  spanIndex?: number;
  endpoint?: "start" | "end";
  anchor?: { x: number; y: number };
};

export type RoutingCorridorView = {
  bands: { id: string; color: string; routes: { id: string; points: RoutingSolution["points"] }[] }[];
  paddingM: number;
  focusedGroupId: string | null;
  showTowerDensity: boolean;
  cameraCommand?: { kind: "focus"; points: readonly LocalPoint[]; token?: number } | { kind: "overview"; token?: number };
};

export type RoutingMapState = {
  active: boolean;
  picking: boolean;
  mode: RoutingTool | null;
  start: LocalPoint | null;
  end: LocalPoint | null;
  checkpoint?: { entry: LocalPoint | null; exit: LocalPoint | null } | null;
  regions: (RoutingRegion & { id: string; index: number })[];
  clusters?: ClusterOverlay[];
  highriseClearance?: number;
  reference?: RoutingReference | null;
  regionFocus?: { points: LocalPoint[]; token?: number } | null;
  inspectedCluster?: string;
  onCluster?: (id: string) => void;
  existingLines?: readonly ExistingPowerLine[];
  /** 未作为既有线路的收藏，只画虚线参考，不参与约束。 */
  referenceFavorites?: readonly ExistingPowerLine[];
  cursor?: LocalPoint | null;
  draft: LocalPoint[];
  routes: RoutingSolution[];
  selectedId: string | null;
  compared?: readonly string[];
  routeNumbers?: Readonly<Record<string, number>>;
  towerRouteIds?: readonly string[];
  towerEditRouteId?: string | null;
  addingTowerRouteId?: string | null;
  deletingTowerRouteId?: string | null;
  corridorView?: RoutingCorridorView | null;
  towerRadius: number;
  onPick: (point: LocalPoint) => void;
  onCursor?: (point: LocalPoint) => void;
  onPreviewStroke: (points: LocalPoint[]) => void;
  onFinishStroke: (points: LocalPoint[]) => void;
  onBoxClick: (point: LocalPoint) => void;
  onBoxMove: (point: LocalPoint) => void;
  onMoveEndpoint: (which: "start" | "end", point: LocalPoint) => void;
  onMoveTower?: (routeId: string, pointIndex: number, point: LocalPoint) => void;
  onAddTower?: (routeId: string, point: LocalPoint) => void;
  onDeleteTower?: (routeId: string, pointIndex: number) => void;
  onEraseRoute?: (routeId: string) => void;
  onEraseRegion: (id: string, kind: RoutingRegion["kind"] | "building_cluster") => void;
  onEraseExistingLine?: (id: string) => void;
  onEraseFavoriteRoute?: (id: string) => void;
  onSelect: (id: string, inspection?: RoutingInspection) => void;
  onSelectFavorite?: (id: string) => void;
  onDeselect?: () => void;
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

const clusterColors = { candidate: "#f6b83e", selected: "#2dbaea", active: "#e76887" };
const clusterShapes = new WeakMap<SiteFrame, WeakMap<BuildingCluster, Polygon>>();
function clusterShape(frame: SiteFrame, zone: BuildingCluster): Polygon {
  let cache = clusterShapes.get(frame);
  if (!cache) { cache = new WeakMap(); clusterShapes.set(frame, cache); }
  let polygon = cache.get(zone);
  if (!polygon) {
    polygon = { type: "Polygon", coordinates: zone.rings.map(ring => ring.map(([x, y]) => projectPoint(frame, { x, y }))) };
    cache.set(zone, polygon);
  }
  return polygon;
}

export function routingFeatures(frame: SiteFrame, state: RoutingMapState | null): FeatureCollection {
  const features: Feature[] = [];
  if (!state?.active) return { type: "FeatureCollection", features };
  const selected = state.routes.find((route) => route.id === state.selectedId);
  const marks = selected ? violationHighlight(selected) : { towers: [], spans: [], endpoints: [] };
  const violatedTowers = new Set(marks.towers);
  const violatedEndpoints = new Set(marks.endpoints);
  const xy = (point: LocalPoint) => projectPoint(frame, point);
  const add = (geometry: Geometry, properties: Record<string, unknown>) => features.push({ type: "Feature", geometry, properties });
  for (const [point, color, label, endpoint] of [[state.start, "#39d8b0", "起点", "start"], [state.end, "#ff8391", "终点", "end"]] as const) {
    if (!point) continue;
    const violated = violatedEndpoints.has(endpoint);
    add({ type: "Point", coordinates: xy(point) }, { kind: "endpoint", color: violated ? VIOLATION_COLOR : color, label, endpoint, ...(violated ? { violation: true } : {}) });
  }
  if (state.checkpoint?.entry && state.checkpoint?.exit) {
    add({ type: "LineString", coordinates: [xy(state.checkpoint.entry), xy(state.checkpoint.exit)] },
      { kind: "checkpoint-span", color: "#00d4ff", boundary_width: 3.5 });
  }
  for (const [point, label, role] of [
    [state.checkpoint?.entry ?? null, "卡口入口塔", "entry"],
    [state.checkpoint?.exit ?? null, "卡口出口塔", "exit"],
  ] as const) {
    if (!point) continue;
    add({ type: "Point", coordinates: xy(point) }, { kind: "checkpoint", checkpoint_role: role, color: "#00d4ff", label });
  }
  for (const band of state.corridorView?.bands ?? []) {
    for (const route of band.routes) if (route.points.length > 1) {
      const { line } = projectRoute(frame, route.points);
      if (state.corridorView?.focusedGroupId == null) {
        add(line, {
          kind: "corridor-density", corridor_id: band.id, color: band.color || ROUTING_CORRIDOR_COLOR,
          opacity: band.routes.length ? 1 - Math.pow(1 - .42, 1 / band.routes.length) : 0,
        });
      }
      if (state.corridorView?.showTowerDensity) for (const [index, point] of route.points.entries()) if (point.role === "tower") {
        add({ type: "Point", coordinates: line.coordinates[index] }, { kind: "corridor-tower-density" });
      }
    }
  }
  for (const { zone, stage, pendingRemoval, selectable } of state.clusters ?? []) {
    add(clusterShape(frame, zone), { kind: "building-cluster", cluster_id: zone.id, selectable,
      ...(stage === "active" ? { region_id: zone.id, region_kind: "building_cluster" } : {}),
      color: clusterColors[stage], fill_opacity: pendingRemoval ? .06 : stage === "candidate" ? .16 : .34,
      boundary_width: state.inspectedCluster === zone.id ? 4 : stage === "candidate" ? 1.5 : 2.5 });
  }
  for (const region of state.regions) {
    if (region.points.length < 3) continue;
    add({ type: "Polygon", coordinates: [[...region.points, region.points[0]].map(xy)] },
      { kind: "zone", region_id: region.id, region_kind: region.kind, region_index: region.index, color: FORBIDDEN_REGION_COLOR[region.kind] });
  }
  for (const line of state.existingLines ?? []) {
    if (line.points.length < 2) continue;
    add({ type: "LineString", coordinates: line.points.map(xy) }, { kind: "existing-line", line_id: line.id, color: EXISTING_LINE_COLOR, width: 3 });
  }
  for (const line of state.referenceFavorites ?? []) {
    if (line.points.length < 2) continue;
    add({ type: "LineString", coordinates: line.points.map(xy) }, { kind: "existing-line", line_id: line.id, color: EXISTING_LINE_COLOR, width: 3, dashed: true });
  }
  const drawingLine = state.mode === "existing_line";
  const preview = drawingLine && state.cursor && state.draft.length ? [...state.draft, state.cursor] : state.draft;
  if (preview.length > 1) add({ type: "LineString", coordinates: preview.map(xy) },
    { kind: drawingLine ? "existing-line" : "zone", color: drawingLine ? EXISTING_LINE_COLOR : FORBIDDEN_REGION_COLOR[routingRegionKind(state.mode) ?? "no_cross"] });
  if (drawingLine) for (const point of state.draft) add({ type: "Point", coordinates: xy(point) }, { kind: "existing-vertex", color: EXISTING_LINE_COLOR });
  // Keep diagnostic features out of normal route picking, tower editing and erasing.
  if (state.reference) {
    const { route } = state.reference;
    const flags = violationHighlight(route);
    const coords = projectRoute(frame, route.points).line.coordinates;
    const color = state.reference.kind === "near" ? "#ffbf52" : "#32dfdc";
    if (state.reference.kind === "relocated") {
      const point = coords[state.reference.endpoint === "start" ? 0 : coords.length - 1];
      add({ type: "LineString", coordinates: [xy(state.reference.original), point] },
        { kind: "trial-displacement", color: "#fff", boundary_width: 2 });
      add({ type: "Point", coordinates: point }, { kind: "trial-endpoint", color });
    }
    add({ type: "LineString", coordinates: coords }, { kind: "reference-line", color, boundary_width: 3.5 });
    for (const i of flags.spans) {
      add({ type: "LineString", coordinates: coords.slice(i - 1, i + 1) }, { kind: "violation-span", color: VIOLATION_COLOR });
    }
    for (let i = 1; i < coords.length - 1; i++) {
      const violation = flags.towers.includes(i);
      add({ type: "Point", coordinates: coords[i] },
        { kind: "reference-tower", color: violation ? VIOLATION_COLOR : color, violation });
    }
  }
  const towerIds = visibleTowerRoutes(state);
  for (const route of state.routes) {
    const projected = projectRoute(frame, route.points);
    add(projected.line, { kind: "route", route_id: route.id });
    const selectedRoute = route.id === state.selectedId;
    if (selectedRoute) for (const span of marks.spans) {
      const coordinates = projected.line.coordinates.slice(span - 1, span + 1);
      if (coordinates.length === 2) add({ type: "LineString", coordinates }, { kind: "violation-span", route_id: route.id, color: VIOLATION_COLOR });
    }
    if (!towerIds.has(route.id)) continue;
    for (const [pointIndex, point] of route.points.entries()) {
      if (point.role !== "tower") continue;
      const violated = selectedRoute && violatedTowers.has(pointIndex);
      const cost = routeMetricsPending(route) ? undefined : route.tower_costs?.[pointIndex - 1];
      const fixed = point.fixed_checkpoint === true;
      add({ type: "Point", coordinates: projected.line.coordinates[pointIndex] },
        { kind: "tower", tower_type: cost?.tower_type, iced: cost?.iced, color: violated ? VIOLATION_COLOR : fixed ? "#00d4ff" : "#ff8f7a", route_id: route.id, point_index: pointIndex, ...(fixed ? { fixed_checkpoint: true } : {}), ...(violated ? { violation: true } : {}) });
    }
    if (state.towerRadius > 0) {
      for (const [index, polygon] of projectFootprints(frame, route.points, state.towerRadius, projected).entries()) {
        const violated = selectedRoute && violatedTowers.has(index + 1);
        add(polygon, { kind: "footprint", color: violated ? VIOLATION_COLOR : "#ffe1a2" });
      }
    }
  }
  for (const point of selectedCrossings(state)) {
    add({ type: "Point", coordinates: xy(point) }, { ...point, kind: "existing-crossing", color: "#ff5a6a" });
  }
  return { type: "FeatureCollection", features };
}

function sameItems<T>(a: readonly T[], b: readonly T[], equal: (left: T, right: T) => boolean): boolean {
  return a === b || (a.length === b.length && a.every((item, i) => equal(item, b[i])));
}

function samePoint(a: LocalPoint | null | undefined, b: LocalPoint | null | undefined): boolean {
  return a === b || (!!a && !!b && a.x === b.x && a.y === b.y);
}

function selectedCrossings(state: RoutingMapState) {
  return state.routes.find((route) => route.id === state.selectedId)?.existing_line_crossings ?? [];
}

function sameGeometry(a: RoutingMapState | null, b: RoutingMapState | null): boolean {
  if (a === b) return true;
  if (!a || !b || !samePoint(a.start, b.start) || !samePoint(a.end, b.end)
      || !samePoint(a.checkpoint?.entry, b.checkpoint?.entry) || !samePoint(a.checkpoint?.exit, b.checkpoint?.exit)
      || a.towerRadius !== b.towerRadius) return false;
  if (a.reference !== b.reference || a.clusters !== b.clusters || a.inspectedCluster !== b.inspectedCluster) return false;
  if (!sameItems(a.regions, b.regions, (left, right) => left.id === right.id && left.index === right.index && left.kind === right.kind && left.points === right.points)) return false;
  if (!sameItems(a.existingLines ?? [], b.existingLines ?? [], (left, right) => left.id === right.id && left.points === right.points)) return false;
  if (!sameItems(a.referenceFavorites ?? [], b.referenceFavorites ?? [], (left, right) => left.id === right.id && left.points === right.points)) return false;
  const drawLine = a.mode === "existing_line";
  if (drawLine !== (b.mode === "existing_line") || (drawLine && a.draft.length > 0 && !samePoint(a.cursor, b.cursor))) return false;
  if (!sameItems(a.draft, b.draft, samePoint) || (a.draft.length > 1 && routingRegionKind(a.mode) !== routingRegionKind(b.mode))) return false;
  if ((a.corridorView?.showTowerDensity ?? false) !== (b.corridorView?.showTowerDensity ?? false)
      || (a.corridorView?.focusedGroupId == null) !== (b.corridorView?.focusedGroupId == null)
      || !sameItems(a.corridorView?.bands ?? [], b.corridorView?.bands ?? [], (left, right) => left.id === right.id
        && left.color === right.color && sameItems(left.routes, right.routes, (one, other) => one.id === other.id && one.points === other.points))
      || !sameItems(selectedCrossings(a), selectedCrossings(b), (p, q) => samePoint(p, q) && p.dataset_id === q.dataset_id && p.version === q.version && p.record_id === q.record_id)) return false;
  const priorTowers = visibleTowerRoutes(a), nextTowers = visibleTowerRoutes(b);
  return violationFeatureKey(a) === violationFeatureKey(b)
    && sameItems(a.routes, b.routes, (left, right) => left.id === right.id && left.points === right.points
      && left.tower_costs === right.tower_costs && routeMetricsPending(left) === routeMetricsPending(right))
    && b.routes.every(({ id }) => priorTowers.has(id) === nextTowers.has(id));
}

function violationFeatureKey(state: RoutingMapState): string {
  const route = state.selectedId ? state.routes.find((item) => item.id === state.selectedId) : undefined;
  if (!route) return "";
  const marks = violationHighlight(route);
  if (!marks.towers.length && !marks.spans.length && !marks.endpoints.length) return "";
  return `${route.id}:${marks.towers.join()}:${marks.spans.join()}:${marks.endpoints.join()}`;
}

function syncRouteStyles(map: Map, selectedId: string | null, compared: readonly string[], corridorView: RoutingCorridorView | null): void {
  const routeId: ExpressionSpecification = ["get", "route_id"];
  const selected: ExpressionSpecification = ["==", routeId, selectedId ?? ""];
  const inComparison: ExpressionSpecification = ["in", routeId, ["literal", compared]];
  const priority: ExpressionSpecification = ["case", selected, 2, inComparison, 1, 0];
  const corridorColors = corridorView?.bands.flatMap((band) => band.routes.flatMap(({ id }) => [id, band.color])) ?? [];
  let color: string | ExpressionSpecification = corridorColors.length
    ? ["match", routeId, ...corridorColors, "#ba9cfa"] as ExpressionSpecification
    : "#ba9cfa";
  if (compared.length) {
    color = ["match", routeId, ...compared.flatMap((id, index) => [id, routingCompareColor(index)]), color] as ExpressionSpecification;
  }
  map.setLayoutProperty("routing-lines", "line-sort-key", priority);
  map.setPaintProperty("routing-lines", "line-color", ["case", selected, "#49e4cf", color]);
  map.setPaintProperty("routing-lines", "line-width", ["case", selected, 4, inComparison, 3, corridorView ? 3.5 : 2]);
  map.setPaintProperty("routing-lines", "line-opacity", ["case", ["any", selected, inComparison], 1, corridorView ? 1 : .65]);
  const isTower: ExpressionSpecification = ["==", ["get", "kind"], "tower"];
  map.setLayoutProperty("routing-points", "circle-sort-key", ["case", isTower, priority, -1]);
  map.setPaintProperty("routing-points", "circle-color", ["case", ["==", ["get", "violation"], true], VIOLATION_COLOR, ["==", ["get", "fixed_checkpoint"], true], "#00d4ff", ["all", isTower, selected], "#ffe1a2", ["get", "color"]]);
}

const renderedRouting = new WeakMap<GeoJSONSource, { frame: SiteFrame; state: RoutingMapState | null }>();

const mercatorScale = new WeakMap<SiteFrame, number>();

export function syncRoutingLayer(map: Map, frame: SiteFrame, state: RoutingMapState | null): void {
  state = state?.active ? state : null;
  // MapLibre's world is 512 px at zoom 0, independently of the raster tile size.
  const paddingM = state?.corridorView?.paddingM ?? 0;
  let metersToWorld = mercatorScale.get(frame);
  const clearanceM = state?.highriseClearance ?? 0;
  if ((paddingM || clearanceM) && metersToWorld === undefined) {
    metersToWorld = maplibregl.MercatorCoordinate.fromLngLat(frame.ring()[0]).meterInMercatorCoordinateUnits();
    mercatorScale.set(frame, metersToWorld);
  }
  const widthAtZoom0 = paddingM * 2 * (metersToWorld ?? 0) * 512;
  const densityWidth: NonNullable<LineLayerSpecification["paint"]>["line-width"] =
    ["interpolate", ["exponential", 2], ["zoom"], 8, widthAtZoom0 * 2 ** 8, 22, widthAtZoom0 * 2 ** 22];
  const clearanceWidth: NonNullable<LineLayerSpecification["paint"]>["line-width"] =
    ["interpolate", ["exponential", 2], ["zoom"], 0, 1024 * clearanceM * (metersToWorld ?? 0), 24, 2 ** 24 * 1024 * clearanceM * (metersToWorld ?? 0)];
  if (!map.getSource("routing")) {
    map.addSource("routing", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    map.addLayer({ id: "routing-fill", source: "routing", type: "fill", filter: ["==", ["geometry-type"], "Polygon"],
      paint: { "fill-color": ["get", "color"], "fill-opacity": ["coalesce", ["get", "fill_opacity"], .18] } });
    map.addLayer({ id: "routing-boundaries", source: "routing", type: "line", filter: BOUNDARY_FILTER,
      paint: { "line-color": ["get", "color"], "line-width": ["coalesce", ["get", "boundary_width"], ["case", ["==", ["get", "kind"], "existing-line"], 3, 1.5]],
        "line-opacity": ["coalesce", ["get", "boundary_opacity"], 1],
        // 虚线收藏与其他边界共用一层，点选和橡皮擦命中不变；[1, 0] 即实线。
        "line-dasharray": ["case", ["==", ["get", "dashed"], true], ["literal", [2, 1.5]], ["literal", [1, 0]]] } });
    map.addLayer({ id: "routing-trial-move", source: "routing", type: "line", filter: ["==", ["get", "kind"], "trial-displacement"],
      paint: { "line-color": "#fff", "line-width": 2.5, "line-dasharray": [2, 2] } });
    map.addLayer({ id: "routing-zone-highlight", source: "routing", type: "line", filter: ["==", ["get", "region_id"], ""],
      paint: { "line-color": "#ffe08a", "line-width": 4 } });
    map.addLayer({ id: "routing-existing-highlight", source: "routing", type: "line", filter: ["==", ["get", "line_id"], ""],
      paint: { "line-color": "#ffe08a", "line-width": 6 } });
    map.addLayer({ id: "routing-lines", source: "routing", type: "line", filter: ["==", ["get", "kind"], "route"],
      paint: { "line-color": "#ba9cfa", "line-width": 2, "line-opacity": .65 } });
    map.addLayer({ id: "routing-violation-lines", source: "routing", type: "line", filter: ["==", ["get", "kind"], "violation-span"],
      paint: { "line-color": VIOLATION_COLOR, "line-width": 5 } });
    map.addLayer({ id: "routing-points", source: "routing", type: "circle", filter: POINT_FILTER,
      paint: { "circle-color": ["get", "color"], "circle-opacity": 1,
        "circle-radius": ["case", ["==", ["get", "kind"], "endpoint"], 7, ["==", ["get", "kind"], "trial-endpoint"], 8, ["==", ["get", "kind"], "checkpoint"], 6.5, ["==", ["get", "fixed_checkpoint"], true], 6, 4],
        "circle-stroke-color": "#102e37", "circle-stroke-width": 1.5,
        "circle-stroke-opacity": 1 } });
  }
  // Keep the existing center point as the common click and drag target.
  if (!map.getLayer("routing-turn-towers")) map.addLayer({ id: "routing-turn-towers", source: "routing", type: "circle",
    filter: ["==", ["get", "tower_type"], "turn"], paint: { "circle-radius": 7, "circle-color": "#ffcd75",
      "circle-stroke-color": "#42331f", "circle-stroke-width": 1 } }, "routing-points");
  if (!map.getLayer("routing-steel-towers")) map.addLayer({ id: "routing-steel-towers", source: "routing", type: "circle",
    filter: ["==", ["get", "tower_type"], "steel_pipe"], paint: { "circle-radius": 7, "circle-color": "#dce4ed",
      "circle-stroke-color": "#435261", "circle-stroke-width": 1 } }, "routing-points");
  if (!map.getLayer("routing-iced-towers")) map.addLayer({ id: "routing-iced-towers", source: "routing", type: "circle",
    filter: ["==", ["get", "iced"], true], paint: { "circle-radius": 10, "circle-opacity": 0,
      "circle-stroke-color": "#48e9ff", "circle-stroke-width": 2, "circle-stroke-opacity": 1 } }, "routing-points");
  const before = map.getLayer("routing-boundaries") ? "routing-boundaries" : undefined;
  if (!map.getLayer("routing-violation-lines")) map.addLayer({ id: "routing-violation-lines", source: "routing", type: "line",
    filter: ["==", ["get", "kind"], "violation-span"], paint: { "line-color": VIOLATION_COLOR, "line-width": 5 } },
    map.getLayer("routing-points") ? "routing-points" : undefined);
  if (!map.getLayer("routing-existing-highlight")) map.addLayer({ id: "routing-existing-highlight", source: "routing", type: "line",
    filter: ["==", ["get", "line_id"], ""], paint: { "line-color": "#ffe08a", "line-width": 6 } },
    map.getLayer("routing-lines") ? "routing-lines" : undefined);
  if (!map.getLayer("routing-highrise-setback")) map.addLayer({id: "routing-highrise-setback", source: "routing", type: "line",
    filter: ["==", ["get", "region_kind"], "building_cluster"], layout: {"line-join":"round", "line-cap":"round"},
    paint: {"line-width":clearanceWidth, "line-color":"#e76887", "line-opacity":0.23} }, before);
  if (JSON.stringify(map.getPaintProperty("routing-highrise-setback", "line-width")) !== JSON.stringify(clearanceWidth)) {
    map.setPaintProperty("routing-highrise-setback", "line-width", clearanceWidth);
  }
  if (!map.getLayer("routing-tower-density")) map.addLayer({ id: "routing-tower-density", source: "routing", type: "heatmap",
    filter: ["==", ["get", "kind"], "corridor-tower-density"],
    paint: { "heatmap-radius": 22, "heatmap-intensity": 1, "heatmap-opacity": .85,
      "heatmap-color": ["interpolate", ["linear"], ["heatmap-density"], 0, "rgba(255,185,53,0)",
        .3, "rgba(255,185,53,.15)", .6, "rgba(255,140,30,.52)", 1, "rgba(191,53,13,.88)"] } }, before);
  if (!map.getLayer("routing-corridor-density")) map.addLayer({ id: "routing-corridor-density", source: "routing", type: "line",
    filter: ["==", ["get", "kind"], "corridor-density"],
    paint: { "line-color": ["get", "color"], "line-opacity": ["get", "opacity"], "line-width": densityWidth } }, before);
  // Existing sources survive hot reload; refresh both filters when adding density features.
  for (const [id, filter] of [["routing-points", POINT_FILTER], ["routing-boundaries", BOUNDARY_FILTER]] as const) {
    if (JSON.stringify(map.getFilter(id)) !== JSON.stringify(filter)) map.setFilter(id, filter);
  }
  if (JSON.stringify(map.getPaintProperty("routing-corridor-density", "line-width")) !== JSON.stringify(densityWidth)) {
    map.setPaintProperty("routing-corridor-density", "line-width", densityWidth);
  }
  const source = map.getSource("routing") as GeoJSONSource;
  const previous = renderedRouting.get(source);
  if (!previous || previous.frame !== frame || !sameGeometry(previous.state, state)) {
    source.setData(routingFeatures(frame, state));
  }
  const selected = state?.selectedId ?? null, compared = state?.compared ?? [];
  const corridorView = state?.corridorView ?? null;
  const corridorChanged = !sameItems(corridorView?.bands ?? [], previous?.state?.corridorView?.bands ?? [], (left, right) => left.id === right.id
    && left.color === right.color && sameItems(left.routes, right.routes, (one, other) => one.id === other.id));
  if (!previous || selected !== (previous.state?.selectedId ?? null) || Boolean(corridorView) !== Boolean(previous.state?.corridorView)
      || corridorChanged
      || !sameItems(compared, previous.state?.compared ?? [], (a, b) => a === b)) {
    syncRouteStyles(map, selected, compared, corridorView);
  }
  renderedRouting.set(source, { frame, state });
}
