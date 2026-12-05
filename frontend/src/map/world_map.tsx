import { useEffect, useRef, useState } from "react";
import type { MutableRefObject } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { basemapStyle, initialView } from "./basemap";
import type { LocalPoint, SiteFrame } from "./site_frame";
import { containShift, continuousLngLatRing, measureMapPadding, paddedView, screenBounds, siteLngLatBounds } from "./site_viewport";
import type { ViewportPadding } from "./site_viewport";
import { RECOMMEND_COLORS, addSiteLayers, adminBoundaryLabels, emptyAgentPreview, syncConstructionFeasibilityOverlay } from "./site_overlay";
import type { AgentPreview, ConstructionFeasibilityLayer, ElevationLayer, FavoriteOverlayPoint, LanduseCorrection, LanduseDraftKind, LanduseLayer, LandusePreviewShape, RegionVisibility, RoadSegment } from "./site_overlay";
import type { BuildingFootprint } from "./building_footprint";
import type { ExclusionZone } from "./exclusion_sketch";
import type { SchemeTarget, ViewportPoint } from "./scheme_connector";
import type { SchemeAnchor, SchemeProjection, SchemeScreenRect } from "./scheme_panel_geometry";
import { sameScreenRects } from "./scheme_panel_geometry";
import { isBoxTool, isLanduseSketchTool, isLoopTool } from "./toolbar_commands";
import type { MapToolName } from "./toolbar_commands";
import { pointInLanduseRing } from "./landuse_sketch";
import { captureMapScene, paintWorkspace } from "./scene_export_map";
import type { SceneCaptureRequest, WorkspacePaint } from "./scene_export_map";
import { syncRoutingLayer } from "../routing/routing_layer";
import type { RoutingCorridorView, RoutingInspection, RoutingMapState } from "../routing/routing_layer";
import { routingBox, routingLoop } from "../routing/routing_interaction";
import { showPowerDetails, powerFeatureAt } from "./power_line_overlay";
import { nearestRoutingSpan, routingHoverText } from "../routing/routing_hover";
import { FAVORITE_ROUTE_PREFIX } from "../routing/route_favorites";

const ERASER_CURSOR_SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32"><path d="M5 21 17 5a3 3 0 0 1 4.2-.6l5.4 4.2a3 3 0 0 1 .5 4.2L17.5 25H8.2Z" fill="#f6fbff" stroke="#06202b" stroke-width="2"/><path d="m11 18 7 5" fill="none" stroke="#ff7d8c" stroke-width="4"/><circle cx="6" cy="25" r="2.2" fill="#ffe08a" stroke="#06202b"/></svg>`;
const ERASER_CURSOR = `url("data:image/svg+xml,${encodeURIComponent(ERASER_CURSOR_SVG)}") 6 25, pointer`;

type EraseTarget =
  | { kind: "origin" }
  | { kind: "region"; id: string }
  | { kind: "favorite"; id: string }
  | { kind: "pose"; id: string }
  | { kind: "landuse"; id: string }
  | { kind: "routing-region"; index: number }
  | { kind: "routing-route"; id: string }
  | { kind: "routing-favorite-line"; id: string }
  | { kind: "routing-existing-line"; id: string }
  | null;

export type WorldMapCapture = {
  captureScene: (request: SceneCaptureRequest) => Promise<Blob>;
};

export function WorldMap({
  frame,
  tool,
  zones,
  draft,
  footprints,
  landuseLayers,
  landuseEdits,
  landuseDraft,
  landuseDraftKind,
  showLanduseOutlines,
  landusePreview,
  elevationLayer,
  feasibilityLayer,
  protectedFarmlandLayer,
  roadSegments,
  roadKinds,
  roadsVisible,
  sharedPowerFeatures = null,
  adminBoundaries = null,
  adminBoundariesVisible = false,
  regionVisibility,
  haulPath,
  origin,
  favoritePoints,
  preview = emptyAgentPreview,
  focusToken,
  focusSite = null,
  onAddDraftPoint,
  onPreviewStroke,
  onFinishStroke,
  onPreviewLanduseDraft,
  onFinishLanduseDraft,
  onDeleteLanduseEdit,
  onCloseDraft,
  onDrawOutside,
  onPickPoint,
  onPickOrigin,
  onSelectFootprint,
  onEraseOrigin,
  onEraseZone,
  onEraseFavorite,
  onErasePose,
  onBoxClick,
  onBoxMove,
  onMoveFootprint,
  onFinishMove,
  onSchemeTarget,
  onSchemeObstacles,
  schemeDetailsOpen,
  schemePlacementRequest,
  routingInspection,
  onRoutingProjection,
  onCreatePose,
  onSelectFavorite,
  captureRef,
  routing = null,
  rectSelecting = false,
  rectSelectingSites = false,
  onRectSelect,
  onRectSelectCancel,
  buildPreviewRing = null,
  buildPreviewFocusToken = 0,
}: {
  frame: SiteFrame;
  tool: MapToolName;
  zones: readonly ExclusionZone[];
  draft: readonly LocalPoint[];
  footprints: readonly BuildingFootprint[];
  landuseLayers: readonly LanduseLayer[];
  landuseEdits: readonly LanduseCorrection[];
  landuseDraft: readonly LocalPoint[];
  landuseDraftKind: LanduseDraftKind;
  showLanduseOutlines: boolean;
  landusePreview: readonly LandusePreviewShape[];
  elevationLayer: ElevationLayer | null;
  feasibilityLayer: ConstructionFeasibilityLayer | null;
  protectedFarmlandLayer: { url: string; visible: boolean } | null;
  roadSegments: readonly RoadSegment[];
  roadKinds: readonly number[];
  roadsVisible: boolean;
  sharedPowerFeatures?: GeoJSON.FeatureCollection | null;
  adminBoundaries?: GeoJSON.FeatureCollection | null;
  adminBoundariesVisible?: boolean;
  regionVisibility: RegionVisibility;
  haulPath: readonly LocalPoint[];
  origin: LocalPoint | null;
  favoritePoints: readonly FavoriteOverlayPoint[];
  preview?: AgentPreview;
  focusToken: number;
  focusSite?: { token: number; x: number; y: number } | null;
  onAddDraftPoint: (point: LocalPoint) => void;
  onPreviewStroke: (points: LocalPoint[]) => void;
  onFinishStroke: (points: LocalPoint[]) => void;
  onPreviewLanduseDraft: (points: LocalPoint[]) => void;
  onFinishLanduseDraft: (points: LocalPoint[]) => void;
  onDeleteLanduseEdit: (editId: string) => void;
  onCloseDraft: () => void;
  onDrawOutside: () => void;
  onPickPoint: (point: LocalPoint) => void;
  onPickOrigin: (point: LocalPoint) => void;
  onSelectFootprint: (id: string) => void;
  onEraseOrigin: () => void;
  onEraseZone: (id: string) => void;
  onEraseFavorite: (id: string) => void;
  onErasePose: (id: string) => void;
  onBoxClick: (point: LocalPoint) => void;
  onBoxMove: (point: LocalPoint) => void;
  onMoveFootprint: (dx: number, dy: number) => void;
  onFinishMove: () => void;
  onSchemeTarget: (point: SchemeTarget | null) => void;
  onSchemeObstacles: (rects: SchemeScreenRect[], source: object, request: string, anchor: SchemeAnchor | null) => void;
  schemeDetailsOpen: boolean;
  schemePlacementRequest: string;
  routingInspection?: RoutingInspection | null;
  onRoutingProjection?: (value: SchemeProjection | null) => void;
  onCreatePose: (point: LocalPoint) => void;
  onSelectFavorite: (favoriteId: string) => void;
  captureRef?: MutableRefObject<WorldMapCapture | null>;
  routing?: RoutingMapState | null;
  /** A drag reports two WGS84 corners for scene creation or site selection. */
  rectSelecting?: boolean;
  rectSelectingSites?: boolean;
  onRectSelect?: (a: { lng: number; lat: number }, b: { lng: number; lat: number }) => void;
  onRectSelectCancel?: () => void;
  /** Closed WGS84 ring of a scene square that has not been built yet. */
  buildPreviewRing?: readonly [number, number][] | null;
  buildPreviewFocusToken?: number;
}) {
  const rectSelectingRef = useRef(rectSelecting);
  rectSelectingRef.current = rectSelecting;
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const lastCorridorCommand = useRef<RoutingCorridorView["cameraCommand"]>(undefined);
  const [ready, setReady] = useState(false);
  const powerPopup = useRef<maplibregl.Popup | null>(null);
  useEffect(() => () => { powerPopup.current?.remove(); powerPopup.current = null; }, [ready, sharedPowerFeatures]);
  const routingRef = useRef(routing);
  const routingCursor = useRef<maplibregl.Popup | null>(null);
  const routingHover = useRef<maplibregl.Popup | null>(null);
  routingRef.current = routing;
  useEffect(() => {
    if (mapRef.current && ready && !captureLock.current) {
      syncRoutingLayer(mapRef.current, frame, routing);
      syncWorkspaceInteraction(mapRef.current, tool, routing);
      routingHover.current?.remove();
      routingHover.current = null;
      if (routing?.mode !== "start" && routing?.mode !== "end") {
        routingCursor.current?.remove();
        routingCursor.current = null;
      }
    }
  }, [ready, frame, routing, tool]);
  const [hoveredZoneId, setHoveredZoneId] = useState<string | null>(null);
  const hoveredZone = useRef<string | null>(null);
  const [originHovered, setOriginHovered] = useState(false);
  const hoveredOrigin = useRef(false);
  const erasePopup = useRef<maplibregl.Popup | null>(null);
  const schemeTarget = useRef(onSchemeTarget);
  schemeTarget.current = onSchemeTarget;
  const lastSchemeTarget = useRef<SchemeTarget | null>(null);
  const projectionUpdate = useRef<(() => void) | null>(null);
  const selectedFootprint = footprints.find((item) => item.selected) ?? null;
  const selectedFootprintRef = useRef(selectedFootprint);
  selectedFootprintRef.current = selectedFootprint;
  const landuseEditsRef = useRef(landuseEdits);
  landuseEditsRef.current = landuseEdits;
  const schemeProjectionKey = selectedFootprint
    ? `${selectedFootprint.id}:${selectedFootprint.center.x}:${selectedFootprint.center.y}:${selectedFootprint.theta}:${selectedFootprint.widthM}:${selectedFootprint.heightM}`
    : "none";
  const handlers = useRef({
    onAddDraftPoint,
    onPreviewStroke,
    onFinishStroke,
    onPreviewLanduseDraft,
    onFinishLanduseDraft,
    onDeleteLanduseEdit,
    onCloseDraft,
    onDrawOutside,
    onPickPoint,
    onPickOrigin,
    onSelectFootprint,
    onEraseOrigin,
    onEraseZone,
    onEraseFavorite,
    onErasePose,
    onBoxClick,
    onBoxMove,
    onMoveFootprint,
    onFinishMove,
    onCreatePose,
    onSelectFavorite,
  });
  handlers.current = {
    onAddDraftPoint,
    onPreviewStroke,
    onFinishStroke,
    onPreviewLanduseDraft,
    onFinishLanduseDraft,
    onDeleteLanduseEdit,
    onCloseDraft,
    onDrawOutside,
    onPickPoint,
    onPickOrigin,
    onSelectFootprint,
    onEraseOrigin,
    onEraseZone,
    onEraseFavorite,
    onErasePose,
    onBoxClick,
    onBoxMove,
    onMoveFootprint,
    onFinishMove,
    onCreatePose,
    onSelectFavorite,
  };
  const gesture = useRef({
    stroke: [] as LocalPoint[],
    drawing: false,
    dragging: false,
    moved: false,
    skipClick: false,
    last: null as LocalPoint | null,
    routingEndpoint: null as "start" | "end" | null,
    routingTowerIndex: null as number | null,
  });
  const framing = useRef(false);
  const clamping = useRef(false);
  const buildPreviewActive = useRef(false);
  buildPreviewActive.current = (buildPreviewRing?.length ?? 0) >= 4;

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const map = new maplibregl.Map({
      container,
      style: basemapStyle(),
      center: initialView.center,
      zoom: initialView.zoom,
      bearing: 0,
      pitch: 0,
      dragRotate: false,
      touchPitch: false,
      attributionControl: { compact: true },
      canvasContextAttributes: { preserveDrawingBuffer: true },
    });
    map.touchZoomRotate.disableRotation();
    map.keyboard.disableRotation();
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-right");
    map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");
    map.on("load", () => {
      addSiteLayers(map, frame);
      mapRef.current = map;
      setReady(true);
    });
    return () => {
      map.remove();
      mapRef.current = null;
      setReady(false);
      if (captureRef) captureRef.current = null;
    };
  }, [frame]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    syncWorkspaceInteraction(map, tool, routingRef.current);
    if (tool !== "erase") {
      if (map.getLayer("footprint-erase")) map.setFilter("footprint-erase", ["==", ["get", "id"], ""]);
      if (map.getLayer("routing-zone-highlight")) map.setFilter("routing-zone-highlight", ["==", ["get", "region_index"], -1]);
      if (map.getLayer("routing-existing-highlight")) map.setFilter("routing-existing-highlight", ["==", ["get", "line_id"], ""]);
      hoveredZone.current = null;
      setHoveredZoneId(null);
      hoveredOrigin.current = false;
      setOriginHovered(false);
      erasePopup.current?.remove();
      erasePopup.current = null;
    }
  }, [tool, ready]);

  const captureLock = useRef(false);
  const paintRef = useRef<WorkspacePaint | null>(null);
  paintRef.current = {
    frame,
    routing,
    tool,
    zones,
    hoveredZoneId,
    draft,
    footprints,
    haulPath,
    origin,
    originHovered,
    preview,
    favoritePoints,
    landuseEdits,
    landuseDraft,
    landuseDraftKind,
    showLanduseOutlines,
    landusePreview,
    landuseLayers,
    elevationLayer,
    feasibilityLayer,
    protectedFarmlandLayer,
    roadSegments,
    roadKinds,
    roadsVisible,
    sharedPowerFeatures,
    adminBoundaries,
    adminBoundariesVisible,
    regionVisibility,
  };
  if (captureRef) {
    captureRef.current = {
      captureScene: (request) => {
        const map = mapRef.current;
        const paint = paintRef.current;
        if (!map || !ready || !paint) return Promise.reject(new Error("地图还没有准备好，不能导出。"));
        if (captureLock.current) return Promise.reject(new Error("正在生成图片，请稍候。"));
        captureLock.current = true;
        return captureMapScene(map, () => paintRef.current ?? paint, request).finally(() => {
          captureLock.current = false;
          const current = mapRef.current;
          if (current && paintRef.current) syncWorkspaceInteraction(current, paintRef.current.tool, routingRef.current);
        });
      },
    };
  }

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready || captureLock.current || !paintRef.current) return;
    paintWorkspace(map, paintRef.current);
    const currentRouting = routingRef.current;
    if (currentRouting?.active && currentRouting.picking) syncWorkspaceInteraction(map, tool, currentRouting);
  }, [tool, zones, hoveredZoneId, draft, footprints, haulPath, origin, originHovered, preview, favoritePoints, landuseEdits, landuseDraft, landuseDraftKind, showLanduseOutlines, landusePreview, landuseLayers, elevationLayer, protectedFarmlandLayer, roadSegments, roadKinds, roadsVisible, sharedPowerFeatures, adminBoundaries, adminBoundariesVisible, regionVisibility, ready, frame]);

  const feasibilityUrl = feasibilityLayer?.url ?? null;
  const feasibilityShown = feasibilityLayer?.visible ?? false;
  useEffect(() => {
    const map = mapRef.current;
    const paint = paintRef.current;
    if (!map || !ready || captureLock.current || !paint) return;
    syncConstructionFeasibilityOverlay(map, paint.feasibilityLayer, paint.frame);
  }, [feasibilityUrl, feasibilityShown, ready, frame]);

  useEffect(() => {
    if (origin || !hoveredOrigin.current) return;
    hoveredOrigin.current = false;
    setOriginHovered(false);
    erasePopup.current?.remove();
  }, [origin]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    const eraseTargetAt = (event: maplibregl.MapMouseEvent): EraseTarget => {
      if (routingRef.current?.active) {
        const point = frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat });
        const patch = [...landuseEditsRef.current].reverse().find((item) => pointInLanduseRing(point, item.points));
        if (patch) return { kind: "landuse", id: patch.id };
        if (!map.getLayer("routing-fill")) return null;
        const zone = map.queryRenderedFeatures(event.point, { layers: ["routing-fill"] })
          .find((item) => item.properties?.kind === "zone");
        const index = zone?.properties?.region_index;
        if (typeof index === "number" && Number.isInteger(index)) return { kind: "routing-region", index };
        // 收藏线与候选线重叠时先取消收藏，避免擦掉原实验方案。
        const favoriteLineId = map.getLayer("routing-boundaries") ? map.queryRenderedFeatures(event.point, { layers: ["routing-boundaries"] })
          .find((item) => item.properties?.kind === "existing-line" && typeof item.properties.line_id === "string"
            && String(item.properties.line_id).startsWith(FAVORITE_ROUTE_PREFIX))?.properties?.line_id : null;
        if (typeof favoriteLineId === "string") return { kind: "routing-favorite-line", id: favoriteLineId };
        const routeId = map.getLayer("routing-lines") ? map.queryRenderedFeatures(event.point, { layers: ["routing-lines"] })[0]?.properties?.route_id : null;
        if (typeof routeId === "string") return { kind: "routing-route", id: routeId };
        const lineId = map.getLayer("routing-boundaries") ? map.queryRenderedFeatures(event.point, { layers: ["routing-boundaries"] })
          .find((item) => item.properties?.kind === "existing-line" && typeof item.properties.line_id === "string"
            && !String(item.properties.line_id).startsWith(FAVORITE_ROUTE_PREFIX))?.properties?.line_id : null;
        return typeof lineId === "string" ? { kind: "routing-existing-line", id: lineId } : null;
      }
      if (map.getLayer("origin-dot") && map.queryRenderedFeatures(event.point, { layers: ["origin-dot"] }).length > 0) {
        return { kind: "origin" };
      }
      if (map.getLayer("favorite-fill")) {
        const favorite = map.queryRenderedFeatures(event.point, { layers: ["favorite-fill", "favorite-center", "favorite-line"] })[0];
        const id = favorite?.properties?.id;
        if (typeof id === "string" && id) return { kind: "favorite", id };
      }
      if (map.getLayer("footprint-fill")) {
        const pose = map.queryRenderedFeatures(event.point, { layers: ["footprint-fill", "footprint-line"] })[0];
        const id = pose?.properties?.id;
        if (typeof id === "string" && id) return { kind: "pose", id };
      }
      const local = frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat });
      const patch = [...landuseEditsRef.current].reverse().find((item) => pointInLanduseRing(local, item.points));
      if (patch) return { kind: "landuse", id: patch.id };
      if (!map.getLayer("forbidden-fill")) return null;
      const feature = map.queryRenderedFeatures(event.point, { layers: ["forbidden-fill"] })[0];
      const id = feature?.properties?.id;
      return typeof id === "string" && id ? { kind: "region", id } : null;
    };
    const setEraseHover = (target: EraseTarget, event?: maplibregl.MapMouseEvent) => {
      if (map.getLayer("footprint-erase")) map.setFilter("footprint-erase", ["==", ["get", "id"], target?.kind === "pose" ? target.id : ""]);
      if (map.getLayer("routing-zone-highlight")) map.setFilter("routing-zone-highlight", ["==", ["get", "region_index"], target?.kind === "routing-region" ? target.index : -1]);
      const highlightedLine = target?.kind === "routing-existing-line" || target?.kind === "routing-favorite-line" ? target.id : "";
      if (map.getLayer("routing-existing-highlight")) map.setFilter("routing-existing-highlight", ["==", ["get", "line_id"], highlightedLine]);
      const zoneId = target?.kind === "region" ? target.id : null;
      const originHit = target?.kind === "origin";
      if (hoveredZone.current !== zoneId) {
        hoveredZone.current = zoneId;
        setHoveredZoneId(zoneId);
      }
      if (hoveredOrigin.current !== originHit) {
        hoveredOrigin.current = originHit;
        setOriginHovered(originHit);
      }
      if (!target || !event) {
        erasePopup.current?.remove();
        return;
      }
      const popup = erasePopup.current ?? new maplibregl.Popup({
        closeButton: false,
        closeOnClick: false,
        offset: 14,
        className: "erase-tip",
      });
      erasePopup.current = popup;
      popup.setLngLat(event.lngLat).setText(target.kind === "origin" ? "点击删除进货原点" : target.kind === "favorite" ? "点击删除收藏点" : target.kind === "pose" ? "点击删除优化方案" : target.kind === "landuse" ? "点击删除土地类型图斑" : target.kind === "routing-route" ? "点击删除整条线路" : target.kind === "routing-favorite-line" ? "点击取消收藏" : target.kind === "routing-existing-line" ? "点击删除整条既有线路" : "点击删除").addTo(map);
    };
    const onClick = (event: maplibregl.MapMouseEvent) => {
      if (rectSelectingRef.current) return;
      const inspectPower = (props: Record<string, unknown>) => {
        powerPopup.current?.remove();
        powerPopup.current = showPowerDetails(map, event.lngLat, props);
      };
      const action = handlers.current;
      if (gesture.current.skipClick) {
        gesture.current.skipClick = false;
        return;
      }
      const currentRouting = routingRef.current;
      if (currentRouting?.active && currentRouting.picking) {
        const point = frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat });
        if (currentRouting.mode === "start" || currentRouting.mode === "end" || currentRouting.mode === "existing_line") currentRouting.onPick(point);
        else if (routingBox(currentRouting.mode)) currentRouting.onBoxClick(point);
        return;
      }
      if (currentRouting?.active && currentRouting.towerEditRouteId) {
        if (currentRouting.addingTowerRouteId) {
          currentRouting.onAddTower?.(currentRouting.addingTowerRouteId, frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat }));
        }
        return;
      }
      if (currentRouting?.active && currentRouting.onCluster && tool === "pan" && map.getLayer("routing-fill")) {
        const hit = map.queryRenderedFeatures(event.point, { layers: ["routing-fill"] })
          .find(feature => feature.properties?.kind === "building-cluster" && feature.properties.selectable);
        if (hit) { currentRouting.onCluster(String(hit.properties.cluster_id)); return; }
      }
      if (currentRouting?.active && tool === "pan") {
        const point = event.point;
        const box: [[number, number], [number, number]] = [[point.x - 7, point.y - 7], [point.x + 7, point.y + 7]];
        const hit = map.getLayer("routing-points") ? map.queryRenderedFeatures(box, { layers: ["routing-points"] })[0]?.properties : null;
        if (hit?.kind === "existing-crossing" && hit.dataset_id) {
          inspectPower(hit);
          return;
        }
        const anchor = { x: point.x, y: point.y };
        const favoriteHit = map.getLayer("routing-boundaries") ? map.queryRenderedFeatures(box, { layers: ["routing-boundaries"] })
          .find((feature) => String(feature.properties?.line_id ?? "").startsWith("favorite-route:")) : null;
        if (favoriteHit) { currentRouting.onSelectFavorite?.(String(favoriteHit.properties!.line_id)); return; }
        if (hit?.kind === "tower" && typeof hit.route_id === "string" && typeof hit.point_index === "number") {
          currentRouting.onSelect(hit.route_id, { kind: "tower", pointIndex: hit.point_index, anchor });
        } else if (hit?.kind === "endpoint" && (hit.endpoint === "start" || hit.endpoint === "end")) {
          if (currentRouting.selectedId) {
            currentRouting.onSelect(currentRouting.selectedId, { kind: "endpoint", endpoint: hit.endpoint, anchor });
          }
        } else {
          const id = map.getLayer("routing-lines") && map.queryRenderedFeatures(box, { layers: ["routing-lines"] })[0]?.properties?.route_id;
          const route = currentRouting.routes.find((item) => item.id === id);
          if (route) {
            const span = nearestRoutingSpan(route, point, (local) => map.project(frame.localToLngLat(local)));
            currentRouting.onSelect(route.id, { kind: "route", ...(span === null ? {} : { spanIndex: span }), anchor });
          } else {
            const shared = powerFeatureAt(map, point);
            if (shared) inspectPower(shared);
            else currentRouting.onDeselect?.();
          }
        }
        return;
      }
      if (tool === "adjust") return;
      if (tool === "pose-add") {
        const local = frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat });
        if (!frame.inside(local)) {
          action.onDrawOutside();
          return;
        }
        action.onCreatePose(local);
        return;
      }
      if (isLanduseSketchTool(tool)) {
        return;
      }
      if (tool === "pick" || tool === "origin") {
        const local = frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat });
        if (!frame.inside(local)) {
          action.onDrawOutside();
          return;
        }
        if (tool === "pick") action.onPickPoint(local);
        else action.onPickOrigin(local);
        return;
      }
      if (isBoxTool(tool)) {
        const local = frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat });
        if (!frame.inside(local)) {
          action.onDrawOutside();
          return;
        }
        action.onBoxClick(local);
        return;
      }
      if (isLoopTool(tool)) return;
      if (tool === "erase") {
        const target = eraseTargetAt(event);
        if (target?.kind === "origin") action.onEraseOrigin();
        else if (target?.kind === "region") action.onEraseZone(target.id);
        else if (target?.kind === "favorite") action.onEraseFavorite(target.id);
        else if (target?.kind === "pose") action.onErasePose(target.id);
        else if (target?.kind === "landuse") action.onDeleteLanduseEdit(target.id);
        else if (target?.kind === "routing-region") currentRouting?.onEraseRegion(target.index);
        else if (target?.kind === "routing-favorite-line") currentRouting?.onEraseFavoriteRoute?.(target.id);
        else if (target?.kind === "routing-route") currentRouting?.onEraseRoute?.(target.id);
        else if (target?.kind === "routing-existing-line") currentRouting?.onEraseExistingLine?.(target.id);
        setEraseHover(null);
        return;
      }
      if (map.getLayer("favorite-fill")) {
        const favorite = map.queryRenderedFeatures(event.point, {
          layers: ["favorite-fill", "favorite-center"],
        })[0];
        const favoriteId = favorite?.properties?.id;
        if (typeof favoriteId === "string" && favoriteId) {
          action.onSelectFavorite(favoriteId);
          return;
        }
      }
      const id = map.getLayer("footprint-fill") && map.queryRenderedFeatures(event.point, { layers: ["footprint-fill"] })[0]?.properties?.id;
      if (typeof id === "string" && id) action.onSelectFootprint(id);
      else if (tool === "pan") {
        const shared = powerFeatureAt(map, event.point);
        if (shared) inspectPower(shared);
      }
    };
    const onMouseDown = (event: maplibregl.MapMouseEvent) => {
      if (event.originalEvent.button !== 0) return;
      gesture.current.skipClick = false;
      const currentRouting = routingRef.current;
      if (currentRouting?.active && currentRouting.picking) {
        const point = frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat });
        if (routingLoop(currentRouting.mode)) {
          if (!frame.inside(point)) { handlers.current.onDrawOutside(); return; }
          gesture.current.drawing = true;
          gesture.current.stroke = [point];
          currentRouting.onPreviewStroke(gesture.current.stroke);
        } else if (currentRouting.mode === "adjust-endpoints" && map.getLayer("routing-points")) {
          const feature = map.queryRenderedFeatures(event.point, { layers: ["routing-points"] })
            .find((item) => item.properties?.kind === "endpoint");
          const endpoint = feature?.properties?.endpoint;
          if (endpoint === "start" || endpoint === "end") {
            gesture.current.routingEndpoint = endpoint;
            gesture.current.moved = false;
          }
        }
        return;
      }
      if (currentRouting?.active && currentRouting.deletingTowerRouteId && map.getLayer("routing-points")) {
        const hit = map.queryRenderedFeatures(event.point, { layers: ["routing-points"] }).find((item) => item.properties?.kind === "tower"
          && item.properties?.route_id === currentRouting.deletingTowerRouteId);
        const index = hit?.properties?.point_index;
        if (typeof index === "number") {
          towerDragLock.set(map, true);
          map.dragPan.disable();
          currentRouting.onDeleteTower?.(currentRouting.deletingTowerRouteId, index);
        }
        return;
      }
      if (currentRouting?.active && currentRouting.towerEditRouteId && !currentRouting.addingTowerRouteId && !currentRouting.deletingTowerRouteId && map.getLayer("routing-points")) {
        const hit = map.queryRenderedFeatures(event.point, { layers: ["routing-points"] }).find((item) => item.properties?.kind === "tower"
          && item.properties?.route_id === currentRouting.towerEditRouteId);
        const index = hit?.properties?.point_index;
        if (typeof index === "number") {
          event.preventDefault();
          towerDragLock.set(map, true);
          map.dragPan.disable();
          gesture.current.routingTowerIndex = index;
          gesture.current.moved = false;
          return;
        }
      }
      if (currentRouting?.active && !isLanduseSketchTool(tool)) return;
      const action = handlers.current;
      if (tool === "adjust") {
        if (!map.getLayer("footprint-fill")) return;
        const feature = map.queryRenderedFeatures(event.point, { layers: ["footprint-fill"] })[0];
        const selected = feature?.properties?.selected;
        if (selected !== true && selected !== "true") return;
        gesture.current.dragging = true;
        gesture.current.moved = false;
        gesture.current.last = frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat });
        return;
      }
      if (!isLoopTool(tool) && !isLanduseSketchTool(tool)) return;
      const local = frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat });
      if (!frame.inside(local)) {
        action.onDrawOutside();
        return;
      }
      gesture.current.drawing = true;
      gesture.current.stroke = [local];
      if (isLanduseSketchTool(tool)) action.onPreviewLanduseDraft(gesture.current.stroke);
      else action.onPreviewStroke(gesture.current.stroke);
    };
    const onMouseMove = (event: maplibregl.MapMouseEvent) => {
      const action = handlers.current;
      const current = gesture.current;
      const currentRouting = routingRef.current;
      if (currentRouting?.active && currentRouting.picking) {
        const point = frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat });
        if (currentRouting.mode === "start" || currentRouting.mode === "end") {
          const isNew = routingCursor.current === null;
          const popup = routingCursor.current ?? new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 16, className: "routing-coordinate" });
          routingCursor.current = popup;
          const label = currentRouting.mode === "start" ? "起点" : "终点";
          popup.setLngLat(event.lngLat).setText(`${label}：经度 ${event.lngLat.lng.toFixed(7)}°，纬度 ${event.lngLat.lat.toFixed(7)}°${frame.inside(point) ? "" : " · 场景外"}`);
          if (isNew) popup.addTo(map);
        } else if (current.routingEndpoint) {
          if (frame.inside(point)) { currentRouting.onMoveEndpoint(current.routingEndpoint, point); current.moved = true; }
        } else if (currentRouting.mode === "existing_line") {
          if (frame.inside(point)) currentRouting.onCursor?.(point);
        } else if (routingBox(currentRouting.mode)) currentRouting.onBoxMove(point);
        else if (routingLoop(currentRouting.mode) && current.drawing && frame.inside(point)) {
          const previous = current.stroke[current.stroke.length - 1];
          if (Math.hypot(point.x - previous.x, point.y - previous.y) >= 2) {
            current.stroke = [...current.stroke, point];
            currentRouting.onPreviewStroke(current.stroke);
          }
        }
        return;
      }
      if (current.routingTowerIndex !== null && currentRouting?.active && currentRouting.towerEditRouteId
        && frame.inside(frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat }))) {
        currentRouting.onMoveTower?.(currentRouting.towerEditRouteId, current.routingTowerIndex,
          frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat }));
        current.moved = true;
        return;
      }
      if (currentRouting?.active && (tool === "pan" || currentRouting.towerEditRouteId)) {
        const point = event.point;
        const box: [[number, number], [number, number]] = [[point.x - 7, point.y - 7], [point.x + 7, point.y + 7]];
        const pointHit = !event.originalEvent.buttons && map.getLayer("routing-points")
          ? map.queryRenderedFeatures(box, { layers: ["routing-points"] })[0] : undefined;
        const lineHit = !pointHit && !event.originalEvent.buttons && map.getLayer("routing-lines")
          ? map.queryRenderedFeatures(box, { layers: ["routing-lines"] })[0] : undefined;
        const properties = pointHit?.properties ?? lineHit?.properties;
        const route = lineHit && currentRouting.routes.find((item) => item.id === properties?.route_id);
        const span = route ? nearestRoutingSpan(route, point, (local) => map.project(frame.localToLngLat(local))) : null;
        const text = properties ? routingHoverText(properties, currentRouting, frame, span) : null;
        if (text) {
          const isNew = routingHover.current === null;
          const popup = routingHover.current ?? new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 14, className: "routing-hover" });
          routingHover.current = popup;
          popup.setLngLat(event.lngLat).setText(text);
          if (isNew) popup.addTo(map);
          map.getCanvas().style.cursor = "pointer";
        } else if (routingHover.current) {
          routingHover.current.remove();
          routingHover.current = null;
          syncWorkspaceInteraction(map, tool, currentRouting);
        }
        return;
      }
      if (tool === "erase") {
        setEraseHover(eraseTargetAt(event), event);
        return;
      }
      if (isBoxTool(tool)) {
        const local = frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat });
        if (!frame.inside(local)) return;
        action.onBoxMove(local);
        return;
      }
      if (current.dragging && current.last) {
        const local = frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat });
        action.onMoveFootprint(local.x - current.last.x, local.y - current.last.y);
        current.last = local;
        current.moved = true;
        return;
      }
      if (!current.drawing) return;
      const local = frame.lngLatToLocal({ lng: event.lngLat.lng, lat: event.lngLat.lat });
      if (!frame.inside(local)) return;
      const previous = current.stroke[current.stroke.length - 1];
      if (Math.hypot(local.x - previous.x, local.y - previous.y) < 2) return;
      current.stroke = [...current.stroke, local];
      if (isLanduseSketchTool(tool)) action.onPreviewLanduseDraft(current.stroke);
      else action.onPreviewStroke(current.stroke);
    };
    const finishAdjustment = () => {
      const current = gesture.current;
      if (current.dragging) handlers.current.onFinishMove();
      current.dragging = false;
      current.last = null;
      current.moved = false;
    };
    const onMouseUp = (event: MouseEvent) => {
      if (event.button !== 0) return;
      const action = handlers.current;
      const current = gesture.current;
      const currentRouting = routingRef.current;
      if (current.routingEndpoint) {
        current.routingEndpoint = null;
        if (current.moved) current.skipClick = true;
        current.moved = false;
        return;
      }
      if (towerDragLock.get(map)) {
        towerDragLock.set(map, false);
        map.dragPan.enable();
      }
      if (current.routingTowerIndex !== null) {
        current.routingTowerIndex = null;
        if (current.moved) current.skipClick = true;
        current.moved = false;
        return;
      }
      if (currentRouting?.active && routingLoop(currentRouting.mode) && current.drawing) {
        const finished = current.stroke;
        current.drawing = false;
        current.stroke = [];
        current.skipClick = true;
        currentRouting.onFinishStroke(finished);
        return;
      }
      if (current.dragging) {
        if (current.moved) current.skipClick = true;
        finishAdjustment();
        return;
      }
      if (!current.drawing) return;
      current.drawing = false;
      const finished = current.stroke;
      current.stroke = [];
      if (isLanduseSketchTool(tool)) {
        if (finished.length >= 3) action.onFinishLanduseDraft(finished);
        else action.onPreviewLanduseDraft([]);
      } else if (finished.length >= 3) action.onFinishStroke(finished);
      else if (finished.length === 1) action.onAddDraftPoint(finished[0]);
      else action.onPreviewStroke([]);
    };
    const onDoubleClick = (event: maplibregl.MapMouseEvent) => {
      if (routingRef.current?.active && routingRef.current.mode === "existing_line") {
        event.preventDefault();
        routingRef.current.onFinishStroke([]);
        return;
      }
      if (!isLoopTool(tool)) return;
      event.preventDefault();
      handlers.current.onCloseDraft();
    };
    const onMouseLeave = () => {
      if (tool === "erase") setEraseHover(null);
      routingCursor.current?.remove();
      routingCursor.current = null;
      routingHover.current?.remove();
      routingHover.current = null;
      if (routingRef.current?.active && tool === "pan") syncWorkspaceInteraction(map, tool, routingRef.current);
    };
    const canvas = map.getCanvas();
    map.on("click", onClick);
    map.on("mousedown", onMouseDown);
    map.on("mousemove", onMouseMove);
    map.on("dblclick", onDoubleClick);
    canvas.addEventListener("mouseleave", onMouseLeave);
    window.addEventListener("mouseup", onMouseUp);
    return () => {
      if (gesture.current.drawing) {
        if (routing?.active && routingLoop(routing.mode)) routing.onPreviewStroke([]);
        else if (isLanduseSketchTool(tool)) handlers.current.onPreviewLanduseDraft([]);
        else handlers.current.onPreviewStroke([]);
      }
      finishAdjustment();
      gesture.current.drawing = false;
      gesture.current.dragging = false;
      gesture.current.skipClick = false;
      gesture.current.stroke = [];
      gesture.current.last = null;
      gesture.current.routingEndpoint = null;
      routingCursor.current?.remove();
      routingCursor.current = null;
      routingHover.current?.remove();
      routingHover.current = null;
      map.off("click", onClick);
      map.off("mousedown", onMouseDown);
      map.off("mousemove", onMouseMove);
      map.off("dblclick", onDoubleClick);
      canvas.removeEventListener("mouseleave", onMouseLeave);
      window.removeEventListener("mouseup", onMouseUp);
      erasePopup.current?.remove();
      erasePopup.current = null;
    };
  }, [tool, ready, frame, routing?.mode]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    let animationFrame = 0;
    const publishTarget = (next: SchemeTarget | null) => {
      const previous = lastSchemeTarget.current;
      if (previous?.schemeId === next?.schemeId && sameProjectedPoint(previous, next)) return;
      lastSchemeTarget.current = next;
      schemeTarget.current(next);
    };
    const update = () => {
      animationFrame = 0;
      const selected = selectedFootprintRef.current;
      if (!selected) {
        publishTarget(null);
        return;
      }
      const containerBounds = map.getContainer().getBoundingClientRect();
      const centerLngLat = frame.localToLngLat(selected.center);
      const centerPixel = map.project([centerLngLat.lng, centerLngLat.lat]);
      const visible = centerPixel.x >= 0
        && centerPixel.y >= 0
        && centerPixel.x <= containerBounds.width
        && centerPixel.y <= containerBounds.height;
      publishTarget(visible ? {
        schemeId: selected.id,
        x: containerBounds.left + centerPixel.x,
        y: containerBounds.top + centerPixel.y,
      } : null);
    };
    const schedule = () => {
      if (animationFrame) return;
      animationFrame = window.requestAnimationFrame(update);
    };
    projectionUpdate.current = schedule;
    schedule();
    map.on("move", schedule);
    map.on("resize", schedule);
    window.addEventListener("resize", schedule);
    window.addEventListener("scroll", schedule, true);
    const resizeObserver = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(schedule);
    resizeObserver?.observe(map.getContainer());
    return () => {
      projectionUpdate.current = null;
      if (animationFrame) window.cancelAnimationFrame(animationFrame);
      map.off("move", schedule);
      map.off("resize", schedule);
      window.removeEventListener("resize", schedule);
      window.removeEventListener("scroll", schedule, true);
      resizeObserver?.disconnect();
      publishTarget(null);
    };
  }, [ready, frame]);

  useEffect(() => {
    projectionUpdate.current?.();
  }, [ready, schemeProjectionKey]);

  // `footprints` is rebuilt on every render; rebuild badges only when ranks or centers change.
  const badgeKey = footprints.filter((item) => item.rank > 0).map((item) => `${item.id}:${item.rank}:${item.center.x}:${item.center.y}`).join("|");
  // Rank badges are DOM markers: the basemap style has no glyphs, so map text layers cannot draw numbers.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    const markers = footprints.filter((item) => item.rank > 0).map((item) => {
      const badge = document.createElement("button");
      badge.type = "button";
      badge.className = "recommend-badge";
      badge.textContent = String(item.rank);
      badge.style.background = RECOMMEND_COLORS[item.rank - 1];
      badge.addEventListener("click", (event) => {
        event.stopPropagation();
        handlers.current.onSelectFootprint(item.id);
      });
      const at = frame.localToLngLat(item.center);
      return new maplibregl.Marker({ element: badge }).setLngLat([at.lng, at.lat]).addTo(map);
    });
    return () => markers.forEach((marker) => marker.remove());
  }, [badgeKey, ready, frame]);

  // Admin boundary names are DOM markers for the same glyph reason as the rank badges.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready || !adminBoundariesVisible || !adminBoundaries) return;
    const markers = adminBoundaryLabels(adminBoundaries).map((label) => {
      const element = document.createElement("span");
      element.className = `admin-label admin-label-${label.level === 6 ? "county" : "township"}`;
      element.textContent = label.name;
      return new maplibregl.Marker({ element, anchor: "center" }).setLngLat([label.lng, label.lat]).addTo(map);
    });
    return () => markers.forEach((marker) => marker.remove());
  }, [adminBoundaries, adminBoundariesVisible, ready]);

  // The site frame is the geographic ring. Panning moves it on screen, so the same measured
  // padding both fits the camera and stops a later pan from sliding the ring under the chrome.
  useEffect(() => {
    const map = mapRef.current;
    const container = containerRef.current;
    if (!map || !container || !ready || focusToken === 0) return;

    let disposed = false;
    let lastKey = "";
    let fitFrame = 0;

    const clamp = () => {
      if (disposed || framing.current || clamping.current || buildPreviewActive.current
        || routingRef.current?.towerEditRouteId || routingRef.current?.corridorView?.focusedGroupId != null) return;
      clamping.current = true;
      try {
        for (let step = 0; step < 4; step += 1) {
          const shift = siteFrameShift(map, frame, container);
          if (!Number.isFinite(shift.x) || !Number.isFinite(shift.y)) break;
          if (Math.abs(shift.x) < 0.5 && Math.abs(shift.y) < 0.5) break;
          shiftCamera(map, shift);
        }
      } finally {
        clamping.current = false;
      }
    };

    const fit = (animate: boolean) => {
      if (disposed || buildPreviewActive.current || container.clientWidth < 2 || container.clientHeight < 2) return;
      // An automatic layout resize must not replace the corridor the operator is inspecting.
      if (!animate && (routingRef.current?.towerEditRouteId || routingRef.current?.corridorView?.focusedGroupId != null)) return;
      const padding = measureMapPadding(container);
      const key = viewportKey(container, padding);
      if (!animate && key === lastKey) return;
      lastKey = key;
      framing.current = true;
      map.fitBounds(siteLngLatBounds(frame.ring()), {
        padding,
        duration: animate ? 900 : 0,
        linear: !animate,
        bearing: 0,
        pitch: 0,
      });
      if (!animate) {
        framing.current = false;
        clamp();
      }
    };

    const onMove = () => {
      if (framing.current) return;
      clamp();
    };
    const onMoveEnd = () => {
      if (!framing.current) return;
      framing.current = false;
      clamp();
    };

    map.on("move", onMove);
    map.on("moveend", onMoveEnd);
    fit(true);

    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(() => {
      if (fitFrame) return;
      fitFrame = window.requestAnimationFrame(() => {
        fitFrame = 0;
        fit(false);
      });
    });
    observer?.observe(container);
    container.closest(".map-app")?.querySelectorAll(".hud-top, .map-toolbar, .hud-panel, .map-quick").forEach((node) => {
      observer?.observe(node);
    });

    return () => {
      disposed = true;
      framing.current = false;
      if (fitFrame) window.cancelAnimationFrame(fitFrame);
      map.off("move", onMove);
      map.off("moveend", onMoveEnd);
      observer?.disconnect();
    };
  }, [focusToken, ready, frame]);

  const editingTower = !!(routing?.active && routing.towerEditRouteId);
  useEffect(() => {
    if (editingTower && ready) mapRef.current?.stop();
  }, [editingTower, ready]);

  const clusterFocus = routing?.active ? routing.clusterFocus : null;
  useEffect(() => {
    const map = mapRef.current, container = containerRef.current;
    if (!map || !container || !ready || !clusterFocus) return;
    const bounds = new maplibregl.LngLatBounds();
    for (const [x, y] of clusterFocus.zone.rings[0]) bounds.extend(frame.localToLngLat({ x, y }));
    map.fitBounds(bounds, { padding: measureMapPadding(container, true), maxZoom: 18, duration: 450 });
  }, [clusterFocus, frame, ready]);

  const corridorCommand = routing?.corridorView?.cameraCommand;
  useEffect(() => {
    const map = mapRef.current;
    const container = containerRef.current;
    // Refitting during a drag changes the geographic position under the pointer.
    if (!map || !container || !ready || editingTower || !corridorCommand || lastCorridorCommand.current === corridorCommand) return;
    lastCorridorCommand.current = corridorCommand;
    map.stop();
    if (corridorCommand.kind === "overview") {
      map.fitBounds(siteLngLatBounds(frame.ring()), { padding: measureMapPadding(container, true), duration: 650 });
      return;
    }
    const points = corridorCommand.points.map((point) => {
      const at = frame.localToLngLat(point);
      return [at.lng, at.lat] as [number, number];
    });
    if (points.length < 2) return;
    map.fitBounds(siteLngLatBounds(points), { padding: measureMapPadding(container, true), maxZoom: 17, duration: 650 });
  }, [corridorCommand, editingTower, ready, frame]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    const source = map.getSource("scene-build-preview") as maplibregl.GeoJSONSource | undefined;
    const ring = continuousLngLatRing(buildPreviewRing ?? []);
    source?.setData({
      type: "FeatureCollection",
      features: ring.length >= 4 ? [{
        type: "Feature",
        properties: {},
        geometry: { type: "Polygon", coordinates: [ring] },
      }] : [],
    });
  }, [ready, buildPreviewRing]);

  useEffect(() => {
    const map = mapRef.current;
    const container = containerRef.current;
    const ring = buildPreviewRing;
    if (!map || !container || !ready || buildPreviewFocusToken === 0 || !ring || ring.length < 4) return;
    if (container.clientWidth < 2 || container.clientHeight < 2) return;
    framing.current = true;
    map.fitBounds(siteLngLatBounds(ring), {
      padding: measureMapPadding(container),
      duration: 900,
      bearing: 0,
      pitch: 0,
    });
    const onMoveEnd = () => {
      framing.current = false;
      map.off("moveend", onMoveEnd);
    };
    map.on("moveend", onMoveEnd);
    return () => {
      map.off("moveend", onMoveEnd);
      if (framing.current) {
        framing.current = false;
        map.stop();
      }
    };
  }, [ready, buildPreviewFocusToken, buildPreviewRing]);

  const detailInputs = useRef({ footprints, routing, routingInspection, onSchemeObstacles, onRoutingProjection, schemeDetailsOpen, schemePlacementRequest });
  detailInputs.current = { footprints, routing, routingInspection, onSchemeObstacles, onRoutingProjection, schemeDetailsOpen, schemePlacementRequest };
  const detailUpdate = useRef<(() => void) | null>(null);
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    let pending = 0;
    let previousBoxes: SchemeScreenRect[] | null = null;
    let previousSource: object | null = null;
    let previousRequest: string | null = null;
    let previousProjection: SchemeProjection | null | undefined;
    const update = () => {
      pending = 0;
      const input = detailInputs.current;
      if (!input.schemeDetailsOpen) {
        previousBoxes = null;
        previousSource = null;
        previousRequest = null;
        if (previousProjection) {
          previousProjection = null;
          input.onRoutingProjection?.(null);
        }
        return;
      }
      const rect = map.getContainer().getBoundingClientRect();
      const project = (point: LocalPoint) => {
        const at = frame.localToLngLat(point);
        const pixel = map.project([at.lng, at.lat]);
        return { x: pixel.x + rect.left, y: pixel.y + rect.top };
      };
      const routeState = input.routing;
      const source = routeState?.active ? routeState : input.footprints;
      const groups = routeState?.active
        ? routeState.routes.flatMap((route) => route.points.slice(1).map((end, i) => [project(route.points[i]), project(end)]))
        : input.footprints.map((footprint) => footprint.corners().map(project));
      const boxes = groups.map(screenBounds).filter((box) => box.right >= rect.left && box.left <= rect.right
        && box.bottom >= rect.top && box.top <= rect.bottom);
      const selectedIndex = routeState?.active ? -1 : input.footprints.findIndex((item) => item.selected);
      const selectedBox = selectedIndex < 0 ? null : screenBounds(groups[selectedIndex]);
      const route = routeState?.active ? routeState.routes.find((item) => item.id === routeState.selectedId) : null;
      const inspection = input.routingInspection;
      let next: SchemeProjection | null = null;
      if (route && inspection) {
        const points = inspection.kind === "tower" ? [route.points[inspection.pointIndex ?? 0]]
          : inspection.kind === "endpoint" ? [inspection.endpoint === "start" ? routeState?.start : routeState?.end] : route.points;
        const pixels = points.filter((point): point is NonNullable<typeof point> => !!point).map(project);
        if (pixels.length) {
          const box = screenBounds(pixels);
          const index = Math.min(inspection.spanIndex ?? Math.floor(pixels.length / 2), pixels.length - 1);
          const first = pixels[index];
          const second = inspection.spanIndex === undefined ? first : pixels[Math.min(index + 1, pixels.length - 1)];
          const at = { x: (first.x + second.x) / 2, y: (first.y + second.y) / 2 };
          next = { anchor: { left: box.left, top: box.top, x: box.right, y: box.bottom },
            target: { schemeId: route.id, ...at } };
        }
      }
      if (JSON.stringify(previousProjection) !== JSON.stringify(next)) {
        previousProjection = next;
        input.onRoutingProjection?.(next);
      }
      if (previousRequest !== input.schemePlacementRequest || previousSource !== source
        || !previousBoxes || !sameScreenRects(previousBoxes, boxes)) {
        previousRequest = input.schemePlacementRequest;
        previousSource = source;
        previousBoxes = boxes;
        const focus = routeState?.active ? next?.anchor ?? null : selectedBox && {
          left: selectedBox.left, top: selectedBox.top, x: selectedBox.right, y: selectedBox.bottom,
        };
        input.onSchemeObstacles(boxes, source, input.schemePlacementRequest, focus);
      }
    };
    const schedule = () => { if (!pending) pending = requestAnimationFrame(update); };
    detailUpdate.current = schedule;
    schedule();
    map.on("move", schedule); map.on("resize", schedule);
    window.addEventListener("resize", schedule);
    window.addEventListener("scroll", schedule, true);
    return () => {
      detailUpdate.current = null;
      cancelAnimationFrame(pending);
      map.off("move", schedule); map.off("resize", schedule);
      window.removeEventListener("resize", schedule);
      window.removeEventListener("scroll", schedule, true);
    };
  }, [ready, frame]);
  useEffect(() => { detailUpdate.current?.(); }, [footprints, routing, routingInspection, schemeDetailsOpen, schemePlacementRequest]);

  // List selection pans only when the station is outside the current view. It does not refit the scene.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready || !focusSite || focusSite.token === 0) return;
    if (!Number.isFinite(focusSite.x) || !Number.isFinite(focusSite.y)) return;
    const at = frame.localToLngLat(focusSite);
    if (map.getBounds().contains([at.lng, at.lat])) return;
    map.easeTo({ center: [at.lng, at.lat], duration: 600, essential: true });
  }, [focusSite, ready, frame]);

  // Scene-build drag rectangle: two WGS84 corners, isolated from the scene tools.
  const rectStart = useRef<{ x: number; y: number } | null>(null);
  const [rectBox, setRectBox] = useState<{ left: number; top: number; width: number; height: number } | null>(null);
  const rectSelectRef = useRef(onRectSelect);
  rectSelectRef.current = onRectSelect;
  const rectCancelRef = useRef(onRectSelectCancel);
  rectCancelRef.current = onRectSelectCancel;
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map || !rectSelecting) return;
    const canvas = map.getCanvas();
    const container = map.getCanvasContainer();
    const previousCursor = canvas.style.cursor;
    map.dragPan.disable();
    canvas.style.cursor = "crosshair";

    const pointOf = (event: MouseEvent) => {
      const rect = canvas.getBoundingClientRect();
      return { x: event.clientX - rect.left, y: event.clientY - rect.top };
    };
    const onDown = (event: MouseEvent) => {
      if (event.button !== 0) return;
      rectStart.current = pointOf(event);
      setRectBox(null);
      event.preventDefault();
    };
    const onMove = (event: MouseEvent) => {
      const start = rectStart.current;
      if (!start) return;
      const current = pointOf(event);
      setRectBox({
        left: Math.min(start.x, current.x),
        top: Math.min(start.y, current.y),
        width: Math.abs(current.x - start.x),
        height: Math.abs(current.y - start.y),
      });
    };
    const onUp = (event: MouseEvent) => {
      const start = rectStart.current;
      if (!start || event.button !== 0) return;
      rectStart.current = null;
      setRectBox(null);
      const current = pointOf(event);
      if (Math.abs(current.x - start.x) < 4 || Math.abs(current.y - start.y) < 4) return;
      const a = map.unproject([start.x, start.y]);
      const b = map.unproject([current.x, current.y]);
      rectSelectRef.current?.({ lng: a.lng, lat: a.lat }, { lng: b.lng, lat: b.lat });
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      rectStart.current = null;
      setRectBox(null);
      rectCancelRef.current?.();
    };
    container.addEventListener("mousedown", onDown);
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    window.addEventListener("keydown", onKey);
    return () => {
      map.dragPan.enable();
      canvas.style.cursor = previousCursor;
      container.removeEventListener("mousedown", onDown);
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
      window.removeEventListener("keydown", onKey);
      rectStart.current = null;
      setRectBox(null);
    };
  }, [ready, rectSelecting]);

  return (
    <div className="map-viewport-shell">
      <div ref={containerRef} className="map-viewport" />
      {rectSelecting && !rectBox && <div className="map-rect-hint">
        {rectSelectingSites ? "按住左键框选站址，Esc 取消" : "按住左键拖出场景范围，Esc 取消"}
      </div>}
      {rectBox && <div className={`map-rect-select${rectSelectingSites ? " site-box" : ""}`} style={rectBox} />}
    </div>
  );
}

function shiftCamera(map: maplibregl.Map, shift: { x: number; y: number }): void {
  const center = map.project(map.getCenter());
  const next = map.unproject([center.x - shift.x, center.y - shift.y]);
  const dragging = map.dragPan.isActive() || map.scrollZoom.isZooming() || map.touchZoomRotate.isActive();
  // panBy cancels the gesture and applies the opposite screen shift. Move the transform
  // directly while dragging, and cancel coasting inertia once the pointer is up.
  if (!dragging && map.isMoving()) map.stop();
  map.transform.setCenter(next);
  map.triggerRepaint();
}

function siteFrameShift(map: maplibregl.Map, frame: SiteFrame, container: HTMLElement): { x: number; y: number } {
  const padding = measureMapPadding(container);
  const projected = frame.ring().map(([lng, lat]) => {
    const point = map.project([lng, lat]);
    return { x: point.x, y: point.y };
  });
  return containShift(screenBounds(projected), paddedView(container.clientWidth, container.clientHeight, padding));
}

function viewportKey(container: HTMLElement, padding: ViewportPadding): string {
  return [
    container.clientWidth,
    container.clientHeight,
    Math.round(padding.top),
    Math.round(padding.right),
    Math.round(padding.bottom),
    Math.round(padding.left),
  ].join(":");
}

function syncMapInteraction(map: maplibregl.Map, tool: string): void {
  const canvas = map.getCanvas();
  if (tool === "pan") {
    map.dragPan.enable();
    map.doubleClickZoom.enable();
    canvas.style.cursor = "";
    return;
  }
  map.dragPan.disable();
  map.doubleClickZoom.disable();
  canvas.style.cursor = tool === "adjust"
    ? "grab"
    : tool === "erase"
      ? ERASER_CURSOR
      : "crosshair";
}

const towerDragLock = new WeakMap<maplibregl.Map, boolean>();

function syncWorkspaceInteraction(map: maplibregl.Map, tool: string, routing: RoutingMapState | null): void {
  if (towerDragLock.get(map)) {
    map.dragPan.disable();
    return;
  }
  if (routing?.active && routing.towerEditRouteId) {
    syncMapInteraction(map, "pan");
    return;
  }
  const current = routing?.active ? routing.mode : null;
  if (current === "existing_line") {
    map.dragPan.enable();
    map.doubleClickZoom.disable();
    map.getCanvas().style.cursor = "crosshair";
    return;
  }
  syncMapInteraction(map, current ? (current === "adjust-endpoints" ? "adjust" : "routing") : tool);
}

function sameProjectedPoint(
  left: ViewportPoint | null,
  right: ViewportPoint | null,
): boolean {
  if (!left || !right) return left === right;
  return Math.abs(left.x - right.x) < 0.5 && Math.abs(left.y - right.y) < 0.5;
}
