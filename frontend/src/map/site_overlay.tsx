/** Map drawing. This file places frames, zones, footprints and land-use images. It does not compute objectives. */

import type { ExpressionSpecification, FillLayerSpecification, GeoJSONSource, ImageSource, LineLayerSpecification, Map } from "maplibre-gl";
import type { LocalPoint, SiteFrame } from "./site_frame";
import { BuildingFootprint } from "./building_footprint";
import type { ExclusionZone } from "./exclusion_sketch";
import type { FavoritePointPose } from "./favorite_points";
import { MANUAL_POSE_COLOR, PARETO_LAYER_COLORS } from "./solution_diversity";

const emptyCollection = { type: "FeatureCollection" as const, features: [] };

/** Rank 1 first. Length matches the `recommend_poses` top_k limit of 10. */
export const RECOMMEND_COLORS = [
  "#ff3df2", "#ff9f1a", "#ffe14d", "#4dff88", "#4da6ff",
  "#c77dff", "#ff66c4", "#a0522d", "#00e5c7", "#9aa5b1",
];

const rankedFootprintColors = ["match", ["get", "rank"], ...RECOMMEND_COLORS.flatMap((color, index) => [index + 1, color])];
const layeredFootprintColors = ["match", ["get", "pareto_layer"], 2, PARETO_LAYER_COLORS[1], 3, PARETO_LAYER_COLORS[2]];
// Compared footprints stay visible even where an ordinary selected footprint overlaps them.
const needsReview: ExpressionSpecification = ["has", "review_status"];
const footprintOrder = ["case",
  needsReview, 4,
  ["all", ["==", ["get", "selected"], true], ["has", "compare_color"]], 3,
  ["has", "compare_color"], 2,
  ["==", ["get", "selected"], true], 1,
  0];
const footprintLayers: (FillLayerSpecification | LineLayerSpecification)[] = [
  {
    id: "footprint-fill", type: "fill", source: "footprints",
    layout: { "fill-sort-key": footprintOrder as never },
    paint: {
      "fill-color": ["case", needsReview, "#df528b", ["coalesce", ["get", "compare_color"], ["case", ["==", ["get", "manual"], true], MANUAL_POSE_COLOR, [...rankedFootprintColors, [...layeredFootprintColors, ["case", ["==", ["get", "selected"], true], "#39f3ff", "#d7fff8"]]]]]] as never,
      "fill-opacity": ["case", needsReview, 0.60, ["has", "compare_color"], 0.65, [">", ["get", "rank"], 0], 0.85, ["==", ["get", "selected"], true], 0.55, ["get", "dimmed"], 0.06, 0.22],
    },
  },
  {
    id: "footprint-line", type: "line", source: "footprints",
    layout: { "line-sort-key": footprintOrder as never },
    paint: {
      "line-color": ["case", needsReview, "#ff9bc3", ["coalesce", ["get", "compare_color"], ["case", ["==", ["get", "selected"], true], "#ffffff", ["==", ["get", "manual"], true], MANUAL_POSE_COLOR, [...layeredFootprintColors, PARETO_LAYER_COLORS[0]]]]] as never,
      "line-width": ["case", ["==", ["get", "selected"], true], 4, needsReview, 3, ["has", "compare_color"], 3, [">", ["get", "rank"], 0], 3, 1.5],
      "line-opacity": ["case", needsReview, 1, ["get", "dimmed"], 0.3, 1],
    },
  },
];

/** The map instance can outlive overlay module changes; unchanged styles need no setter. */
function syncFootprintStyles(map: Map): void {
  for (const layer of footprintLayers) {
    if (!map.getLayer(layer.id)) continue;
    for (const [key, value] of Object.entries(layer.paint ?? {})) {
      if (JSON.stringify(map.getPaintProperty(layer.id, key)) !== JSON.stringify(value)) map.setPaintProperty(layer.id, key, value);
    }
    for (const [key, value] of Object.entries(layer.layout ?? {})) {
      if (JSON.stringify(map.getLayoutProperty(layer.id, key)) !== JSON.stringify(value)) map.setLayoutProperty(layer.id, key, value);
    }
  }
}

export function addSiteLayers(map: Map, frame: SiteFrame): void {
  map.addSource("site-frame", { type: "geojson", data: siteFrameCollection(frame) });
  map.addLayer({
    id: "site-frame-fill",
    type: "fill",
    source: "site-frame",
    paint: { "fill-color": "#39f3ff", "fill-opacity": 0.08 },
  });
  map.addLayer({
    id: "site-frame-line",
    type: "line",
    source: "site-frame",
    paint: { "line-color": "#7dfff1", "line-width": 2 },
  });

  map.addSource("forbidden-zones", { type: "geojson", data: emptyCollection });
  map.addLayer({
    id: "forbidden-fill",
    type: "fill",
    source: "forbidden-zones",
    paint: {
      "fill-color": ["match", ["get", "kind"], "feasible", "#3dd68c", "#ff5a6a"],
      "fill-opacity": 0.35,
    },
  });
  map.addLayer({
    id: "forbidden-line",
    type: "line",
    source: "forbidden-zones",
    paint: {
      "line-color": [
        "case",
        ["boolean", ["get", "hovered"], false],
        "#ffe08a",
        ["match", ["get", "kind"], "feasible", "#b8ffd4", "#ff8b96"],
      ],
      "line-width": ["case", ["boolean", ["get", "hovered"], false], 4, 2],
    },
  });

  map.addSource("draft-zone", { type: "geojson", data: emptyCollection });
  map.addLayer({
    id: "draft-fill",
    type: "fill",
    source: "draft-zone",
    paint: {
      "fill-color": ["match", ["get", "kind"], "feasible", "#3dd68c", "exclusion", "#ff5a6a", "#7dfff1"],
      "fill-opacity": 0.22,
    },
  });
  map.addLayer({
    id: "draft-line",
    type: "line",
    source: "draft-zone",
    paint: {
      "line-color": ["match", ["get", "kind"], "feasible", "#b8ffd4", "exclusion", "#ff8b96", "#7dfff1"],
      "line-width": 2,
      "line-dasharray": [2, 1.5],
    },
  });
  map.addSource("draft-anchor", { type: "geojson", data: emptyCollection });
  map.addLayer({
    id: "draft-anchor",
    type: "circle",
    source: "draft-anchor",
    paint: {
      "circle-radius": 6,
      "circle-color": ["match", ["get", "kind"], "feasible", "#3dd68c", "#ff5a6a"],
      "circle-stroke-width": 2,
      "circle-stroke-color": "#ffffff",
    },
  });

  map.addSource("landuse-corrections", { type: "geojson", data: emptyCollection });
  map.addLayer({
    id: "landuse-correction-line",
    type: "line",
    source: "landuse-corrections",
    paint: {
      "line-color": landuseColor(),
      "line-width": ["case", ["==", ["get", "correction"], 1], 2.5, 2],
    },
  });
  map.addSource("landuse-draft", { type: "geojson", data: emptyCollection });
  map.addLayer({
    id: "landuse-draft-fill",
    type: "fill",
    source: "landuse-draft",
    paint: {
      "fill-color": landuseColor(),
      "fill-opacity": ["case", ["==", ["get", "correction"], 1], 0.08, 0.2],
    },
  });
  map.addLayer({
    id: "landuse-draft-line",
    type: "line",
    source: "landuse-draft",
    paint: {
      "line-color": landuseColor(),
      "line-width": ["case", ["==", ["get", "correction"], 1], 2.5, 2],
      "line-dasharray": [2, 1.5],
    },
  });
  map.addSource("landuse-preview", { type: "geojson", data: emptyCollection });
  map.addLayer({
    id: "landuse-preview-fill",
    type: "fill",
    source: "landuse-preview",
    filter: ["!=", ["get", "status"], "removed"],
    paint: {
      "fill-color": landuseColor(),
      "fill-opacity": ["case", ["==", ["get", "correction"], 1], 0.08, 0.16],
    },
  });
  map.addLayer({
    id: "landuse-preview-line",
    type: "line",
    source: "landuse-preview",
    paint: {
      "line-color": ["case", ["==", ["get", "status"], "removed"], "#f4f4f4", landuseColor()],
      "line-width": ["case", ["==", ["get", "correction"], 1], 2.5, 2],
      "line-dasharray": [2, 1.5],
    },
  });

  map.addSource("origin-mark", { type: "geojson", data: emptyCollection });
  map.addLayer({
    id: "origin-halo",
    type: "circle",
    source: "origin-mark",
    paint: {
      "circle-radius": ["case", ["boolean", ["get", "hovered"], false], 21, 16],
      "circle-color": "#ffd166",
      "circle-opacity": ["case", ["boolean", ["get", "hovered"], false], 0.62, 0.35],
    },
  });
  map.addLayer({
    id: "origin-dot",
    type: "circle",
    source: "origin-mark",
    paint: {
      "circle-radius": ["case", ["boolean", ["get", "hovered"], false], 9, 7],
      "circle-color": "#ffd166",
      "circle-stroke-width": ["case", ["boolean", ["get", "hovered"], false], 4, 3],
      "circle-stroke-color": ["case", ["boolean", ["get", "hovered"], false], "#ffffff", "#042028"],
    },
  });

  map.addSource("haul-route", { type: "geojson", data: emptyCollection });
  map.addLayer({
    id: "haul-route",
    type: "line",
    source: "haul-route",
    paint: { "line-color": "#ffd166", "line-width": 4 },
  });

  map.addSource("footprints", { type: "geojson", data: emptyCollection });
  for (const layer of footprintLayers) map.addLayer(layer);

  map.addLayer({
    id: "footprint-erase",
    type: "line",
    source: "footprints",
    filter: ["==", ["get", "id"], ""],
    paint: { "line-color": "#ff7d8c", "line-width": 5 },
  });

  map.addSource("favorite-points", { type: "geojson", data: emptyCollection });
  map.addLayer({
    id: "favorite-fill",
    type: "fill",
    source: "favorite-points",
    filter: ["==", ["get", "kind"], "footprint"],
    paint: {
      "fill-color": ["case", ["==", ["get", "selected"], true], "#ffb000", "#ffe08a"],
      "fill-opacity": 0.36,
    },
  });
  map.addLayer({
    id: "favorite-line",
    type: "line",
    source: "favorite-points",
    filter: ["==", ["get", "kind"], "footprint"],
    paint: {
      "line-color": "#fff2b3",
      "line-width": ["case", ["==", ["get", "selected"], true], 3, 2],
      "line-dasharray": [2, 1],
    },
  });
  map.addLayer({
    id: "favorite-center",
    type: "circle",
    source: "favorite-points",
    filter: ["==", ["get", "kind"], "center"],
    paint: {
      "circle-radius": 6,
      "circle-color": "#ffb000",
      "circle-stroke-width": 2,
      "circle-stroke-color": "#17252b",
    },
  });


  map.addSource("agent-preview", { type: "geojson", data: emptyCollection });
  map.addLayer({
    id: "agent-preview-fill",
    type: "fill",
    source: "agent-preview",
    paint: {
      "fill-color": ["match", ["get", "kind"], "feasible", "#3dd68c", "pose", "#ffe08a", "#ff5a6a"],
      "fill-opacity": 0.18,
    },
  });
  map.addLayer({
    id: "agent-preview-line",
    type: "line",
    source: "agent-preview",
    paint: {
      "line-color": ["match", ["get", "kind"], "feasible", "#b8ffd4", "pose", "#ffe08a", "#ff8b96"],
      "line-width": 2,
      "line-dasharray": [1.2, 1.2],
    },
  });
  map.addSource("agent-preview-origin", { type: "geojson", data: emptyCollection });
  map.addLayer({
    id: "agent-preview-origin",
    type: "circle",
    source: "agent-preview-origin",
    paint: { "circle-radius": 7, "circle-color": "#ffe08a", "circle-stroke-width": 2, "circle-stroke-color": "#042028" },
  });
  map.addSource("scene-build-preview", { type: "geojson", data: emptyCollection });
  map.addLayer({
    id: "scene-build-preview-fill",
    type: "fill",
    source: "scene-build-preview",
    paint: { "fill-color": "#4da3ff", "fill-opacity": 0.18 },
  });
  map.addLayer({
    id: "scene-build-preview-line",
    type: "line",
    source: "scene-build-preview",
    paint: { "line-color": "#4da3ff", "line-width": 2, "line-dasharray": [2, 1] },
  });
}

export type AgentPreview = {
  zones: readonly ExclusionZone[];
  footprints: readonly BuildingFootprint[];
  origin: LocalPoint | null;
};

export type LanduseCorrection = {
  id: string;
  classId?: 1 | 2 | 3 | 5;
  operation?: "water_to_other" | "class_to_other";
  targetClassId?: 1 | 2 | 3 | 5;
  points: readonly LocalPoint[];
};

export const emptyAgentPreview: AgentPreview = { zones: [], footprints: [], origin: null };

export type LanduseLayer = { id: string; url: string; visible: boolean };
export type ElevationLayer = { url: string; visible: boolean; opacity: number };
export type ConstructionFeasibilityLayer = { url: string; visible: boolean };
export type TerrainClassificationLayer = { url: string; visible: boolean };
export type RoadSegment = [number, number, number, number];
export type RegionVisibility = { exclusion: boolean; feasible: boolean };

export type FavoriteOverlayPoint = FavoritePointPose & {
  id: string;
  selected: boolean;
};

const feasibilitySourceUrls = new WeakMap<ImageSource, string>();
const terrainClassificationSourceUrls = new WeakMap<ImageSource, string>();
const landuseSourceUrls = new WeakMap<ImageSource, string>();
const roadNetworkInputs = new WeakMap<Map, { segments: readonly RoadSegment[]; kinds: readonly number[]; frame: SiteFrame }>();

export function syncTerrainClassificationOverlay(
  map: Map,
  layer: TerrainClassificationLayer | null,
  frame: SiteFrame,
): void {
  const sourceId = "terrain-classification";
  let source = map.getSource(sourceId) as ImageSource | undefined;
  if (!layer) {
    if (map.getLayer(sourceId)) map.setLayoutProperty(sourceId, "visibility", "none");
    return;
  }
  const coordinates = frame.imageRing().slice(0, 4) as [
    [number, number], [number, number], [number, number], [number, number],
  ];
  if (!source) {
    map.addSource(sourceId, { type: "image", url: layer.url, coordinates });
    map.addLayer({
      id: sourceId,
      type: "raster",
      source: sourceId,
      paint: { "raster-opacity": 1, "raster-fade-duration": 0 },
    }, map.getLayer("forbidden-fill") ? "forbidden-fill" : "site-frame-fill");
    source = map.getSource(sourceId) as ImageSource;
    terrainClassificationSourceUrls.set(source, layer.url);
  } else if (terrainClassificationSourceUrls.get(source) !== layer.url) {
    source.updateImage({ url: layer.url, coordinates });
    terrainClassificationSourceUrls.set(source, layer.url);
  }
  map.setLayoutProperty(sourceId, "visibility", layer.visible ? "visible" : "none");
}

export function syncConstructionFeasibilityOverlay(
  map: Map,
  layer: ConstructionFeasibilityLayer | null,
  frame: SiteFrame,
): void {
  const sourceId = "construction-feasibility";
  let source = map.getSource(sourceId) as ImageSource | undefined;
  if (!layer) {
    if (map.getLayer(sourceId)) map.setLayoutProperty(sourceId, "visibility", "none");
    return;
  }
  const coordinates = frame.imageRing().slice(0, 4) as [
    [number, number], [number, number], [number, number], [number, number],
  ];
  if (!source) {
    map.addSource(sourceId, { type: "image", url: layer.url, coordinates });
    map.addLayer({
      id: sourceId,
      type: "raster",
      source: sourceId,
      paint: { "raster-opacity": 1, "raster-fade-duration": 0 },
    }, map.getLayer("forbidden-fill") ? "forbidden-fill" : "site-frame-fill");
    source = map.getSource(sourceId) as ImageSource;
    feasibilitySourceUrls.set(source, layer.url);
  } else if (feasibilitySourceUrls.get(source) !== layer.url) {
    source.updateImage({ url: layer.url, coordinates });
    feasibilitySourceUrls.set(source, layer.url);
  }
  map.setLayoutProperty(sourceId, "visibility", layer.visible ? "visible" : "none");
}

export function syncFavoritePoints(
  map: Map,
  favorites: readonly FavoriteOverlayPoint[],
  frame: SiteFrame,
): void {
  const source = map.getSource("favorite-points") as GeoJSONSource | undefined;
  if (!source) return;
  const features = favorites.flatMap((favorite) => {
    const project = (point: LocalPoint) => {
      const lngLat = frame.localToLngLat(point);
      return [lngLat.lng, lngLat.lat];
    };
    const corners = new BuildingFootprint(
      favorite.id,
      favorite.center,
      favorite.theta,
      favorite.widthM,
      favorite.heightM,
      favorite.selected,
    ).corners().map(project);
    corners.push(corners[0]);
    return [
      {
        type: "Feature" as const,
        properties: { id: favorite.id, kind: "footprint", selected: favorite.selected },
        geometry: { type: "Polygon" as const, coordinates: [corners] },
      },
      {
        type: "Feature" as const,
        properties: { id: favorite.id, kind: "center", selected: favorite.selected },
        geometry: { type: "Point" as const, coordinates: project(favorite.center) },
      },

    ];
  });
  source.setData({ type: "FeatureCollection", features });
}

export function syncElevationOverlay(map: Map, layer: ElevationLayer | null, frame: SiteFrame): void {
  const sourceId = "dem-elevation";
  const existing = map.getSource(sourceId) as ImageSource | undefined;
  if (!layer) {
    if (map.getLayer(sourceId)) map.setLayoutProperty(sourceId, "visibility", "none");
    return;
  }
  if (!existing) {
    const coordinates = frame.imageRing().slice(0, 4) as [
      [number, number], [number, number], [number, number], [number, number],
    ];
    map.addSource(sourceId, { type: "image", url: layer.url, coordinates });
    map.addLayer({
      id: sourceId,
      type: "raster",
      source: sourceId,
      paint: { "raster-opacity": layer.opacity, "raster-fade-duration": 0 },
    }, "site-frame-fill");
  }
  map.setLayoutProperty(sourceId, "visibility", layer.visible ? "visible" : "none");
  map.setPaintProperty(sourceId, "raster-opacity", layer.opacity);
}

const farmlandSourceUrls = new WeakMap<ImageSource, string>();

export function syncProtectedFarmlandOverlay(
  map: Map,
  layer: { url: string; visible: boolean } | null,
  frame: SiteFrame,
): void {
  const sourceId = "protected-farmland";
  const existing = map.getSource(sourceId) as ImageSource | undefined;
  if (!layer) {
    if (map.getLayer(sourceId)) map.setLayoutProperty(sourceId, "visibility", "none");
    return;
  }
  const coordinates = frame.imageRing().slice(0, 4) as [
    [number, number], [number, number], [number, number], [number, number],
  ];
  if (!existing) {
    map.addSource(sourceId, { type: "image", url: layer.url, coordinates });
    map.addLayer({
      id: sourceId,
      type: "raster",
      source: sourceId,
      paint: { "raster-opacity": 1, "raster-fade-duration": 0 },
    }, "site-frame-fill");
    farmlandSourceUrls.set(map.getSource(sourceId) as ImageSource, layer.url);
  } else if (farmlandSourceUrls.get(existing) !== layer.url) {
    existing.updateImage({ url: layer.url, coordinates });
    farmlandSourceUrls.set(existing, layer.url);
  }
  if (map.getLayer(sourceId)) {
    map.setLayoutProperty(sourceId, "visibility", layer.visible ? "visible" : "none");
  }
}

export function syncLanduseOverlays(map: Map, layers: readonly LanduseLayer[], frame: SiteFrame): void {
  const coordinates = frame.imageRing().slice(0, 4) as [
    [number, number],
    [number, number],
    [number, number],
    [number, number],
  ];
  for (const layer of layers) {
    const sourceId = `landuse-${layer.id}`;
    const existing = map.getSource(sourceId) as ImageSource | undefined;
    if (!existing) {
      if (!layer.visible) continue;
      map.addSource(sourceId, { type: "image", url: layer.url, coordinates });
      map.addLayer({
        id: sourceId,
        type: "raster",
        source: sourceId,
        paint: { "raster-opacity": 0.95, "raster-fade-duration": 0 },
      }, "site-frame-fill");
      landuseSourceUrls.set(map.getSource(sourceId) as ImageSource, layer.url);
      continue;
    }
    if (landuseSourceUrls.get(existing) !== layer.url) {
      existing.updateImage({ url: layer.url, coordinates });
      landuseSourceUrls.set(existing, layer.url);
    }
    if (map.getLayer(sourceId)) {
      map.setLayoutProperty(sourceId, "visibility", layer.visible ? "visible" : "none");
    }
  }
}

export function syncRoadNetwork(map: Map, segments: readonly RoadSegment[], visible: boolean, frame: SiteFrame, kinds: readonly number[] = []): void {
  const sourceId = "osm-road-network";
  let source = map.getSource(sourceId) as GeoJSONSource | undefined;
  const previous = roadNetworkInputs.get(map);
  const unchanged = previous?.segments === segments && previous?.kinds === kinds && previous?.frame === frame && source !== undefined;
  if (!source && segments.length > 0) {
    map.addSource(sourceId, { type: "geojson", data: roadCollection(segments, frame, kinds) });
    source = map.getSource(sourceId) as GeoJSONSource;
  } else if (source && !unchanged) {
    source.setData(roadCollection(segments, frame, kinds));
  }
  const colors = ["#76e6ff", "#f6ae55", "#ff647c", "#b8a2f5"];
  for (let kind = 0; kind < colors.length; kind++) {
    const id = kind === 0 ? sourceId : `${sourceId}-${kind}`;
    if (source && !map.getLayer(id)) {
      map.addLayer({
        id, type: "line", source: sourceId,
        filter: ["==", ["get", "kind"], kind],
        paint: {
          "line-color": colors[kind],
          "line-width": ["interpolate", ["linear"], ["zoom"], 12, 0.8, 17, 2.2],
          "line-opacity": 0.82,
          ...(kind === 1 ? { "line-dasharray": [3, 1] } : kind === 3 ? { "line-dasharray": [1, 2] } : {}),
        },
      }, "site-frame-line");
    }
    if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", visible ? "visible" : "none");
  }
  if (source) roadNetworkInputs.set(map, { segments, kinds, frame });
}

const ADMIN_BOUNDARY_SOURCE = "admin-boundaries";
const ADMIN_BOUNDARY_LAYERS = ["admin-boundaries-township", "admin-boundaries-county"];
const adminBoundaryInputs = new WeakMap<Map, GeoJSON.FeatureCollection | null>();

export type AdminBoundaryLabel = { name: string; lng: number; lat: number; level: number };

/** Point features carry the label positions (polylabel), polygons the outlines. */
export function adminBoundaryLabels(collection: GeoJSON.FeatureCollection | null): AdminBoundaryLabel[] {
  if (!collection) return [];
  const labels: AdminBoundaryLabel[] = [];
  for (const feature of collection.features) {
    if (feature.geometry.type !== "Point") continue;
    const [lng, lat] = feature.geometry.coordinates as [number, number];
    const name = String(feature.properties?.name ?? "");
    if (!name || !Number.isFinite(lng) || !Number.isFinite(lat)) continue;
    labels.push({ name, lng, lat, level: Number(feature.properties?.admin_level ?? 8) });
  }
  return labels;
}

/** Admin boundaries arrive as WGS84 GeoJSON, so no SiteFrame conversion. */
export function syncAdminBoundaries(map: Map, collection: GeoJSON.FeatureCollection | null, visible: boolean): void {
  let source = map.getSource(ADMIN_BOUNDARY_SOURCE) as GeoJSONSource | undefined;
  if (!source && collection) {
    map.addSource(ADMIN_BOUNDARY_SOURCE, { type: "geojson", data: collection });
    source = map.getSource(ADMIN_BOUNDARY_SOURCE) as GeoJSONSource;
  } else if (source && collection && adminBoundaryInputs.get(map) !== collection) {
    source.setData(collection);
  }
  if (source && !map.getLayer(ADMIN_BOUNDARY_LAYERS[0])) {
    map.addLayer({
      id: ADMIN_BOUNDARY_LAYERS[0],
      type: "line",
      source: ADMIN_BOUNDARY_SOURCE,
      filter: ["all", ["!=", ["geometry-type"], "Point"], ["==", ["get", "admin_level"], 8]],
      paint: {
        "line-color": "#cfc9e6",
        "line-width": ["interpolate", ["linear"], ["zoom"], 12, 0.5, 17, 1.4],
        "line-opacity": 0.75,
        "line-dasharray": [2.5, 1.5],
      },
    }, "site-frame-line");
    map.addLayer({
      id: ADMIN_BOUNDARY_LAYERS[1],
      type: "line",
      source: ADMIN_BOUNDARY_SOURCE,
      filter: ["all", ["!=", ["geometry-type"], "Point"], ["==", ["get", "admin_level"], 6]],
      paint: {
        "line-color": "#efecf8",
        "line-width": ["interpolate", ["linear"], ["zoom"], 12, 1.2, 17, 2.6],
        "line-opacity": 0.85,
      },
    }, "site-frame-line");
  }
  for (const id of ADMIN_BOUNDARY_LAYERS) {
    if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", visible && collection ? "visible" : "none");
  }
  if (collection) adminBoundaryInputs.set(map, collection);
}

export function syncRegionVisibility(map: Map, visibility: RegionVisibility): void {
  const filter = visibility.exclusion && visibility.feasible
    ? null
    : visibility.exclusion
      ? ["==", ["get", "kind"], "exclusion"]
      : visibility.feasible
        ? ["==", ["get", "kind"], "feasible"]
        : ["==", ["get", "kind"], "__hidden__"];
  for (const id of ["forbidden-fill", "forbidden-line"]) {
    if (map.getLayer(id)) map.setFilter(id, filter as never);
  }
}

export function syncSiteOverlay(map: Map, input: {
  zones: readonly ExclusionZone[];
  hoveredZoneId?: string | null;
  draft: readonly LocalPoint[];
  draftKind?: "exclusion" | "feasible" | null;
  footprints: readonly BuildingFootprint[];
  haulPath: readonly LocalPoint[];
  origin: LocalPoint | null;
  originHovered?: boolean;
  preview?: AgentPreview;
}, frame: SiteFrame): void {
  const preview = input.preview ?? emptyAgentPreview;
  syncFootprintStyles(map);
  setSource(map, "forbidden-zones", zoneCollection(input.zones, frame, input.hoveredZoneId));
  setSource(map, "draft-zone", draftCollection(input.draft, frame, input.draftKind));
  setSource(map, "draft-anchor", draftAnchorCollection(input.draft, frame, input.draftKind));
  setSource(map, "footprints", footprintCollection(input.footprints, frame));
  setSource(map, "haul-route", haulCollection(input.haulPath, frame));
  setSource(map, "origin-mark", originCollection(input.origin, frame, input.originHovered));
  setSource(map, "agent-preview", previewCollection(preview, frame));
  setSource(map, "agent-preview-origin", originCollection(preview.origin, frame));
}

export type LandusePreviewStatus = "added" | "modified" | "removed";

export type LandusePreviewShape = {
  id: string;
  classId?: number;
  operation?: "water_to_other" | "class_to_other";
  targetClassId?: 1 | 2 | 3 | 5;
  points: readonly LocalPoint[];
  status: LandusePreviewStatus;
};

export type LanduseDraftKind =
  | { classId: 1 | 2 | 3 | 5 }
  | { operation: "water_to_other" }
  | { operation: "class_to_other"; targetClassId: 1 | 2 | 3 | 5 }
  | null;

export function syncLanduseCorrections(
  map: Map,
  edits: readonly LanduseCorrection[],
  draft: readonly LocalPoint[],
  draftKind: LanduseDraftKind,
  showOutlines: boolean,
  frame: SiteFrame,
  preview: readonly LandusePreviewShape[] = [],
): void {
  setSource(map, "landuse-corrections", showOutlines ? landuseCorrectionCollection(edits, frame) : emptyCollection);
  setSource(map, "landuse-draft", landuseDraftCollection(draft, draftKind, frame));
  setSource(map, "landuse-preview", landusePreviewCollection(preview, frame));
}

function setSource(map: Map, id: string, data: GeoJSON.FeatureCollection): void {
  const source = map.getSource(id) as GeoJSONSource | undefined;
  source?.setData(data);
}

function siteFrameCollection(frame: SiteFrame): GeoJSON.FeatureCollection {
  return {
    type: "FeatureCollection",
    features: [{
      type: "Feature",
      properties: {},
      geometry: { type: "Polygon", coordinates: [frame.ring()] },
    }],
  };
}

function zoneCollection(zones: readonly ExclusionZone[], frame: SiteFrame, hoveredZoneId?: string | null): GeoJSON.FeatureCollection {
  return {
    type: "FeatureCollection",
    features: zones.filter((zone) => zone.points.length >= 3).map((zone) => ({
      type: "Feature",
      properties: { id: zone.id, kind: zone.kind, hovered: zone.id === hoveredZoneId },
      geometry: { type: "Polygon", coordinates: [zone.points, ...zone.holes].map(ring => closeRing(ring, frame)) },
    })),
  };
}

function originCollection(origin: LocalPoint | null, frame: SiteFrame, hovered = false): GeoJSON.FeatureCollection {
  if (!origin) return emptyCollection;
  return {
    type: "FeatureCollection",
    features: [{
      type: "Feature",
      properties: { label: "进货原点", hovered },
      geometry: { type: "Point", coordinates: toCoordinate(origin, frame) },
    }],
  };
}

function haulCollection(points: readonly LocalPoint[], frame: SiteFrame): GeoJSON.FeatureCollection {
  if (points.length < 2) return emptyCollection;
  return {
    type: "FeatureCollection",
    features: [{
      type: "Feature",
      properties: {},
      geometry: { type: "LineString", coordinates: points.map((point) => toCoordinate(point, frame)) },
    }],
  };
}

function draftCollection(
  points: readonly LocalPoint[],
  frame: SiteFrame,
  kind?: "exclusion" | "feasible" | null,
): GeoJSON.FeatureCollection {
  if (points.length < 2) return emptyCollection;
  if (kind && points.length >= 4) {
    return {
      type: "FeatureCollection",
      features: [{
        type: "Feature",
        properties: { kind },
        geometry: { type: "Polygon", coordinates: [points.map((point) => toCoordinate(point, frame))] },
      }],
    };
  }
  return {
    type: "FeatureCollection",
    features: [{
      type: "Feature",
      properties: { kind },
      geometry: { type: "LineString", coordinates: points.map((point) => toCoordinate(point, frame)) },
    }],
  };
}

function roadCollection(segments: readonly RoadSegment[], frame: SiteFrame, kinds: readonly number[]): GeoJSON.FeatureCollection {
  return {
    type: "FeatureCollection",
    features: segments.map((segment, index) => ({
      type: "Feature",
      properties: { segment_id: index, kind: kinds[index] ?? 0 },
      geometry: {
        type: "LineString",
        coordinates: [
          toCoordinate({ x: segment[0], y: segment[1] }, frame),
          toCoordinate({ x: segment[2], y: segment[3] }, frame),
        ],
      },
    })),
  };
}

function draftAnchorCollection(
  points: readonly LocalPoint[],
  frame: SiteFrame,
  kind?: "exclusion" | "feasible" | null,
): GeoJSON.FeatureCollection {
  if (!kind || points.length === 0) return emptyCollection;
  return {
    type: "FeatureCollection",
    features: [{
      type: "Feature",
      properties: { kind },
      geometry: { type: "Point", coordinates: toCoordinate(points[0], frame) },
    }],
  };
}

function previewCollection(preview: AgentPreview, frame: SiteFrame): GeoJSON.FeatureCollection {
  const regions = zoneCollection(preview.zones, frame).features;
  const poses = preview.footprints.flatMap((item) => {
    const feature = item.toFeature((point) => toCoordinate(point, frame));
    if (!feature) return [];
    return [{ ...feature, properties: { ...feature.properties, kind: "pose" } }];
  });
  return { type: "FeatureCollection", features: [...regions, ...poses] };
}

/** While a recommendation is shown, unranked and unselected footprints fade so the ranked ones stand out. */
function footprintCollection(footprints: readonly BuildingFootprint[], frame: SiteFrame): GeoJSON.FeatureCollection {
  const ranking = footprints.some((item) => item.rank > 0);
  return {
    type: "FeatureCollection",
    features: footprints.flatMap((item) => {
      const feature = item.toFeature((point) => toCoordinate(point, frame));
      if (!feature) return [];
      return [{ ...feature, properties: { ...feature.properties, dimmed: ranking && item.rank === 0 && !item.selected } }];
    }),
  };
}

function closeRing(points: LocalPoint[], frame: SiteFrame): number[][] {
  const ring = points.map((point) => toCoordinate(point, frame));
  ring.push(ring[0]);
  return ring;
}

function landuseCorrectionCollection(edits: readonly LanduseCorrection[], frame: SiteFrame): GeoJSON.FeatureCollection {
  return {
    type: "FeatureCollection",
    features: edits.filter((edit) => edit.points.length >= 3).map((edit) => ({
      type: "Feature",
      properties: landuseFeatureProps(edit),
      geometry: { type: "Polygon", coordinates: [closeRing([...edit.points], frame)] },
    })),
  };
}

function landuseDraftCollection(
  points: readonly LocalPoint[],
  draftKind: LanduseDraftKind,
  frame: SiteFrame,
): GeoJSON.FeatureCollection {
  if (!draftKind || points.length === 0) return emptyCollection;
  const geometry: GeoJSON.Geometry = points.length === 1
    ? { type: "Point", coordinates: toCoordinate(points[0], frame) }
    : points.length >= 3
      ? { type: "Polygon", coordinates: [closeRing([...points], frame)] }
      : { type: "LineString", coordinates: points.map((point) => toCoordinate(point, frame)) };
  return {
    type: "FeatureCollection",
    features: [{ type: "Feature", properties: landuseFeatureProps(draftKind), geometry }],
  };
}

function landusePreviewCollection(preview: readonly LandusePreviewShape[], frame: SiteFrame): GeoJSON.FeatureCollection {
  return {
    type: "FeatureCollection",
    features: preview.filter((item) => item.points.length >= 3).map((item) => ({
      type: "Feature",
      properties: { ...landuseFeatureProps(item), status: item.status },
      geometry: { type: "Polygon", coordinates: [closeRing([...item.points], frame)] },
    })),
  };
}

const CORRECTION_LABEL: Record<number, string> = { 1: "清除农田", 2: "清除建筑", 3: "清除道路", 5: "清除水体" };

function landuseFeatureProps(item: {
  classId?: number | null;
  operation?: string | null;
  targetClassId?: number | null;
}): Record<string, string | number> {
  const target = item.operation === "water_to_other" ? 5 : item.operation === "class_to_other" ? item.targetClassId ?? item.classId ?? 0 : null;
  if (target !== null) {
    return { operation: item.operation ?? "", correction: 1, class_id: target, label: CORRECTION_LABEL[target] ?? "清除指定类别" };
  }
  return { correction: 0, class_id: item.classId ?? 0 };
}

function landuseColor(): ExpressionSpecification {
  return ["match", ["get", "class_id"], 1, "#e6be28", 2, "#d6308c", 3, "#dc3030", 5, "#2470d6", "#ffffff"];
}

function toCoordinate(point: LocalPoint, frame: SiteFrame): number[] {
  const lngLat = frame.localToLngLat(point);
  return [lngLat.lng, lngLat.lat];
}
