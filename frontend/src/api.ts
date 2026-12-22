/** Typed HTTP seam shared by every frontend feature. */
import type { components } from "./generated/api";
import { resolveSchemaRefs } from "./config_check";
import { adaptProblemSnapshot, selectProblemArtifacts } from "./problem_snapshot";
import type { ProblemSnapshot } from "./problem_snapshot";
import type { SearchConfig, SiteReportBody } from "./map/site_edit";
import type { PoseObjectives } from "./map/decision_run";
import type { RecordedSitePose } from "./map/site_edited_result";
import type { SceneFrameInfo } from "./map/site_frame";
import type { FavoritePointRecord } from "./map/favorite_points";
import type { FavoriteSnapshot, RouteFavorite, RouteFavoriteDetail } from "./routing/route_favorites";
import type { LngLat } from "./map/site_frame";

const routingEngineeringPath = (sceneId: string) => `/api/v1/scenes/${encodeURIComponent(sceneId)}/routing-engineering`;
export function getRoutingEngineering(sceneId: string, signal?: AbortSignal) {
  return request<import("./routing/routing_engineering").SceneEngineering>(routingEngineeringPath(sceneId), { signal });
}
export function putRoutingEngineering(sceneId: string, update: import("./routing/routing_engineering").ProfileUpdate | import("./routing/routing_engineering").SceneTerrain) {
  return request<import("./routing/routing_engineering").SceneEngineering>(routingEngineeringPath(sceneId), { method: "PUT", body: JSON.stringify(update) });
}

const icingPricePath = "/api/v1/settings/icing-pricing";
export function getIcingPricing(signal?: AbortSignal) {
  return request<import("./routing/icing_pricing").IcingPricingSettings>(icingPricePath, {signal});
}
export function putIcingPricing(voltage: number, multipliers: import("./routing/icing_pricing").IcingMultipliers,
    expected: import("./routing/icing_pricing").IcingMultipliers) {
  return request<import("./routing/icing_pricing").IcingPricingSettings>(`${icingPricePath}/${voltage}`, {
    method: "PUT", body: JSON.stringify({multipliers, expected_multipliers: expected}),
  });
}

export function getRouteFavorites(sceneId: string): Promise<RouteFavorite[]> {
  return request(`/api/v1/scenes/${encodeURIComponent(sceneId)}/route-favorites`);
}
export function getRouteFavorite(sceneId: string, id: string, signal?: AbortSignal): Promise<RouteFavoriteDetail> {
  return request(`/api/v1/scenes/${encodeURIComponent(sceneId)}/route-favorites/${encodeURIComponent(id)}`, {signal});
}
export function createRouteFavorite(sceneId: string, points: LngLat[], snapshot: FavoriteSnapshot, source?: { experiment_id: string; route_id: string; geometry_hash?: string }): Promise<RouteFavorite> {
  return request(`/api/v1/scenes/${encodeURIComponent(sceneId)}/route-favorites`, { method: "POST", body: JSON.stringify({ points, snapshot, ...source }) });
}
export function setRouteFavoriteExistingLine(sceneId: string, id: string, asExistingLine: boolean): Promise<RouteFavorite> {
  return request(`/api/v1/scenes/${encodeURIComponent(sceneId)}/route-favorites/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify({ as_existing_line: asExistingLine }) });
}
export function deleteRouteFavorite(sceneId: string, id: string): Promise<void> {
  return request(`/api/v1/scenes/${encodeURIComponent(sceneId)}/route-favorites/${encodeURIComponent(id)}`, { method: "DELETE" });
}
export function deleteRoutingEdit(experimentId: string, body: { route_id: string; expected_edit_revision: number; scene_name: string; frame_id: string }) {
  return request<{ workspace_revision: number }>(`/api/v1/experiments/${encodeURIComponent(experimentId)}/routing-edits/delete`, { method: "POST", body: JSON.stringify(body) });
}
import type { SiteReport } from "./map/site_report_types";
export type { SiteReport } from "./map/site_report_types";

export type { ProblemSnapshot };

export type JsonSchema = {
  type?: string;
  title?: string;
  description?: string;
  default?: unknown;
  enum?: unknown[];
  required?: string[];
  properties?: Record<string, JsonSchema>;
  items?: JsonSchema;
  minimum?: number;
  maximum?: number;
  exclusiveMinimum?: number;
  exclusiveMaximum?: number;
  minItems?: number;
  maxItems?: number;
  /** Presentation hints. A new plugin can set these in its schema without a form change. */
  "x-unit"?: string;
  "x-group"?: "identity" | "site" | "preference" | "algorithm";
  "x-readonly"?: boolean;
  $ref?: string;
  $defs?: Record<string, JsonSchema>;
  allOf?: JsonSchema[];
};

type GeneratedPluginSpec = components["schemas"]["PluginSpecResponse"];
export type PluginSpec = Omit<GeneratedPluginSpec, "config_schema"> & {
  config_schema: JsonSchema;
};

type GeneratedJobRecord = components["schemas"]["JobResponse"];
export type JobRecord = Omit<GeneratedJobRecord, "status" | "result" | "error"> & {
  status: "queued" | "running" | "cancelling" | "succeeded" | "failed" | "cancelled";
  result: Record<string, unknown> | null;
  error: Record<string, unknown> | null;
};

import type { PowerDataset, PowerPreview, PowerLayer, PowerLineSelection } from "./map/power_lines";

export class ApiRequestError extends Error {
  readonly status: number;
  readonly code: string | null;
  readonly sceneRevision: string | null;

  constructor(message: string, status: number, code: string | null, sceneRevision: string | null) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.code = code;
    this.sceneRevision = sceneRevision;
  }
}

export function isPowerLineSourceChanged(error: unknown, acceptLegacyDetail = false): error is ApiRequestError {
  return error instanceof ApiRequestError && error.status === 409 &&
    (error.code === "power_line_source_changed" || (acceptLegacyDetail && error.code === null));
}

function errorParts(body: { detail?: string | { message?: string; code?: string; scene_revision?: string } | { msg?: string }[] }, status: number): {
  message: string;
  code: string | null;
  sceneRevision: string | null;
} {
  const detail = body.detail;
  if (typeof detail === "string") return { message: detail, code: null, sceneRevision: null };
  if (Array.isArray(detail)) {
    const text = detail.map((item) => item.msg).filter(Boolean).join("；");
    return { message: text || `请求失败 (${status})`, code: null, sceneRevision: null };
  }
  if (detail?.message || detail?.code) {
    return {
      message: detail.message || `请求失败 (${status})`,
      code: detail.code ?? null,
      sceneRevision: detail.scene_revision ?? null,
    };
  }
  return { message: `请求失败 (${status})`, code: null, sceneRevision: null };
}

function errorDetail(body: Parameters<typeof errorParts>[0], status: number): string {
  return errorParts(body, status).message;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (!headers.has("Content-Type") && !(init?.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, {
    ...init,
    headers,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const parts = errorParts(body, response.status);
    throw new ApiRequestError(parts.message, response.status, parts.code, parts.sceneRevision);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

async function requestBlob(path: string, init?: RequestInit, onHeaders?: (headers: Headers) => void): Promise<Blob> {
  const headers = new Headers(init?.headers);
  if (!headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, { ...init, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const parts = errorParts(body, response.status);
    throw new ApiRequestError(parts.message, response.status, parts.code, parts.sceneRevision);
  }
  onHeaders?.(response.headers);
  return response.blob();
}

export const getHealth = () => request<components["schemas"]["HealthResponse"]>("/api/v1/health");
export const getPlugins = async () => {
  const catalog = await request<{ items: PluginSpec[] }>("/api/v1/plugins");
  return {
    items: catalog.items.map((item) => ({
      ...item,
      config_schema: resolveSchemaRefs(item.config_schema),
    })),
  };
};
export const createJob = (payload: JobCreateRequest) =>
  request<JobRecord>("/api/v1/jobs", { method: "POST", body: JSON.stringify(payload) });
export const getJob = (jobId: string, signal?: AbortSignal) => request<JobRecord>(`/api/v1/jobs/${jobId}`, { signal });
export const cancelJob = (jobId: string) =>
  request<JobRecord>(`/api/v1/jobs/${jobId}/cancel`, { method: "POST" });

export type JobCreateRequest = components["schemas"]["JobCreateRequest"];

export type ArtifactRecord = Omit<components["schemas"]["ArtifactResponse"], "kind"> & {
  kind: "image" | "html" | "json" | "table";
};

export type ExperimentRecord = Omit<components["schemas"]["ExperimentResponse"], "artifacts"> & {
  artifacts: ArtifactRecord[];
  /** UTC time of run_summary.json. Present after the catalog adds it; older generated types omit it. */
  modified_at?: string;
};

export const getExperiments = (casesOnly = false) => request<ExperimentRecord[]>(`/api/v1/experiments${casesOnly ? "?cases_only=true" : ""}`);
export const getExperiment = (id: string) => request<ExperimentRecord>(`/api/v1/experiments/${encodeURIComponent(id)}`);

export const getComputeInventory = () => request<{ logical_cpus: number; available_cpus: number; cpu_quota: number | null;
  cuda: boolean; gpus: { index: number; name: string; total_memory_mib: number }[] }>("/api/v1/compute-inventory");

export const resolveRoutingParameters = (algorithm: Record<string, unknown>) =>
  request<Record<string, unknown>>("/api/v1/routing/resolve-parameters", {
    method: "POST", body: JSON.stringify(algorithm),
  });

export const saveFilterCase = (body: { name: string; snapshot: import("./results/filter_snapshot").FilterSnapshot }) =>
  request<{ id: string; name: string; solution_count: number }>("/api/v1/filter-cases", {
    method: "POST", body: JSON.stringify(body),
  });

/** Remove one completed experiment directory. The id must come from the catalog. */
export const deleteExperiment = (experimentId: string) =>
  request<{ id: string; deleted: boolean }>(
    `/api/v1/experiments/${encodeURIComponent(experimentId)}`,
    { method: "DELETE" },
  );

export type SceneRecord = {
  id: string;
  title: string;
  ready: boolean;
  missing: string[];
  frame: SceneFrameInfo | null;
  source_site_id: string | null;
  read_only?: boolean;
  default?: boolean;
};

export const getScenes = () => request<SceneRecord[]>("/api/v1/scenes");

/** Study-domain frame for a scene that has not been built. Does not switch scenes. */
export const getScenePreview = (lat: number, lon: number, sideLengthM: number) =>
  request<SceneFrameInfo>(
    `/api/v1/scene-preview?lat=${encodeURIComponent(String(lat))}&lon=${encodeURIComponent(String(lon))}&side_length_m=${encodeURIComponent(String(sideLengthM))}`,
  );

/** Physically remove a scene directory and its favorites; experiment outputs are kept. */
export const deleteScene = (sceneId: string) =>
  request<{ id: string; deleted: boolean; favorites_removed: number; regions_removed: number }>(
    `/api/v1/scenes/${encodeURIComponent(sceneId)}`,
    { method: "DELETE" },
  );

/** Update the display title. The scene id and stored products stay in place. */
export const renameScene = (sceneId: string, title: string) =>
  request<{ id: string; title: string }>(
    `/api/v1/scenes/${encodeURIComponent(sceneId)}`,
    { method: "PATCH", body: JSON.stringify({ title }) },
  );

export type SceneRegionCatalog = components["schemas"]["RegionCatalog"];
export type StoredSceneRegion = components["schemas"]["StoredRegion"];
export type SceneRegionEdit = components["schemas"]["RegionEdit"];

export const getSceneRegions = (sceneId: string) =>
  request<SceneRegionCatalog>(`/api/v1/scenes/${encodeURIComponent(sceneId)}/regions?catalog=true`);

export const changeSceneRegions = (sceneId: string, edit: SceneRegionEdit) =>
  request<SceneRegionCatalog>(`/api/v1/scenes/${encodeURIComponent(sceneId)}/regions?catalog=true`, {
    method: "PATCH", body: JSON.stringify(edit),
  });

export type FavoritePointCreate = Omit<
  FavoritePointRecord,
  "id" | "scene_id" | "created_at" | "updated_at"
>;
export type FavoritePointUpdate = Pick<
  FavoritePointRecord,
  "longitude" | "latitude" | "bearing_deg"
>;

export const getFavoritePoints = (sceneId: string) =>
  request<FavoritePointRecord[]>(
    `/api/v1/scenes/${encodeURIComponent(sceneId)}/favorites`,
    { cache: "no-store" },
  );

export const createFavoritePoint = (sceneId: string, payload: FavoritePointCreate) =>
  request<FavoritePointRecord>(
    `/api/v1/scenes/${encodeURIComponent(sceneId)}/favorites`,
    { method: "POST", body: JSON.stringify(payload) },
  );

export const updateFavoritePoint = (
  sceneId: string,
  favoriteId: string,
  payload: FavoritePointUpdate,
) => request<FavoritePointRecord>(
  `/api/v1/scenes/${encodeURIComponent(sceneId)}/favorites/${encodeURIComponent(favoriteId)}`,
  { method: "PUT", body: JSON.stringify(payload) },
);

export const deleteFavoritePoint = (sceneId: string, favoriteId: string) =>
  request<void>(
    `/api/v1/scenes/${encodeURIComponent(sceneId)}/favorites/${encodeURIComponent(favoriteId)}`,
    { method: "DELETE" },
  );

export type ProtectedFarmlandInfo = {
  content_sha256?: string;
  available: boolean;
  source_name?: string;
  source_crs?: string;
  feature_count?: number;
  intersecting_feature_count?: number;
  area_m2?: number;
  access_road_width_m?: number;
  osm_overlap_cells?: number;
  imported_at?: string;
  error?: string;
};

export type SceneLayerInfo = {
  scene_id: string;
  data_version?: {frame_id: string | null; scene_revision: string};
  dem: {
    available: boolean;
    min_elevation_m?: number;
    max_elevation_m?: number;
    unit?: "m";
    source_resolution_m?: number | null;
    grid_resolution_m?: number;
    resampling?: string;
    error?: string;
  };
  landuse: Record<"field" | "building" | "road" | "water", boolean>;
  roads: { available: boolean; segment_count: number; provider?: string; road_product_id?: string; error?: string };
  protected_farmland?: ProtectedFarmlandInfo;
};

export type FarmlandPreview = {
  token: string;
  scene_id: string;
  source_name: string;
  source_crs: string;
  scene_crs: string;
  feature_count: number;
  empty_feature_count: number;
  intersecting_feature_count: number;
  area_m2: number;
  osm_overlap_cells: number;
  access_road_width_m: number;
  saved: boolean;
};

export type RoadSegment = [number, number, number, number];

export const getSceneLayerInfo = (sceneId: string) =>
  request<SceneLayerInfo>(`/api/v1/scenes/${encodeURIComponent(sceneId)}/map-layers`);

export type SceneDataPreview = {
  scene_revision?: string;
  token: string;
  scene_id: string;
  saved: boolean;
  access_overlap_cells?: number;
  farmland: Omit<FarmlandPreview, "token" | "scene_id" | "saved"> | null;
  roads: {
    provider: string; n_segments: number;
    segment_kind_counts: Record<string, number>;
    import: { included_classes: Record<string, number>; excluded_classes: string[]; excluded_feature_counts: Record<string, number> };
  } | null;
};

export type CadFileRecord = components["schemas"]["CadFileResponse"] & { reused?: boolean };

export class CadNameConflict extends Error {
  readonly matches: CadFileRecord[];

  constructor(message: string, matches: CadFileRecord[]) {
    super(message);
    this.name = "CadNameConflict";
    this.matches = matches;
  }
}

export const getCadFiles = (sceneId: string, signal?: AbortSignal) =>
  request<CadFileRecord[]>(`/api/v1/scenes/${encodeURIComponent(sceneId)}/cad-files`, { signal });

export async function addCadFile(sceneId: string, body: FormData): Promise<CadFileRecord> {
  const response = await fetch(`/api/v1/scenes/${encodeURIComponent(sceneId)}/cad-files`, { method: "POST", body });
  const payload = await response.json().catch(() => ({}));
  const detail = payload.detail;
  if (response.status === 409 && detail?.code === "cad_name_conflict") {
    throw new CadNameConflict(detail.message || "同名 CAD 内容不同，请确认要替换的附件", detail.matches ?? []);
  }
  if (!response.ok) throw new Error(errorDetail(payload, response.status));
  return payload as CadFileRecord;
}

export async function replaceCadFile(sceneId: string, cadId: string, body: FormData): Promise<CadFileRecord> {
  const response = await fetch(`/api/v1/scenes/${encodeURIComponent(sceneId)}/cad-files/${encodeURIComponent(cadId)}/replace`, { method: "POST", body });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(errorDetail(payload, response.status));
  return payload as CadFileRecord;
}

export const deleteCadFile = (sceneId: string, cadId: string) =>
  request<void>(`/api/v1/scenes/${encodeURIComponent(sceneId)}/cad-files/${encodeURIComponent(cadId)}`, { method: "DELETE" });

export type CadKind = "field" | "building" | "road" | "water" | "ignore";
export type CadInspection = {
  layers: { name: string; polygon_count: number; invalid_count: number; unsupported_count: number;
    open_line_count: number; suggested_kind: Exclude<CadKind, "ignore"> | null }[];
  drawing_units: number;
  warnings: string[];
};
export type CadLandusePreview = {
  token: string; cell_counts: Record<string, number>; covered_area_m2: number; warnings: string[];
};
export type CadFeasibleZones = { points: [number, number][] }[];
export type CadFeasiblePreview = {
  token: string; covered_area_m2: number; layer_name: string; feasible_zones: CadFeasibleZones; warnings: string[];
};
export const previewCadFeasible = (sceneId: string, cadId: string, sourceCrs: string) =>
  request<CadFeasiblePreview>(`/api/v1/scenes/${encodeURIComponent(sceneId)}/cad-files/${cadId}/feasible-preview`, {
    method: "POST", body: JSON.stringify({ source_crs: sourceCrs.trim() }),
  });
export const confirmCadFeasible = (sceneId: string, token: string) =>
  request<{ feasible_zones: CadFeasibleZones }>(`/api/v1/scenes/${encodeURIComponent(sceneId)}/cad-files/feasible-confirm`, {
    method: "POST", body: JSON.stringify({ token }),
  });
export const inspectCadFile = (sceneId: string, cadId: string) =>
  request<CadInspection>(`/api/v1/scenes/${encodeURIComponent(sceneId)}/cad-files/${cadId}/inspect`, { method: "POST" });

export async function previewSceneData(sceneId: string, body: FormData): Promise<SceneDataPreview> {
  const response = await fetch(`/api/v1/scenes/${encodeURIComponent(sceneId)}/data-import/preview`, { method: "POST", body });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(errorDetail(payload, response.status));
  return payload as SceneDataPreview;
}

export const confirmSceneData = (sceneId: string, token: string) =>
  request<SceneDataPreview>(`/api/v1/scenes/${encodeURIComponent(sceneId)}/data-import/confirm`, {
    method: "POST", body: JSON.stringify({ token }),
  });

export const restoreOsmRoads = (sceneId: string) =>
  request<{scene_revision?: string}>(`/api/v1/scenes/${encodeURIComponent(sceneId)}/data-import/restore-osm`, { method: "POST" });

export const getRoadPreview = (sceneId: string, token: string) =>
  request<{ segments: RoadSegment[]; kinds: number[] }>(`/api/v1/scenes/${encodeURIComponent(sceneId)}/data-import/preview/${token}/roads`);

export async function deleteProtectedFarmland(sceneId: string): Promise<{scene_revision?: string}> {
  const response = await fetch(`/api/v1/scenes/${encodeURIComponent(sceneId)}/protected-farmland`, {method: "DELETE"});
  if (!response.ok) throw new Error(errorDetail(await response.json(), response.status));
  return {scene_revision: response.headers.get("X-Scene-Revision") ?? undefined};
}

export const getRoadSegments = (sceneId: string) =>
  request<{ segments: RoadSegment[]; kinds: number[]; count: number }>(
    `/api/v1/scenes/${encodeURIComponent(sceneId)}/road-segments`,
  );

export const getPowerDatasets = () => request<components["schemas"]["PowerDatasetList"]>("/api/v1/power-line-datasets");
export const previewPowerDataset = (body: FormData) => request<PowerPreview>("/api/v1/power-line-datasets/preview", { method: "POST", body });
export const confirmPowerDataset = (token: string) =>
  request<PowerDataset>("/api/v1/power-line-datasets/confirm", { method: "POST", body: JSON.stringify({ token }) });
export function previewPowerExclusion(scene: string, selection: PowerLineSelection, signal?: AbortSignal) {
  return request<components["schemas"]["PowerExclusionPreview"]>(`/api/v1/scenes/${encodeURIComponent(scene)}/power-line-exclusions/preview`,
    { method: "POST", body: JSON.stringify(selection), signal });
}

export function applyPowerExclusion(scene: string, selection: PowerLineSelection) {
  return request<components["schemas"]["PowerExclusionChange"]>(`/api/v1/scenes/${encodeURIComponent(scene)}/power-line-exclusions`,
    { method: "POST", body: JSON.stringify(selection) });
}

export function getScenePowerLines(scene: string, reach: number, signal?: AbortSignal) {
  const query = new URLSearchParams({ reach_m: String(reach) });
  return request<PowerLayer>(`/api/v1/scenes/${encodeURIComponent(scene)}/power-lines?${query}`, { signal });
}

import type { ClusterState, ClusterPreview } from "./routing/building_cluster_types";
const clusterPath = (scene: string) => `/api/v1/scenes/${encodeURIComponent(scene)}/building-clusters`;
export const getBuildingClusters = (scene: string, signal?: AbortSignal) => request<ClusterState>(clusterPath(scene), { signal });
export const previewBuildingClusters = (scene: string, gap_m?: number, min_coverage?: number) =>
  request<ClusterPreview>(clusterPath(scene) + "/preview", { method: "POST", body: JSON.stringify({ gap_m, min_coverage }) });
export const publishBuildingClusters = (scene: string, generation: string, expected_revision: string | null, ids: string[]) =>
  request<ClusterState>(clusterPath(scene) + "/selection", { method: "PUT", body: JSON.stringify({ generation, expected_revision, ids }) });

export type AdminBoundaryCollection = GeoJSON.FeatureCollection & { source?: string };

export const getAdminBoundaries = (sceneId: string) =>
  request<AdminBoundaryCollection>(`/api/v1/scenes/${encodeURIComponent(sceneId)}/admin-boundaries`);

export type LandusePatch = {
  class_id: number;
  cell_count: number;
  points: [number, number][];
};

export const pickLandusePatch = (sceneId: string, x: number, y: number) =>
  request<LandusePatch>(`/api/v1/scenes/${encodeURIComponent(sceneId)}/landuse-patch`, {
    method: "POST",
    body: JSON.stringify({ x, y }),
  });

export type LanduseEditClassId = 1 | 2 | 3 | 5;
export type LanduseEdit = {
  id: string;
  class_id?: LanduseEditClassId;
  operation?: "water_to_other" | "class_to_other";
  target_class_id?: LanduseEditClassId;
  points: [number, number][];
};

export const getLanduseEdits = (sceneId: string) =>
  request<{ items: LanduseEdit[]; scene_revision: string }>(
    `/api/v1/scenes/${encodeURIComponent(sceneId)}/landuse-edits`,
    { cache: "no-store" },
  );

export const replaceLanduseEdits = (
  sceneId: string,
  expectedSceneRevision: string,
  items: LanduseEdit[],
) => request<{ items: LanduseEdit[]; scene_revision: string; changed: boolean }>(
  `/api/v1/scenes/${encodeURIComponent(sceneId)}/landuse-edits/batch`,
  {
    method: "POST",
    body: JSON.stringify({ expected_scene_revision: expectedSceneRevision, items }),
  },
);

export const clearLanduseEdits = (sceneId: string) =>
  request<{ items: LanduseEdit[] }>(
    `/api/v1/scenes/${encodeURIComponent(sceneId)}/landuse-edits`,
    { method: "DELETE" },
  );

export type SiteReportRequest = SiteReportBody;

export const fetchSiteReport = (
  sceneId: string,
  body: SiteReportRequest,
  signal?: AbortSignal,
) => request<SiteReport>(`/api/v1/scenes/${encodeURIComponent(sceneId)}/site-report`, {
  method: "POST",
  body: JSON.stringify(body),
  signal,
});

/** Same columns as the search's solution table, for poses placed outside the search. */
export const fetchPoseObjectives = (
  sceneId: string,
  body: Omit<SearchConfig, "scene_name"> & {
    poses: (Omit<RecordedSitePose, "id"> & { id?: string })[];
    source_experiment_id?: string; expected_revision?: string;
  },
  signal?: AbortSignal,
) => request<{ items: PoseObjectives[] }>(`/api/v1/scenes/${encodeURIComponent(sceneId)}/pose-objectives`, {
  method: "POST",
  body: JSON.stringify(body),
  signal,
});

export type ConstructionFeasibilityRequest = Pick<
  SearchConfig,
  "mountain_policy" | "field_policy" | "field_cost" | "exclusion_zones" | "feasible_zones" | "road_setback_m" | "water_setback_m" | "max_elevation_m"
>;

export const fetchConstructionFeasibilityOverlay = (
  sceneId: string,
  body: ConstructionFeasibilityRequest,
  signal?: AbortSignal,
) => requestBlob(
  `/api/v1/scenes/${encodeURIComponent(sceneId)}/construction-feasibility-overlay`,
  { method: "POST", body: JSON.stringify(body), signal },
);

export async function fetchTerrainClassificationOverlay(
  sceneId: string, slope: number | null, signal: AbortSignal, reliefFactor: number, valleyStrength: string, terrainMethod: string,
) {
  const query = new URLSearchParams({relief_factor: String(reliefFactor), valley_strength: valleyStrength, terrain_method: terrainMethod});
  if (slope !== null) query.set("mountain_slope_deg", String(slope));
  let percent: number | undefined;
  const blob = await requestBlob(
    `/api/v1/scenes/${encodeURIComponent(sceneId)}/terrain-classification-overlay?${query}`,
    {signal}, headers => {
      const raw = headers.get("X-Terrain-Mountain-Percent");
      if (raw && Number.isFinite(Number(raw))) percent = Number(raw);
    },
  );
  return {blob, percent};
}

export type SoftwareUpdateStatus = {
  configured: boolean;
  updating: boolean;
  id: string;
  result: "succeeded" | "rolled_back" | "failed" | null;
  message: string;
  commit: string;
};

export const getSoftwareUpdate = () => request<SoftwareUpdateStatus>("/api/v1/software-update");

export const postSoftwareUpdate = (password: string) =>
  request<{ id: string; message: string }>("/api/v1/software-update", {
    method: "POST",
    body: JSON.stringify({ password }),
  });

/** Read an artifact body as text. The URL must come from the experiment manifest. */
export function fetchRoutingArtifactText(url: string): Promise<string> {
  const target = new URL(url, window.location.href);
  target.searchParams.set("routing_table", "true");
  return fetchArtifactText(target.href);
}

export async function fetchArtifactText(url: string): Promise<string> {
  const response = await fetch(url);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(errorDetail(body, response.status));
  }
  return response.text();
}

/** Load one experiment's problem overview from manifest URLs only. */
export async function loadProblemSnapshot(experiment: ExperimentRecord): Promise<ProblemSnapshot> {
  const selected = selectProblemArtifacts(experiment.artifacts);
  const [dataMetadata, resolvedConfig] = await Promise.all([
    selected.metadataUrl ? request<unknown>(selected.metadataUrl) : Promise.resolve(null),
    selected.configUrl ? request<unknown>(selected.configUrl) : Promise.resolve(null),
  ]);
  return adaptProblemSnapshot({
    experimentName: experiment.name,
    dataMetadata,
    resolvedConfig,
    mapImageUrl: selected.mapImageUrl,
  });
}

export function adjustmentHistory(identity: import("./results/adjustment_round").AdjustmentIdentity) {
  const { scene_name, problem_type, workspace_id, candidate_id } = identity;
  return request<import("./results/adjustment_round").AdjustmentRecord[]>(`/api/v1/adjustments?${new URLSearchParams({ scene_name, problem_type, workspace_id, candidate_id })}`);
}
export function previewAdjustment(body: import("./results/adjustment_round").AdjustmentRound) {
  return request<import("./results/adjustment_round").Change[]>("/api/v1/adjustments/preview", { method: "POST", body: JSON.stringify(body) });
}
export function saveAdjustment(body: import("./results/adjustment_round").SaveAdjustment) {
  return request<import("./results/adjustment_round").AdjustmentRecord>("/api/v1/adjustments", { method: "POST", body: JSON.stringify(body) });
}
