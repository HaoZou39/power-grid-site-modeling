import { AdjustmentBook, adjustmentId, siteSide } from "../results/adjustment_round";
import { AdjustmentPanel } from "../results/adjustment_panel";
import { useSceneRegions, siteRegionChange, type MapRegion } from "./scene_regions";
import { RegionStatus, useRegionRemoval } from "./scene_region_controls";
import defaultConfig from "../../../config/default_config.json";
import { TerrainControls } from "../routing/terrain_controls";
import { RoutingWorkspace } from "../routing/routing_workspace";
import { OptimizationPanel } from "./optimization_panel";
import { clampWorkPanelWidth, WorkPanelResize } from "./work_panel_resize";
import type { CSSProperties, ReactNode, RefObject } from "react";
import { useRoutingController } from "../routing/use_routing_controller";
import { rememberRoutingWorkspace, routingWorkspaceToResume } from "../routing/routing_recovery";
import { routingEscapeAction } from "../routing/routing_interaction";
import type { RoutingCorridorView } from "../routing/routing_layer";
import { SetbackInput } from "./setback_input";
import { StationSizeInputs } from "./station_size_inputs";
import { CoordinateDialog } from "./coordinate_dialog";
import { CoordinateInputs } from "./coordinate_inputs";
import { coordinatePosition, originCoordinatePosition } from "./pose_coordinates";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { ApiRequestError, cancelJob, createJob, deleteExperiment, deleteProtectedFarmland, deleteScene, fetchArtifactText, fetchConstructionFeasibilityOverlay, fetchPoseObjectives, fetchSiteReport, fetchTerrainClassificationOverlay, getAdminBoundaries, getExperiment, getExperiments, getJob, getLanduseEdits, getPlugins, getRoadSegments, getSceneLayerInfo, getScenePreview, getScenes, isPowerLineSourceChanged, pickLandusePatch, renameScene, replaceLanduseEdits } from "../api";
import type { AdminBoundaryCollection, ExperimentRecord, JobRecord, RoadSegment, SceneLayerInfo, SceneRecord, SiteReport } from "../api";
import { mapJobStatusLine, submittedExperimentId } from "../run_status";
import { completionAlert } from "./completion_alert_browser";
import { SiteResults } from "./site_results";
import { reviewedRoutingSnapshot } from "../routing/routing_filter_snapshot";
import { readFilterSnapshot, type FilterSnapshot } from "../results/filter_snapshot";
import type { FilterCaseSource } from "../results/use_filter_case_source";
import { exportFilterResult, retainedFilterData } from "../results/filter_export";
import { routingExportCorridors } from "../routing/routing_export";
import type { RoutingSolution } from "../routing/routing_result";
import { WorldMap } from "./world_map";
import type { WorldMapCapture } from "./world_map";
import { BuildingFootprint } from "./building_footprint";
import { siteCompareColor } from "./site_compare";
import {
  angleDegreesToRadians,
  BuildingSize,
  JobFollowUp,
  GuidedDecisionRun,
  buildingSizeFromResolvedConfig,
  compareChart,
  comparedFields,
  isChoiceEdited,
  measuredChoice,
  manualChoice,
  placeDescription,
  refineSquare,
  refinedChoices,
  restoreChoice,
  rotateChoice,
  presentChoice,
  presentSiteOutcome,
  readSiteResultSummary,
  classifySiteRun,
  SiteResultLoadError,
  schemeCard,
  restoreFilterChoice,
  unmeasured,
  widthAzimuthDeg,
} from "./decision_run";
import type { ParetoChoice, SiteResultSummary, SiteRunKind, StatusRow } from "./decision_run";
import { HISTORY_EVALUATION, acceptImportedPoses, archivedEvaluationInputs, autoPendingPoses, batches, evaluationKey, evaluationRequestKey, isAwaitingReview, poseFreshness, siteReviewStatuses } from "./pose_evaluation";
import { SiteEdit, defaultMaxElevationDraft, elevationLimitNote, elevationSliderEnds, rectangleCorners } from "./site_edit";
import type { ImportedSiteForm, RegionKind } from "./site_edit";
import { siteReportFailureNotice } from "./site_report_feedback";
import { ExclusionZone } from "./exclusion_sketch";
import { RECOMMEND_COLORS, adminBoundaryLabels, emptyAgentPreview } from "./site_overlay";
import type { RegionVisibility } from "./site_overlay";
import { proposedRoutingEdit, routingJobFeedback, routingSearchState } from "../agent/routing_search";
import { AgentPanel } from "../agent/agent_panel";
import { routingAttachment, routingContext } from "../agent/routing_context";
import type { AskPose, AskRouting } from "../agent/agent_panel";
import { recordPreferenceChoice } from "../agent/agent_api";
import { IcingPricingDialog } from "../routing/icing_pricing_dialog";
import { AgentSettingsDialog } from "../agent/agent_settings_dialog";
import { preferenceChoice, toSnapshot } from "../agent/workspace_snapshot";
import type { WorkspaceLayerState } from "../agent/workspace_snapshot";
import { applyOps, proposalPreview } from "../agent/edit_ops";
import type { EditOp } from "../agent/edit_ops";
import type { LocalPoint } from "./site_frame";
import { activateSiteFrame, canonicalFrameId, clampFootprintCenter, sameSceneGrid, siteFrame, siteFrameFromInfo } from "./site_frame";
import type { SceneFrameInfo, SiteFrame } from "./site_frame";
import {solutionContext, requireSolutionContext, contextFromMetadata} from "./solution_context";
import type {SolutionContext} from "./solution_context";
import {restoreReevaluation} from "./reevaluation_recovery";
import {useSiteReevaluation} from "./use_site_reevaluation";
import { mergeSiteEdits, recordedSitePose, type SiteEditedResult } from "./site_edited_result";
import type {PendingReevaluation} from "./reevaluation_recovery";
import { HistoryPanel } from "./history_panel";
import { acceptCaseListResponse, siteImportSceneError, visibleSavedCases } from "./saved_cases";
import { SoftwareUpdateDialog, useSoftwareUpdate } from "./software_update_dialog";
import { MapToolbar } from "./map_toolbar";
import { SceneDataImportDialog } from "./scene_data_import_dialog";
import { saveFilterCase } from "../api";
import { siteExperimentName, routingExperimentName } from "../experiment_name";
import { installSearchSolutions, preserveDisplayedSize, submittedBuildingSize } from "./site_size";
import type { SubmittedBuildingSize } from "./site_size";
import { SaveExperimentDialog } from "./save_experiment_dialog";
import type { ImportMapPreview } from "./scene_data_import_dialog";
import { PowerLineControls } from "./power_line_controls";
import { LayerPanel } from "./layer_panel";
import { FavoritePanel } from "./favorite_panel";
import { mergeDisplayedChoices, PARETO_LAYER_COLORS, visibleAtLevel } from "./solution_diversity";
import type { ParetoLayer } from "./solution_diversity";
import { bearingToTheta, favoritePoseSnapshot, favoriteMatches } from "./favorite_points";
import type { FavoritePointInput } from "./favorite_points";
import { useFavoritePoints } from "./use_favorite_points";
import { readMapTheme, toggleMapTheme, writeMapTheme } from "./theme";
import type { MapTheme } from "./theme";
import { applyAgentLanduseVisibility, editingLanduseClass, effectiveShownClasses, highlightSuppressedAfterChange, landuseHighlightKey, toggleLanduseVisibility } from "./landuse_visibility.js";
import { LANDUSE_CLASSES, LANDUSE_SAVE_TITLE, hiddenLanduseClasses, isLanduseSketchTool, landuseEditClass, landuseModeNotice, nextLanduseSelection, regionKind } from "./toolbar_commands";
import type { LanduseEditClass, LanduseOperation, MapToolName } from "./toolbar_commands";
import { landuseEditClassId } from "./landuse_sketch";
import {
  CLASS_TO_OTHER,
  LANDUSE_DRAFT_NOTICE,
  LANDUSE_REFRESH_WARNING,
  WATER_TO_OTHER,
  acceptPublishedLanduse,
  addLanduseDraft,
  beginLanduseSave,
  completeLanduseSave,
  conflictLanduseSave,
  discardLanduseDraft,
  emptyLanduseDraft,
  failLanduseSave,
  isClassCorrection,
  isWaterCorrection,
  type LanduseDraftItem,
  landuseComputeBlocked,
  landusePreviewMarks,
  landuseSaveEnabled,
  landuseSceneSwitch,
  newLanduseEditId,
  noteLanduseScene,
  parseLanduseEdit,
  reloadPublishedLanduse,
  removeLanduseDraft,
} from "./landuse_draft";
import {
  PARETO_LAYER_NOTE,
  afterLandusePublish,
  computeFailedAfterSave,
  computeStoppedNotice,
  createActionGate,
  siteReportAllowed,
  type LandusePublishOutcome,
} from "./landuse_compute";
import { simplifyStroke } from "./exclusion_sketch";
import { acceptsMapShortcut, MapShortcuts } from "./map_shortcuts";
import { FINISH_TOWER_EDIT_NOTICE, resolveMapInteraction } from "./map_interaction";
import type { MapCommands } from "./map_shortcuts";
import { useDraggablePanel } from "./use_draggable_panel.js";
import type { SchemePanelPlacement } from "./use_scheme_panel";
import { SchemeConnector } from "./scheme_connector";
import type { SchemeCardBounds, SchemeTarget, ViewportRect, WorkspaceBounds } from "./scheme_connector";
import { bringPanelToFront, floatingPanelZIndex } from "./floating_panel_order";
import type { FloatingPanelId } from "./floating_panel_order";
import type { SchemeAnchor, SchemeProjection, SchemeScreenRect } from "./scheme_panel_geometry";
import { sameScreenRects } from "./scheme_panel_geometry";
import { useSchemePanel } from "./use_scheme_panel";
import { isSchemeCardVisible, schemeCardShouldOpen } from "./scheme_card_state";
import {
  type CachedOverlay, FeasibilityImageCache, FEASIBILITY_PRELOAD_MAX_CELLS, LatestOverlayRequest,
  feasibilityCacheKey, feasibilityRequest, scheduleIdle, terrainOverlayRequest, visibleOverlayUrl,
} from "./feasibility_overlay";
import { SolutionGeneration } from "./solution_generation";
import {
  BUILD_SCENE_PLUGIN,
  DEFAULT_SIDE_LENGTH_M,
  builtSceneId,
  parseBuildSceneConfig,
  protectedFarmlandNotice,
  selectBuiltScene,
} from "./scene_build";
import { SceneBuildDialog } from "./scene_build_dialog";
import { rectToSceneConfig } from "./scene_rect_select.js";
import { SceneExportDialog } from "./scene_export_dialog";
import type { SceneExportDialogValue } from "./scene_export_dialog";
import {
  EXPORT_LAYERS,
  describeExportLayers,
  exportLegendRows,
  exportRankMarks,
  paretoLayerCounts,
  pngFilename,
  selectExportPoses,
} from "./scene_export";
import type { ExportLayerId } from "./scene_export";

function landuseOverlayShape(item: LanduseDraftItem) {
  const points = item.points.map(([x, y]) => ({ x, y }));
  if (isWaterCorrection(item)) return { id: item.id, operation: WATER_TO_OTHER, classId: 5 as const, points };
  if (isClassCorrection(item)) {
    return { id: item.id, operation: CLASS_TO_OTHER, classId: item.target_class_id, targetClassId: item.target_class_id, points };
  }
  return { id: item.id, classId: item.class_id, points };
}

const STANDALONE = import.meta.env.MODE === "standalone";
const PREPARE_PLUGIN = "site.prepare_scene";
const DEFAULT_SCENE = "cangnan";
type EvaluationState = "idle" | "loading" | "success" | "error" | "stale";
function outcomeOf(
  record: { job_id: string },
  sceneId: string,
  kind: SiteRunKind,
  extra: Partial<Pick<SiteOutcome, "summary" | "message" | "experimentId" | "loaded" | "retainedPrior">> = {},
): SiteOutcome {
  return {
    kind,
    sceneId,
    jobId: record.job_id,
    summary: extra.summary ?? null,
    message: extra.message ?? "",
    experimentId: extra.experimentId ?? null,
    loaded: extra.loaded ?? false,
    retainedPrior: extra.retainedPrior ?? false,
  };
}

type SiteOutcome = {
  kind: SiteRunKind;
  sceneId: string;
  jobId: string;
  summary: SiteResultSummary | null;
  message: string;
  experimentId: string | null;
  loaded: boolean;
  retainedPrior: boolean;
};

/** Decision map. Scene data is prepared once. Optimization only reads that scene. */
export function MapWorkspace({ health }: { health: string }) {
  const [routingSceneToRestore] = useState(() => routingWorkspaceToResume(sessionStorage));
  const [problemType, setProblemType] = useState<"site" | "routing">(routingSceneToRestore ? "routing" : "site");
  const [displayedRoutes, setDisplayedRoutes] = useState<string[] | null>(null);
  const [routingCorridorView, setRoutingCorridorView] = useState<RoutingCorridorView | null>(null);
  const [retainedSiteIds, setRetainedSiteIds] = useState<string[] | null>(null);
  const [siteCompareDisabled, setSiteCompareDisabled] = useState(true);
  const [siteFilterSource, setSiteFilterSource] = useState<FilterCaseSource | null>(null);
  const [routingFilterSource, setRoutingFilterSource] = useState<FilterCaseSource | null>(null);
  const activeFilterSource = problemType === "site" ? siteFilterSource : routingFilterSource;
  const [routingBusy, setRoutingBusy] = useState(false);
  const workspaceRef = useRef<HTMLDivElement>(null);
  const [tool, setTool] = useState<MapToolName>("pan");
  const [landuseOperation, setLanduseOperation] = useState<LanduseOperation>("paint");
  const [landuseTargetClass, setLanduseTargetClass] = useState<LanduseEditClass>("field");
  const landuseOperationRef = useRef(landuseOperation);
  const landuseTargetRef = useRef(landuseTargetClass);
  const boxAnchor = useRef<LocalPoint | null>(null);
  const [adjusting, setAdjusting] = useState(false);
  const [diversityLevel, setDiversityLevel] = useState<ParetoLayer>(1);
  const diversityPool = useRef<readonly ParetoChoice[]>([]);
  const [notice, setNoticeText] = useState("");
  const [noticeToken, setNoticeToken] = useState(0);
  const [noticeFading, setNoticeFading] = useState(false);
  function setNotice(message: string) {
    setNoticeFading(false);
    setNoticeText(message);
    setNoticeToken((token) => token + 1);
  }
  const softwareUpdate = useSoftwareUpdate(setNotice);
  const [icingPricingOpen, setIcingPricingOpen] = useState(false);
  const [agentSettingsOpen, setAgentSettingsOpen] = useState(false);
  const [memoryDisabledToken, setMemoryDisabledToken] = useState(0);
  // 尺寸在插件默认值读到之前留空，优化会因尺寸无效而拒绝提交。
  const [rectW, setRectW] = useState("");
  const [rectH, setRectH] = useState("");
  const [defaultSize, setDefaultSize] = useState<{ widthM: number; heightM: number } | null>(null);
  const [job, setJob] = useState<JobRecord | null>(null);
  const [siteOutcome, setSiteOutcome] = useState<SiteOutcome | null>(null);
  const jobRef = useRef(job);
  const stoppingPrepare = useRef(false);
  jobRef.current = job;
  const [jobStarting, setJobStarting] = useState(false);
  const [submittingShownJob, setSubmittingShownJob] = useState(false);
  const jobStartingRef = useRef(false);
  const [focusToken, setFocusToken] = useState(0);
  const [focusSite, setFocusSite] = useState<{ token: number; x: number; y: number } | null>(null);
  const [scenes, setScenes] = useState<SceneRecord[]>([]);
  const [buildLat, setBuildLat] = useState("");
  const [buildLon, setBuildLon] = useState("");
  const [buildSide, setBuildSide] = useState(String(DEFAULT_SIDE_LENGTH_M));
  const [buildName, setBuildName] = useState("");
  const [buildFormError, setBuildFormError] = useState("");
  const [sceneBuildOpen, setSceneBuildOpen] = useState(false);
  const [rectSelecting, setRectSelecting] = useState(false);
  const previousSiteZones = useRef<{ scope: string; zones: string } | null>(null);
  const [zoneReview, setZoneReview] = useState<{ scope: string; keys: ReadonlyMap<string, string> } | null>(null);
  const [buildPreviewRing, setBuildPreviewRing] = useState<readonly [number, number][] | null>(null);
  const [buildPreviewFocus, setBuildPreviewFocus] = useState(0);
  const buildPreviewSeq = useRef(0);
  const [sceneExportOpen, setSceneExportOpen] = useState(false);
  const [sceneExportFilter, setSceneExportFilter] = useState<FilterSnapshot | null>(null);
  const [farmlandImportOpen, setFarmlandImportOpen] = useState(false);
  const [powerVisible, setPowerVisible] = useState(true);
  const [powerPreview, setPowerPreview] = useState<GeoJSON.FeatureCollection | null>(null);
  const [farmlandVisible, setFarmlandVisible] = useState(false);
  const [farmlandVersion, setFarmlandVersion] = useState(0);
  const [farmlandPreviewUrl, setFarmlandPreviewUrl] = useState<string | null>(null);
  const [farmlandDeleting, setFarmlandDeleting] = useState(false);
  const [exportingScene, setExportingScene] = useState(false);
  const [sceneExportError, setSceneExportError] = useState("");
  const [scene, setScene] = useState<SceneRecord | null>(null);
  const [sceneFrame, setSceneFrame] = useState<SiteFrame | null>(STANDALONE ? null : siteFrame);
  const sceneRegions = useSceneRegions(scene?.ready ? scene.id : null, scene?.frame?.frame_id, sceneFrame);
  const regionRemoval = useRegionRemoval(sceneRegions, problemType, setNotice);
  const savedSiteRegions = sceneRegions.snapshot().site;
  const siteRegionProblem = sceneRegions.blocked("site");
  const [storedEdit, setStoredEdit] = useState(() => new SiteEdit<ParetoChoice>());
  const edit = useMemo(() => storedEdit.withRegions(savedSiteRegions), [storedEdit, savedSiteRegions]);
  const initialEdit = useRef(edit);
  const editRef = useRef(edit);
  editRef.current = edit;
  const setEdit = useCallback((update: SiteEdit<ParetoChoice> | ((current: SiteEdit<ParetoChoice>) => SiteEdit<ParetoChoice>)) => {
    setStoredEdit(current => typeof update === "function" ? update(current.withRegions(sceneRegions.snapshot().site)) : update);
  }, [sceneRegions]);
  const [sceneVersion, setSceneVersion] = useState(0);
  const siteResultToRestore = useRef<{ sceneId: string; experimentId: string } | null>(
    JSON.parse(sessionStorage.getItem("site-open-result") ?? "null"),
  );
  const [landuseLayers, setLanduseLayers] = useState(() => ({
    manual: hiddenLanduseClasses(),
    suppressed: false,
  }));
  const shownClasses = landuseLayers.manual;
  const [landuseState, setLanduseState] = useState(emptyLanduseDraft);
  const landuseStateRef = useRef(landuseState);
  landuseStateRef.current = landuseState;
  const [landuseAwaitingReview, setLanduseAwaitingReview] = useState(false);
  const [pendingSceneSwitch, setPendingSceneSwitch] = useState<{ next: SceneRecord; options?: { reload?: boolean; notice?: string } } | null>(null);
  const [landuseDraft, setLanduseDraft] = useState<LocalPoint[]>([]);
  const [layersOpen, setLayersOpen] = useState(false);
  const [favoritesOpen, setFavoritesOpen] = useState(false);
  const favorites = useFavoritePoints(scene?.id ?? null, sceneFrame, setNotice);
  const {
    items: favoritePoints, selectedId: selectedFavoriteId,
    loading: favoritePointsLoading, saving: favoriteSaving, error: favoritePointsError,
    outOfRangeIds: favoriteOutOfRangeIds, overlays: favoriteOverlayPoints,
  } = favorites;
  const [layerInfo, setLayerInfo] = useState<SceneLayerInfo | null>(null);
  const layerInfoRef = useRef(layerInfo);
  layerInfoRef.current = layerInfo;
  const [layerError, setLayerError] = useState("");
  const [demVisible, setDemVisible] = useState(false);
  const [demOpacity, setDemOpacity] = useState(0.6);
  const [roadsVisible, setRoadsVisible] = useState(false);
  const [roadSegments, setRoadSegments] = useState<RoadSegment[]>([]);
  const [roadKinds, setRoadKinds] = useState<number[]>([]);
  const [adminBoundariesVisible, setAdminBoundariesVisible] = useState(true);
  const [adminBoundaries, setAdminBoundaries] = useState<AdminBoundaryCollection | null>(null);
  const [adminBoundaryError, setAdminBoundaryError] = useState("");
  const [importPreview, setImportPreview] = useState<ImportMapPreview | null>(null);
  const [roadError, setRoadError] = useState("");
  const [regionVisibility, setRegionVisibility] = useState<RegionVisibility>({ exclusion: true, feasible: true });
  const [feasibilityVisible, setFeasibilityVisible] = useState(false);
  const [feasibilityPreparing, setFeasibilityPreparing] = useState(false);
  const [feasibilityUrl, setFeasibilityUrl] = useState<string | null>(null);
  const [terrainVisible, setTerrainVisible] = useState(false);
  const [terrainPreparing, setTerrainPreparing] = useState(false);
  const [terrainError, setTerrainError] = useState("");
  const [terrainImage, setTerrainImage] = useState<CachedOverlay | null>(null);
  const [overlayElevation, setOverlayElevation] = useState({ enabled: false, draft: "" });
  const overlayElevationRef = useRef(overlayElevation);
  const publishElevationPreview = useCallback((enabled: boolean, draft: string) => {
    if (overlayElevationRef.current.enabled === enabled && overlayElevationRef.current.draft === draft) return;
    const next = { enabled, draft };
    overlayElevationRef.current = next;
    setOverlayElevation(next);
  }, []);
  const [report, setReport] = useState<SiteReport | null>(null);
  const [azimuthDeg, setAzimuthDeg] = useState("");
  const azimuthEditing = useRef(false);
  const azimuthPoseId = useRef<string | undefined>(undefined);
  const evaluationInFlight = useRef(new Set<string>());
  const evaluationFailed = useRef(new Map<string, string>());
  const reevaluatingRef = useRef(false);
  const [reevaluating, setReevaluating] = useState(false);
  const actionGate = useRef(createActionGate());
  const sceneRevisionOverride = useRef<{ sceneId: string; revision: string } | null>(null);
  const [paretoLayerNote, setParetoLayerNote] = useState("");
  const [evaluationRevision, setEvaluationRevision] = useState(0);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [saveExperimentOpen, setSaveExperimentOpen] = useState(false);
  const [filterSave, setFilterSave] = useState<{ snapshot: FilterSnapshot; name: string } | null>(null);
  const [savingExperiment, setSavingExperiment] = useState(false);
  const savingExperimentRef = useRef(false);
  const [saveExperimentError, setSaveExperimentError] = useState("");
  const [agentOpen, setAgentOpen] = useState(false);
  const [siteResultsOpen, setSiteResultsOpen] = useState(false);
  const [routingResultsOpen, setRoutingResultsOpen] = useState(false);
  const [routingControlsOpen, setRoutingControlsOpen] = useState(true);
  const controlsButton = useRef<HTMLButtonElement>(null);
  const [workPanelTop, setWorkPanelTop] = useState(0);
  const [resultsTopInset, setResultsTopInset] = useState(0);
  const [seenRoutingLoad, setSeenRoutingLoad] = useState(0);
  const [askPose, setAskPose] = useState<AskPose | null>(null);
  const [askRouting, setAskRouting] = useState<AskRouting | null>(null);
  const [previewOps, setPreviewOps] = useState<readonly EditOp[] | null>(null);
  const [panelMinimized, setPanelMinimized] = useState(false);
  const sitePanelCollapsedAfterSubmit = useRef(false);
  const [requestedPanelWidth, setRequestedPanelWidth] = useState(340);
  const [theme, setTheme] = useState<MapTheme>(() => readMapTheme(window.localStorage));
  const [history, setHistory] = useState<ExperimentRecord[] | null>(null);
  const [historyError, setHistoryError] = useState("");
  const [importingHistory, setImportingHistory] = useState(false);
  const importingHistoryRef = useRef(false);
  const historyGeneration = useRef(new SolutionGeneration());
  const historySceneId = useRef(scene?.id);
  const [pendingDeleteId, setPendingDeleteId] = useState<string | null>(null);
  const [loadedCaseId, setLoadedCaseId] = useState<string | null>(null);
  const [siteFilterCase, setSiteFilterCase] = useState<{ id: string; snapshot: FilterSnapshot; load: number } | null>(null);
  const [schemeObstacles, setSchemeObstacles] = useState<{
    source: object; request: string; boxes: SchemeScreenRect[]; anchor: SchemeAnchor | null;
  } | null>(null);
  const updateSchemeObstacles = useCallback((boxes: SchemeScreenRect[], source: object, request: string, anchor: SchemeAnchor | null) => {
    setSchemeObstacles((previous) => previous?.source === source && previous.request === request
      && sameScreenRects(previous.boxes, boxes) ? previous : { source, request, boxes, anchor });
  }, []);
  const schemePosition = useRef<SchemePanelPlacement | null>(null);
  const [routingProjection, setRoutingProjection] = useState<SchemeProjection | null>(null);
  const [schemeTarget, setSchemeTarget] = useState<SchemeTarget | null>(null);
  const [schemeCardBounds, setSchemeCardBounds] = useState<SchemeCardBounds | null>(null);
  const [workspaceBounds, setWorkspaceBounds] = useState<WorkspaceBounds | null>(null);
  const workspaceBoundsRef = useRef<WorkspaceBounds | null>(null);
  const [schemeCardOpen, setSchemeCardOpen] = useState(false);
  const [schemeClickToken, setSchemeClickToken] = useState(0);
  const [comparedIds, setComparedIds] = useState<string[]>([]);
  const [recommendedIds, setRecommendedIds] = useState<readonly string[]>([]);
  const [panelOrder, setPanelOrder] = useState<readonly FloatingPanelId[]>([]);
  const run = useRef(new GuidedDecisionRun({ getExperiments, fetchArtifactText }));
  const followUp = useRef(new JobFollowUp());
  // A local re-search adds its picks next to this scheme instead of replacing the map.
  const refining = useRef<{ jobId: string; origin: ParetoChoice; hasOrigin: boolean; includeDemand: boolean; edit: SiteEdit<ParetoChoice> } | null>(null);
  const dragStart = useRef<{ id: string; x: number; y: number } | null>(null);
  const commands = useRef<MapCommands>(idleCommands);
  const feasibilityRequests = useRef(new LatestOverlayRequest());
  const feasibilityUrlRef = useRef<string | null>(null);
  const feasibilityImages = useRef(new FeasibilityImageCache(2, (url) => URL.revokeObjectURL(url)));
  const feasibilityShownKey = useRef<string | null>(null);
  const feasibilityActiveKey = useRef<string | null>(null);
  const feasibilityPreloaded = useRef(new Set<string>());
  const feasibilityFlight = useRef<{
    key: string;
    controller: AbortController;
    token: number;
    opened: boolean;
    done: Promise<string | null>;
  } | null>(null);
  const lastTerrainScene = useRef<string | null>(null);
  const terrainImages = useRef(new FeasibilityImageCache(2, (url) => URL.revokeObjectURL(url)));
  const solutionGeneration = useRef(new SolutionGeneration());
  const workspaceGeneration = useRef(0);
  const workspaceMounted = useRef(true);
  useEffect(() => {
    workspaceMounted.current = true;
    return () => { workspaceMounted.current = false; };
  }, []);
  const sceneRef = useRef(scene);
  sceneRef.current = scene;
  const jobWorkspace = useRef<{id: string; generation: number} | null>(null);
  const publicationPending = useRef<{revision?: string} | null>(null);
  const [publicationBlocked, setPublicationBlocked] = useState(false);
  const reportController = useRef<AbortController | null>(null);
  const pendingDisplaySize = useRef<SubmittedBuildingSize | null>(null);
  const mapCapture = useRef<WorldMapCapture | null>(null);
  const sceneExportToken = useRef(0);
  const exportingSceneRef = useRef(false);

  const selected = edit.selected;
  const retainedCount = mergeDisplayedChoices(diversityPool.current, edit.poses).length;
  const selectedFavoriteSnapshot = selected && sceneFrame
    ? favoritePoseSnapshot(selected, selected.theta, edit.widthM, edit.heightM, sceneFrame) : null;
  const selectedAlreadyFavorite = selectedFavoriteSnapshot !== null && favoritePoints.some((item) => favoriteMatches(item, edit.sceneName, selectedFavoriteSnapshot));
  const origin = edit.origin;
  const originPlace = origin ? placeDescription(origin) : null;
  const liveReport = report ? {
    offroadHaulM: report.offroad_haul_m,
    haulRiseM: report.haul_rise_m,
    accessSlopeDeg: report.access_slope_deg,
    accessWarning: report.access_warning,
    roadHaulM: report.road_haul_m,
  } : null;
  const compared = comparedIds.flatMap((id) => {
    const index = edit.poses.findIndex((pose) => pose.id === id);
    const pose = edit.poses[index];
    if (!pose) return [];
    return [{ id, name: `方案 ${index + 1}`, choice: pose }];
  });
  const showSchemeCard = problemType === "site" && isSchemeCardVisible(selected?.id ?? null, schemeCardOpen);
  const schemePanelKey = showSchemeCard ? selected?.id ?? null : null;
  const compareOpen = compared.length > 0;
  const bringToFront = useCallback((id: FloatingPanelId) => {
    setPanelOrder((current) => bringPanelToFront(current, id));
  }, []);
  const showFeasibilityUrl = useCallback((key: string | null, next: string | null) => {
    feasibilityShownKey.current = key;
    feasibilityUrlRef.current = next;
    feasibilityImages.current.pin(next);
    setFeasibilityUrl(next);
  }, []);
  useEffect(() => {
    const enabled = edit.elevationEnabled;
    const draft = edit.elevationDraft;
    const handle = window.setTimeout(() => publishElevationPreview(enabled, draft), 350);
    return () => window.clearTimeout(handle);
  }, [edit.elevationEnabled, edit.elevationDraft, publishElevationPreview]);
  useEffect(() => {
    if (edit.elevationEnabled) return;
    const range = matchedDemRange(layerInfo, scene?.id);
    if (!range) return;
    const next = defaultMaxElevationDraft(range.max);
    if (edit.elevationDraft === next) return;
    setEdit((current) => current.elevationEnabled ? current : current.withElevation(false, next));
    publishElevationPreview(false, next);
  }, [edit.elevationEnabled, edit.elevationDraft, layerInfo, scene?.id, publishElevationPreview]);
  const feasibilityBody = useMemo(() => {
    // 预览用防抖后的阈值。开始优化仍读当前 edit，不等这 350 ms。
    const source = edit.withElevation(overlayElevation.enabled, overlayElevation.draft);
    if (siteRegionProblem || source.elevationProblem()) return null;
    return feasibilityRequest(source.searchConfig());
  }, [
    edit.sceneName, edit.mountainPolicy, edit.fieldPolicy, edit.fieldCost, edit.regions, siteRegionProblem,
    edit.roadSetbackM, edit.waterSetbackM, edit.highwaySetbackM, edit.marks, edit.includeDemand,
    overlayElevation.enabled, overlayElevation.draft,
  ]);
  const feasibilityKey = useMemo(
    () => (feasibilityBody === null ? null : JSON.stringify(feasibilityBody)),
    [feasibilityBody],
  );

  const publishedRevision = layerInfo && layerInfo.scene_id === scene?.id ? layerInfo.data_version?.scene_revision : undefined;
  if (
    sceneRevisionOverride.current
    && (sceneRevisionOverride.current.sceneId !== scene?.id || publishedRevision === sceneRevisionOverride.current.revision)
  ) {
    sceneRevisionOverride.current = null;
  }
  // 引用要稳定。选线把 sceneVersion 放进回调依赖，每次新对象都会换 layer 并 setState，整页刷进更新循环。
  const dataVersion = useMemo(() => ({
    road_product_id: layerInfo?.roads.road_product_id ?? "",
    farmland_content_sha256: layerInfo?.protected_farmland?.content_sha256 ?? "",
    ...layerInfo?.data_version,
    ...(sceneRevisionOverride.current ? { scene_revision: sceneRevisionOverride.current.revision } : {}),
  }), [layerInfo, scene?.id, publishedRevision, sceneVersion]);
  const evaluationSnapshot = useRef({ sceneId: scene?.id, dataVersion });
  evaluationSnapshot.current = { sceneId: scene?.id, dataVersion };
  const coordinateProblem = useMemo(() => {
    if (!edit.poses.length) return "";
    try { requireSolutionContext(edit.solutionContext, edit.sceneName, scene?.frame ?? undefined); return ""; }
    catch (reason) { return reason instanceof Error ? reason.message : String(reason); }
  }, [edit, scene?.frame]);
  const evaluationInputs = useMemo(() => ({ ...edit.searchConfig(), ...dataVersion }), [edit, dataVersion]);
  const keyOf = (pose: ParetoChoice) => evaluationKey(scene?.id ?? edit.sceneName, evaluationInputs, pose);
  const zoneScope = JSON.stringify([scene?.id, loadedCaseId]);
  const { exclusion_zones, feasible_zones } = evaluationInputs;
  const zoneSignature = JSON.stringify([exclusion_zones, feasible_zones]);
  const zonesChanging = previousSiteZones.current?.scope === zoneScope && previousSiteZones.current.zones !== zoneSignature;
  const freshnessOf = (pose: ParetoChoice, current = edit) => publicationBlocked ? "revision-stale" as const
    : poseFreshness(
    pose.evaluatedFor, scene?.id ?? current.sceneName, current === edit ? evaluationInputs : { ...current.searchConfig(), ...dataVersion }, pose,
    zoneReview?.scope === zoneScope ? zoneReview.keys.get(pose.id) : undefined,
  );
  const siteAdjustments = useMemo(() => new AdjustmentBook(), [scene?.id, loadedCaseId, siteFilterCase?.load]);
  function adjustmentSiteSide(pose: ParetoChoice) {
    if (!dataVersion.scene_revision) return null;
    const savedRevision = siteFilterCase?.id === loadedCaseId && !pose.reevaluated
      ? siteFilterCase.snapshot.scene_version.scene_revision : undefined;
    return siteSide(pose, dataVersion.scene_revision, edit.searchConfig(),
      (!savedRevision || savedRevision === dataVersion.scene_revision) &&
      freshnessOf(pose) === "current" && !edit.elevationProblem() && !siteRegionProblem && !coordinateProblem);
  }
  function beginSiteAdjustment(pose: ParetoChoice) {
    const workspace = pose.adjustment_workspace ?? loadedCaseId;
    const before = adjustmentSiteSide(pose);
    if (workspace && before) siteAdjustments.begin(JSON.stringify([workspace, pose.id]), before);
  }
  const retainedSitePoses = mergeDisplayedChoices(diversityPool.current, edit.poses);
  useLayoutEffect(() => {
    previousSiteZones.current = { scope: zoneScope, zones: zoneSignature };
    if (zonesChanging && retainedSitePoses.length) {
      setZoneReview({ scope: zoneScope, keys: new Map(retainedSitePoses.map(pose => [pose.id, keyOf(pose)])) });
    }
  }, [zoneScope, zoneSignature, zonesChanging, retainedSitePoses]);
  const selectedKey = selected ? keyOf(selected) : "";
  const requestKey = (pose: ParetoChoice) => evaluationRequestKey(loadedCaseId, pose.id, keyOf(pose));
  const siteReevaluation = useSiteReevaluation({
    job, layersReady: !siteRegionProblem && !!layerInfo && layerInfo.scene_id === scene?.id,
    routingAtStartup: !!routingSceneToRestore, openResult: siteResultToRestore.current,
    workspace: () => ({ ...evaluationSnapshot.current, frame: sceneRef.current?.frame, edit: editRef.current,
      pool: diversityPool.current, generation: solutionGeneration.current.capture(), experimentId: loadedCaseId, diversityLevel }),
    navigation: () => workspaceGeneration.current, submitJob: createTrackedJob,
    trackJob: record => { jobWorkspace.current = {id: record.job_id, generation: workspaceGeneration.current}; jobRef.current = record; setJob(record); },
    canRestore: id => !optimizationActive() || jobRef.current?.job_id === id,
    restore: restoreReviewWorkspace, failures: evaluationFailed.current,
    apply: ({edit: updated, pool}) => { diversityPool.current = pool; editRef.current = updated; setEdit(updated); },
    onStartupError: navigation => { if (!sceneRef.current) void refreshScene(DEFAULT_SCENE, navigation); }, notice: setNotice,
  });
  const {recoveryBlocking} = siteReevaluation;
  const siteReviewColors = siteReviewStatuses(retainedSitePoses, freshnessOf, pose => evaluationFailed.current.has(requestKey(pose)));
  const failedSiteIds = [...siteReviewColors].filter(([, status]) => status === "failed").map(([id]) => id);
  const elevationProblem = edit.elevationProblem();
  const selectedFailed = !!selected && siteReviewColors.get(selected.id) === "failed";
  const evaluationError = elevationProblem ?? (selectedFailed
    ? "重新评价失败。请重试。" : "");
  const selectedFreshness = selected ? freshnessOf(selected) : "current";
  const evaluationState: EvaluationState = !selected || scene?.read_only ? "idle"
    : evaluationError ? "error"
    : isAwaitingReview(selectedFreshness)
      ? evaluationInFlight.current.has(requestKey(selected)) ? "loading" : "stale"
      : adjusting || selected.evaluatedFor !== selectedKey ? "loading"
      : selected.reevaluated ? "success" : "idle";

  useLayoutEffect(() => {
    if (!defaultSize || !scene?.ready || scene.read_only || !layerInfo || layerInfo.scene_id !== scene.id) return;
    if (siteRegionProblem || edit.elevationProblem() || zonesChanging) return;
    if (coordinateProblem || publicationPending.current || recoveryBlocking.current || optimizationActive() || reevaluatingRef.current || landuseComputeBlocked(landuseStateRef.current)) return;
    if (evaluationInFlight.current.size) return;
    if (loadedCaseId && !dataVersion.scene_revision) return;
    const candidates = edit.poses.filter((pose) => !(adjusting && pose.id === edit.selectedPoseId));
    const inputs = { ...edit.searchConfig(), ...dataVersion };
    const pending = autoPendingPoses(
      candidates,
      (pose) => keyOf(pose),
      evaluationInFlight.current,
      evaluationFailed.current,
      freshnessOf,
      requestKey,
    );
    if (!pending.length) return;
    const pendingIds = new Set(pending.map((pose) => pose.id));
    const { scene_name: _scene, ...config } = edit.searchConfig();
    const requestedScene = scene.id;
    const requestedGeneration = solutionGeneration.current.capture();
    const requests = batches(pending).map((poses) => ({ poses, keys: poses.map(pose => keyOf(pose)), requestKeys: poses.map(requestKey) }));
    requests.forEach(({ requestKeys }) => requestKeys.forEach(key => evaluationInFlight.current.add(key)));
    setEdit((current) => current.withPoses(current.poses.map((pose) => (
      pendingIds.has(pose.id) && pose.demSoft !== "重算中" ? unmeasured(pose) : pose
    ))));
    void (async () => {
      for (const { poses, keys, requestKeys } of requests) {
        let submittedKeys: string[] = [];
        try {
          const latest = evaluationSnapshot.current;
          if (publicationPending.current || !solutionGeneration.current.isCurrent(requestedGeneration)
            || latest.sceneId !== requestedScene || latest.dataVersion.scene_revision !== inputs.scene_revision) continue;
          const live = editRef.current;
          const liveInputs = { ...live.searchConfig(), ...latest.dataVersion };
          const currentById = new Map(live.poses.map(pose => [pose.id, pose]));
          const currentPoses = poses.flatMap((pose, index) => {
            const current = currentById.get(pose.id);
            return current && evaluationKey(requestedScene, liveInputs, current) === keys[index] ? [{ pose, index }] : [];
          });
          if (!currentPoses.length) continue;
          submittedKeys = currentPoses.map(({ index }) => requestKeys[index]);
          const { items } = await fetchPoseObjectives(requestedScene, {
            ...config, poses: currentPoses.map(({ pose }) => recordedSitePose(pose)),
            ...(loadedCaseId ? { source_experiment_id: loadedCaseId } : {}),
            ...(loadedCaseId || currentPoses.some(({ pose }) => pose.adjustment_workspace) ? { expected_revision: inputs.scene_revision } : {}),
          });
          if (items.length !== currentPoses.length) throw new Error("评价返回的方案数量不一致。");
          const resultById = new Map(currentPoses.map(({ pose, index }, resultIndex) =>
            [pose.id, { key: keys[index], metrics: items[resultIndex] }]));
          setEdit((current) => {
            const latest = evaluationSnapshot.current;
            if (publicationPending.current || !solutionGeneration.current.isCurrent(requestedGeneration) || latest.sceneId !== requestedScene || current.elevationProblem()) return current;
            const latestInputs = { ...current.searchConfig(), ...latest.dataVersion };
            return current.withPoses(current.poses.map((pose) => {
              const result = resultById.get(pose.id);
              return result && evaluationKey(requestedScene, latestInputs, pose) === result.key
                ? measuredChoice(pose, result.metrics, result.key) : pose;
            }));
          });
        } catch (reason) {
          const message = reason instanceof Error ? reason.message : "请求失败";
          if (solutionGeneration.current.isCurrent(requestedGeneration))
            submittedKeys.forEach(key => evaluationFailed.current.set(key, message));
        } finally {
          requestKeys.forEach(key => evaluationInFlight.current.delete(key));
          setEvaluationRevision((value) => value + 1);
        }
      }
    })();
  }, [edit, scene?.id, scene?.ready, sceneVersion, layerInfo, adjusting, evaluationRevision, defaultSize, loadedCaseId, zoneReview, siteRegionProblem, landuseState.dirty, landuseState.saving, landuseState.conflict]);

  function retrySelectedEvaluation(pose: ParetoChoice) {
    void reevaluateStaleSolutions([pose.id]);
  }

  function restoreReviewWorkspace(owner: SceneRecord, pending: PendingReevaluation, record: JobRecord, available: SceneRecord[]) {
    setScenes(available);
    if (switchScene(owner, {reload: true, recovering: true}) !== true) throw new Error("请先保存或放弃当前草稿，再恢复重评。");
    const restored = restoreReevaluation(pending).withRegions(sceneRegions.sceneId === owner.id ? sceneRegions.snapshot().site : []);
    editRef.current = restored;
    setEdit(restored);
    setSiteResultsOpen(restored.poses.length > 0);
    setLoadedCaseId(pending.experimentId ?? null);
    if (pending.experimentId) sessionStorage.setItem("site-open-result", JSON.stringify({sceneId: pending.sceneId, experimentId: pending.experimentId}));
    else sessionStorage.removeItem("site-open-result");
    diversityPool.current = pending.poses;
    setDiversityLevel(pending.diversityLevel);
    setRectW(String(restored.widthM)); setRectH(String(restored.heightM));
    jobWorkspace.current = {id: record.job_id, generation: workspaceGeneration.current};
    jobRef.current = record;
    setJob(record);
  }

  async function reevaluateStaleSolutions(requestedIds: readonly string[]) {
    if (publicationPending.current) { setNotice("场景版本尚未确认，请等待或重试刷新。"); return; }
    const elevationProblem = editRef.current.elevationProblem();
    if (elevationProblem) {
      setNotice(elevationProblem);
      return;
    }
    if (reevaluatingRef.current || optimizationActive() || actionGate.current.held() || scene?.read_only || !scene?.ready
      || evaluationInFlight.current.size || adjusting) return;
    const sceneId = scene.id;
    await actionGate.current.run("review", async () => {
      reevaluatingRef.current = true;
      setReevaluating(true);
      let published = false;
      try {
        const step = await afterLandusePublish({
          publish: async () => {
            const outcome = await publishLanduseDraft();
            published = outcome.status === "published";
            return outcome;
          },
          sceneRevision: () => evaluationSnapshot.current.sceneId === sceneId
            ? evaluationSnapshot.current.dataVersion.scene_revision
            : undefined,
          run: () => { setLanduseAwaitingReview(false); return siteReevaluation.submit(sceneId, requestedIds); },
        });
        if (!step.ran) {
          const stopped = computeStoppedNotice("重新评价", step.outcome);
          if (stopped) setNotice(stopped);
          return;
        }
        if (step.value === "failed" && published) setNotice(computeFailedAfterSave("重新评价"));
      } catch (reason) {
        setNotice(published
          ? computeFailedAfterSave("重新评价")
          : (reason instanceof Error ? reason.message : "无法提交方案重评，请稍后重试。"));
      } finally {
        reevaluatingRef.current = false;
        setReevaluating(false);
      }
    });
  }

  function createManualPose(point: LocalPoint) {
    if (!sceneReady || optimizationActive()) return;
    try {
      let current = editRef.current;
      if (!current.poses.length) {
        const size = BuildingSize.parse(rectW, rectH);
        current = current.withBuilding(size.widthM, size.heightM);
      }
      const theta = bearingToTheta(0, current.widthM, current.heightM, siteFrame, point);
      const center = clampFootprintCenter(point.x, point.y, theta, current.widthM, current.heightM);
      const number = Math.max(0, ...mergeDisplayedChoices(diversityPool.current, current.poses)
        .map((pose) => /^manual-(\d+)$/.exec(pose.id)).map((match) => match ? Number(match[1]) : 0)) + 1;
      if (!sceneRef.current?.frame) throw new Error("当前场景缺少坐标信息。");
      current = current.withSolutionContext(solutionContext(current.sceneName, sceneRef.current.frame));
      const next = current.addPose({ ...manualChoice(`manual-${number}`, center, theta), adjustment_workspace: `manual-${adjustmentId()}` });
      editRef.current = next;
      setEdit(next);
      diversityPool.current = mergeDisplayedChoices(diversityPool.current, next.poses);
      setSchemeCardOpen(true);
      setSchemeClickToken((token) => token + 1);
      selectTool("pan");
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : "无法添加方案");
    }
  }

  function deleteDisplayedSolution(id: string) {
    if (optimizationActive() || adjusting) {
      setNotice("优化或调整进行中，结束后才能删除方案。");
      return;
    }
    const current = editRef.current;
    const index = current.poses.findIndex((pose) => pose.id === id);
    if (index < 0) return;
    const next = current.removePose(id);
    const retained = mergeDisplayedChoices(diversityPool.current, current.poses).filter((pose) => pose.id !== id);
    if (!retained.length) clearDisplayedSolutions(false);
    else {
      diversityPool.current = retained;
      editRef.current = next;
      setEdit(next);
      setComparedIds((items) => items.filter((item) => item !== id));
      setRecommendedIds((items) => items.filter((item) => item !== id));
      setPreviewOps(null);
      setAskPose(null);
      if (current.selectedPoseId === id) {
        solutionGeneration.current.advance();
        setSchemeCardOpen(false);
        setSchemeTarget(null);
        setSchemeCardBounds(null);
        setReport(null);
        setAzimuthDeg("");
        dragStart.current = null;
      }
    }
    setNotice(current.poses[index].manual
      ? `已删除手动方案 ${index + 1}。`
      : `已删除方案 ${index + 1}。历史优化结果不受影响，重新导入该案例可恢复。`);
  }

  useLayoutEffect(() => {
    if (agentOpen) bringToFront("agent");
  }, [agentOpen, bringToFront]);

  useLayoutEffect(() => {
    if (layersOpen) bringToFront("gis");
  }, [layersOpen, bringToFront]);

  useLayoutEffect(() => {
    if (favoritesOpen) bringToFront("favorites");
  }, [favoritesOpen, bringToFront]);

  useLayoutEffect(() => {
    if (schemePanelKey) bringToFront("scheme");
  }, [schemePanelKey, bringToFront]);

  useLayoutEffect(() => {
    if (compareOpen) bringToFront("compare");
  }, [compareOpen, bringToFront]);

  const recommended = recommendedIds.flatMap((id, rank) => {
    const index = edit.poses.findIndex((pose) => pose.id === id);
    const pose = edit.poses[index];
    if (!pose || isAwaitingReview(freshnessOf(pose))) return [];
    return [{ id, rank: rank + 1, name: `方案 ${index + 1}` }];
  });
  const recommendedKey = JSON.stringify(recommended.map((item) => item.id));
  const reviewColorKey = JSON.stringify([...siteReviewColors]);
  const mapFootprints = useMemo(() => problemType === "site" && !coordinateProblem
    ? BuildingFootprint.layer(edit.poses, { widthM: edit.widthM, heightM: edit.heightM }, edit.selectedIndex,
      recommended.map((item) => item.id), retainedSiteIds ? new Set(retainedSiteIds) : null, compared.map((item) => item.id), siteReviewColors)
    : [], [problemType, coordinateProblem, edit.poses, edit.widthM, edit.heightM, edit.selectedPoseId, recommendedKey, retainedSiteIds, comparedIds, reviewColorKey]);
  const selectedSiteVisible = mapFootprints.some(footprint => footprint.selected);
  const running = jobStarting || (job !== null && JobFollowUp.isActive(job.status));
  const siteReviewJob = job?.plugin_id === "site.reevaluate_poses" && JobFollowUp.isActive(job.status) ? job : null;
  const sitePendingCount = landuseState.dirty ? retainedSitePoses.length : siteReviewColors.size;
  const comparisonFrozen = landuseState.dirty || landuseState.saving || landuseState.conflict
    || publicationBlocked || landuseAwaitingReview || reevaluating || !!siteReviewJob
    || retainedSitePoses.some(pose => freshnessOf(pose) !== "current" || siteReviewColors.has(pose.id));
  const siteConstraintsPending = sitePendingCount > 0 && (landuseState.dirty || retainedSitePoses.some(pose => {
    const freshness = freshnessOf(pose);
    return freshness === "zone-stale" || freshness === "revision-stale";
  }));

  function reviewAllPendingSitePoses() {
    void reevaluateStaleSolutions(landuseState.dirty ? retainedSitePoses.map(({ id }) => id) : [...siteReviewColors.keys()]);
  }

  const preparing = running && (job?.plugin_id === PREPARE_PLUGIN || job?.plugin_id === BUILD_SCENE_PLUGIN);
  const shownJobLine = mapJobStatusLine(job && job.plugin_id !== BUILD_SCENE_PLUGIN ? job : null, submittingShownJob);
  const shownSiteOutcome = siteOutcome && siteOutcome.sceneId === scene?.id
    ? presentSiteOutcome(siteOutcome.kind, siteOutcome.summary, {
      message: siteOutcome.message,
      retainedPrior: siteOutcome.retainedPrior && edit.poses.some((pose) => !pose.manual),
      loaded: siteOutcome.loaded,
    })
    : null;
  const originLockMessage = running
    ? "优化进行中，暂不能修改进货原点。"
    : retainedCount > 0
      ? "当前方案已绑定进货原点，请先清空当前方案后再修改。"
      : null;
  const sceneReady = scene?.ready === true;
  const currentLanduseEditClass = landuseEditClass(tool);
  const landuseSketchActive = isLanduseSketchTool(tool);
  const editingLanduseHighlight = editingLanduseClass(tool, landuseTargetClass);
  const landuseClassVisible = effectiveShownClasses(shownClasses, editingLanduseHighlight, landuseLayers.suppressed);
  const landuseDraftKind = currentLanduseEditClass
    ? { classId: landuseEditClassId(currentLanduseEditClass) }
    : tool === "landuse-clear-class"
      ? { operation: CLASS_TO_OTHER, targetClassId: landuseEditClassId(landuseTargetClass) }
      : null;
  const landuseBlocked = landuseComputeBlocked(landuseState);
  const landuseBusy = landuseState.saving || landuseState.conflict;
  const siteReviewDisabled = !!siteRegionProblem || running || reevaluating || adjusting || !!coordinateProblem || publicationBlocked
    || evaluationInFlight.current.size > 0 || !sceneReady || scene?.read_only === true || landuseBusy;
  const landuseMarks = landuseState.dirty || landuseState.conflict
    ? landusePreviewMarks(landuseState.publishedItems, landuseState.draftItems)
    : [];
  const agentLayers: WorkspaceLayerState = {
    panel_open: layersOpen,
    scene_ready: sceneReady,
    dem: {
      visible: demVisible,
      opacity: demOpacity,
      available: sceneReady && layerInfo?.dem.available === true,
    },
    landuse: {
      field: { visible: shownClasses.field, available: sceneReady && layerInfo?.landuse.field === true },
      building: { visible: shownClasses.building, available: sceneReady && layerInfo?.landuse.building === true },
      road: { visible: shownClasses.road, available: sceneReady && layerInfo?.landuse.road === true },
      water: { visible: shownClasses.water, available: sceneReady && layerInfo?.landuse.water === true },
    },
    osm_roads: {
      visible: roadsVisible,
      available: sceneReady && layerInfo?.roads.available === true,
    },
    admin_boundaries: {
      visible: adminBoundariesVisible,
      available: sceneReady && (adminBoundaries?.features.length ?? 0) > 0,
    },
    regions: { ...regionVisibility },
  };
  const agentLayersRef = useRef(agentLayers);
  agentLayersRef.current = agentLayers;

  function openSavedFavorite(saved: boolean) {
    if (!saved) return;
    setFavoritesOpen(true);
    setSchemeCardOpen(false);
    selectTool("pan");
  }

  async function saveFavorite(input: FavoritePointInput): Promise<void> {
    openSavedFavorite(await favorites.save(input));
  }

  function optimizationActive(): boolean {
    return jobStartingRef.current || (jobRef.current !== null && JobFollowUp.isActive(jobRef.current.status));
  }

  function originEditingBlockedMessage(): string | null {
    if (optimizationActive()) return "优化进行中，暂不能修改进货原点。";
    if (mergeDisplayedChoices(diversityPool.current, editRef.current.poses).length > 0) return "当前方案已绑定进货原点，请先清空当前方案后再修改。";
    return null;
  }

  function requireOriginEditable(): void {
    const message = originEditingBlockedMessage();
    if (message) throw new Error(message);
  }

  async function createTrackedJob(request: Parameters<typeof createJob>[0]): Promise<JobRecord> {
    if (publicationPending.current) throw new Error("场景版本尚未确认，请等待图层刷新或重试。");
    const requestedGeneration = workspaceGeneration.current;
    const shown = request.plugin_id !== BUILD_SCENE_PLUGIN;
    jobStartingRef.current = true;
    setJobStarting(true);
    if (shown) setSubmittingShownJob(true);
    try {
      if (shown) await sceneRegions.verify("site");
      if (requestedGeneration !== workspaceGeneration.current) throw new Error("场景已切换。");
      const record = await createJob(request);
      if (requestedGeneration !== workspaceGeneration.current) return record;
      jobWorkspace.current = {id: record.job_id, generation: requestedGeneration};
      jobRef.current = record;
      setJob(record);
      if (shown && request.plugin_id === GuidedDecisionRun.pluginId) setSiteOutcome(null);
      return record;
    } finally {
      jobStartingRef.current = false;
      setJobStarting(false);
      if (shown) setSubmittingShownJob(false);
    }
  }

  useEffect(() => {
    if (!notice) {
      setNoticeFading(false);
      return;
    }
    setNoticeFading(false);
    const fade = window.setTimeout(() => setNoticeFading(true), 4500);
    const clear = window.setTimeout(() => setNoticeText(""), 5400);
    return () => {
      window.clearTimeout(fade);
      window.clearTimeout(clear);
    };
  }, [noticeToken]);

  async function refreshScene(selectedId = sceneRef.current?.id ?? DEFAULT_SCENE, generation = workspaceGeneration.current) {
    const available = await getScenes();
    setScenes(available);
    if (generation !== workspaceGeneration.current) return;
    const current = sceneRef.current;
    const nextScene = available.find(item => item.id === selectedId)
      ?? (!current ? available.find(item => item.default) ?? available[0] : null);
    if (!nextScene) return;
    if (!current && selectedId === routingSceneToRestore && selectedId !== nextScene.id) setProblemType("site");
    if (current) {
      if (current.id !== nextScene.id || JSON.stringify([current.frame?.crs, current.frame?.transform, current.frame?.width, current.frame?.height])
        !== JSON.stringify([nextScene.frame?.crs, nextScene.frame?.transform, nextScene.frame?.width, nextScene.frame?.height])) {
        switchScene(nextScene, {reload: true});
        return;
      }
    } else {
      const previous = editRef.current;
      const next = previous.withScene(nextScene.id);
      if (previous === initialEdit.current) initialEdit.current = next;
      editRef.current = next;
      setEdit(next);
    }
    sceneRef.current = nextScene;
    setSceneFrame(nextScene.frame ? activateSiteFrame(nextScene.frame) : null);
    beginSceneHistory(nextScene?.id);
    setScene(nextScene);
    setSceneVersion(version => version + 1);
  }

  function switchScene(next: SceneRecord, options?: { reload?: boolean; notice?: string; recovering?: boolean }) {
    if (savingExperimentRef.current) {
      setNotice("正在保存实验，请稍候再切换场景。");
      return;
    }
    if (exportingSceneRef.current) {
      setNotice("正在生成图片，请稍候再切换场景。");
      return;
    }
    if ((!options?.recovering && optimizationActive()) || (!options?.reload && next.id === sceneRef.current?.id)) return false;
    if (landuseStateRef.current.saving) {
      setNotice("正在保存土地类型，请稍候再切换场景。");
      return;
    }
    const gate = landuseSceneSwitch(landuseStateRef.current, next.id, options?.reload === true);
    if (!gate.allowed) {
      setPendingSceneSwitch({ next, options });
      setNotice("有未保存的土地类型修改。请先保存或放弃，再切换场景。");
      return;
    }
    workspaceGeneration.current += 1;
    const leavingScene = sceneRef.current?.id !== next.id;
    sceneRef.current = next;
    publicationPending.current = null;
    setPublicationBlocked(false);
    setPendingSceneSwitch(null);
    buildPreviewSeq.current += 1;
    setBuildPreviewRing(null);
    setBuildPreviewFocus(0);
    landuseStateRef.current = gate.state;
    setLanduseState(gate.state);
    setLanduseAwaitingReview(false);
    sceneRevisionOverride.current = null;
    setParetoLayerNote("");
    const frame = next.frame ? activateSiteFrame(next.frame) : null;
    solutionGeneration.current.advance();
    const current = editRef.current;
    const reset = new SiteEdit<ParetoChoice>(
      next.id,
      current.widthM,
      current.heightM,
      current.mountainPolicy,
      current.fieldPolicy,
      current.fieldCost,
      [],
      [],
      [],
      null,
      [],
      current.includeDemand,
      current.diagonalAccess,
      current.roadSetbackM,
      current.waterSetbackM,
      current.highwaySetbackM,
      null,
      false,
      "",
    );
    publishElevationPreview(false, "");
    setSiteOutcome(null);
    editRef.current = reset;
    diversityPool.current = [];
    setDiversityLevel(1);
    setEdit(reset);
    setSceneFrame(frame);
    setScene(next);
    setSceneVersion((version) => version + 1);
    setTool("pan");
    boxAnchor.current = null;
    setLanduseDraftPoints([]);
    setLayerInfo(null);
    setLayerError("");
    setRoadSegments([]);
    setRoadKinds([]);
    setRoadError("");
    setAdminBoundaries(null);
    setAdminBoundaryError("");
    setLanduseLayers({ manual: hiddenLanduseClasses(), suppressed: false });
    setFarmlandDeleting(false);
    setFarmlandPreviewUrl(null);
    setFarmlandVisible(false);
    setDemVisible(false);
    setRoadsVisible(false);
    setFeasibilityVisible(false);
    setFeasibilityPreparing(false);
    showFeasibilityUrl(null, null);
    setReport(null);
    setAzimuthDeg("");
    evaluationFailed.current.clear();
    setLoadedCaseId(null);
    setZoneReview(null);
    setSiteResultsOpen(false);
    if (leavingScene) {
      setRoutingResultsOpen(false);
      sessionStorage.removeItem("site-open-result");
    }
    setComparedIds([]);
    setRecommendedIds([]);
    setSchemeCardOpen(false);
    setSchemeTarget(null);
    setSchemeCardBounds(null);
    setPreviewOps(null);
    setAskPose(null);
    setAdjusting(false);
    beginSceneHistory(next.id);
    setFocusToken((token) => token + 1);
    setNotice(options?.notice ?? `已切换到${next.title}。${next.ready ? "场景可直接优化。" : "请先构建场景数据。"}`);
    return true;
  }

  function activeKind(): RegionKind {
    const kind = regionKind(tool);
    if (!kind) throw new Error("当前工具不能画范围。");
    return kind;
  }

  function selectTool(next: MapToolName, keepRoutingPick = false) {
    if (next !== "pan" && interaction.kind === "tower") {
      setNotice(FINISH_TOWER_EDIT_NOTICE);
      return;
    }
    if (scene?.read_only && next !== "pan") {
      setNotice("历史场景已封存，请切换到 UTM 场景编辑。");
      return;
    }
    if (next === "origin") {
      const message = originEditingBlockedMessage();
      if (message) {
        setNotice(message);
        return;
      }
    }
    if (!keepRoutingPick && interaction.kind === "routing") routing.beginPick(null);
    if (next !== tool) {
      boxAnchor.current = null;
      setEdit((current) => current.draft.length > 0 ? current.cancelDraft() : current);
      setLanduseDraftPoints([]);
    }
    const kind = regionKind(next);
    if (kind) {
      setRegionVisibility((current) => current[kind] ? current : { ...current, [kind]: true });
    }
    const previousKey = landuseHighlightKey(tool, landuseTargetClass);
    const painted = landuseEditClass(next);
    if (painted) {
      rememberLanduse("paint", painted);
      setNotice(landuseModeNotice("paint", painted));
    }
    if (next === "landuse-clear-class") {
      const target = landuseTargetRef.current;
      rememberLanduse("clear", target);
      setNotice(landuseModeNotice("clear", target));
    } else if (!painted && isLanduseSketchTool(tool)) {
      setNotice("");
    }
    const nextTarget = next === "landuse-clear-class" ? landuseTargetRef.current : (painted ?? landuseTargetClass);
    const nextKey = landuseHighlightKey(next, nextTarget);
    setLanduseLayers((current) => {
      const suppressed = highlightSuppressedAfterChange(current.suppressed, previousKey, nextKey);
      return suppressed === current.suppressed ? current : { manual: current.manual, suppressed };
    });
    setTool(next);
  }

  function rememberLanduse(operation: LanduseOperation, target: LanduseEditClass) {
    landuseOperationRef.current = operation;
    landuseTargetRef.current = target;
    setLanduseOperation(operation);
    setLanduseTargetClass(target);
  }

  function chooseLanduseOperation(next: LanduseOperation) {
    if (interaction.kind === "tower") return;
    const selection = nextLanduseSelection(
      { operation: landuseOperationRef.current, target: landuseTargetRef.current },
      { operation: next },
    );
    landuseTargetRef.current = selection.target;
    selectTool(selection.tool);
  }

  function chooseLanduseClass(next: LanduseEditClass) {
    if (interaction.kind === "tower") return;
    const selection = nextLanduseSelection(
      { operation: landuseOperationRef.current, target: landuseTargetRef.current },
      { target: next },
    );
    if (selection.operation === "clear") landuseTargetRef.current = selection.target;
    selectTool(selection.tool);
  }

  function setLanduseDraftPoints(points: LocalPoint[]) {
    setLanduseDraft(points);
  }

  function previewLanduseDraft(points: LocalPoint[]) {
    if (!isLanduseSketchTool(tool)) return;
    setLanduseDraftPoints(points);
    setNotice("");
  }

  function finishLanduseDraft(stroke: readonly LocalPoint[]) {
    const category = landuseEditClass(tool);
    const clearClass = tool === "landuse-clear-class";
    const points = simplifyStroke(stroke, 4);
    setLanduseDraftPoints([]);
    if ((!category && !clearClass) || !scene || points.length < 3) {
      setNotice("土地类型图斑至少需要三个折点。");
      return;
    }
    const current = landuseStateRef.current;
    if (scene.read_only) {
      setNotice("历史场景已封存，不能修改土地类型。");
      return;
    }
    let id: string;
    try {
      id = newLanduseEditId(current.draftItems);
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : "无法生成图斑编号。");
      return;
    }
    const next = addLanduseDraft(current, clearClass
      ? { id, operation: CLASS_TO_OTHER, target_class_id: landuseEditClassId(landuseTargetRef.current), points: localRing(points) }
      : { id, class_id: landuseEditClassId(category!), points: localRing(points) });
    if (next === current) {
      setNotice(current.saving ? "正在保存土地类型，请稍候再编辑。" : current.conflict ? current.error ?? "场景版本冲突，请先处理未保存修改。" : "这个图斑没有加入草稿。");
      return;
    }
    landuseStateRef.current = next;
    setLanduseState(next);
    const draftedClass = clearClass ? landuseTargetRef.current : category!;
    setNotice(`${landuseModeNotice(clearClass ? "clear" : "paint", draftedClass)}${LANDUSE_DRAFT_NOTICE}`);
  }

  function removeLandusePatch(editId: string) {
    const next = removeLanduseDraft(landuseStateRef.current, editId);
    if (next === landuseStateRef.current) {
      setNotice("无法从草稿中删除这个图斑。");
      return;
    }
    landuseStateRef.current = next;
    setLanduseState(next);
    setNotice("已从草稿中删除图斑。保存后才会改场景土地类型。");
  }

  function rememberPublishedRevision(sceneId: string, revision: string) {
    invalidatePublishedScene(revision);
    sceneRevisionOverride.current = { sceneId, revision };
    const info = layerInfoRef.current;
    const nextInfo = info && info.scene_id === sceneId ? {
      ...info,
      data_version: {
        frame_id: info.data_version?.frame_id ?? null,
        scene_revision: revision,
      },
    } : info;
    layerInfoRef.current = nextInfo;
    evaluationSnapshot.current = {
      sceneId,
      dataVersion: {
        road_product_id: nextInfo?.roads.road_product_id ?? "",
        farmland_content_sha256: nextInfo?.protected_farmland?.content_sha256 ?? "",
        ...nextInfo?.data_version,
        scene_revision: revision,
      },
    };
    setLayerInfo(nextInfo);
    // Landuse publication confirms the revision; road/farmland identities stay unchanged.
    if (nextInfo?.scene_id === sceneId) {
      publicationPending.current = null;
      setPublicationBlocked(false);
    }
    setSceneVersion((version) => version + 1);
    setReport(null);
    setLanduseAwaitingReview(true);
    if (mergeDisplayedChoices(diversityPool.current, editRef.current.poses).length > 0) {
      setParetoLayerNote(PARETO_LAYER_NOTE);
    }
  }

  function invalidatePublishedScene(revision?: string) {
    publicationPending.current = {revision};
    setPublicationBlocked(true);
    solutionGeneration.current.advance();
    reportController.current?.abort();
    setReport(null);
    setLanduseAwaitingReview(true);
    setSceneVersion(version => version + 1);
  }

  async function publishLanduseDraft(): Promise<LandusePublishOutcome> {
    const started = beginLanduseSave(landuseStateRef.current);
    if (!started.request) {
      const current = landuseStateRef.current;
      if (current.conflict) return { status: "conflict" };
      if (current.saving) return { status: "cancelled" };
      if (current.dirty) return { status: "failed", message: "当前还没有场景版本，不能保存土地类型。" };
      return { status: "unchanged", sceneRevision: current.baseRevision ?? "" };
    }
    const sceneId = started.request.sceneId;
    landuseStateRef.current = started.state;
    setLanduseState(started.state);
    try {
      const result = await replaceLanduseEdits(sceneId, started.request.expected_scene_revision, started.request.items);
      if (landuseStateRef.current.sceneId !== sceneId) return { status: "cancelled" };
      const saved = completeLanduseSave(landuseStateRef.current, {
        ...result,
        items: result.items.flatMap((item) => {
          const parsed = parseLanduseEdit(item);
          return parsed ? [parsed] : [];
        }),
      });
      landuseStateRef.current = saved;
      setLanduseState(saved);
      if (!result.changed) return { status: "unchanged", sceneRevision: result.scene_revision };
      rememberPublishedRevision(sceneId, result.scene_revision);
      return { status: "published", sceneRevision: result.scene_revision };
    } catch (reason) {
      if (landuseStateRef.current.sceneId !== sceneId) return { status: "cancelled" };
      if (reason instanceof ApiRequestError && reason.status === 409 && reason.code === "landuse_revision_conflict") {
        const conflicted = conflictLanduseSave(landuseStateRef.current);
        landuseStateRef.current = conflicted;
        setLanduseState(conflicted);
        return { status: "conflict" };
      }
      const message = reason instanceof Error ? reason.message : "无法保存土地类型修改";
      const failed = failLanduseSave(landuseStateRef.current, message);
      landuseStateRef.current = failed;
      setLanduseState(failed);
      return { status: "failed", message };
    }
  }

  async function saveLanduseDraft() {
    if (actionGate.current.held() || reevaluatingRef.current || optimizationActive()) {
      setNotice("正在处理上一次操作。");
      return;
    }
    const result = await actionGate.current.run("save", () => publishLanduseDraft());
    if (result.skipped) return;
    const outcome = result.value;
    if (outcome.status === "published") setNotice("土地类型已保存。旧方案需要重新评价后才会使用新的土地类型。");
    else if (outcome.status === "unchanged") setNotice("土地类型没有变化，场景版本保持不变。");
    else if (outcome.status === "conflict") setNotice(landuseStateRef.current.error ?? "场景版本冲突，未写入。");
    else if (outcome.status === "failed") setNotice(outcome.message);
  }

  function discardLanduseChanges() {
    if (!window.confirm("放弃未保存的土地类型修改？这些草稿不会写入场景。")) return;
    const next = discardLanduseDraft(landuseStateRef.current);
    landuseStateRef.current = next;
    setLanduseState(next);
    setLanduseDraftPoints([]);
    setNotice("已放弃未保存的土地类型修改。");
  }

  function discardLanduseAndSwitch() {
    const pending = pendingSceneSwitch;
    if (!pending) return;
    const next = discardLanduseDraft(landuseStateRef.current);
    landuseStateRef.current = next;
    setLanduseState(next);
    setPendingSceneSwitch(null);
    switchScene(pending.next, pending.options);
  }

  async function reloadPublishedLanduseEdits() {
    const current = landuseStateRef.current;
    if (!current.sceneId) return;
    if (!window.confirm("重新加载会放弃当前草稿，改用服务器上已发布的图斑。")) return;
    const sceneId = current.sceneId;
    try {
      const payload = await getLanduseEdits(sceneId);
      if (landuseStateRef.current.sceneId !== sceneId) return;
      const items = payload.items.flatMap((item) => {
        const parsed = parseLanduseEdit(item);
        return parsed ? [parsed] : [];
      });
      const next = reloadPublishedLanduse(landuseStateRef.current, items, payload.scene_revision);
      landuseStateRef.current = next;
      setLanduseState(next);
      setLanduseDraftPoints([]);
      setNotice("已重新加载服务器上的土地类型图斑，未保存修改已放弃。");
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : "无法重新加载土地类型图斑");
    }
  }

  function applySiteDrawing(next: SiteEdit<ParetoChoice>, success = "场景区域已保存。") {
    const before = editRef.current;
    if (next.regions === before.regions) { setEdit(next); return; }
    const { add } = siteRegionChange(before.regions, next.regions);
    setEdit(current => current.cancelDraft());
    void sceneRegions.change(add, [], () => setNotice(success)).catch(reason => {
      if (sceneRegions.current) setNotice(reason.message);
    });
  }

  function clickBox(point: LocalPoint) {
    const kind = activeKind();
    const kindLabel = kind === "feasible" ? "可行域" : "禁区";
    const anchor = boxAnchor.current;
    if (!anchor) {
      boxAnchor.current = point;
      setEdit((current) => current.replaceDraft([point]));
      setNotice("已确定第一个角点，请单击对角点完成方框。");
      return;
    }
    try {
      applySiteDrawing(editRef.current.addRectangle(kind, anchor, point), `${kindLabel}已保存。`);
      boxAnchor.current = null;
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : "无法画方框");
    }
  }

  function previewBox(point: LocalPoint) {
    const anchor = boxAnchor.current;
    if (!anchor) return;
    const ring = rectangleCorners(anchor, point);
    setEdit((current) => current.replaceDraft([...ring, ring[0]]));
  }

  function addDraftPoint(point: LocalPoint) {
    applySiteDrawing(editRef.current.addDraftPoint(point, activeKind()));
  }

  function previewStroke(points: LocalPoint[]) {
    setEdit((current) => current.replaceDraft(points));
  }

  function erasePose(id: string) {
    if (evaluationState === "loading") {
      setNotice("重算进行中，结束后才能删除方案。");
      return;
    }
    deleteDisplayedSolution(id);
  }

  function eraseRegion(id: string) {
    const region = editRef.current.regions.find((item) => item.id === id);
    if (!region || (region.kind !== "exclusion" && region.kind !== "feasible")) {
      setNotice("这里没有可擦掉的范围。");
      return;
    }
    const target: MapRegion = { id, kind: region.kind, points: region.ring };
    regionRemoval.request(target, () => setNotice("已删除场景区域。"));
  }

  function replaceOriginAndRemeasure(next: SiteEdit<ParetoChoice>) {
    setReport(null);
    editRef.current = next;
    setEdit(next);
  }

  function clearLogisticsOrigin() {
    const message = originEditingBlockedMessage();
    if (message) {
      setNotice(message);
      return;
    }
    const current = editRef.current;
    if (!current.origin) return;
    replaceOriginAndRemeasure(current.clearOrigin());
    if (tool === "origin") selectTool("pan");
    setNotice("已清除进货原点。");
  }

  function putLogisticsOrigin(point: LocalPoint) {
    requireOriginEditable();
    const next = editRef.current.putOrigin(point);
    replaceOriginAndRemeasure(next);
    const place = placeDescription(point);
    setNotice(`已设置进货原点：经度 ${place.lng}°，纬度 ${place.lat}°。`);
  }

  function applyOriginCoordinates(longitude: string, latitude: string) {
    requireOriginEditable();
    if (!sceneFrame || scene?.read_only) throw new Error("当前场景不能修改进货原点。");
    const point = originCoordinatePosition(longitude, latitude, sceneFrame, editRef.current.origin ?? undefined);
    putLogisticsOrigin(point);
    selectTool("pan");
  }

  function clearDisplayedSolutions(announce = true, allowEmpty = false): boolean {
    if (optimizationActive()) throw new Error("优化进行中，结束后才能清空方案。");
    const current = editRef.current;
    const retained = mergeDisplayedChoices(diversityPool.current, current.poses).length;
    if (retained === 0 && !allowEmpty) return false;
    solutionGeneration.current.advance();
    const cleared = current.clearPoses();
    diversityPool.current = [];
    setDiversityLevel(1);
    editRef.current = cleared;
    setEdit(cleared);
    setLoadedCaseId(null);
    sessionStorage.removeItem("site-open-result");
    previousSiteZones.current = null;
    setZoneReview(null);
    setSiteResultsOpen(false);
    setComparedIds([]);
    setRecommendedIds([]);
    setSchemeCardOpen(false);
    setSchemeTarget(null);
    setSchemeCardBounds(null);
    setReport(null);
    setAzimuthDeg("");
    evaluationFailed.current.clear();
    setParetoLayerNote("");
    setPreviewOps(null);
    setAskPose(null);
    setAdjusting(false);
    dragStart.current = null;
    refining.current = null;
    if (tool === "adjust") setTool("pan");
    setSiteOutcome(null);
    if (!optimizationActive()) {
      jobRef.current = null;
      setJob(null);
    }
    if (announce) setNotice("已清空当前方案。");
    return retained > 0;
  }

  function changeDiversity(level: ParetoLayer) {
    if (running || adjusting) return;
    const current = editRef.current;
    diversityPool.current = mergeDisplayedChoices(diversityPool.current, current.poses);
    const visible = diversityPool.current.filter((choice) => visibleAtLevel(choice, level));
    const ids = new Set(visible.map((choice) => choice.id));
    const next = current.withPoses(visible);
    editRef.current = next;
    setEdit(next);
    setDiversityLevel(level);
    setComparedIds((items) => items.filter((id) => ids.has(id)));
    setRecommendedIds((items) => items.filter((id) => ids.has(id)));
  }

  function clearDisplayedSolutionsFromUi() {
    try {
      clearDisplayedSolutions();
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : "无法清空方案");
    }
  }

  function finishStroke(points: LocalPoint[]) {
    try {
      applySiteDrawing(editRef.current.finishStroke(points, activeKind()));
    } catch (reason) {
      setEdit(editRef.current.cancelDraft());
      setNotice(reason instanceof Error ? reason.message : "无法闭合禁行区");
    }
  }

  async function pickPatch(point: LocalPoint) {
    if (!scene) {
      setNotice("场景还没有准备好，不能点选用地。");
      return;
    }
    try {
      const patch = await pickLandusePatch(scene.id, point.x, point.y);
      if (!sceneRegions.current || sceneRef.current?.id !== scene.id) return;
      const points = patch.points.map(([x, y]) => ({ x, y }));
      applySiteDrawing(editRef.current.addExclusion(points), `已标出 ${patch.cell_count} 个同类格子。`);
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : "无法标出这块用地");
    }
  }

  function closeDraft() {
    try {
      applySiteDrawing(editRef.current.closeDraft(activeKind()));
      setTool("pan");
      setNotice("");
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : "无法闭合禁行区");
    }
  }

  function clearBuildPreview() {
    buildPreviewSeq.current += 1;
    setBuildPreviewRing(null);
  }

  async function showBuildPreview(lat: number, lon: number, sideLengthM: number): Promise<"shown" | "stale" | "failed"> {
    if (!sceneFrame) return "failed";
    const seq = ++buildPreviewSeq.current;
    try {
      const info = await getScenePreview(lat, lon, sideLengthM);
      if (seq !== buildPreviewSeq.current) return "stale";
      setBuildPreviewRing(siteFrameFromInfo(info).ring());
      setBuildPreviewFocus((token) => token + 1);
      return "shown";
    } catch (reason) {
      if (seq !== buildPreviewSeq.current) return "stale";
      setNotice(reason instanceof Error ? reason.message : "无法预览场景范围。");
      return "failed";
    }
  }

  async function locateBuild() {
    if (optimizationActive()) return;
    const parsed = parseBuildSceneConfig({
      lat: buildLat,
      lon: buildLon,
      sideLengthM: buildSide,
      siteName: buildName,
    });
    if (!parsed.ok) {
      setBuildFormError(parsed.error);
      setNotice(parsed.error);
      return;
    }
    if (!sceneFrame) {
      setBuildFormError("当前没有可显示的地图。");
      return;
    }
    const preview = await showBuildPreview(parsed.config.lat, parsed.config.lon, parsed.config.side_length_m);
    if (preview === "stale") return;
    if (preview !== "shown") {
      setBuildFormError("无法预览场景范围。");
      return;
    }
    setBuildFormError("");
    setSceneBuildOpen(false);
    setNotice("已按中心经纬度定位场景范围。确认后打开「新建场景」并点击「构建场景」。");
  }

  function focusCurrentSite() {
    clearBuildPreview();
    setFocusToken((token) => token + 1);
  }

  async function queueBuild(config: Record<string, unknown>) {
    setBuildFormError("");
    setNotice("");
    try {
      await createTrackedJob({ plugin_id: BUILD_SCENE_PLUGIN, config });
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : "无法提交场景构建任务。";
      setBuildFormError(message);
      setNotice(message);
    }
  }

  async function submitBuild() {
    if (optimizationActive()) return;
    const parsed = parseBuildSceneConfig({
      lat: buildLat,
      lon: buildLon,
      sideLengthM: buildSide,
      siteName: buildName,
    });
    if (!parsed.ok) {
      setBuildFormError(parsed.error);
      setNotice(parsed.error);
      return;
    }
    await queueBuild(parsed.config);
  }

  async function retryBuild() {
    if (job?.plugin_id !== BUILD_SCENE_PLUGIN || job.status !== "failed" || optimizationActive()) return;
    await queueBuild(job.config);
  }

  async function prepareScene() {
    const blocked = landuseComputeBlocked(landuseStateRef.current);
    if (blocked) {
      setNotice(`${blocked}然后再重新准备场景数据。`);
      return;
    }
    if (optimizationActive()) return;
    setNotice("");
    clearDisplayedSolutions(false, true);
    try {
      await createTrackedJob({
        plugin_id: PREPARE_PLUGIN,
        config: { scene_name: scene?.id ?? DEFAULT_SCENE, rebuild: true },
      });
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : "无法构建场景数据");
    }
  }

  async function cancelSiteOptimization() {
    const current = jobRef.current;
    if (!current || !current.plugin_id.startsWith("site.") || current.plugin_id === "site.reevaluate_poses"
      || !JobFollowUp.isActive(current.status) || current.status === "cancelling") return;
    try {
      const record = await cancelJob(current.job_id);
      if (jobRef.current?.job_id !== current.job_id) return;
      jobRef.current = record; setJob(record);
    } catch (reason) {
      if (jobRef.current?.job_id === current.job_id) setNotice(reason instanceof Error ? reason.message : "无法取消优化");
    }
  }

  async function stopPrepare() {
    const current = jobRef.current;
    if (!current || (current.plugin_id !== PREPARE_PLUGIN && current.plugin_id !== BUILD_SCENE_PLUGIN)
      || (current.status !== "queued" && current.status !== "running") || stoppingPrepare.current) return;
    stoppingPrepare.current = true;
    try {
      const record = await cancelJob(current.job_id);
      if (jobRef.current?.job_id !== current.job_id || !JobFollowUp.isActive(jobRef.current.status)) return;
      jobRef.current = record;
      setJob(record);
      if (record.status === "cancelling") setNotice("正在终止构建，等待当前处理退出。");
      if (record.status === "cancelled") setNotice("构建已终止。");
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : "无法终止构建");
    } finally {
      stoppingPrepare.current = false;
    }
  }

  function beginSceneHistory(nextSceneId: string | undefined) {
    if (historySceneId.current === nextSceneId) return;
    historySceneId.current = nextSceneId;
    historyGeneration.current.advance();
    setHistory(null);
    setHistoryError("");
    setHistoryOpen(false);
    setPendingDeleteId(null);
  }

  async function toggleHistory() {
    if (historyOpen) {
      setHistoryOpen(false);
      setPendingDeleteId(null);
      return;
    }
    const sceneId = scene?.id;
    if (!sceneId) {
      setHistoryOpen(true);
      setHistoryError("正在读取场景");
      return;
    }
    const token = historyGeneration.current.advance();
    setHistoryOpen(true);
    setHistoryError("");
    setPendingDeleteId(null);
    try {
      const records = await getExperiments(true);
      if (!acceptCaseListResponse(token, historyGeneration.current.capture(), sceneId, historySceneId.current)) return;
      setHistory(records);
    } catch (reason) {
      if (!acceptCaseListResponse(token, historyGeneration.current.capture(), sceneId, historySceneId.current)) return;
      setHistory(null);
      setHistoryError(reason instanceof Error ? reason.message : "无法读取历史结果");
    }
  }

  async function importHistory(experimentId: string, restoring = false) {
    if (optimizationActive()) {
      setNotice("优化进行中，结束后再导入历史结果。");
      return;
    }
    recoveryBlocking.current = false;
    workspaceGeneration.current += 1;
    const workspace = workspaceGeneration.current;
    const generation = solutionGeneration.current.advance();
    try {
      const experiment = await getExperiment(experimentId);
      const filterSnapshot = await readFilterSnapshot(experiment, fetchArtifactText);
      const historyScene = filterSnapshot?.scene_name ?? await importedSceneName(experiment);
      const sceneError = siteImportSceneError(
        historyScene,
        scene?.id,
        scene?.title,
        scenes.find((item) => item.id === historyScene)?.title,
      );
      if (sceneError || !historyScene) throw new Error(sceneError ?? "这次历史结果没有记录 scene_name，不能安全导入当前地图。");
      const metadataUrl = experiment?.artifacts.find((item) => item.name === "data_metadata.json")?.url;
      const metadata = metadataUrl ? JSON.parse(await fetchArtifactText(metadataUrl)) as {
        data_version?: typeof dataVersion & { frame_id?: string }; frame_id?: string;
        dem?: { reference_crs?: string; target_transform?: number[]; shape?: number[] };
        coordinate_context?: SolutionContext;
        frame?: SceneFrameInfo;
      } : null;
      const sourceFrame = (filterSnapshot?.scene_version as { frame_id?: string } | undefined)?.frame_id
        ?? (filterSnapshot?.context.frame as SceneFrameInfo | undefined)?.frame_id
        ?? metadata?.data_version?.frame_id ?? metadata?.frame_id;
      if (sourceFrame && dataVersion.frame_id && canonicalFrameId(sourceFrame, scene?.frame) !== dataVersion.frame_id) {
        throw new Error("历史结果使用了不同坐标网格，请在对应历史场景查看。");
      }
      // Filter cases store the authoritative grid on the snapshot; prefer it over
      // data_metadata.json which older writers only filled with a bare `frame`.
      let context: SolutionContext;
      if (filterSnapshot?.context.frame) {
        context = solutionContext(historyScene, filterSnapshot.context.frame as SceneFrameInfo);
      } else if (metadata) {
        context = contextFromMetadata(historyScene, metadata);
      } else {
        throw new Error("历史结果缺少原始坐标元数据，不能安全导入。");
      }
      if (filterSnapshot && !sameSceneGrid(filterSnapshot.context.frame as SceneFrameInfo, scene?.frame)) {
        throw new Error("筛选案例的坐标网格与当前场景不一致。");
      }
      if (workspace !== workspaceGeneration.current || !solutionGeneration.current.isCurrent(generation)) return;
      requireSolutionContext(context, sceneRef.current?.id ?? "", sceneRef.current?.frame ?? undefined);
      const loaded = filterSnapshot
        ? filterSnapshot.candidates.map((item) => restoreFilterChoice(item.data as Record<string, unknown>))
        : await run.current.readSolutions(experiment.artifacts, true);
      const size = filterSnapshot ? { widthM: Number(filterSnapshot.context.widthM), heightM: Number(filterSnapshot.context.heightM) }
        : await importedBuildingSize(experiment);
      if (!solutionGeneration.current.isCurrent(generation)) return;
      const form = filterSnapshot ? filterSnapshot.context.form as ImportedSiteForm : await importedSiteForm(experiment);
      const edited = await run.current.readEdits(experiment.artifacts);
      if (!solutionGeneration.current.isCurrent(generation)) return;
      const current = editRef.current;
      const sized = size ? current.withBuilding(size.widthM, size.heightM) : current;
      const restored = (form ? sized.withImportedSiteForm(form) : sized).withSolutionContext(context);
      const baseVersion = edited ? filterSnapshot?.scene_version ?? metadata?.data_version ?? evaluationSnapshot.current.dataVersion
        : evaluationSnapshot.current.dataVersion;
      const base = acceptImportedPoses(
        loaded,
        scene?.id ?? restored.sceneName,
        { ...restored.searchConfig(), ...evaluationSnapshot.current.dataVersion, ...archivedEvaluationInputs(baseVersion, scene?.frame) },
      );
      const pool = edited ? mergeSiteEdits(base, edited, historyScene, scene?.frame?.frame_id, evaluationSnapshot.current.dataVersion, scene?.frame) : base;
      const choices = filterSnapshot ? pool : pool.filter((choice) => visibleAtLevel(choice, 1));
      diversityPool.current = pool;
      const live = edited ? restored.withBuilding(edited.form.rect_w_m, edited.form.rect_h_m).withImportedSiteForm(edited.form) : restored;
      const imported = live.withRegions(sceneRegions.snapshot().site).withPoses(choices);
      editRef.current = imported;
      setEdit(imported);
      setSiteResultsOpen(choices.length > 0);
      setDiversityLevel(1);
      setParetoLayerNote("");
      if (size || edited) {
        setRectW(String(imported.widthM));
        setRectH(String(imported.heightM));
      }
      setComparedIds([]);
      setRecommendedIds([]);
      setSchemeCardOpen(schemeCardShouldOpen("automatic", choices.length > 0));
      setLoadedCaseId(experimentId);
      evaluationFailed.current.clear();
      previousSiteZones.current = null;
      setZoneReview(null);
      if (restoring) {
        sitePanelCollapsedAfterSubmit.current = true;
        setPanelMinimized(true);
      }
      sessionStorage.setItem("site-open-result", JSON.stringify({ sceneId: historyScene, experimentId }));
      setSiteFilterCase(filterSnapshot ? { id: experimentId, snapshot: filterSnapshot, load: generation } : null);
      setFocusToken((token) => token + 1);
      setHistoryOpen(false);
      const label = experiment?.name ?? experimentId;
      const description = experiment?.algorithm === "workspace_snapshot"
        ? `已导入 ${label}，保留 ${pool.length} 个方案，当前显示 ${choices.length} 个。`
        : `已导入 ${label}，共 ${choices.length} 个可行帕累托方案。`;
      const keptDraft = landuseStateRef.current.dirty || landuseStateRef.current.conflict;
      let notice = keptDraft
        ? `${form ? description : `${description}这次结果没有保存当时的约束，侧栏仍是当前设置。`}未保存的土地类型修改仍保留，没有提交。`
        : (form ? description : `${description}这次结果没有保存当时的约束，侧栏仍是当前设置。`);
      if (form?.field_policy === "costly") {
        notice += "旧实验使用了已停用的农田成本策略，当前编辑已切换为允许选址；历史实验结果保持不变。";
      }
      setHistoryError("");
      const archived = live.searchConfig(), active = imported.searchConfig();
      const regionsDiffer = JSON.stringify([archived.exclusion_zones, archived.feasible_zones]) !== JSON.stringify([active.exclusion_zones, active.feasible_zones]);
      const regionNote = regionsDiffer ? " 场景区域已变化，重评和新优化使用当前区域。" : "";
      setNotice((filterSnapshot ? `已恢复筛选案例：${filterSnapshot.candidates.length} 个候选，保留 ${filterSnapshot.retained_ids.length} 个。${filterSnapshot.scene_version.scene_revision !== dataVersion.scene_revision ? "场景版本已变化，当前显示保存时的快照指标。" : ""}` : notice) + regionNote);
    } catch (reason) {
      if (!solutionGeneration.current.isCurrent(generation)) return;
      if (restoring) throw reason;
      const message = reason instanceof Error ? reason.message : "无法导入这次结果";
      setHistoryError(message);
      setNotice(message);
    }
  }

  async function importSavedHistory(experimentId: string) {
    if (importingHistoryRef.current) return;
    const token = historyGeneration.current.capture();
    importingHistoryRef.current = true;
    setImportingHistory(true);
    setHistoryError("");
    try {
      if (problemType === "site") {
        await importHistory(experimentId);
        return;
      }
      const record = history?.find((item) => item.id === experimentId);
      if (!record) throw new Error("案例已不在当前列表，请重新打开导入案例。");
      const loaded = await routing.loadHistory(record);
      if (!historyGeneration.current.isCurrent(token)) return;
      if (!loaded) {
        setHistoryError("导入请求已失效，请重试。");
        return;
      }
      setHistoryOpen(false);
      setPendingDeleteId(null);
    } catch (reason) {
      if (historyGeneration.current.isCurrent(token))
        setHistoryError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      importingHistoryRef.current = false;
      setImportingHistory(false);
    }
  }

  async function reviewFileSnapshot(snapshot: FilterSnapshot): Promise<FilterSnapshot> {
    if (routingLive.current.loadedExperimentId !== snapshot.source_experiment_id) throw new Error("当前选线实验已变化，请重新操作。");
    const reviewed = await routingLive.current.ensureReviewed(snapshot.candidates.map((item) => item.data as RoutingSolution));
    if (!reviewed) throw new Error("线路尚未完成当前约束下的评价，请重试。");
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    return reviewedRoutingSnapshot(snapshot, filterSourceRef.current?.capture());
  }

  async function saveCurrentExperiment(name: string) {
    if (sceneRegions.blocked(problemType)) { setSaveExperimentError(sceneRegions.blocked(problemType)); return; }
    if (publicationPending.current) { setSaveExperimentError("场景版本尚未确认，请等待或重试刷新。"); return; }
    if (savingExperimentRef.current) return;
    try {
      if (optimizationActive() || adjusting) throw new Error("请在优化和方案调整结束后保存。");
      if (!scene?.ready) throw new Error("请先准备当前场景数据。");
      if (filterSave) {
        if (routingAction.current) return;
        routingAction.current = true;
        savingExperimentRef.current = true; setSavingExperiment(true); setSaveExperimentError("");
        try {
          let snapshot = filterSave.snapshot;
          if (snapshot.problem_type === "routing") {
            setNotice("正在重新评价并保存");
            snapshot = await reviewFileSnapshot(snapshot);
          }
          const saved = await saveFilterCase({ name, snapshot });
          setSaveExperimentOpen(false); setHistory(null);
          if (snapshot.problem_type === "routing") await routingLive.current.refreshHistory();
          setNotice(`已保存「${saved.name}」，共 ${saved.solution_count} 个方案，可从「导入案例」重新打开。`);
        } finally { routingAction.current = false; }
        return;
      }
    } catch (reason) {
      if (reason instanceof ApiRequestError && reason.code === "building_clusters_changed") routing.clusters.refresh();
      if (isPowerLineSourceChanged(reason)) routing.sharedPower.refresh();
      setSaveExperimentError(reason instanceof Error ? reason.message : "无法保存实验");
    } finally {
      savingExperimentRef.current = false;
      setSavingExperiment(false);
    }
  }

  function openFilterSave() {
    if (!activeFilterSource?.total || routingAction.current) return;
    try {
      const snapshot = activeFilterSource.capture();
      const parent = snapshot.problem_type === "site" ? siteFilterCase?.snapshot : routing.filterSnapshot;
      const inherited = new Map(parent?.candidates.map(c => [c.id, c.adjustments]));
      for (const candidate of snapshot.candidates) {
        const history = inherited.get(candidate.id);
        if (history?.length && !candidate.data.adjustment_workspace) candidate.adjustments = history;
      }
      setFilterSave({ snapshot, name: defaultExperimentName });
      setHistoryOpen(false); setSaveExperimentError(""); setSaveExperimentOpen(true);
    } catch (error) { setNotice(error instanceof Error ? error.message : String(error)); }
  }

  async function downloadFiltered(format: "csv" | "png") {
    if (!activeFilterSource?.total || routingAction.current) return;
    try {
      let snapshot = activeFilterSource.capture();
      if (snapshot.problem_type === "routing") {
        routingAction.current = true;
        setNotice("正在重新评价并导出");
        snapshot = await reviewFileSnapshot(snapshot);
      }
      if (format === "png") {
        setSceneExportFilter(snapshot);
        setSceneExportError("");
        setSceneExportOpen(true);
        return;
      }
      const task = snapshot.context.task as { start: { lng: number; lat: number }; end: { lng: number; lat: number } };
      const baseName = snapshot.problem_type === "site" ? `${snapshot.scene_name}-solutions`
        : routingExperimentName(scene?.title ?? snapshot.scene_name, task.start, task.end);
      const url = URL.createObjectURL(new Blob([exportFilterResult(snapshot, format)], { type: "text/csv;charset=utf-8" }));
      const link = document.createElement("a"); link.href = url; link.download = `${baseName}.${format}`; link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 0);
      setNotice(`已导出全部 ${snapshot.candidates.length} 个方案及筛选状态（${format.toUpperCase()}）。`);
    } catch (error) { setNotice(error instanceof Error ? error.message : String(error)); }
    finally { routingAction.current = false; }
  }

  async function exportScenePng(value: SceneExportDialogValue) {
    if (exportingSceneRef.current) return;
    if (edit.poses.length && coordinateProblem) { setSceneExportError(coordinateProblem); return; }
    const currentScene = scene;
    if (!mapCapture.current || !currentScene || !sceneFrame || !sceneReady) {
      setSceneExportError("当前没有可导出的场景。");
      setNotice("当前没有可导出的场景。");
      return;
    }
    const token = sceneExportToken.current + 1;
    sceneExportToken.current = token;
    exportingSceneRef.current = true;
    setExportingScene(true);
    setSceneExportError("");
    setNotice("正在生成图片…");
    const pool = problemType === "site" ? mergeDisplayedChoices(diversityPool.current, editRef.current.poses) : [];
    const poses = selectExportPoses(sceneExportFilter?.problem_type === "site"
      ? retainedFilterData(sceneExportFilter) as ParetoChoice[] : pool, value.pareto);
    // Export the captured retained set, independently of map-only visibility controls.
    const exportRoutes = sceneExportFilter?.problem_type === "routing"
      ? retainedFilterData(sceneExportFilter) as RoutingSolution[] : routing.fileRoutes;
    const captureRouting = problemType === "routing" && value.showRouting && routingLayer
      ? { ...routingLayer, reference: null, routes: exportRoutes, towerRouteIds: exportRoutes.map((route) => route.id), picking: false, draft: [],
          selectedId: null, compared: [], corridorView: routingExportCorridors(sceneExportFilter?.context.corridor_grouping,
            sceneExportFilter?.candidates.map(item => item.data as RoutingSolution) ?? exportRoutes, exportRoutes) } : null;
    const rankIds = value.showRecommendRanks
      ? recommendedIds.filter((id) => {
        const pose = poses.find((item) => item.id === id);
        return pose !== undefined && !isAwaitingReview(freshnessOf(pose, editRef.current));
      })
      : [];
    const footprints = BuildingFootprint.layer(
      poses,
      { widthM: edit.widthM, heightM: edit.heightM },
      -1,
      rankIds,
    );
    const ranks = exportRankMarks(poses, rankIds, value.showRecommendRanks).map((mark) => ({
      rank: mark.rank,
      x: mark.x,
      y: mark.y,
      color: RECOMMEND_COLORS[mark.rank - 1] ?? RECOMMEND_COLORS[RECOMMEND_COLORS.length - 1],
    }));
    const haulPath = selectedSiteVisible && poses.some(pose => pose.id === edit.selectedPoseId) ? report?.haul_path ?? [] : [];
    try {
      let feasibility: { url: string } | null = null;
      if (value.layers.feasibility) {
        if (feasibilityBody === null || feasibilityKey === null) {
          throw new Error(editRef.current.elevationProblem() ?? "请输入有效的最高允许海拔（m）。");
        }
        const overlayKey = feasibilityCacheKey(currentScene.id, sceneVersion, farmlandVersion, feasibilityKey);
        const existing = feasibilityImages.current.get(overlayKey)
          ?? (feasibilityShownKey.current === overlayKey ? feasibilityUrlRef.current : null);
        const pending = feasibilityFlight.current?.key === overlayKey ? feasibilityFlight.current.done : null;
        if (existing) feasibility = { url: existing };
        else if (pending) {
          const url = await pending;
          if (sceneExportToken.current !== token) return;
          if (url) feasibility = { url };
        } else {
          const blob = await fetchConstructionFeasibilityOverlay(currentScene.id, feasibilityBody);
          if (sceneExportToken.current !== token) return;
          const url = URL.createObjectURL(blob);
          feasibilityImages.current.put(overlayKey, url);
          feasibilityImages.current.pin(url);
          if (feasibilityShownKey.current === overlayKey) showFeasibilityUrl(overlayKey, url);
          feasibility = { url };
        }
      }
      let segments = roadSegments;
      let kinds = roadKinds;
      if (value.layers.osm && segments.length === 0 && layerInfo?.roads.available === true) {
        const loaded = await getRoadSegments(currentScene.id);
        if (sceneExportToken.current !== token) return;
        segments = loaded.segments;
        kinds = loaded.kinds;
      }
      let boundaries = adminBoundaries;
      if (value.layers["admin-boundaries"] && boundaries === null) {
        boundaries = await getAdminBoundaries(currentScene.id);
        if (sceneExportToken.current !== token) return;
      }
      if (scene?.id !== currentScene.id || !mapCapture.current) throw new Error("场景已切换，已取消导出。");
      const hasData: Record<ExportLayerId, boolean> = {
        satellite: true,
        dem: layerInfo?.dem.available === true,
        field: layerInfo?.landuse.field === true,
        "protected-farmland": farmlandPreviewUrl !== null || layerInfo?.protected_farmland?.available === true,
        building: layerInfo?.landuse.building === true,
        road: layerInfo?.landuse.road === true,
        water: layerInfo?.landuse.water === true,
        osm: segments.length > 0,
        "power-lines": !!mapPower?.features.features.length,
        "admin-boundaries": (boundaries?.features.length ?? 0) > 0,
        feasibility: feasibility !== null,
        exclusion: edit.zones.some((zone) => zone.kind === "exclusion"),
        feasible: edit.zones.some((zone) => zone.kind === "feasible"),
        haul: haulPath.length > 0,
        origin: edit.origin !== null,
        favorites: favoriteOverlayPoints.length > 0,
      };
      const blob = await mapCapture.current.captureScene({
        mode: problemType,
        routing: captureRouting,
        extent: value.extent,
        satellite: value.layers.satellite,
        title: currentScene.title,
        legend: [...exportLegendRows({
          layers: EXPORT_LAYERS.map((item) => ({
            id: item.id,
            selected: value.layers[item.id],
            hasData: hasData[item.id],
          })),
          pareto: ([1, 2, 3] as const).map((layer) => ({
            layer,
            selected: value.pareto[layer],
            count: poses.filter((pose) => (pose.paretoLayer ?? 1) === layer).length,
          })),
        }), ...(captureRouting?.corridorView
          ? captureRouting.corridorView.bands.flatMap((band, index) => band.routes.length
            ? [{ label: `走廊 ${index + 1}（${band.routes.length} 条）`, color: band.color }] : [])
          : captureRouting?.routes.length ? [{ label: "选线方案", color: "#ba9cfa" }] : [])],
        landuseVisible: {
          field: value.layers.field,
          building: value.layers.building,
          road: value.layers.road,
          water: value.layers.water,
        },
        dem: value.layers.dem,
        feasibility,
        roads: value.layers.osm,
        powerLines: value.layers["power-lines"] ? mapPower?.features ?? null : null,
        roadSegments: segments,
        roadKinds: kinds,
        adminBoundaries: value.layers["admin-boundaries"],
        adminBoundaryCollection: boundaries,
        adminLabels: adminBoundaryLabels(boundaries),
        regions: { exclusion: value.layers.exclusion, feasible: value.layers.feasible },
        haul: value.layers.haul && haulPath.length > 0,
        origin: value.layers.origin,
        favorites: value.layers.favorites,
        protectedFarmland: value.layers["protected-farmland"],
        footprints,
        ranks,
      });
      if (sceneExportToken.current !== token) return;
      const filename = pngFilename(value.filename, currentScene.title, problemType);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 0);
      setNotice(`已导出 ${filename}。`);
      setSceneExportOpen(false);
    } catch (reason) {
      if (sceneExportToken.current !== token) return;
      const message = reason instanceof Error ? reason.message : "无法导出图片";
      setSceneExportError(message);
      setNotice(message);
    } finally {
      feasibilityImages.current.pin(feasibilityUrlRef.current);
      if (sceneExportToken.current === token) {
        exportingSceneRef.current = false;
        setExportingScene(false);
      }
    }
  }

  async function confirmDeleteHistory(experimentId: string) {
    const activeName = running ? String(job?.config.experiment_name ?? "") : "";
    if (activeName && activeName === experimentId) {
      setPendingDeleteId(null);
      setNotice("这次优化还在写入该目录，结束后才能删除。");
      return;
    }
    if (loadedCaseId === experimentId && optimizationActive()) {
      setPendingDeleteId(null);
      setNotice("优化进行中，结束后才能删除当前加载的案例。");
      return;
    }
    try {
      await deleteExperiment(experimentId);
      setHistory((current) => current?.filter((item) => item.id !== experimentId) ?? null);
      setPendingDeleteId(null);
      if (loadedCaseId === experimentId) {
        clearDisplayedSolutions(false, true);
      }
      if (problemType === "routing" && routing.loadedExperimentId === experimentId) routing.clearRoutes();
      setNotice(`已删除 ${experimentId}。`);
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : "无法删除这次结果");
    }
  }

  async function submitSearch(current: SiteEdit<ParetoChoice>): Promise<boolean> {
    const elevationProblem = current.elevationProblem();
    if (elevationProblem) {
      setNotice(elevationProblem);
      return false;
    }
    if (optimizationActive()) {
      setNotice("优化还在进行，这次没有重新开始。");
      return false;
    }
    if (reevaluatingRef.current || actionGate.current.held()) {
      setNotice("正在处理上一次操作。");
      return false;
    }
    if (scene?.read_only) { setNotice("历史场景已封存，请切换到 UTM 场景优化。"); return false; }
    if (!sceneReady) {
      setNotice("请先完成场景数据构建。优化不会在搜索时重新生成 DEM、道路和需求点。");
      return false;
    }
    const result = await actionGate.current.run("optimize", async () => {
      let published = false;
      try {
        const step = await afterLandusePublish({
          publish: async () => {
            const outcome = await publishLanduseDraft();
            published = outcome.status === "published";
            return outcome;
          },
          sceneRevision: () => evaluationSnapshot.current.dataVersion.scene_revision,
          run: async () => {
            setLanduseAwaitingReview(false);
            setParetoLayerNote("");
            const submitted = current.withScene(scene?.id ?? DEFAULT_SCENE).withRegions(sceneRegions.snapshot().site);
            const map = preserveDisplayedSize(submitted, editRef.current);
            setNotice("");
            setEdit(map);
            refining.current = null;
            solutionGeneration.current.advance();
            const record = await createTrackedJob(run.current.createRequest(submitted, new Date(), scene?.title));
            pendingDisplaySize.current = submittedBuildingSize(record.job_id, submitted);
            if (!sitePanelCollapsedAfterSubmit.current) {
              sitePanelCollapsedAfterSubmit.current = true;
              setPanelMinimized(true);
            }
          },
        });
        if (!step.ran) {
          const stopped = computeStoppedNotice("优化", step.outcome);
          if (stopped) setNotice(stopped);
          return false;
        }
        return true;
      } catch (reason) {
        setNotice(published
          ? computeFailedAfterSave("优化")
          : (reason instanceof Error ? reason.message : "无法开始优化"));
        return false;
      }
    });
    return result.skipped ? false : result.value;
  }

  async function submitRefine(current: SiteEdit<ParetoChoice>, poseId: string, halfWidthM: number) {
    const elevationProblem = current.elevationProblem();
    if (elevationProblem) {
      setNotice(elevationProblem);
      return;
    }
    if (optimizationActive() || reevaluatingRef.current || actionGate.current.held()) {
      setNotice("优化还在进行，这次没有开始局部优化。");
      return;
    }
    const pose = current.poses.find((item) => item.id === poseId);
    if (!pose || !sceneReady || scene?.read_only) return;
    await actionGate.current.run("optimize", async () => {
      let published = false;
      try {
        const step = await afterLandusePublish({
          publish: async () => {
            const outcome = await publishLanduseDraft();
            published = outcome.status === "published";
            return outcome;
          },
          sceneRevision: () => evaluationSnapshot.current.dataVersion.scene_revision,
          run: async () => {
            setLanduseAwaitingReview(false);
            const submitted = current.withScene(scene?.id ?? DEFAULT_SCENE).withRegions(sceneRegions.snapshot().site);
            solutionGeneration.current.advance();
            const record = await createTrackedJob(run.current.createRefineRequest(submitted, pose, halfWidthM, new Date(), scene?.title));
            refining.current = {
              jobId: record.job_id,
              origin: pose,
              hasOrigin: submitted.origin !== null,
              includeDemand: submitted.includeDemand,
              edit: submitted,
            };
            setNotice(`正在方案 ${current.poses.indexOf(pose) + 1} 周围局部优化，原方案保留。`);
          },
        });
        if (!step.ran) {
          const stopped = computeStoppedNotice("优化", step.outcome);
          if (stopped) setNotice(stopped);
        }
      } catch (reason) {
        setNotice(published
          ? computeFailedAfterSave("优化")
          : (reason instanceof Error ? reason.message : "无法开始局部优化"));
      }
    });
  }

  async function startOptimization() {
    if (publicationPending.current) { setNotice("场景版本尚未确认，请等待或重试刷新。"); return; }
    try {
      const current = editRef.current;
      const size = BuildingSize.parse(rectW, rectH);
      if (optimizationActive() || reevaluatingRef.current) return;
      completionAlert.prime();
      const fieldPolicy = current.fieldPolicy === "blocked" ? "blocked" : "allowed";
      const submitted = await submitSearch(
        current.withBuilding(size.widthM, size.heightM).withPolicies(current.mountainPolicy, fieldPolicy, 0.5),
      );
      if (submitted) selectTool("pan");
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : "无法开始优化");
    }
  }

  function applyPoseCoordinates(longitude: string, latitude: string, expectedId: string) {
    const current = editRef.current;
    const choice = current.selected;
    if (!choice || choice.id !== expectedId || !sceneFrame || scene?.read_only || optimizationActive() || adjusting) {
      throw new Error("当前方案暂不能调整。");
    }
    const point = coordinatePosition(longitude, latitude, sceneFrame, choice.theta, current.widthM, current.heightM, choice);
    if (point.x !== choice.x || point.y !== choice.y) {
      beginSiteAdjustment(choice);
      const next = current.updateSelected((item) => ({ ...item, ...point }));
      editRef.current = next;
      setEdit(next);
    }
    setNotice(`方案 ${current.selectedIndex + 1} 的坐标已应用，评价状态见方案详情。`);
  }

  function changeAzimuth(value: string) {
    if (scene?.read_only) return;
    azimuthEditing.current = true;
    setAzimuthDeg(value);
    const current = editRef.current;
    const choice = current.selected;
    if (!choice || value.trim() === "") return;
    try {
      angleDegreesToRadians(Number(value));
      const theta = siteFrame.thetaFromBearing(Number(value), choice);
      const next = current.updateSelected((item) => rotateChoice(
        item,
        theta,
        new BuildingSize(current.widthM, current.heightM),
      ));
      beginSiteAdjustment(choice);
      setEdit(next);
      setNotice("");
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : "无法应用这个方位角");
    }
  }

  function resetAzimuth() {
    azimuthEditing.current = false;
    const choice = editRef.current.selected;
    setAzimuthDeg(choice ? formatAzimuthDegrees(choice.theta, choice) : "");
  }

  function restoreOriginal() {
    const current = editRef.current;
    const choice = current.selected;
    if (!choice || !isChoiceEdited(choice)) return;
    beginSiteAdjustment(choice);
    setEdit(current.updateSelected(restoreChoice));
    setNotice("");
  }

  async function confirmAgent(ops: readonly EditOp[]) {
    if (problemType === "routing") {
      setRoutingControlsOpen(true);
      const next = agentRoutingEdit(ops);
      return routingLive.current.submitRouting(next, next.voltage);
    }
    validateAgentOps(ops);
    const before = editRef.current;
    const applied = applyOps(before, ops, agentLayersRef.current);
    const { add, remove } = siteRegionChange(before.regions, applied.edit.regions);
    if (add.length || remove.length) {
      await sceneRegions.change(add, remove);
      if (!sceneRegions.current) throw new Error("场景已切换。");
      applied.edit = applied.edit.withRegions(sceneRegions.snapshot().site);
    }
    if (applied.clearPoses) {
      clearDisplayedSolutions();
      return;
    }
    if (!samePoint(before.origin, applied.edit.origin)) setReport(null);
    const displayChanged = applied.layerChanges.some((op) => op.kind !== "set_layer_panel_open");
    const panelChanged = applied.layerChanges.some((op) => op.kind === "set_layer_panel_open");
    if (displayChanged) {
      setDemVisible(applied.layers.dem.visible);
      setDemOpacity(applied.layers.dem.opacity);
      setLanduseLayers((current) => applyAgentLanduseVisibility(current.suppressed, {
        field: applied.layers.landuse.field.visible,
        building: applied.layers.landuse.building.visible,
        road: applied.layers.landuse.road.visible,
        water: applied.layers.landuse.water.visible,
      }));
      setRoadsVisible(applied.layers.osm_roads.visible);
      setAdminBoundariesVisible(applied.layers.admin_boundaries.visible);
      setRegionVisibility({ ...applied.layers.regions });
    }
    if (panelChanged) setLayersOpen(applied.layers.panel_open);
    else if (displayChanged) setLayersOpen(true);
    const edit = applied.edit;
    if (applied.pendingBuilding) {
      setRectW(String(applied.pendingBuilding.widthM));
      setRectH(String(applied.pendingBuilding.heightM));
    }
    if (applied.edit !== before) setEdit(applied.edit);
    try {
      if (applied.runSearch) {
        const pending = applied.pendingBuilding ?? BuildingSize.parse(rectW, rectH);
        await submitSearch(edit.withBuilding(pending.widthM, pending.heightM));
      }
      if (applied.refine) await submitRefine(edit, applied.refine.poseId, applied.refine.halfWidthM);
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : "无法开始优化");
    }
  }

  function agentRoutingEdit(ops: readonly EditOp[]) {
    const current = routingLive.current;
    const next = proposedRoutingEdit(ops, current.edit, agentRoutingState(), sceneFrame);
    return current.engineering.resolve(next, ops[0]?.kind === "run_routing" ? ops[0].voltage_kv ?? current.engineering.voltage : null);
  }

  function validateAgentOps(ops: readonly EditOp[]): string[] | void {
    if (problemType === "routing") {
      const next = agentRoutingEdit(ops);
      if (!next.icingPeriod) throw new Error("请先在选线面板选择覆冰重现期。");
      return [`${next.voltage} kV · 覆冰重现期 ${next.icingPeriod} 年`, `起点（经度，纬度）　${next.start.lng}，${next.start.lat}`, `终点（经度，纬度）　${next.end.lng}，${next.end.lat}`];
    }
    if (ops.some((op) => op.kind === "set_origin" || op.kind === "clear_origin")) requireOriginEditable();
    applyOps(editRef.current, ops, agentLayersRef.current);
  }

  function mergeRefined(
    refine: NonNullable<typeof refining.current>,
    experimentId: string,
    local: ParetoChoice[],
  ) {
    const current = editRef.current;
    const original = current.poses.find((pose) => pose.id === refine.origin.id) ?? refine.origin;
    const fields = comparedFields(refine.hasOrigin, refine.includeDemand);
    const { choices, improved } = refinedChoices(original, local, fields);
    // Local ids restart at 0 in every run, so they are scoped by the run directory.
    const added = choices.map((choice) => ({ ...choice, id: `${experimentId}/${choice.id}`, derivedFrom: original.id }));
    diversityPool.current = mergeDisplayedChoices(diversityPool.current, [...current.poses, ...added]);
    const originIndex = current.poses.findIndex((pose) => pose.id === refine.origin.id);
    const next = current.withPoses([...current.poses, ...added]);
    setEdit(added.length > 0 ? next.selectPose(added[0].id) : next);
    if (added.length > 0) setSiteResultsOpen(true);
    setSchemeCardOpen(schemeCardShouldOpen("automatic", added.length > 0));
    setFocusToken((token) => token + 1);
    const first = current.poses.length + 1;
    const range = added.length > 1 ? `方案 ${first}–${first + added.length - 1}` : `方案 ${first}`;
    const notice = added.length === 0
      ? `局部优化完成：方案 ${originIndex + 1} 附近没有在任何一项目标上更好的点。`
      : improved
        ? `局部优化完成：加入${range}，其中有各项目标都不差于方案 ${originIndex + 1} 的点。`
        : `局部优化完成：附近没有各项都不差于方案 ${originIndex + 1} 的点。加入的${range}各在一项上更好，其余项变差最少。`;
    setNotice(notice);
    return notice;
  }

  async function recordChoice(poseId: string, label: string) {
    try {
      const recorded = editRef.current.withPoses(editRef.current.poses.map((pose) => presentChoice(pose, freshnessOf(pose, editRef.current))));
      const { count } = await recordPreferenceChoice(
        preferenceChoice(toSnapshot(recorded, { experimentId: loadedCaseId }), poseId),
      );
      setNotice(`已记下：这次选了${label}，累计 ${count} 次。之后可以让 AI 按以往的选择推荐方案。`);
    } catch (reason) {
      setNotice(reason instanceof Error ? reason.message : "无法记下这次选择");
    }
  }

  function toggleSiteComparison(id: string) {
    if (comparedIds.includes(id)) {
      setComparedIds((current) => current.filter((item) => item !== id));
      return;
    }
    if (comparedIds.length >= 5) {
      setNotice("最多同时对比 5 个方案。");
      return;
    }
    setComparedIds((current) => (
      current.includes(id) || current.length >= 5 ? current : [...current, id]
    ));
  }

  function selectPoseAndOpen(id: string) {
    const hasSelection = editRef.current.poses.some((pose) => pose.id === id);
    setEdit((current) => current.selectPose(id));
    setSchemeCardOpen(schemeCardShouldOpen("user", hasSelection));
    if (hasSelection) setSchemeClickToken((token) => token + 1);
  }

  function selectPoseFromList(id: string) {
    const pose = editRef.current.poses.find((item) => item.id === id);
    selectPoseAndOpen(id);
    if (!pose) return;
    setFocusSite((current) => ({ token: (current?.token ?? 0) + 1, x: pose.x, y: pose.y }));
  }

  function stepPoseAndOpen(delta: number) {
    const hasSelection = editRef.current.poses.length > 0;
    setEdit((current) => current.stepPose(delta));
    setSchemeCardOpen(schemeCardShouldOpen("user", hasSelection));
    if (hasSelection) setSchemeClickToken((token) => token + 1);
  }

  commands.current = {
    drawing: regionKind(tool) !== null || isLanduseSketchTool(tool),
    pan: () => selectTool("pan"),
    draw: () => selectTool("exclusion"),
    focus: focusCurrentSite,
    closeDraft,
    cancelDraft: () => {
      boxAnchor.current = null;
      setAdjusting(false);
      setEdit((current) => current.cancelDraft());
      setLanduseDraftPoints([]);
      setLanduseLayers((current) => ({ manual: current.manual, suppressed: false }));
      setTool("pan");
    },
    undoPoint: () => {
      if (isLanduseSketchTool(tool)) {
        setLanduseDraftPoints([]);
        return;
      }
      setEdit((current) => current.undoPoint());
    },
    previous: () => stepPoseAndOpen(-1),
    next: () => stepPoseAndOpen(1),
    optimize: () => void startOptimization(),
  };

  function applySearchResult(jobId: string, experimentId: string, context: SolutionContext, original: ParetoChoice[], edited: SiteEditedResult | null) {
    const pool = edited ? mergeSiteEdits(original, edited, context.scene_id, context.frame.frame_id, evaluationSnapshot.current.dataVersion, sceneRef.current?.frame) : original;
    const choices = pool.filter(choice => visibleAtLevel(choice, 1));
    const submittedSize = pendingDisplaySize.current?.jobId === jobId ? pendingDisplaySize.current : null;
    diversityPool.current = pool;
    setEdit((current) => {
      const installed = installSearchSolutions(current.withSolutionContext(context), submittedSize, jobId, choices);
      const next = edited ? installed.withBuilding(edited.form.rect_w_m, edited.form.rect_h_m).withImportedSiteForm(edited.form).withRegions(sceneRegions.snapshot().site) : installed;
      editRef.current = next;
      return next;
    });
    if (submittedSize) pendingDisplaySize.current = null;
    setDiversityLevel(1);
    setParetoLayerNote("");
    setSiteResultsOpen(choices.length > 0);
    setComparedIds([]);
    setRecommendedIds([]);
    setSchemeCardOpen(schemeCardShouldOpen("automatic", choices.length > 0));
    setLoadedCaseId(experimentId);
    evaluationFailed.current.clear();
    previousSiteZones.current = null;
    setZoneReview(null);
    if (edited) {
      setRectW(String(edited.form.rect_w_m));
      setRectH(String(edited.form.rect_h_m));
    }
    sessionStorage.setItem("site-open-result", JSON.stringify({ sceneId: context.scene_id, experimentId }));
  }

  async function retrySiteResult() {
    const current = siteOutcome;
    if (!current || current.kind !== "result_load_failed" || !current.experimentId) return;
    const experimentId = current.experimentId;
    if (current.sceneId !== editRef.current.sceneName) return;
    const generation = solutionGeneration.current.capture();
    const isCurrent = () => workspaceMounted.current && solutionGeneration.current.isCurrent(generation);
    try {
      const loaded = await run.current.loadBoundSolutions(experimentId, current.sceneId, sceneRef.current?.frame ?? undefined,
        true, isCurrent);
      if (!loaded || !isCurrent()) return;
      applySearchResult(current.jobId, experimentId, loaded.context, loaded.pool, loaded.edited);
      const kind = classifySiteRun(current.summary);
      setSiteOutcome(kind === "success_with_solutions"
        ? { ...current, kind, loaded: true, retainedPrior: false, message: "" }
        : { ...current, kind: "stats_unavailable", loaded: true, retainedPrior: false, message: "" });
    } catch (reason) {
      if (!isCurrent()) return;
      if (reason instanceof SiteResultLoadError && reason.reason === "empty" && classifySiteRun(current.summary) === "stats_unavailable") {
        retainPriorPoses();
        setSiteOutcome({ ...current, kind: "stats_unavailable", loaded: false, retainedPrior: true, message: "" });
        return;
      }
      setSiteOutcome({
        ...current,
        message: reason instanceof Error ? reason.message : "无法读取这次结果",
      });
    }
  }

  function retainPriorPoses() {
    const mark = <T extends { manual?: true }>(pose: T): T => (
      pose.manual ? pose : { ...pose, evaluatedFor: HISTORY_EVALUATION }
    );
    diversityPool.current = diversityPool.current.map(mark);
    setEdit((current) => {
      const next = current.withPoses(current.poses.map(mark));
      editRef.current = next;
      return next;
    });
  }

  useEffect(() => {
    if (!job || !JobFollowUp.isActive(job.status)) return;
    const { job_id: jobId, plugin_id: pluginId } = job;
    const isSceneBuild = pluginId === BUILD_SCENE_PLUGIN;
    const interval = isSceneBuild ? 2000 : 1000;
    const request = new AbortController();
    let timer = 0;
    const activeStatus = () => {
      const tracked = jobRef.current;
      return !request.signal.aborted && tracked?.job_id === jobId && JobFollowUp.isActive(tracked.status)
        ? tracked.status : null;
    };
    const poll = async () => {
      if (!activeStatus()) return;
      let delay = interval;
      try {
        const record = await getJob(jobId, request.signal);
        const status = activeStatus();
        if (!status) return;
        const stale = status === "cancelling" && (record.status === "queued" || record.status === "running");
        if (!stale) {
          jobRef.current = record;
          setJob(record);
          if (!JobFollowUp.isActive(record.status)) return;
        }
      } catch (reason) {
        if (!activeStatus()) return;
        if (isSceneBuild && reason instanceof ApiRequestError && reason.status === 404) {
          const message = "服务已找不到这次构建任务。请先查看场景列表，必要时重新提交。";
          jobRef.current = null;
          setJob(null);
          setBuildFormError(message);
          setNotice(message);
          return;
        }
        setNotice(reason instanceof Error ? reason.message : "无法读取任务状态");
        if (isSceneBuild) delay = 5000;
      }
      if (activeStatus()) timer = window.setTimeout(() => void poll(), delay);
    };
    void poll();
    return () => {
      request.abort();
      window.clearTimeout(timer);
    };
  }, [job?.job_id, job?.plugin_id]);

  useEffect(() => {
    if (!job || JobFollowUp.isActive(job.status) || job.plugin_id === "site.reevaluate_poses") return;
    const record = job;
    const navigation = jobWorkspace.current?.id === record.job_id ? jobWorkspace.current.generation : workspaceGeneration.current;
    const isCurrent = () => workspaceMounted.current && jobRef.current?.job_id === record.job_id
      && navigation === workspaceGeneration.current;
    let resultGeneration: number | null = null;
    let classified: ReturnType<typeof classifySiteRun> | null = null;
    const load = async () => {
      try {
        if (!isCurrent()) return;
        if (record.plugin_id === PREPARE_PLUGIN || record.plugin_id === BUILD_SCENE_PLUGIN) {
          const failed = followUp.current.failureNotice(record);
          if (failed) setNotice(failed);
          if (followUp.current.opened(record.job_id, record.status)) {
            const available = await getScenes();
            if (!isCurrent()) return;
            setScenes(available);
            if (record.plugin_id === BUILD_SCENE_PLUGIN) {
              const next = selectBuiltScene(available, builtSceneId(record.result) ?? "");
              if (!next) {
                setNotice("场景已构建，但场景列表里没有它。");
                return;
              }
              const farmlandNotice = protectedFarmlandNotice(record.result);
              switchScene(next, {
                reload: true,
                notice: farmlandNotice
                  ? `场景已构建。${farmlandNotice}`
                  : "场景已构建。之后的优化会直接读取它，不会重新构建。",
              });
              return;
            }
            await refreshScene(String(record.config.scene_name ?? scene?.id ?? DEFAULT_SCENE), navigation);
            if (!isCurrent()) return;
            const farmlandNotice = protectedFarmlandNotice(record.result);
            setNotice(farmlandNotice
              ? `场景数据已更新。${farmlandNotice}`
              : "场景数据已更新。之后的优化会直接读取它，不会重新构建。");
          }
          return;
        }
        const sceneId = String(record.config.scene_name ?? DEFAULT_SCENE);
        if (record.status === "failed" || record.status === "cancelled") {
          const failed = followUp.current.failureNotice(record);
          if (failed) setNotice(failed);
          const local = refining.current?.jobId === record.job_id;
          if (record.plugin_id === GuidedDecisionRun.pluginId) {
            const detail = record.status === "cancelled"
              ? (local ? "这次局部优化已停止，原方案仍在。" : "这次优化已停止，没有新方案。")
              : (failed ?? "运行失败");
            completionAlert.finish(record.job_id, local ? "refine" : "search", record.status, detail);
          }
          if (local) refining.current = null;
          if (sceneId !== editRef.current.sceneName) return;
          if (pendingDisplaySize.current?.jobId === record.job_id) pendingDisplaySize.current = null;
          setSiteOutcome(record.status === "cancelled"
            ? outcomeOf(record, sceneId, "cancelled")
            : outcomeOf(record, sceneId, "job_failed", { message: failed ?? "运行失败" }));
          return;
        }
        const experimentId = followUp.current.claimExperiment(record);
        if (!experimentId) return;
        if (sceneId !== editRef.current.sceneName) return;
        if (!isCurrent()) return;
        resultGeneration = solutionGeneration.current.capture();
        const refine = refining.current?.jobId === record.job_id ? refining.current : null;
        const alertKind = refine ? "refine" : "search";
        const summary = readSiteResultSummary(record.result) ?? await run.current.experimentSummary(experimentId);
        if (!isCurrent() || !solutionGeneration.current.isCurrent(resultGeneration)) return;
        classified = classifySiteRun(summary);
        const resultData = record.result?.data as {data_version?: {frame_id?: string; scene_revision?: string}} | undefined;
        const sourceVersion = resultData?.data_version;
        const currentVersion = evaluationSnapshot.current.dataVersion;
        if (sourceVersion?.frame_id && currentVersion.frame_id && sourceVersion.frame_id !== currentVersion.frame_id) {
          const message = "结果使用了不同坐标网格，不能导入当前场景。请在对应历史场景查看。";
          setSiteOutcome(outcomeOf(record, sceneId, "result_load_failed", { message, experimentId: null, summary }));
          completionAlert.finish(record.job_id, alertKind, "failed", message);
          return;
        }
        if (classified === "completed_no_feasible" || classified === "completed_no_pareto") {
          if (refine) {
            refining.current = null;
            setSiteOutcome(outcomeOf(record, sceneId, "refine_no_feasible", { summary }));
            completionAlert.finish(record.job_id, "refine", "succeeded", "本次局部优化未找到新的可行站址，原方案仍在。");
            return;
          }
          if (pendingDisplaySize.current?.jobId === record.job_id) pendingDisplaySize.current = null;
          retainPriorPoses();
          setSiteOutcome(outcomeOf(record, sceneId, classified, { summary, retainedPrior: true }));
          completionAlert.finish(record.job_id, "search", "succeeded", classified === "completed_no_feasible"
            ? "计算已完成，未找到可行站址。"
            : "计算已完成，未生成可展示的 Pareto 方案。");
          return;
        }
        const sameVersion = sourceVersion?.scene_revision && sourceVersion.scene_revision === currentVersion.scene_revision;
        const generation = resultGeneration;
        const isCurrentResult = () => isCurrent() && solutionGeneration.current.isCurrent(generation);
        const loaded = await run.current.loadBoundSolutions(experimentId, sceneId, sceneRef.current?.frame ?? undefined,
          !refine, isCurrentResult);
        if (!loaded || !isCurrentResult()) return;
        const { context } = loaded;
        const pool = loaded.pool.map(choice => ({
          ...choice, evaluatedFor: sameVersion ? evaluationKey(sceneId, { ...record.config, ...currentVersion }, choice) : undefined,
        }));
        const choices = pool.filter(choice => (choice.paretoLayer ?? 1) === 1);
        if (refine) {
          refining.current = null;
          if (choices.length === 0) {
            setSiteOutcome(outcomeOf(record, sceneId, "refine_no_feasible", { summary }));
            completionAlert.finish(record.job_id, "refine", "succeeded", "本次局部优化未找到新的可行站址，原方案仍在。");
            return;
          }
          const notice = mergeRefined(refine, experimentId, choices);
          setSiteOutcome(null);
          completionAlert.finish(record.job_id, "refine", "succeeded", notice);
          return;
        }
        applySearchResult(record.job_id, experimentId, context, pool, loaded.edited);
        setFocusToken((token) => token + 1);
        setNotice("");
        setSiteOutcome(classified === "success_with_solutions"
          ? outcomeOf(record, sceneId, "success_with_solutions", { summary, loaded: true })
          : outcomeOf(record, sceneId, "stats_unavailable", { loaded: true }));
        completionAlert.finish(record.job_id, "search", "succeeded", `已给出 ${choices.length} 个可行方案。`);
      } catch (reason) {
        if (!isCurrent()) return;
        if (resultGeneration !== null && !solutionGeneration.current.isCurrent(resultGeneration)) return;
        const message = reason instanceof Error ? reason.message : "无法读取任务结果";
        const sceneId = String(record.config.scene_name ?? editRef.current.sceneName);
        if (record.status !== "succeeded" || record.plugin_id !== GuidedDecisionRun.pluginId) {
          setNotice(message);
          return;
        }
        const refine = refining.current?.jobId === record.job_id;
        if (refine) refining.current = null;
        const summary = readSiteResultSummary(record.result);
        const experimentId = submittedExperimentId(record.result);
        if (
          reason instanceof SiteResultLoadError && reason.reason === "empty"
          && classified !== "success_with_solutions"
          && (classified === "stats_unavailable" || refine)
        ) {
          if (!refine) {
            if (pendingDisplaySize.current?.jobId === record.job_id) pendingDisplaySize.current = null;
            retainPriorPoses();
          }
          setSiteOutcome(outcomeOf(record, sceneId, refine ? "refine_no_feasible" : "stats_unavailable", {
            summary,
            retainedPrior: !refine,
          }));
          completionAlert.finish(record.job_id, refine ? "refine" : "search", "succeeded", refine
            ? "本次局部优化未找到新的可行站址，原方案仍在。"
            : "计算已完成，但结果统计不可用。");
          return;
        }
        setSiteOutcome(outcomeOf(record, sceneId, "result_load_failed", { message, experimentId, summary }));
        completionAlert.finish(record.job_id, refine ? "refine" : "search", "failed", message);
      }
    };
    void load();
  }, [job?.job_id, job?.status]);

  useEffect(() => {
    if (!job || job.status !== "succeeded" || job.plugin_id !== GuidedDecisionRun.pluginId) return;
    if (siteOutcome?.jobId === job.job_id) return;
    const sceneId = String(job.config.scene_name ?? "");
    if (!sceneId || sceneId !== editRef.current.sceneName) return;
    const experimentId = submittedExperimentId(job.result ?? null);
    if (!experimentId) return;
    let cancel = false;
    void (async () => {
      const summary = readSiteResultSummary(job.result) ?? await run.current.experimentSummary(experimentId);
      if (cancel || !summary) return;
      const kind = classifySiteRun(summary);
      if (kind !== "completed_no_feasible" && kind !== "completed_no_pareto") return;
      const refine = refining.current?.jobId === job.job_id;
      if (refine) refining.current = null;
      else {
        if (pendingDisplaySize.current?.jobId === job.job_id) pendingDisplaySize.current = null;
        retainPriorPoses();
      }
      setSiteOutcome((current) => current?.jobId === job.job_id ? current : outcomeOf(job, sceneId, refine ? "refine_no_feasible" : kind, {
        summary,
        retainedPrior: !refine,
      }));
    })();
    return () => {
      cancel = true;
    };
  }, [job, siteOutcome?.jobId]);

  useEffect(() => {
    if (scene?.id) rememberRoutingWorkspace(sessionStorage, problemType === "routing" ? scene.id : null);
  }, [problemType, scene?.id]);

  useEffect(() => {
    if (recoveryBlocking.current) return;
    refreshScene(routingSceneToRestore ?? siteResultToRestore.current?.sceneId ?? DEFAULT_SCENE).catch((reason) => {
      setNotice(reason instanceof Error ? reason.message : "无法读取场景");
    });
  }, []);

  useEffect(() => {
    const saved = siteResultToRestore.current;
    if (problemType !== "site" || !saved || !scene?.id || layerInfo?.scene_id !== scene.id || !defaultSize || recoveryBlocking.current) return;
    siteResultToRestore.current = null;
    if (saved.sceneId !== scene.id || editRef.current.poses.length) return;
    void importHistory(saved.experimentId, true).catch(reason => {
      sessionStorage.removeItem("site-open-result");
      setNotice(reason instanceof Error ? reason.message : "无法恢复选址结果。");
    });
  }, [problemType, scene?.id, layerInfo, defaultSize]);

  useEffect(() => {
    getPlugins()
      .then(({ items }) => {
        const plugin = items.find((item) => item.id === GuidedDecisionRun.pluginId);
        if (!plugin) throw new Error("没有找到引导搜索插件。");
        const defaults = initialEdit.current.withFormDefaults(plugin.config_schema.properties ?? {});
        setDefaultSize({ widthM: defaults.widthM, heightM: defaults.heightM });
        if (recoveryBlocking.current || editRef.current !== initialEdit.current) return;
        initialEdit.current = defaults;
        editRef.current = defaults;
        setEdit(defaults);
        setRectW(String(defaults.widthM));
        setRectH(String(defaults.heightM));
      })
      .catch((reason) => {
        setNotice(reason instanceof Error ? reason.message : "无法读取默认参数");
      });
  }, []);

  useEffect(() => {
    if (!azimuthEditing.current || azimuthPoseId.current !== selected?.id) {
      azimuthEditing.current = false;
      setAzimuthDeg(selected ? formatAzimuthDegrees(selected.theta, selected) : "");
    }
    azimuthPoseId.current = selected?.id;
  }, [selected?.id, selected?.theta, selected?.x, selected?.y]);

  useEffect(() => {
    setLayerInfo(null);
    setLayerError("");
    setRoadSegments([]);
    setRoadKinds([]);
    setRoadError("");
    setAdminBoundaries(null);
    setAdminBoundaryError("");
    setFarmlandDeleting(false);
    setFarmlandPreviewUrl(null);
    if (!sceneReady || !scene) return;
    let stopped = false;
    getSceneLayerInfo(scene.id)
      .then((value) => {
        if (stopped) return;
        const pending = publicationPending.current;
        if (pending?.revision && value.data_version?.scene_revision !== pending.revision) {
          setLayerError("场景版本尚未确认，请重试刷新。");
          return;
        }
        setLayerInfo(value);
        if (pending && value.data_version?.scene_revision) {
          publicationPending.current = null;
          setPublicationBlocked(false);
        }
      })
      .catch((reason) => {
        if (!stopped) setLayerError(reason instanceof Error ? reason.message : "无法读取图层资源");
      });
    return () => {
      stopped = true;
    };
  }, [scene, sceneVersion, farmlandVersion]);

  useEffect(() => {
    if (!sceneReady || !scene || !layerInfo || layerInfo.scene_id !== scene.id) return;
    if (!Object.values(layerInfo.landuse).some(Boolean)) return;
    const sceneId = scene.id;
    const bound = landuseStateRef.current;
    if (bound.sceneId !== sceneId) {
      const next = noteLanduseScene(bound, sceneId);
      if (next === bound) return;
      landuseStateRef.current = next;
      setLanduseState(next);
      return;
    }
    const token = bound.loadToken;
    let stopped = false;
    getLanduseEdits(sceneId)
      .then((payload) => {
        if (stopped) return;
        setLanduseState((current) => {
          const accepted = acceptPublishedLanduse(current, {
            sceneId,
            items: payload.items.flatMap((item) => {
              const parsed = parseLanduseEdit(item);
              return parsed ? [parsed] : [];
            }),
            sceneRevision: payload.scene_revision,
            token,
          });
          landuseStateRef.current = accepted;
          return accepted;
        });
      })
      .catch((reason) => {
        if (!stopped) setNotice(reason instanceof Error ? reason.message : "无法读取场景土地类型修正");
      });
    return () => {
      stopped = true;
    };
  }, [scene?.id, sceneReady, layerInfo, landuseState.sceneId, landuseState.loadToken]);

  useEffect(() => {
    const sceneId = scene?.id;
    if (!sceneReady || !sceneId) {
      feasibilityFlight.current?.controller.abort();
      feasibilityFlight.current = null;
      feasibilityRequests.current.begin();
      showFeasibilityUrl(null, null);
      setFeasibilityPreparing(false);
      return;
    }
    if (feasibilityBody === null || feasibilityKey === null) {
      feasibilityFlight.current?.controller.abort();
      feasibilityFlight.current = null;
      feasibilityRequests.current.begin();
      setFeasibilityPreparing(false);
      return;
    }
    const overlayBody = feasibilityBody;
    const key = feasibilityCacheKey(sceneId, sceneVersion, farmlandVersion, feasibilityKey);
    feasibilityActiveKey.current = key;
    if (feasibilityFlight.current && feasibilityFlight.current.key !== key) {
      feasibilityFlight.current.controller.abort();
      feasibilityFlight.current = null;
      feasibilityRequests.current.begin();
    }
    const cached = feasibilityImages.current.get(key);
    if (cached) {
      if (feasibilityVisible) {
        if (feasibilityPreloaded.current.delete(key)) {
          console.info("construction_feasibility client=preload-hit");
        }
        showFeasibilityUrl(key, cached);
        setFeasibilityPreparing(false);
      }
      return;
    }
    if (feasibilityShownKey.current !== key) {
      const sameScene = feasibilityShownKey.current?.split("\n")[0] === sceneId;
      if (feasibilityVisible && feasibilityUrlRef.current && sameScene) setFeasibilityPreparing(true);
      else showFeasibilityUrl(key, null);
    }
    const cells = (sceneFrame?.widthM ?? 0) * (sceneFrame?.heightM ?? 0);
    if (!feasibilityVisible) {
      setFeasibilityPreparing(false);
      if (problemType === "routing" || defaultSize === null || cells > FEASIBILITY_PRELOAD_MAX_CELLS) return;
      if (feasibilityFlight.current?.key === key) return;
      return scheduleIdle(() => {
        if (feasibilityActiveKey.current !== key) return;
        if (feasibilityImages.current.get(key) || feasibilityFlight.current?.key === key) return;
        beginFeasibilityLoad(sceneId, false);
      });
    }
    const flight = feasibilityFlight.current;
    if (flight?.key === key) {
      if (!flight.opened) {
        flight.opened = true;
        console.info("construction_feasibility client=join");
      }
      setFeasibilityPreparing(true);
      return;
    }
    console.info("construction_feasibility client=compute");
    setFeasibilityPreparing(true);
    beginFeasibilityLoad(sceneId, true);

    function beginFeasibilityLoad(targetSceneId: string, opened: boolean) {
      const controller = new AbortController();
      const token = feasibilityRequests.current.begin();
      let resolveDone: (url: string | null) => void = () => undefined;
      const done = new Promise<string | null>((resolve) => {
        resolveDone = resolve;
      });
      feasibilityFlight.current = { key, controller, token, opened, done };
      fetchConstructionFeasibilityOverlay(targetSceneId, overlayBody, controller.signal)
        .then((blob) => {
          if (!feasibilityRequests.current.isCurrent(token)) {
            resolveDone(null);
            return;
          }
          const url = URL.createObjectURL(blob);
          feasibilityImages.current.put(key, url);
          const current = feasibilityFlight.current;
          const showIt = current?.token === token && current.opened;
          if (current?.token === token) {
            if (!current.opened) feasibilityPreloaded.current.add(key);
            feasibilityFlight.current = null;
          }
          if (showIt && feasibilityActiveKey.current === key) {
            showFeasibilityUrl(key, url);
            setFeasibilityPreparing(false);
          }
          resolveDone(url);
        })
        .catch(() => {
          const stale = controller.signal.aborted || !feasibilityRequests.current.isCurrent(token);
          const current = feasibilityFlight.current;
          const showIt = !stale && current?.token === token && current.opened;
          if (current?.token === token) feasibilityFlight.current = null;
          if (showIt && feasibilityActiveKey.current === key) {
            showFeasibilityUrl(key, null);
            setFeasibilityPreparing(false);
          }
          resolveDone(null);
        });
    }
  }, [
    feasibilityVisible,
    problemType,
    sceneReady,
    scene?.id,
    sceneVersion,
    farmlandVersion,
    feasibilityKey,
    feasibilityBody,
    sceneFrame,
    defaultSize,
    showFeasibilityUrl,
  ]);

  useEffect(() => () => {
    feasibilityFlight.current?.controller.abort();
    feasibilityRequests.current.begin();
    feasibilityImages.current.releaseAll();
    feasibilityUrlRef.current = null;
  }, []);

  useEffect(() => {
    if (!roadsVisible || !sceneReady || !scene || layerInfo?.roads.available !== true || roadSegments.length > 0) return;
    let stopped = false;
    setRoadError("");
    getRoadSegments(scene.id)
      .then((value) => {
        if (!stopped) { setRoadSegments(value.segments); setRoadKinds(value.kinds); }
      })
      .catch((reason) => {
        if (!stopped) setRoadError(reason instanceof Error ? reason.message : "无法读取道路网络");
      });
    return () => {
      stopped = true;
    };
  }, [roadsVisible, scene?.id, sceneReady, layerInfo?.roads.available, roadSegments.length]);

  useEffect(() => {
    if (!adminBoundariesVisible || !sceneReady || !scene || adminBoundaries !== null) return;
    let stopped = false;
    setAdminBoundaryError("");
    getAdminBoundaries(scene.id)
      .then((value) => {
        if (!stopped) setAdminBoundaries(value);
      })
      .catch((reason) => {
        if (!stopped) setAdminBoundaryError(reason instanceof Error ? reason.message : "无法读取行政边界");
      });
    return () => {
      stopped = true;
    };
  }, [adminBoundariesVisible, scene?.id, sceneReady, adminBoundaries]);

  const reportRequestKey = JSON.stringify([scene?.id, selected?.id, edit.reportRequest(), sceneVersion, farmlandVersion, selectedFreshness]);
  useEffect(() => {
    if (siteRegionProblem || elevationProblem) { setReport(null); return; }
    if (coordinateProblem || publicationPending.current || recoveryBlocking.current || optimizationActive()) return;
    if (!siteReportAllowed(landuseComputeBlocked(landuseStateRef.current) !== null, selectedFreshness)) {
      if (!selected || isAwaitingReview(selectedFreshness)) setReport(null);
      return;
    }
    if (!scene || !selected || adjusting || scene.read_only) return;
    const controller = new AbortController();
    reportController.current = controller;
    const generation = solutionGeneration.current.capture();
    const requestedKey = selectedKey;
    const selectedIndex = edit.selectedIndex;
    const body = edit.reportRequest();
    if (!body) return;
    setReport(null);
    fetchSiteReport(scene.id, body, controller.signal)
      .then((value) => {
        if (landuseComputeBlocked(landuseStateRef.current)) return;
        const latest = editRef.current.selected;
        if (!publicationPending.current && latest && evaluationSnapshot.current.sceneId === scene.id
          && evaluationKey(scene.id, {...editRef.current.searchConfig(), ...evaluationSnapshot.current.dataVersion}, latest) === requestedKey
          && !controller.signal.aborted && solutionGeneration.current.isCurrent(generation)) setReport(value);
      })
      .catch((reason) => {
        if (!controller.signal.aborted && solutionGeneration.current.isCurrent(generation)) {
          setNotice(siteReportFailureNotice(selectedIndex, reason));
        }
      });
    return () => controller.abort();
  }, [reportRequestKey, adjusting, selectedFreshness, publicationBlocked, job?.status, elevationProblem, siteRegionProblem]);

  useEffect(() => {
    const onLeave = (event: BeforeUnloadEvent) => {
      const current = landuseStateRef.current;
      if (!current.dirty && !current.conflict) return;
      event.preventDefault();
      event.returnValue = LANDUSE_REFRESH_WARNING;
    };
    window.addEventListener("beforeunload", onLeave);
    return () => window.removeEventListener("beforeunload", onLeave);
  }, []);

  useEffect(() => {
    if (problemType !== "site") return;
    const shortcuts = new MapShortcuts(() => commands.current);
    const onKeyDown = (event: KeyboardEvent) => shortcuts.handle(event);
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [problemType]);

  // 尺寸没变就不要 setState。无依赖的 layout effect 每次提交都会测量；fiber 上还有别的更新时，
  // React 19 不会因为 updater 返回原状态而跳过这次嵌套更新，连续 50 次后整棵地图被卸掉。
  const publishWorkspaceBounds = (next: WorkspaceBounds) => {
    if (sameViewportRect(workspaceBoundsRef.current, next)) return;
    workspaceBoundsRef.current = next;
    setWorkspaceBounds(next);
  };

  useLayoutEffect(() => {
    const node = workspaceRef.current;
    if (!node) return;
    let animationFrame = 0;
    const update = () => {
      animationFrame = 0;
      publishWorkspaceBounds(workspaceRect(node));
    };
    const schedule = () => {
      if (animationFrame) return;
      animationFrame = window.requestAnimationFrame(update);
    };
    update();
    window.addEventListener("resize", schedule);
    window.addEventListener("scroll", schedule, true);
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(schedule);
    observer?.observe(node);
    return () => {
      if (animationFrame) window.cancelAnimationFrame(animationFrame);
      window.removeEventListener("resize", schedule);
      window.removeEventListener("scroll", schedule, true);
      observer?.disconnect();
    };
  }, []);

  useLayoutEffect(() => {
    const node = workspaceRef.current;
    if (!node) return;
    publishWorkspaceBounds(workspaceRect(node));
  });

  useLayoutEffect(() => {
    const root = workspaceRef.current;
    const title = root?.querySelector(".hud-top");
    const toolbar = root?.querySelector(".map-toolbar");
    const settings = root?.querySelector(".map-quick-settings");
    const navigation = root?.querySelector(".map-quick-navigation");
    if (!root || !title || !toolbar || !settings || !navigation) return;
    const measure = () => {
      const rootTop = root.getBoundingClientRect().top;
      const titleHeight = title.getBoundingClientRect().bottom - rootTop;
      root.style.setProperty("--hud-title-height", `${titleHeight}px`);
      const chromeBottom = toolbar.getBoundingClientRect().bottom - rootTop;
      root.style.setProperty("--map-chrome-bottom", `${chromeBottom}px`);
      const floating = getComputedStyle(navigation).position === "absolute";
      const below = (tools: Element) => floating ? Math.ceil(tools.getBoundingClientRect().bottom - rootTop) + 12 : 0;
      setWorkPanelTop(below(settings));
      setResultsTopInset(below(navigation));
    };
    measure();
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
    observer?.observe(title);
    observer?.observe(toolbar);
    observer?.observe(settings);
    observer?.observe(navigation);
    window.addEventListener("resize", measure);
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, []);

  const reportDisplayedRoutes = useCallback((ids: string[]) => {
    setDisplayedRoutes(ids);
  }, []);
  const reportCorridorView = useCallback((view: RoutingCorridorView | null) => {
    setRoutingCorridorView(view);
  }, []);
  const routingProps = {
    active: problemType === "routing", sceneRegions, requestRegionRemoval: regionRemoval.request, scene, scenes, frame: sceneFrame, sceneRevision: dataVersion.scene_revision,
    onSceneChange: (id: string) => { const next = scenes.find((item) => item.id === id); if (next) switchScene(next); },
    onFocus: focusCurrentSite, onBusy: setRoutingBusy,
    onDisplayedRoutesChange: reportDisplayedRoutes,
    onCorridorViewChange: reportCorridorView,
    onFilterSourceChange: setRoutingFilterSource,
    onBeginPick: () => selectTool("pan", true),
    landuseBlocked: landuseState.dirty || landuseState.saving || landuseState.conflict,
    landuseStartBlocked: landuseBusy,
    beforeStart: async () => {
      const sceneId = sceneRef.current?.id;
      const result = await actionGate.current.run("optimize", () => afterLandusePublish({
        publish: publishLanduseDraft,
        sceneRevision: () => evaluationSnapshot.current.dataVersion.scene_revision,
        run: async () => {
          if (sceneRef.current?.id !== sceneId) throw new Error("场景已切换，未开始选线。");
        },
      }));
      if (result.skipped) throw new Error("正在处理上一次操作，请稍后重试。");
      if (!result.value.ran) throw new Error(computeStoppedNotice("优化", result.value.outcome) ?? "土地类型尚未保存，未开始选线。");
    },
    externalBusy: running || landuseState.saving || savingExperiment,
    sceneVersion: dataVersion,
  };
  const routing = useRoutingController(routingProps);
  const terrainSceneId = problemType === "routing" && terrainVisible && sceneReady && scene?.id
    && layerInfo?.scene_id === scene.id && layerInfo.dem.available ? scene.id : null;
  const terrainFactor = routing.edit.terrainOptions?.relief_factor ?? defaultConfig.routing_terrain_classification.relief_factors[0];
  const valleyStrength = routing.edit.terrainOptions?.valley_strength ?? "off";
  const terrainMethod = routing.edit.terrainOptions?.method ?? "legacy";
  const terrainReady = routing.edit.terrainOptions !== undefined || routing.engineering.legacyTerrainApi;
  const terrainRequest = terrainSceneId && terrainReady && routing.edit.values.mountain_slope_deg.trim()
    ? terrainOverlayRequest(terrainSceneId, sceneVersion, dataVersion.scene_revision ?? "", routing.edit.values.mountain_slope_deg,
        terrainFactor, valleyStrength, terrainMethod)
    : null;
  const terrainKey = terrainRequest?.key ?? null;
  const terrainSlope = terrainRequest?.slope ?? null;
  const terrainUrl = visibleOverlayUrl(terrainImage, terrainKey);
  useEffect(() => {
    const cache = terrainImages.current;
    const cached = terrainKey ? cache.lookup(terrainKey) : null;
    cache.pin(cached?.url ?? null);
    setTerrainImage(cached);
    setTerrainError(terrainSceneId && terrainReady && !terrainKey ? "请输入 0 到 90 之间的山地坡度分界（°）。" : "");
    setTerrainPreparing(Boolean(terrainKey && !cached));
    if (!terrainSceneId || !terrainKey || cached) return;

    const controller = new AbortController();
    const delay = lastTerrainScene.current === terrainSceneId ? 250 : 0;
    lastTerrainScene.current = terrainSceneId;
    const timer = window.setTimeout(() => {
      fetchTerrainClassificationOverlay(terrainSceneId, terrainSlope, controller.signal, terrainFactor, valleyStrength, terrainMethod)
        .then(({blob, percent}) => {
          if (controller.signal.aborted) return;
          const url = URL.createObjectURL(blob);
          cache.put(terrainKey, url, percent);
          cache.pin(url);
          setTerrainImage({ key: terrainKey, url, percent });
          setTerrainPreparing(false);
        })
        .catch((reason) => {
          if (controller.signal.aborted) return;
          setTerrainPreparing(false);
          setTerrainError(reason instanceof Error ? reason.message : "无法生成山地/平地判定图");
        });
    }, delay);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [terrainSceneId, terrainReady, terrainKey, terrainSlope, terrainFactor, valleyStrength, terrainMethod]);
  useEffect(() => () => {
    terrainImages.current.releaseAll();
  }, []);
  const routingLayer = routing.layer;
  const { pick, towerEditRouteId, addingTowerRouteId, deletingTowerRouteId } = routing;
  const interaction = useMemo(() => resolveMapInteraction(tool, problemType === "routing"
    ? { pick, towerEditRouteId, addingTowerRouteId, deletingTowerRouteId } : null),
  [tool, problemType, pick, towerEditRouteId, addingTowerRouteId, deletingTowerRouteId]);
  if (routing.resultLoad !== seenRoutingLoad) {
    setSeenRoutingLoad(routing.resultLoad);
    const nextOpen = routing.bundle != null;
    if (nextOpen !== routingResultsOpen) setRoutingResultsOpen(nextOpen);
  } else if (routing.bundle == null && routingResultsOpen) {
    setRoutingResultsOpen(false);
  }
  const routingLive = useRef(routing);
  routingLive.current = routing;
  const startRoutingFromMap = useCallback(() => {
    setRoutingControlsOpen(true);
    void routingLive.current.start();
  }, []);
  function agentRoutingState() {
    const current = routingLive.current;
    const blocked = current.startBlockedReason()
      || (current.sketchPending || landuseDraft.length ? "请先完成或取消地图上正在绘制的区域或线路。" : null)
      || (current.towerEditRouteId ? FINISH_TOWER_EDIT_NOTICE : null);
    return { ...routingSearchState(current.edit, sceneFrame, current.endpointsLocked, blocked), voltage_kv: current.engineering.voltage, icing_return_period_years: current.engineering.period };
  }
  const routingProposalRevision = useMemo(() => agentOpen && problemType === "routing" ? JSON.stringify([
    dataVersion, routing.engineering.voltage, routing.engineering.period, routing.edit.highriseClearance, routing.edit.values, routing.edit.terrainOptions, routing.edit.existingLines, routing.edit.existingLineBuffer, routing.edit.values.parallel_line_clearance_m,
    routing.edit.values.parallel_line_angle_deg, routing.clusters.data?.pin?.digest,
    routing.sharedPower.layer?.pin, landuseState.dirty ? landuseState.draftItems : null,
  ]) : "", [agentOpen, problemType, dataVersion, routing.engineering.voltage, routing.engineering.period, routing.edit.highriseClearance, routing.edit.values, routing.edit.terrainOptions, routing.edit.existingLines, routing.edit.existingLineBuffer,
    routing.edit.values.parallel_line_clearance_m, routing.edit.values.parallel_line_angle_deg, routing.clusters.data?.pin?.digest, routing.sharedPower.layer?.pin, landuseState.dirty, landuseState.draftItems]);
  const filterSourceRef = useRef(activeFilterSource);
  filterSourceRef.current = activeFilterSource;
  const routingAction = useRef(false);
  const buildingMaskControl = <label className="cluster-mask"><input type="checkbox"
    checked={landuseClassVisible.building} disabled={!layerInfo?.landuse.building}
    onChange={() => setLanduseLayers(current => toggleLanduseVisibility(
      current.manual, editingLanduseClass(tool, landuseTargetClass), current.suppressed, "building"))} />
    对照原始建筑图层</label>;
  const clusterReview = {
    active: routing.clusters.data ? routing.clusters.data.pin?.zones.length ?? 0 : null,
    candidates: routing.clusters.preview?.zones.length ?? null,
    selected_for_review: routing.clusters.preview ? routing.clusters.ids.length : null,
    needs_review: !!routing.clusters.data?.needs_review,
  };
  const mapPower = routing.sharedPower.layer;
  const defaultExperimentName = problemType === "routing" ? routingExperimentName(scene?.title ?? edit.sceneName,
    { lng: Number(routing.edit.start.lng), lat: Number(routing.edit.start.lat) },
    { lng: Number(routing.edit.end.lng), lat: Number(routing.edit.end.lat) })
    : siteExperimentName(scene?.title ?? edit.sceneName, edit.widthM, edit.heightM);
  const routingDisplayLayer = useMemo(() => {
    if (!routingLayer) return null;
    const visibleIds = displayedRoutes ?? routingLayer.routes.map((route) => route.id);
    const catalogById = new Map(routing.catalog.map((route) => [route.id, route]));
    const routes = visibleIds.flatMap((id) => {
      const route = catalogById.get(id);
      return route ? [route] : [];
    });
    return { ...routingLayer, reference: routingResultsOpen ? routingLayer.reference : null, routes, corridorView: routingCorridorView,
      towerRouteIds: routingCorridorView && routingCorridorView.focusedGroupId === null ? [] : visibleIds };
  }, [routingLayer, routingResultsOpen, displayedRoutes, routing.catalog, routingCorridorView]);
  const schemePlacementRequest = problemType === "site"
    ? `site:${selected?.id ?? ""}:${schemeClickToken}`
    : `routing:${routing.selected?.id ?? ""}:${routing.inspectionToken}`;
  // A closed detail card may outlive several map moves; only this click's projection can place it.
  const currentSchemeSnapshot = schemeObstacles?.request === schemePlacementRequest ? schemeObstacles : null;
  const siteSchemeSnapshot = currentSchemeSnapshot?.source === mapFootprints ? currentSchemeSnapshot : null;
  const routingSchemeSnapshot = currentSchemeSnapshot?.source === routingDisplayLayer ? currentSchemeSnapshot : null;
  useEffect(() => { setAskRouting(null); }, [scene?.id, problemType]);
  useEffect(() => {
    if (problemType === "routing" && routing.inspection) bringToFront("scheme");
  }, [problemType, routing.inspection, bringToFront]);
  useEffect(() => {
    if (problemType === "routing" && routing.compared.length > 0) bringToFront("compare");
  }, [problemType, routing.compared, bringToFront]);
  useEffect(() => {
    if (problemType !== "routing") return;
    const onKey = (event: KeyboardEvent) => {
      if (!acceptsMapShortcut(event)) return;
      const key = event.key.toLowerCase();
      if (key === "escape") {
        if (interaction.kind === "tower") return;
        if (routingEscapeAction(interaction.kind === "routing", interaction.kind === "map" && interaction.tool === "pan") === "cancel-tool") {
          selectTool("pan");
        }
        else routing.deselectRoute();
      }
      else if (key === "v") selectTool("pan");
      else if (key === "f") routingProps.onFocus();
      else if (key === "p") startRoutingFromMap();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [problemType, routing, interaction, startRoutingFromMap]);
  const landuseFooter = landuseState.dirty && (
    <div className="landuse-draft-footer" role="status">
      <p className="landuse-draft-title">土地类型有未保存修改</p>
      <p className="landuse-draft-note">{landuseState.saving ? "正在保存土地类型修改…" : landuseState.conflict
        ? (landuseState.error ?? "场景版本冲突，未写入。") : "保存后场景数据才会更新。"}</p>
      <div className="hud-actions landuse-draft-actions">
        <button type="button" className="primary" onClick={() => void saveLanduseDraft()}
          title={LANDUSE_SAVE_TITLE}
          disabled={!landuseSaveEnabled(landuseState) || scene?.read_only === true || routingBusy}>保存土地分类修改</button>
        <button type="button" onClick={discardLanduseChanges} disabled={landuseState.saving || routingBusy}>放弃未保存修改</button>
      </div>
      {(landuseState.conflict || pendingSceneSwitch) && <div className="hud-actions landuse-draft-actions">
        {landuseState.conflict && <button type="button" onClick={() => void reloadPublishedLanduseEdits()}>重新加载已发布图斑</button>}
        {pendingSceneSwitch && <button type="button" onClick={discardLanduseAndSwitch}>放弃并切换场景</button>}
      </div>}
    </div>
  );
  const viewportWidth = workspaceBounds ? workspaceBounds.right - workspaceBounds.left : window.innerWidth;
  const workPanelWidth = clampWorkPanelWidth(requestedPanelWidth, viewportWidth);
  const resizeHandle = <WorkPanelResize width={workPanelWidth} viewportWidth={viewportWidth} onChange={setRequestedPanelWidth} />;
  const controlsOpen = problemType === "site" ? !panelMinimized : routingControlsOpen;
  function changeControlsOpen(open: boolean) {
    if (problemType === "site") setPanelMinimized(!open);
    else setRoutingControlsOpen(open);
  }
  function closeControls() {
    changeControlsOpen(false);
    controlsButton.current?.focus();
  }
  const selectedCoordinates = selected && sceneFrame ? {
    value: sceneFrame.localToLngLat(selected),
    resetKey: `${edit.sceneName}:${selected.id}`,
    disabled: running || adjusting || scene?.read_only === true,
    onConfirm: (longitude: string, latitude: string) => applyPoseCoordinates(longitude, latitude, selected.id),
  } : null;
  return (
    <div ref={workspaceRef} className={controlsOpen ? "map-app" : "map-app panel-minimized"} data-theme={theme}
      style={{ "--work-panel-width": `${workPanelWidth}px`, "--work-panel-top": workPanelTop ? `${workPanelTop}px` : undefined,
        "--results-top-inset": `${resultsTopInset}px` } as CSSProperties}>
      {regionRemoval.dialog}
      <RegionStatus store={sceneRegions} mode={problemType} />
      {sceneFrame ? <WorldMap
        key={scene?.id ?? "loading"}
        frame={sceneFrame}
        routing={problemType === "routing" ? routingDisplayLayer : null}
        interaction={interaction}
        zones={problemType === "site" ? edit.zones : []}
        draft={problemType === "site" ? edit.draft : []}
        footprints={mapFootprints}
        landuseEdits={landuseState.draftItems.map(landuseOverlayShape)}
        landuseDraft={landuseDraft}
        landuseDraftKind={landuseDraftKind}
        showLanduseOutlines={tool === "erase" || landuseSketchActive || (!landuseState.dirty && (currentLanduseEditClass !== null || previewOps !== null))}
        landusePreview={landuseMarks.map((item) => ({ ...landuseOverlayShape(item), status: item.status }))}
        landuseLayers={sceneReady && scene ? LANDUSE_CLASSES.map((item) => ({
          id: item.id,
          url: `/api/v1/scenes/${scene.id}/landuse-overlay/${item.id}?v=${sceneVersion}`,
          visible: landuseClassVisible[item.id],
        })) : []}
        elevationLayer={sceneReady && scene && layerInfo?.dem.available ? {
          url: `/api/v1/scenes/${scene.id}/dem-overlay`,
          visible: demVisible,
          opacity: demOpacity,
        } : null}
        feasibilityLayer={problemType === "site" && feasibilityUrl ? {
          url: feasibilityUrl,
          visible: feasibilityVisible,
        } : null}
        terrainClassificationLayer={problemType === "routing" && terrainUrl ? {
          url: terrainUrl,
          visible: terrainVisible,
        } : null}
        protectedFarmlandLayer={sceneReady && scene && (farmlandPreviewUrl || layerInfo?.protected_farmland?.available) ? {
          url: farmlandPreviewUrl ?? `/api/v1/scenes/${scene.id}/protected-farmland-overlay?v=${farmlandVersion}`,
          visible: farmlandPreviewUrl !== null || farmlandVisible,
        } : null}
        sharedPowerFeatures={(farmlandImportOpen && powerPreview) || (powerVisible ? mapPower?.features : null) || null}
        powerEdit={scene && !scene.read_only && powerVisible && !farmlandImportOpen && !running && !routingBusy
          && interaction.kind === "map" && (interaction.tool === "pan" || interaction.tool === "erase")
          && mapPower?.pin && mapPower.exclusion_revision ? {
            scene: scene.id, frame: mapPower.pin.frame_id, revision: mapPower.exclusion_revision,
            reach: routing.sharedPower.reach, mode: problemType + "/" + interaction.tool,
            refresh: routing.sharedPower.published, notice: setNotice,
          } : undefined}
        roadSegments={importPreview?.roads?.segments ?? roadSegments}
        roadKinds={importPreview?.roads?.kinds ?? roadKinds}
        roadsVisible={importPreview?.roads !== null && importPreview?.roads !== undefined || roadsVisible}
        adminBoundaries={adminBoundaries}
        adminBoundariesVisible={adminBoundariesVisible}
        regionVisibility={regionVisibility}
        haulPath={problemType === "site" && !landuseBlocked && selectedSiteVisible ? (report?.haul_path ?? []).map(([x, y]) => ({ x, y })) : []}
        origin={problemType === "site" ? origin : null}
        favoritePoints={problemType === "site" ? favoriteOverlayPoints : []}
        preview={regionRemoval.preview ?? (problemType === "site" ? agentMapPreview(edit, previewOps, agentLayers) : undefined)}
        focusToken={focusToken}
        focusSite={problemType === "site" ? focusSite : null}
        onAddDraftPoint={addDraftPoint}
        onPreviewStroke={previewStroke}
        onFinishStroke={finishStroke}
        onPreviewLanduseDraft={previewLanduseDraft}
        onFinishLanduseDraft={(points) => void finishLanduseDraft(points)}
        onDeleteLanduseEdit={(editId) => void removeLandusePatch(editId)}
        onPickPoint={(point) => void pickPatch(point)}
        onPickOrigin={(point) => {
          try {
            putLogisticsOrigin(point);
          } catch (reason) {
            setNotice(reason instanceof Error ? reason.message : "无法标出进货原点");
          }
        }}
        onCloseDraft={closeDraft}
        onDrawOutside={() => setNotice(problemType === "routing" ? "范围只能画在当前场景内。" : "范围只能画在选址范围框内。")}
        onSelectFootprint={selectPoseAndOpen}
        onCreatePose={createManualPose}
        onSelectFavorite={(id) => {
          favorites.select(id);
          setFavoritesOpen(true);
          setSchemeCardOpen(false);
          bringToFront("favorites");
        }}
        captureRef={mapCapture}
        rectSelecting={rectSelecting}
        buildPreviewRing={buildPreviewRing}
        buildPreviewFocusToken={buildPreviewFocus}
        onRectSelect={(a, b) => {
          setRectSelecting(false);
          const config = rectToSceneConfig(a, b);
          setSceneBuildOpen(true);
          if (!config) {
            setBuildFormError("框选范围太小或超出可建区域，请拖出至少 2 m 的范围。");
            return;
          }
          setBuildFormError("");
          setBuildLat(String(Number(config.lat.toFixed(6))));
          setBuildLon(String(Number(config.lon.toFixed(6))));
          setBuildSide(String(config.sideLengthM));
          void showBuildPreview(config.lat, config.lon, config.sideLengthM).then((preview) => {
            if (preview === "failed") setBuildFormError(sceneFrame ? "无法预览场景范围。" : "当前没有可显示的地图。");
          });
        }}
        onRectSelectCancel={() => {
          setRectSelecting(false);
          setSceneBuildOpen(true);
        }}
        onBoxClick={clickBox}
        onBoxMove={previewBox}
        onEraseOrigin={clearLogisticsOrigin}
        onEraseZone={eraseRegion}
        onErasePose={erasePose}
        onEraseFavorite={(id) => void favorites.remove(id)}
        onMoveFootprint={(dx, dy) => {
          const pose = editRef.current.selected;
          if (pose && !dragStart.current) {
            beginSiteAdjustment(pose);
            dragStart.current = { id: pose.id, x: pose.x, y: pose.y };
          }
          setAdjusting(true);
          setEdit((current) => current.moveSelected(dx, dy));
        }}
        onFinishMove={() => {
          setAdjusting(false);
          dragStart.current = null;
        }}
        onSchemeTarget={setSchemeTarget}
        onSchemeObstacles={updateSchemeObstacles}
        schemeDetailsOpen={showSchemeCard || problemType === "routing" && routing.inspection !== null}
        schemePlacementRequest={schemePlacementRequest}
        routingInspection={routing.inspection}
        onRoutingProjection={setRoutingProjection}
      /> : (
        <div className="map-viewport-shell map-unavailable" role="status">
          {STANDALONE
            ? "当前场景尚未准备好。请从场景列表选择已准备的场景，或按运行包中的《使用说明》补齐数据。"
            : "当前场景缺少可用的 reference GeoTIFF 或 landuse 网格；请补齐四份原始文件后构建场景数据。"}
        </div>
      )}
      {problemType === "site" && tool === "adjust" && selectedCoordinates && (
        <CoordinateDialog title="调整方案" onClose={() => selectTool("pan")}>
          <p className="hud-note">可拖动选中方案，或输入中心经纬度。建筑须完整位于选址范围内。</p>
          <CoordinateInputs {...selectedCoordinates} onConfirm={(longitude, latitude) => {
            selectedCoordinates.onConfirm(longitude, latitude);
            selectTool("pan");
            setSchemeCardOpen(true);
            setSchemeClickToken((token) => token + 1);
            bringToFront("scheme");
          }} />
        </CoordinateDialog>
      )}
      {problemType === "site" && tool === "origin" && sceneFrame && (
        <CoordinateDialog title="进货原点" onClose={() => selectTool("pan")}>
          <p className="hud-note">可在地图点选，或输入经纬度并点击「确定坐标」。坐标须位于当前场景内。</p>
          <CoordinateInputs value={origin ? sceneFrame.localToLngLat(origin) : null} resetKey={`${edit.sceneName}:origin`}
            disabled={originLockMessage !== null || scene?.read_only === true} onConfirm={applyOriginCoordinates} />
        </CoordinateDialog>
      )}
      <header className="hud-top">
        <div>
          <p>温州电力设计院</p>
          <strong>{scene ? `${scene.title}${problemType === "routing" ? "选线规划" : "选址规划"}` : "选址规划"}</strong>
        </div>
        <div className="workspace-mode" aria-label="问题模式">
          <button type="button" aria-pressed={problemType === "site"} disabled={running || routingBusy || savingExperiment || importingHistory}
            onClick={() => { selectTool("pan"); setHistoryOpen(false); setProblemType("site"); }}>选址</button>
          <button type="button" aria-pressed={problemType === "routing"} disabled={running || routingBusy || savingExperiment || importingHistory}
            onClick={() => { selectTool("pan"); setHistoryOpen(false); setProblemType("routing"); }}>选线</button>
        </div>
        <div className="hud-brand">
          <span className={health.includes("失败") ? "hud-health bad" : "hud-health"}>{health}</span>
        </div>
      </header>
      {problemType === "site" && <SchemeConnector
        target={schemeTarget?.schemeId === selected?.id ? schemeTarget : null}
        cardBounds={schemeCardBounds && schemeCardBounds.schemeId === selected?.id ? schemeCardBounds.bounds : null}
        workspaceBounds={workspaceBounds}
        visible={showSchemeCard}
      />}
      <MapToolbar
        controlsOpen={controlsOpen} controlsButtonRef={controlsButton} onToggleControls={() => changeControlsOpen(!controlsOpen)}
        routing={problemType === "routing" ? {
          busy: routing.busy, endpointsLocked: routing.endpointsLocked, allowStopPrepare: preparing && !routingBusy,
          editDisabled: !sceneReady || scene?.read_only === true, beginPick: routing.beginPick,
          picking: interaction.kind === "routing" ? interaction.tool : null,
          editBlockedReason: interaction.kind === "tower" ? FINISH_TOWER_EDIT_NOTICE : undefined,
        } : undefined}
        poseAddDisabled={!sceneReady || running || scene?.read_only === true}
        poseAddDisabledReason={!sceneReady ? "请先准备场景数据" : running ? "优化进行中" : undefined}
        tool={interaction.kind === "map" ? interaction.tool : null}
        notify={setNotice}
        focusSite={focusCurrentSite}
        setTool={selectTool}
        hasSelection={selected !== null}
        scenes={scenes}
        sceneId={scene?.id ?? null}
        onSceneChange={(sceneId) => {
          const next = scenes.find((item) => item.id === sceneId);
          if (next) switchScene(next);
        }}
        onRenameScene={async (sceneId, title) => {
          const renamed = await renameScene(sceneId, title);
          const available = await getScenes();
          setScenes(available);
          setScene((current) => current?.id === renamed.id ? available.find((item) => item.id === renamed.id) ?? current : current);
          setNotice(`已将场景名称改为「${renamed.title}」。`);
        }}
        onDeleteScene={(sceneId) => void (async () => {
          if (sceneId === scene?.id) {
            setNotice("当前场景正在使用，请先切换到其他场景后再删除。");
            return;
          }
          const target = scenes.find((item) => item.id === sceneId);
          try {
            const result = await deleteScene(sceneId);
            setScenes(await getScenes());
            setNotice(`已删除场景「${target?.title ?? sceneId}」及其 ${result.favorites_removed} 个收藏点、${result.regions_removed} 个场景区域，历史实验保留。`);
          } catch (reason) {
            setNotice(reason instanceof Error ? `删除场景失败：${reason.message}` : "删除场景失败");
          }
        })()}
        sceneSwitchDisabled={running || routingBusy || exportingScene || savingExperiment}
        sceneLabel={preparing ? "终止构建" : "数据有效性检查"}
        sceneDisabled={scene?.read_only === true || routingBusy || (!preparing && running)}
        onPrepare={() => void (preparing ? stopPrepare() : prepareScene())}
        onNewScene={() => setSceneBuildOpen(true)}
        onImportData={() => setFarmlandImportOpen(true)}
        importDataDisabled={!sceneReady || scene?.read_only === true || routingBusy}
        optimizeLabel={problemType === "routing" ? (routingBusy ? "正在选线…" : "开始选线") : running && !preparing ? "正在优化…" : "开始优化"}
        optimizeDisabled={!!sceneRegions.blocked(problemType) || running || routingBusy || !sceneReady || scene?.read_only === true || landuseBusy || (problemType === "routing" && (!routing.engineering.readyToRun || routing.sharedPower.blocked || routing.clusters.blocked))}
        onOptimize={problemType === "routing" ? startRoutingFromMap : startOptimization}
        clearSolutionsDisabled={problemType === "routing" ? routing.clearRoutesDisabled : running || retainedCount === 0}
        onClearSolutions={problemType === "routing" ? routing.clearRoutes : clearDisplayedSolutionsFromUi}
        historyOpen={historyOpen}
        onImportCase={() => void toggleHistory()}
        filteredResults={{ total: activeFilterSource?.total ?? 0, retained: activeFilterSource?.retained ?? 0,
          disabled: !activeFilterSource?.total || !sceneReady || scene?.read_only === true || running || adjusting || savingExperiment || routing.busy || exportingScene,
          onSave: openFilterSave, onExport: downloadFiltered }}
        landuseEditDisabled={{
          field: !sceneReady || layerInfo?.landuse.field !== true,
          building: !sceneReady || layerInfo?.landuse.building !== true,
          road: !sceneReady || layerInfo?.landuse.road !== true,
          water: !sceneReady || layerInfo?.landuse.water !== true,
        }}
        originDisabled={originLockMessage !== null}
        originDisabledReason={originLockMessage ?? undefined}
        onSoftwareUpdate={softwareUpdate.openDialog}
        onDefaultParameters={() => setIcingPricingOpen(true)}
        onAgentSettings={() => setAgentSettingsOpen(true)}
        themeLight={theme === "light"}
        onToggleTheme={() => {
          const next = toggleMapTheme(theme);
          writeMapTheme(window.localStorage, next);
          setTheme(next);
        }}
        updateDisabled={STANDALONE || softwareUpdate.busy}
        agentOpen={agentOpen}
        resultsAvailable={problemType === "routing" ? routing.bundle != null : edit.poses.length > 0}
        resultsOpen={problemType === "routing" ? routingResultsOpen : siteResultsOpen}
        onToggleResults={() => {
          if (problemType === "routing") setRoutingResultsOpen((open) => !open);
          else setSiteResultsOpen((open) => !open);
        }}
        onToggleAgent={() => {
          setAgentOpen((open) => !open);
          setPreviewOps(null);
        }}
        layersOpen={layersOpen}
        onToggleLayers={() => setLayersOpen((open) => !open)}
        landuseOperation={landuseOperation}
        landuseTargetClass={landuseTargetClass}
        landuseEditing={landuseSketchActive}
        onLanduseOperation={chooseLanduseOperation}
        onLanduseClass={chooseLanduseClass}
      />
      <RoutingWorkspace buildingMaskControl={buildingMaskControl} controlsOpen={routingControlsOpen}
        terrainControl={<TerrainControls state={routing} visible={terrainVisible} toggle={() => setTerrainVisible(v => !v)}
          percent={terrainUrl ? terrainImage?.percent : undefined} preparing={terrainPreparing} error={terrainError} />}
        onCloseControls={closeControls} resultsTopInset={resultsTopInset}
        resultsOpen={routingResultsOpen} onCloseResults={() => setRoutingResultsOpen(false)} positionRef={schemePosition} obstacles={routingSchemeSnapshot?.boxes ?? null}
        projection={routingSchemeSnapshot ? routingProjection : null} workspaceBounds={workspaceBounds} {...routingProps} state={routing} resizeHandle={resizeHandle}
        zIndex={floatingPanelZIndex(panelOrder, "scheme")} onBringToFront={() => bringToFront("scheme")}
        compareZIndex={floatingPanelZIndex(panelOrder, "compare")} onCompareBringToFront={() => bringToFront("compare")}
        onAsk={() => {
          if (!routing.selected || !routing.inspection) return;
          const target = routing.inspection;
          const number = routing.routeNumbers[routing.selected.id];
          const part = target.kind === "tower" ? ` · 塔位 ${routing.selected.points.slice(0, target.pointIndex).filter((point) => point.role === "tower").length + 1}`
            : target.kind === "endpoint" ? (target.endpoint === "start" ? " · 起点" : " · 终点")
            : target.spanIndex !== undefined ? ` · 第 ${target.spanIndex + 1} 档` : "";
          const context = routingContext({ clusterReview, regions: routing.savedRegions, sceneName: scene?.id ?? edit.sceneName, edit: routing.edit, selected: routing.selected,
            resultStale: routing.resultStale, jobStatus: routing.job?.status ?? null, regionVisibility: routing.regionVisibility });
          setAskRouting({ label: `线路 ${number}${part}`, nonce: Date.now(), context: routingAttachment(context, target) });
          bringToFront("agent"); setAgentOpen(true);
        }}>{landuseFooter}</RoutingWorkspace>
      {saveExperimentOpen && <SaveExperimentDialog
        count={filterSave?.snapshot.candidates.length ?? (problemType === "routing" ? routing.saveCount : retainedCount)}
        filtered={filterSave !== null}
        routingFiltered={routing.portfolio?.status === "complete"}
        routing={problemType === "routing"}
        defaultName={filterSave?.name ?? defaultExperimentName}
        busy={savingExperiment}
        error={saveExperimentError}
        onClose={() => { if (!savingExperiment) setSaveExperimentOpen(false); }}
        onSave={(name) => void saveCurrentExperiment(name)}
      />}
      <SceneBuildDialog
        open={sceneBuildOpen}
        lat={buildLat}
        lon={buildLon}
        side={buildSide}
        name={buildName}
        onLat={(value) => { setBuildFormError(""); setBuildLat(value); clearBuildPreview(); }}
        onLon={(value) => { setBuildFormError(""); setBuildLon(value); clearBuildPreview(); }}
        onSide={(value) => { setBuildFormError(""); setBuildSide(value); clearBuildPreview(); }}
        onName={(value) => { setBuildFormError(""); setBuildName(value); }}
        submitDisabled={running || routingBusy}
        formError={buildFormError}
        job={job?.plugin_id === BUILD_SCENE_PLUGIN ? job : null}
        onClose={() => setSceneBuildOpen(false)}
        onRectPick={() => {
          setSceneBuildOpen(false);
          setRectSelecting(true);
        }}
        onLocate={() => locateBuild()}
        onSubmit={() => void submitBuild()}
        onRetry={() => void retryBuild()}
        onStop={() => void stopPrepare()}
      />
      <SceneDataImportDialog
        open={farmlandImportOpen}
        sceneId={scene?.id ?? null}
        sceneTitle={scene?.title ?? ""}
        onClose={() => setFarmlandImportOpen(false)}
        powerReach={routing.sharedPower.reach}
        onPowerPreview={setPowerPreview}
        onPowerPublished={() => { routing.sharedPower.published(); setPowerVisible(true); setNotice("共享电力线数据集已发布。"); }}
        roadProvider={layerInfo?.roads.provider ?? ""}
        onCadFeasible={async () => {
          const loaded = await sceneRegions.reload();
          if (!sceneRegions.current) return;
          if (!loaded) throw new Error(sceneRegions.snapshot().error || "CAD 可行域已保存，请稍后重试加载。");
          setEdit(current => current.cancelDraft());
          setRegionVisibility((current) => ({ ...current, feasible: true }));
          setNotice("已追加 CAD 可行域，原有可行域和禁区保留，可继续编辑、删除。旧方案需重新评价。");
        }}
        onPreview={(preview) => { setImportPreview(preview); setFarmlandPreviewUrl(preview?.farmlandUrl ?? null); }}
        onCommitted={(message, revision) => {
          invalidatePublishedScene(revision);
          setFarmlandVisible(true);
          setFarmlandVersion((version) => version + 1);
          setRoadSegments([]);
          setRoadKinds([]);
          setSceneVersion((version) => version + 1);
          setNotice(message);
        }}
      />
      <SceneExportDialog
        open={sceneExportOpen}
        filteredCount={sceneExportFilter?.retained_ids.length}
        routingCount={routing.fileRoutes.length}
        mode={problemType}
        hasRouting={problemType === "routing" && routingLayer !== null && routing.fileRoutes.length > 0}
        sceneTitle={scene?.title ?? ""}
        layers={describeExportLayers({
          satellite: { available: sceneReady, visible: true, reason: "场景尚未准备完成" },
          dem: {
            available: layerInfo?.dem.available === true,
            visible: demVisible,
            reason: layerInfo?.dem.error || (layerInfo ? "当前场景没有 DEM 高程" : "正在读取图层资源"),
          },
          field: {
            available: layerInfo?.landuse.field === true,
            visible: landuseClassVisible.field,
            reason: layerInfo ? "当前场景没有农田" : "正在读取图层资源",
          },
          "protected-farmland": {
            available: layerInfo?.protected_farmland?.available === true,
            visible: farmlandVisible,
            reason: layerInfo ? "尚未导入永久基本农田" : "正在读取图层资源",
          },
          building: {
            available: layerInfo?.landuse.building === true,
            visible: landuseClassVisible.building,
            reason: layerInfo ? "当前场景没有已有建筑" : "正在读取图层资源",
          },
          road: {
            available: layerInfo?.landuse.road === true,
            visible: landuseClassVisible.road,
            reason: layerInfo ? "当前场景没有遥感道路" : "正在读取图层资源",
          },
          water: {
            available: layerInfo?.landuse.water === true,
            visible: landuseClassVisible.water,
            reason: layerInfo ? "当前场景没有水体" : "正在读取图层资源",
          },
          "power-lines": { available: !!mapPower?.features.features.length, visible: powerVisible, reason: "当前图层没有既有电力线" },
          osm: {
            available: layerInfo?.roads.available === true,
            visible: roadsVisible,
            reason: layerInfo?.roads.error || (layerInfo ? "当前场景没有道路网络" : "正在读取图层资源"),
          },
          "admin-boundaries": {
            available: sceneReady && !adminBoundaryError && (adminBoundaries === null || adminBoundaries.features.length > 0),
            visible: adminBoundariesVisible,
            reason: !sceneReady ? "场景尚未准备完成" : adminBoundaryError || "当前范围没有行政边界数据",
          },
          feasibility: { available: sceneReady, visible: feasibilityVisible, reason: "场景尚未准备完成" },
          exclusion: {
            available: edit.zones.some((zone) => zone.kind === "exclusion"),
            visible: regionVisibility.exclusion,
            reason: "当前没有手绘禁区",
          },
          feasible: {
            available: edit.zones.some((zone) => zone.kind === "feasible"),
            visible: regionVisibility.feasible,
            reason: "当前没有手绘可行域",
          },
          haul: { available: (report?.haul_path?.length ?? 0) > 0, visible: true, reason: "当前没有进站路径" },
          origin: { available: origin !== null, visible: true, reason: "当前没有进货原点" },
          favorites: { available: favoriteOverlayPoints.length > 0, visible: true, reason: "当前没有收藏站址" },
        }).filter((layer) => problemType === "site" || !["feasibility", "exclusion", "feasible", "haul", "origin", "favorites"].includes(layer.id))}
        paretoCounts={paretoLayerCounts(problemType === "site" ? (sceneExportFilter?.problem_type === "site"
          ? retainedFilterData(sceneExportFilter) as ParetoChoice[] : diversityPool.current) : [])}
        busy={exportingScene}
        error={sceneExportError}
        onClose={() => { if (!exportingScene) setSceneExportOpen(false); }}
        onExport={(value) => void exportScenePng(value)}
      />
      <SoftwareUpdateDialog update={softwareUpdate} />
      {icingPricingOpen && <IcingPricingDialog onClose={() => setIcingPricingOpen(false)} />}
      <AgentSettingsDialog
        open={agentSettingsOpen}
        onClose={() => setAgentSettingsOpen(false)}
        onMemoryDisabled={() => setMemoryDisabledToken((token) => token + 1)}
      />
      <LayerPanel
        routing={problemType === "routing"}
        dataLocked={routing.busy || running}
        powerLines={<PowerLineControls state={routing.sharedPower} visible={powerVisible} onVisible={() => setPowerVisible(!powerVisible)} />}
        routingRegions={routing.regionVisibility}
        onToggleRoutingRegion={(kind) => routing.setRegionVisibility((current) => ({ ...current, [kind]: !current[kind] }))}
        open={layersOpen}
        zIndex={floatingPanelZIndex(panelOrder, "gis")}
        onBringToFront={() => bringToFront("gis")}
        sceneReady={sceneReady}
        info={layerInfo}
        error={layerError}
        shownClasses={landuseClassVisible}
        demVisible={demVisible}
        demOpacity={demOpacity}
        roadsVisible={roadsVisible}
        roadError={roadError}
        adminBoundariesVisible={adminBoundariesVisible}
        adminBoundaryError={adminBoundaryError}
        onToggleAdminBoundaries={() => setAdminBoundariesVisible((visible) => !visible)}
        regionVisibility={regionVisibility}
        feasibilityVisible={feasibilityVisible}
        feasibilityPreparing={feasibilityPreparing}
        feasibilityRefreshing={feasibilityVisible && feasibilityUrl !== null && !edit.elevationProblem() && (feasibilityPreparing || edit.elevationEnabled !== overlayElevation.enabled || edit.elevationDraft !== overlayElevation.draft)}
        terrainVisible={terrainVisible}
        terrainPercent={terrainUrl ? terrainImage?.percent : undefined}
        terrainPreparing={terrainPreparing}
        terrainError={terrainError}
        onToggleTerrain={() => setTerrainVisible((visible) => !visible)}
        farmlandVisible={farmlandVisible}
        farmlandDeleting={farmlandDeleting}
        onClose={() => setLayersOpen(false)}
        onToggleClass={(id) => setLanduseLayers((current) => toggleLanduseVisibility(
          current.manual,
          editingLanduseClass(tool, landuseTargetClass),
          current.suppressed,
          id,
        ))}
        onToggleDem={() => setDemVisible((visible) => !visible)}
        onDemOpacity={setDemOpacity}
        onToggleRoads={() => setRoadsVisible((visible) => !visible)}
        onToggleRegion={(kind) => setRegionVisibility((current) => ({ ...current, [kind]: !current[kind] }))}
        onToggleFeasibility={() => setFeasibilityVisible((visible) => !visible)}
        onToggleFarmland={() => setFarmlandVisible((visible) => !visible)}
        onReplaceFarmland={() => {
          setFarmlandDeleting(false);
          setFarmlandImportOpen(true);
        }}
        onDeleteFarmland={() => {
          if (!scene || layerInfo?.protected_farmland?.available !== true) return;
          if (!farmlandDeleting) {
            setFarmlandDeleting(true);
            return;
          }
          const sceneId = scene.id;
          const navigation = workspaceGeneration.current;
          const isCurrent = () => sceneRef.current?.id === sceneId && navigation === workspaceGeneration.current;
          void deleteProtectedFarmland(sceneId).then((result) => {
            if (!isCurrent()) return;
            invalidatePublishedScene(result.scene_revision);
            setFarmlandDeleting(false);
            setFarmlandVersion((version) => version + 1);
            setNotice("已删除永久基本农田。");
          }).catch((reason) => {
            if (!isCurrent()) return;
            setFarmlandDeleting(false);
            setNotice(reason instanceof Error ? reason.message : "无法删除永久基本农田");
          });
        }}
      />
      {problemType === "site" && <FavoritePanel
        open={favoritesOpen}
        zIndex={floatingPanelZIndex(panelOrder, "favorites")}
        sceneTitle={scene?.title ?? "未选择场景"}
        frame={sceneFrame}
        config={edit.searchConfig()}
        sceneVersion={sceneVersion}
        pauseEvaluation={landuseBlocked !== null || landuseAwaitingReview}
        ready={sceneReady}
        busy={favoriteSaving}
        favorites={favoritePoints.filter((favorite) => favorite.scene_id === scene?.id)}
        selectedId={selectedFavoriteId}
        outOfRangeIds={favoriteOutOfRangeIds}
        loading={favoritePointsLoading}
        error={favoritePointsError}
        onBringToFront={() => bringToFront("favorites")}
        onClose={() => setFavoritesOpen(false)}
        onSelect={favorites.select}
        onDelete={favorites.remove}
      />}
      {agentOpen && (
        <AgentPanel
          problemType={problemType}
          routingSearch={problemType === "routing" ? agentRoutingState() : undefined}
          routingRevision={routingProposalRevision}
          routingJob={problemType === "routing" ? routingJobFeedback({ ...routing, candidateCount: routing.fileRoutes.length,
            portfolioError: routing.portfolio?.status === "failed" ? routing.portfolio.message || "未生成筛选清单。" : undefined }) : null}
          routeContext={problemType === "routing" ? routingContext({ clusterReview, regions: routing.savedRegions,
            sceneName: scene?.id ?? edit.sceneName, edit: routing.edit, selected: routing.selected,
            resultStale: routing.resultStale, jobStatus: routing.job?.status ?? null, regionVisibility: routing.regionVisibility,
          }) : null}
          edit={edit.withPoses(edit.poses.map((pose) => presentChoice(pose, freshnessOf(pose))))}
          zIndex={floatingPanelZIndex(panelOrder, "agent")}
          onBringToFront={() => bringToFront("agent")}
          experimentId={problemType === "routing" ? routing.loadedExperimentId : loadedCaseId}
          layers={agentLayers}
          onValidate={validateAgentOps}
          onApply={confirmAgent}
          onPreview={setPreviewOps}
          onRecommend={setRecommendedIds}
          ask={askPose}
          askRouting={askRouting}
          memoryDisabledToken={memoryDisabledToken}
        />
      )}
      {historyOpen && (
        <HistoryPanel
          routing={problemType === "routing"}
          busy={running || routing.busy || importingHistory}
          experiments={visibleSavedCases(history ?? [], problemType === "routing" ? "routing" : "site", scene?.id)}
          loading={history === null && !historyError}
          error={historyError}
          pendingDeleteId={pendingDeleteId}
          onClose={() => {
            setHistoryOpen(false);
            setPendingDeleteId(null);
          }}
          onImport={(experimentId) => void importSavedHistory(experimentId)}
          onAskDelete={setPendingDeleteId}
          onConfirmDelete={(experimentId) => void confirmDeleteHistory(experimentId)}
          onCancelDelete={() => setPendingDeleteId(null)}
        />
      )}
      <div style={{ display: problemType === "site" ? "contents" : "none" }}>
      <OptimizationPanel mode="site" open={!panelMinimized} onClose={closeControls} resizeHandle={resizeHandle} footer={landuseFooter}>
        <p className="hud-note">{scene ? `${scene.title} · ${scene.ready ? "已准备" : "尚未构建"}` : "正在读取场景"}</p>
        <StationSizeInputs length={rectW} width={rectH} ready={defaultSize !== null} onChange={(length, width) => {
          setRectW(length);
          setRectH(width);
        }} />
        <label>农田建设策略
          <select
            value={edit.fieldPolicy === "blocked" ? "blocked" : "allowed"}
            onChange={(event) => {
              const fieldPolicy = event.target.value === "blocked" ? "blocked" : "allowed";
              setEdit((current) => current.withPolicies(current.mountainPolicy, fieldPolicy, 0.5));
            }}
          >
            <option value="allowed">允许选址</option>
            <option value="blocked">禁止选址</option>
          </select>
        </label>
        <label>道路最小退距（m）
          <SetbackInput key={`${scene?.id}-road`} value={edit.roadSetbackM}
            onCommit={(value) => setEdit((current) => current.withRoadSetback(value))} />
        </label>
        <label>水体最小退距（m）
          <SetbackInput key={`${scene?.id}-water`} value={edit.waterSetbackM}
            onCommit={(value) => setEdit((current) => current.withWaterSetback(value))} />
        </label>
        <ElevationLimit
          edit={edit}
          range={matchedDemRange(layerInfo, scene?.id)}
          onToggle={(enabled, draft) => {
            setEdit((current) => current.withElevation(enabled, draft));
            publishElevationPreview(enabled, draft);
          }}
          onDraft={(draft) => setEdit((current) => current.withElevation(true, draft))}
          onFlush={(draft) => {
            const enabled = editRef.current.elevationEnabled;
            const next = draft ?? editRef.current.elevationDraft;
            if (draft !== undefined) setEdit((current) => current.withElevation(enabled, next));
            publishElevationPreview(enabled, next);
          }}
        />
        <section className="site-constraints" aria-label="手绘约束">
          <strong>手绘约束</strong>
          <p>禁区 {edit.zones.filter((zone) => zone.kind === "exclusion").length} · 可行域 {edit.zones.filter((zone) => zone.kind === "feasible").length}</p>
          <p className="hud-note">通过「编辑」工具绘制与修改</p>
          {edit.zones.length > 0 && (
            <details className="site-region-manage">
              <summary>管理已绘范围</summary>
              {edit.zones.map((zone, index) => (
                <button key={zone.id} type="button" className="legend-toggle" disabled={running || scene?.read_only || sceneRegions.snapshot().saving} onClick={() => eraseRegion(zone.id)}>
                  删除 {zone.kind === "feasible" ? "可行域" : "禁区"} {index + 1}{sceneRegions.snapshot().outside.has(zone.id) ? "（当前范围外）" : ""}
                </button>
              ))}
            </details>
          )}
        </section>
        {originPlace ? (
          <section className="origin-status" aria-label="进货原点">
            <strong>进货原点（可选）</strong>
            <p className="hud-note">已设置 · 参与沿路运输距离评价</p>
            <dl>
              <div><dt>经度</dt><dd>{originPlace.lng}°</dd></div>
              <div><dt>纬度</dt><dd>{originPlace.lat}°</dd></div>
            </dl>
            <button
              type="button"
              className="legend-toggle"
              onClick={clearLogisticsOrigin}
              disabled={originLockMessage !== null}
              title={originLockMessage ?? undefined}
            >清除</button>
          </section>
        ) : (
          <section className="origin-status empty" aria-label="进货原点未设置">
            <strong>进货原点（可选）</strong>
            <p className="hud-note">未设置 · 不考虑沿路运输距离</p>
            <p className="hud-note">可在「编辑 → 进货原点」中设置</p>
          </section>
        )}
        <div className="hud-actions hud-optimize-actions">
          <button type="button" className="primary" onClick={() => void startOptimization()} disabled={!!siteRegionProblem || publicationBlocked || running || !sceneReady || scene?.read_only === true || landuseBusy}>
            {running && job?.plugin_id === "site.reevaluate_poses" ? "正在重新评价…" : running && !preparing ? "正在优化…" : "开始优化"}
          </button>
          {running && job?.plugin_id.startsWith("site.") && job.plugin_id !== "site.reevaluate_poses" && !preparing && <button type="button"
            disabled={job.status === "cancelling"} onClick={() => void cancelSiteOptimization()}>
            {job.status === "cancelling" ? "正在取消优化…" : "取消优化"}
          </button>}
          {siteConstraintsPending && <button type="button" onClick={reviewAllPendingSitePoses}
            disabled={siteReviewDisabled}>重新评价旧方案</button>}
          <button type="button" onClick={clearDisplayedSolutionsFromUi} disabled={running || retainedCount === 0}>清空方案</button>
        </div>
        {coordinateProblem && <p role="alert">{coordinateProblem} 已停止显示方案，请重新导入正确场景的结果。</p>}
        {shownJobLine && <p className="hud-note">{shownJobLine}</p>}
        {publicationBlocked && <p role="status">场景版本确认中，旧方案待重评。<button onClick={() => setSceneVersion(v => v + 1)}>重试刷新</button></p>}
        {shownSiteOutcome && (
          <section className={`site-run-outcome ${shownSiteOutcome.tone}`} role="status" aria-live="polite">
            <strong>{shownSiteOutcome.title}</strong>
            {shownSiteOutcome.lines.map((line) => <p key={line}>{line}</p>)}
            {shownSiteOutcome.retry && siteOutcome?.experimentId && (
              <button type="button" onClick={() => void retrySiteResult()}>重新读取结果</button>
            )}
          </section>
        )}
        <section className="solution-diversity" aria-label="方案多样性">
          <label htmlFor="solution-diversity">方案多样性 <strong>{diversityLevel} 档</strong></label>
          <input id="solution-diversity" type="range" min="1" max="3" step="1"
            value={diversityLevel} aria-valuetext={`显示前 ${diversityLevel} 层帕累托方案`}
            disabled={running || adjusting || diversityPool.current.length === 0}
            onChange={(event) => changeDiversity(Number(event.target.value) as ParetoLayer)} />
          <div className="diversity-ticks" aria-hidden="true"><span>少 · 1</span><span>2</span><span>3 · 多</span></div>
          <div className="diversity-legend">{PARETO_LAYER_COLORS.map((color, index) => (
            <span key={color} className={index < diversityLevel ? "" : "muted"}>
              <i style={{ backgroundColor: color }} />第 {index + 1} 层 · {diversityPool.current.filter((choice) => !choice.manual && (choice.paretoLayer ?? 1) === index + 1).length}
            </span>
          ))}</div>
          {paretoLayerNote && <p className="hud-note">{paretoLayerNote}</p>}
        </section>
        {selected && (
          <p className="hud-note">方案 {edit.selectedIndex + 1}/{edit.poses.length}。点矩形或按 [ ] 切换。要移动时先点「调整方案」。</p>
        )}
        <details className="site-help">
          <summary>操作说明与快捷键</summary>
          <p className="hud-kicker">绘图操作</p>
          <ul>
            <li>禁区、可行域支持画圈或方框。</li>
            <li>画圈：拖动绘制，松手后闭合。</li>
            <li>方框：依次点击两个对角点。</li>
            <li>橡皮擦：悬停高亮，点击删除。</li>
          </ul>
          <p className="hud-kicker">快捷键</p>
          <ul>
            <li>V：拖拽</li>
            <li>B：绘制禁区</li>
            <li>F：定位选址区</li>
            <li>[ / ]：切换方案</li>
            <li>P：开始优化</li>
            <li>Esc：取消当前操作</li>
          </ul>
        </details>
      </OptimizationPanel>
      <SiteResults
        active={problemType === "site"}
        open={siteResultsOpen} topInset={resultsTopInset}
        onClose={() => setSiteResultsOpen(false)}
        key={`${scene?.id}:${loadedCaseId}:${siteFilterCase?.load ?? 0}`}
        poses={edit.poses}
        restoredSnapshot={siteFilterCase?.id === loadedCaseId ? siteFilterCase.snapshot : null}
        caseContext={scene ? { problem_type: "site", scene_name: scene.id,
          source_experiment_id: loadedCaseId ?? siteOutcome?.experimentId ?? null,
          scene_version: siteFilterCase?.id === loadedCaseId && !edit.poses.some((pose) => pose.reevaluated)
            ? siteFilterCase.snapshot.scene_version : { ...dataVersion }, scope: { diversity_level: diversityLevel },
          context: { frame: scene.frame, widthM: edit.widthM, heightM: edit.heightM, form: edit.searchConfig(),
            coordinate_system: "local_meters", theta_unit: "radian" },
        } : undefined}
        sourceKey={`${scene?.id ?? ""}:${loadedCaseId ?? siteOutcome?.experimentId ?? "current"}:${diversityLevel}`}
        onRetainedChange={setRetainedSiteIds}
        onSelectedCompareDisabledChange={setSiteCompareDisabled}
        comparisonFrozen={comparisonFrozen}
        onFilterSourceChange={setSiteFilterSource}
        selectedId={edit.selectedPoseId}
        hasOrigin={origin !== null}
        includeDemand={edit.includeDemand}
        freshness={(pose) => siteReviewColors.get(pose.id) === "failed" ? "pending" : freshnessOf(pose)}
        comparedIds={comparedIds}
        onToggleCompare={toggleSiteComparison}
        onSelect={selectPoseFromList}
        review={{ pending: sitePendingCount, busy: !!siteReviewJob || reevaluating, onOpen: () => {
          const pose = edit.poses.find(item => siteReviewColors.has(item.id)) ?? edit.poses[0];
          if (pose) selectPoseAndOpen(pose.id);
        } }}
      />
      {showSchemeCard && selected && (
        <SchemeCard
          adjustmentPanel={(selected.adjustment_workspace || loadedCaseId) && edit.solutionContext && <AdjustmentPanel
            key={JSON.stringify([scene?.id, selected.adjustment_workspace ?? loadedCaseId, selected.id, siteFilterCase?.load])}
            book={siteAdjustments} current={adjustmentSiteSide(selected)} disabled={adjusting}
            frozen={siteFilterCase?.id === loadedCaseId && !selected.adjustment_workspace
              ? siteFilterCase.snapshot.candidates.find(c => c.id === selected.id)?.adjustments : undefined}
            identity={{ scene_name: edit.sceneName, frame_id: dataVersion.frame_id ?? edit.solutionContext.frame_id,
              grid: edit.solutionContext.frame, problem_type: "site", workspace_id: selected.adjustment_workspace ?? loadedCaseId!, candidate_id: selected.id,
              source_experiment_id: loadedCaseId }} />}
          schemeId={selected.id}
          title={`方案 ${edit.selectedIndex + 1}/${edit.poses.length} · ${selected.manual ? "手动添加" : `第 ${selected.paretoLayer ?? 1} 层${isAwaitingReview(selectedFreshness) ? " · 旧优化结果" : ""}`}${derivedLabel(edit, selected)}${recommended.some((item) => item.id === selected.id) ? ` · 推荐第 ${recommended.find((item) => item.id === selected.id)?.rank} 名` : ""}`}
          card={schemeCard(presentChoice(selected, selectedFailed ? "zone-stale" : selectedFreshness),
            selectedFailed ? null : liveReport, origin !== null, edit.includeDemand)}
          coordinateEditor={selectedCoordinates && <CoordinateInputs {...selectedCoordinates} />}
          azimuthDeg={azimuthDeg}
          evaluationState={evaluationState}
          evaluationError={evaluationError}
          adjusting={adjusting}
          canRestore={isChoiceEdited(selected)}
          onAzimuthChange={changeAzimuth}
          onAzimuthBlur={resetAzimuth}
          onRestore={restoreOriginal}
          onRetry={() => retrySelectedEvaluation(selected)}
          failedCount={failedSiteIds.length}
          onRetryAll={() => void reevaluateStaleSolutions(failedSiteIds)}
          pendingCount={siteConstraintsPending ? sitePendingCount : 0}
          onReviewAll={reviewAllPendingSitePoses}
          reviewJob={siteReviewJob}
          recoveryError={siteReevaluation.error}
          onCancelReview={() => {
            siteReevaluation.stopContinuation();
            if (siteReviewJob) void cancelJob(siteReviewJob.job_id).then(record => { jobRef.current = record; setJob(record); })
              .catch(() => setNotice("无法取消重评，请稍后重试。"));
          }}
          staleMessage={selectedFreshness === "history-stale"
            ? "这是导入的历史结果，目标值尚未按当前约束评价。"
            : selectedFreshness === "revision-stale"
              ? "土地类型已更新，本方案目标值尚未按新场景评价。"
              : "当前禁区或可行域已变化，本方案目标值尚未按新约束评价。"}
          canReevaluate={!siteReviewDisabled && !elevationProblem}
          onReevaluate={() => retrySelectedEvaluation(selected)}
          onDelete={() => deleteDisplayedSolution(selected.id)}
          deleteDisabled={running || adjusting || scene?.read_only === true}
          obstacles={!sceneFrame ? [] : siteSchemeSnapshot?.boxes ?? null}
          positionRef={schemePosition}
          selectionKey={schemePlacementRequest}
          anchor={siteSchemeSnapshot?.anchor ?? null}
          waitForAnchor={!!sceneFrame}
          onBoundsChange={setSchemeCardBounds}
          zIndex={floatingPanelZIndex(panelOrder, "scheme")}
          onBringToFront={() => bringToFront("scheme")}
          onClose={() => setSchemeCardOpen(false)}
          onAsk={() => {
            setAskPose({ id: selected.id, label: `方案 ${edit.selectedIndex + 1}/${edit.poses.length}`, nonce: Date.now() });
            bringToFront("agent");
            setAgentOpen(true);
          }}
          favoriteSaving={favoriteSaving}
          isFavorite={selectedAlreadyFavorite}
          onFavorite={() => { if (selectedFavoriteSnapshot) void saveFavorite(selectedFavoriteSnapshot); }}
          onChoose={() => void recordChoice(selected.id, `方案 ${edit.selectedIndex + 1}`)}
          compared={comparedIds.includes(selected.id)}
          compareDisabled={siteCompareDisabled}
          onToggleCompare={() => toggleSiteComparison(selected.id)}
        />
      )}
      {recommended.length > 0 && (
        <div className="recommend-legend">
          <strong>助手推荐</strong>
          {recommended.map((item) => (
            <button key={item.id} type="button" onClick={() => {
              selectPoseAndOpen(item.id);
            }}>
              <i style={{ background: RECOMMEND_COLORS[item.rank - 1] }} />第 {item.rank} 名 · {item.name}
            </button>
          ))}
          <button type="button" className="recommend-clear" onClick={() => setRecommendedIds([])}>清除颜色</button>
        </div>
      )}
      {compared.length > 0 && (
        <ComparePanel
          items={compared.map((item) => ({ ...item, choice: presentChoice(item.choice, freshnessOf(item.choice)) }))}
          scale={edit.poses.map((pose) => presentChoice(pose, freshnessOf(pose)))}
          includeDemand={edit.includeDemand}
          hasOrigin={origin !== null}
          panelMinimized={panelMinimized}
          workPanelTop={workPanelTop}
          workPanelWidth={workPanelWidth}
          frozen={comparisonFrozen}
          zIndex={floatingPanelZIndex(panelOrder, "compare")}
          onBringToFront={() => bringToFront("compare")}
          onClear={() => setComparedIds([])}
        />
      )}
      </div>
      {notice && <p className={noticeFading ? "map-toast fading" : "map-toast"} role="status">{notice}</p>}
    </div>
  );
}

async function importedSiteForm(experiment: ExperimentRecord | undefined): Promise<ImportedSiteForm | null> {
  const url = experiment?.artifacts.find((item) => item.name === "site_form_snapshot.json")?.url;
  if (!url) return null;
  return JSON.parse(await fetchArtifactText(url)) as ImportedSiteForm;
}

async function importedBuildingSize(experiment: ExperimentRecord | undefined): Promise<BuildingSize | null> {
  const url = experiment?.artifacts.find((item) => item.name === "resolved_config.json")?.url;
  if (!url) return null;
  try {
    return buildingSizeFromResolvedConfig(JSON.parse(await fetchArtifactText(url)));
  } catch {
    return null;
  }
}

async function importedSceneName(experiment: ExperimentRecord | undefined): Promise<string | null> {
  const recorded = experiment?.summary?.scene_name;
  if (typeof recorded === "string" && recorded) return recorded;
  for (const name of ["site_form_snapshot.json", "resolved_config.json"]) {
    const url = experiment?.artifacts.find((item) => item.name === name)?.url;
    if (!url) continue;
    try {
      const value = JSON.parse(await fetchArtifactText(url)) as { scene_name?: unknown };
      if (typeof value.scene_name === "string" && value.scene_name) return value.scene_name;
    } catch {
      return null;
    }
  }
  return null;
}

function SchemeCard({
  adjustmentPanel, schemeId,
  title,
  card,
  coordinateEditor,
  azimuthDeg,
  evaluationState,
  evaluationError,
  adjusting,
  canRestore,
  onAzimuthChange,
  onAzimuthBlur,
  onRestore,
  onRetry,
  failedCount,
  onRetryAll,
  pendingCount,
  onReviewAll,
  reviewJob,
  onCancelReview,
  recoveryError,
  staleMessage,
  canReevaluate,
  onReevaluate,
  onDelete,
  deleteDisabled,
  anchor,
  obstacles,
  positionRef,
  selectionKey,
  waitForAnchor,
  onBoundsChange,
  zIndex,
  onBringToFront,
  compared,
  onToggleCompare,
  compareDisabled,
  onClose,
  onAsk,
  onChoose,
  onFavorite,
  favoriteSaving,
  isFavorite,
}: {
  adjustmentPanel: ReactNode;
  schemeId: string;
  title: string;
  card: { decisions: StatusRow[]; objectives: StatusRow[] };
  coordinateEditor: ReactNode;
  azimuthDeg: string;
  evaluationState: EvaluationState;
  evaluationError: string;
  adjusting: boolean;
  canRestore: boolean;
  onAzimuthChange: (value: string) => void;
  onAzimuthBlur: () => void;
  onRestore: () => void;
  onRetry: () => void;
  failedCount: number;
  onRetryAll: () => void;
  pendingCount: number;
  onReviewAll: () => void;
  reviewJob: JobRecord | null;
  onCancelReview: () => void;
  recoveryError: string;
  staleMessage: string;
  canReevaluate: boolean;
  onReevaluate: () => void;
  onDelete: () => void;
  deleteDisabled: boolean;
  anchor: SchemeAnchor | null;
  obstacles: readonly SchemeScreenRect[] | null;
  positionRef: RefObject<SchemePanelPlacement | null>;
  selectionKey: string;
  waitForAnchor: boolean;
  onBoundsChange: (bounds: SchemeCardBounds | null) => void;
  zIndex: number;
  onBringToFront: () => void;
  compared: boolean;
  onToggleCompare: () => void;
  compareDisabled: boolean;
  onClose: () => void;
  onAsk: () => void;
  onChoose: () => void;
  onFavorite: () => void;
  favoriteSaving: boolean;
  isFavorite: boolean;
}) {
  const panelRef = useRef<HTMLElement>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const panel = useSchemePanel(panelRef, {
    defaultSize: { width: 360, height: 540 }, minSize: { width: 300, height: 280 },
    anchor, obstacles, positionRef, selectionKey, waitForAnchor,
  });
  useLayoutEffect(() => { setConfirmDelete(false); }, [schemeId]);
  useLayoutEffect(() => {
    onBoundsChange(panel.bounds ? { schemeId, bounds: panel.bounds } : null);
  }, [panel.bounds, onBoundsChange, schemeId]);
  useLayoutEffect(() => () => onBoundsChange(null), [onBoundsChange]);

  return (
    <aside
      ref={panelRef}
      className={["scheme-card scheme-detail-panel", panel.dragging ? "panel-dragging" : "", panel.resizing ? "panel-resizing" : ""].filter(Boolean).join(" ")}
      style={{ ...panel.style, zIndex, visibility: panel.placed ? undefined : "hidden" }}
      onPointerDownCapture={onBringToFront}
      onFocusCapture={onBringToFront}
      onWheel={(event) => event.stopPropagation()}
    >
      <div className="scheme-card-head panel-drag-handle" {...panel.dragHandleProps}>
        <strong>{title}</strong>
        <button type="button" className="drawer-close" onClick={onClose}>关闭</button>
      </div>
      <div className="scheme-card-content">
        <p className="hud-kicker">决策变量</p>
        {coordinateEditor}
        <dl className="hud-metrics">{card.decisions.filter((row) => !coordinateEditor || (row.label !== "经度" && row.label !== "纬度")).map((row) => row.label === "方位角（宽边）"
          ? <div key={row.label} className="scheme-azimuth"><dt>{row.label}</dt><dd>
            <input
              type="number"
              min="0"
              max="360"
              step="1"
              aria-label="方位角（宽边）"
              disabled={deleteDisabled}
              value={azimuthDeg}
              onChange={(event) => onAzimuthChange(event.target.value)}
              onBlur={onAzimuthBlur}
            />
          </dd></div>
          : <Metric key={row.label} row={row} />)}</dl>
        <div className="hud-actions hud-edit-actions">
          <button type="button" onClick={onRestore} disabled={!canRestore || deleteDisabled}>恢复原始方案</button>
          {confirmDelete ? <>
            <button type="button" onClick={onDelete} disabled={deleteDisabled}>确认删除</button>
            <button type="button" onClick={() => setConfirmDelete(false)}>取消</button>
          </> : <button type="button" onClick={() => setConfirmDelete(true)} disabled={deleteDisabled}>删除方案</button>}
        </div>
        {evaluationState === "loading" && (
          <p className="hud-evaluation loading">{adjusting ? "调整中，松手后重新评价…" : "正在重新评价目标与约束…"}</p>
        )}
        {evaluationState === "success" && <p className="hud-evaluation success">目标与约束已重新评价</p>}
        {evaluationState === "error" && <div className="hud-evaluation error">
          <div role="status">{evaluationError}</div>
          {canReevaluate && <div className="site-review-actions">
            <button type="button" onClick={onRetry}>重试本方案</button>
            {failedCount > 1 && <button type="button" onClick={onRetryAll}>重评所有失败方案（{failedCount}）</button>}
          </div>}
        </div>}
        {evaluationState === "stale" && (
          <p className="hud-evaluation">{staleMessage}
            <button type="button" onClick={onReevaluate} disabled={!canReevaluate}>重评本方案</button>
          </p>
        )}
        {pendingCount > 0 && <div className="hud-evaluation">
          <span>{pendingCount} 个方案待重评。</span>
          <button type="button" onClick={onReviewAll} disabled={!canReevaluate}>重评全部待评方案（{pendingCount}）</button>
        </div>}
        {(evaluationState === "error" || evaluationState === "stale" || pendingCount > 0) && <p className="hud-evaluation">
          如有未恢复的重评记录，重评时会恢复提交时的方案快照，之后对方案的修改将被覆盖。
        </p>}
        {recoveryError && <p className="hud-evaluation error" role="alert">{recoveryError}</p>}
        {reviewJob && <p role="status">{mapJobStatusLine(reviewJob, false)}
          {reviewJob.status !== "cancelling" && <button type="button" onClick={onCancelReview}>取消重评</button>}
        </p>}
        {adjustmentPanel}
        <p className="hud-kicker">目标</p>
        <dl className="hud-metrics">{card.objectives.map((row) => <Metric key={row.label} row={row} />)}</dl>
        <div className="hud-actions">
          <button type="button" className="legend-toggle" disabled={compareDisabled} onClick={onToggleCompare}>{compared ? "移出对比" : "加入对比"}</button>
          <button type="button" className="legend-toggle" onClick={onFavorite} disabled={favoriteSaving || isFavorite}>
            {favoriteSaving ? "收藏中…" : isFavorite ? "已收藏" : "收藏站址"}
          </button>
          <button type="button" className="legend-toggle" onClick={onAsk}>问 AI</button>
          <button type="button" className="legend-toggle" onClick={onChoose}>记为我的选择</button>
        </div>
      </div>
      <button
        type="button"
        className="panel-resize"
        aria-label="调整方案详情面板大小"
        title="调整大小"
        {...panel.resizeHandleProps}
      />
    </aside>
  );
}

function viewportRect(rect: DOMRect): ViewportRect {
  return {
    left: rect.left,
    top: rect.top,
    right: rect.right,
    bottom: rect.bottom,
    width: rect.width,
    height: rect.height,
  };
}

function workspaceRect(node: HTMLDivElement): WorkspaceBounds {
  const rect = node.getBoundingClientRect();
  return {
    ...viewportRect(rect),
    width: Math.max(rect.width, node.scrollWidth),
    height: Math.max(rect.height, node.scrollHeight),
    scrollLeft: node.scrollLeft,
    scrollTop: node.scrollTop,
  };
}

function sameViewportRect(left: ViewportRect | null, right: ViewportRect): boolean {
  if (!left) return false;
  return Math.abs(left.left - right.left) < 0.5
    && Math.abs(left.top - right.top) < 0.5
    && Math.abs(left.right - right.right) < 0.5
    && Math.abs(left.bottom - right.bottom) < 0.5
    && Math.abs(left.width - right.width) < 0.5
    && Math.abs(left.height - right.height) < 0.5
    && Math.abs(((left as Partial<WorkspaceBounds>).scrollLeft ?? 0) - ((right as Partial<WorkspaceBounds>).scrollLeft ?? 0)) < 0.5
    && Math.abs(((left as Partial<WorkspaceBounds>).scrollTop ?? 0) - ((right as Partial<WorkspaceBounds>).scrollTop ?? 0)) < 0.5;
}

function samePoint(left: LocalPoint | null, right: LocalPoint | null): boolean {
  return left?.x === right?.x && left?.y === right?.y;
}

function Metric({ row }: { row: StatusRow }) {
  return <div><dt>{row.label}</dt><dd>{row.value}</dd></div>;
}

function ComparePanel({
  items,
  scale,
  includeDemand,
  hasOrigin,
  panelMinimized,
  workPanelTop,
  workPanelWidth,
  frozen,
  zIndex,
  onBringToFront,
  onClear,
}: {
  items: { id: string; name: string; choice: ParetoChoice }[];
  scale: readonly ParetoChoice[];
  includeDemand: boolean;
  hasOrigin: boolean;
  panelMinimized: boolean;
  workPanelTop: number;
  workPanelWidth: number;
  frozen: boolean;
  zIndex: number;
  onBringToFront: () => void;
  onClear: () => void;
}) {
  const panelRef = useRef<HTMLElement>(null);
  const panel = useDraggablePanel(panelRef, {
    defaultSize: { width: 680, height: 400 },
    minSize: { width: 420, height: 260 },
    topInset: panelMinimized ? Math.max(148, workPanelTop) : 148,
    positionKey: panelMinimized ? "work-panel-minimized" : `work-panel-open:${workPanelWidth}`,
    initialPosition: (bounds, size) => ({
      x: panelMinimized ? 18 : workPanelWidth + 40,
      y: bounds.height - size.height - 18,
    }),
  });
  const chart = compareChart(items, scale, includeDemand, hasOrigin);
  const lastComparison = useRef<{chart: typeof chart; items: typeof items} | null>(null);
  useLayoutEffect(() => {
    if (!frozen) lastComparison.current = {chart, items};
  }, [frozen, chart, items]);
  const displayed = frozen ? lastComparison.current : {chart, items};
  const visibleChart = displayed?.chart;
  const visibleItems = displayed?.items.filter(item => items.some(current => current.id === item.id)) ?? [];
  const width = 680;
  const height = 240;
  const padLeft = 44;
  const padRight = 44;
  const padTop = 12;
  const padBottom = 44;
  const span = Math.max((visibleChart?.labels.length ?? 0) - 1, 1);
  const inner = height - padTop - padBottom;
  const xAt = (index: number) => padLeft + (index * (width - padLeft - padRight)) / span;
  const yAt = (value: number) => height - padBottom - value * inner;

  return (
    <section
      ref={panelRef}
      className={["compare-panel", panel.dragging ? "panel-dragging" : "", panel.resizing ? "panel-resizing" : ""].filter(Boolean).join(" ")}
      style={{ ...panel.style, zIndex }}
      onPointerDownCapture={onBringToFront}
      onFocusCapture={onBringToFront}
      onWheel={(event) => event.stopPropagation()}
    >
      <div className="scheme-card-head panel-drag-handle" {...panel.dragHandleProps}>
        <strong>方案对比</strong>
        <button type="button" className="drawer-close" onClick={onClear}>清空</button>
      </div>
      <div className="compare-panel-body">
        <p className="hud-note">每条线是一个方案。各项都是越小越好，线越低越优。纵轴按这次全部帕累托方案固定，再加入一条线不会改动已经画出的线。</p>
        {frozen && <p className="hud-note" role="status">方案待重评或重评中，暂显示修改前的对比结果，完成后更新。</p>}
        {!visibleChart && <p className="hud-note">暂无可显示的修改前对比结果。</p>}
        {visibleChart && (visibleItems.length < 2 ? <p className="hud-note">再加入一个方案，折线才会叠在一起。</p> : (
          <svg
            className="compare-chart"
            viewBox={"0 0 " + width + " " + height}
            preserveAspectRatio="xMidYMid meet"
            role="img"
            aria-label="方案目标折线对比"
          >
            {visibleChart.labels.map((label, index) => (
              <g key={label}>
                <line x1={xAt(index)} y1={padTop} x2={xAt(index)} y2={height - padBottom} stroke="currentColor" opacity="0.28" />
                <text x={xAt(index)} y={height - 14} textAnchor="middle" fill="currentColor" fontSize="22">{label}</text>
              </g>
            ))}
            {visibleChart.series.filter(series => visibleItems.some(item => item.id === series.id)).map((series, seriesIndex) => {
              const points = series.values.flatMap((value, index) => (
                value === null ? [] : [xAt(index) + "," + yAt(value)]
              ));
              const color = siteCompareColor(seriesIndex);
              return <polyline key={series.id} points={points.join(" ")} fill="none" stroke={color} strokeWidth="2.5" />;
            })}
          </svg>
        ))}
        <div className="compare-legend">
          {visibleItems.map((item, index) => (
            <span key={item.id}><i style={{ background: siteCompareColor(index) }} />{item.name}</span>
          ))}
        </div>
      </div>
      <button
        type="button"
        className="panel-resize"
        aria-label="调整方案对比面板大小"
        title="调整大小"
        {...panel.resizeHandleProps}
      />
    </section>
  );
}
function derivedLabel(edit: SiteEdit<ParetoChoice>, pose: ParetoChoice): string {
  if (!pose.derivedFrom) return "";
  const index = edit.poses.findIndex((item) => item.id === pose.derivedFrom);
  return index < 0 ? " · 局部优化" : ` · 由方案 ${index + 1} 局部优化`;
}

function localRing(points: readonly LocalPoint[]): [number, number][] {
  return points.map(({ x, y }) => [x, y]);
}

function matchedDemRange(
  info: SceneLayerInfo | null,
  sceneId: string | undefined,
): { min: number; max: number } | null {
  if (!info || !sceneId || info.scene_id !== sceneId || !info.dem.available) return null;
  const min = info.dem.min_elevation_m;
  const max = info.dem.max_elevation_m;
  if (typeof min !== "number" || typeof max !== "number" || !Number.isFinite(min) || !Number.isFinite(max)) return null;
  return { min, max };
}

function formatSceneElevation(value: number): string {
  const text = value.toFixed(1);
  return text.endsWith(".0") ? text.slice(0, -2) : text;
}

function ElevationLimit({
  edit,
  range,
  onToggle,
  onDraft,
  onFlush,
}: {
  edit: { elevationEnabled: boolean; elevationDraft: string };
  range: { min: number; max: number } | null;
  onToggle: (enabled: boolean, draft: string) => void;
  onDraft: (draft: string) => void;
  onFlush: (draft?: string) => void;
}) {
  const ends = range ? elevationSliderEnds(range.min, range.max) : null;
  const singleElevation = range !== null && range.min === range.max;
  const typed = Number(edit.elevationDraft.trim());
  const finite = edit.elevationDraft.trim() !== "" && Number.isFinite(typed) ? typed : null;
  const sliderValue = ends ? Math.min(ends.max, Math.max(ends.min, finite ?? ends.max)) : 0;
  const hint = elevationLimitNote(edit.elevationEnabled, edit.elevationDraft, range);
  return (
    <section className="site-elevation">
      <label className="hud-check">
        <input
          type="checkbox"
          checked={edit.elevationEnabled}
          onChange={(event) => {
            const enabled = event.target.checked;
            let draft = edit.elevationDraft;
            if (!enabled && range) draft = defaultMaxElevationDraft(range.max);
            if (enabled && finite === null && range) draft = defaultMaxElevationDraft(range.max);
            onToggle(enabled, draft);
          }}
        />
        启用最高海拔限制
      </label>
      {edit.elevationEnabled && <>
      {range ? (
        <p className="site-elevation-span">
          场景海拔范围
          <b>{singleElevation ? `${formatSceneElevation(range.min)} m` : `${formatSceneElevation(range.min)} – ${formatSceneElevation(range.max)} m`}</b>
        </p>
      ) : (
        <p className="hud-note">当前场景暂无可用 DEM 高程范围</p>
      )}
      <label className="site-elevation-value">最高允许海拔
        <span>
          <input
            className="site-elevation-input"
            inputMode="decimal"
            aria-label="最高允许海拔"
            disabled={!edit.elevationEnabled}
            value={edit.elevationDraft}
            onChange={(event) => onDraft(event.target.value)}
            onBlur={(event) => onFlush(event.currentTarget.value)}
          />
          m
        </span>
      </label>
      <div className="site-elevation-slider">
        <span>{ends ? `${ends.min} m` : "—"}</span>
        <input
          type="range"
          aria-label="最高允许海拔滑块"
          min={ends?.min ?? 0}
          max={ends?.max ?? 0}
          step={1}
          disabled={!edit.elevationEnabled || !ends || ends.flat || singleElevation}
          value={sliderValue}
          onChange={(event) => onDraft(event.target.value)}
          onPointerUp={(event) => onFlush(event.currentTarget.value)}
          onKeyUp={(event) => onFlush(event.currentTarget.value)}
        />
        <span>{ends ? `${ends.max} m` : "—"}</span>
      </div>
      {hint && <p className="hud-note">{hint}</p>}
      </>}
    </section>
  );
}

function agentMapPreview(
  edit: SiteEdit<ParetoChoice>,
  ops: readonly EditOp[] | null,
  layers: WorkspaceLayerState,
) {
  if (!ops) return emptyAgentPreview;
  try {
    const applied = applyOps(edit, ops, layers);
    const geometry = proposalPreview(edit, applied.edit);
    const refined = applied.refine ? applied.edit.poses.find((pose) => pose.id === applied.refine?.poseId) : undefined;
    const square = refined && applied.refine
      ? [new ExclusionZone("refine", refineSquare(refined, applied.refine.halfWidthM).map(([x, y]) => ({ x, y })), "feasible")]
      : [];
    return {
      zones: [...geometry.regions.map((region) => new ExclusionZone(region.id, region.ring, region.kind)), ...square],
      footprints: BuildingFootprint.layer(
        geometry.poses,
        { widthM: applied.edit.widthM, heightM: applied.edit.heightM },
        -1,
      ),
      origin: geometry.origin,
    };
  } catch {
    return emptyAgentPreview;
  }
}

const idleCommands: MapCommands = {
  drawing: false,
  pan: () => undefined,
  draw: () => undefined,
  focus: () => undefined,
  closeDraft: () => undefined,
  cancelDraft: () => undefined,
  undoPoint: () => undefined,
  previous: () => undefined,
  next: () => undefined,
  optimize: () => undefined,
};

function formatAzimuthDegrees(theta: number, point: LocalPoint): string {
  return widthAzimuthDeg(theta, point).toFixed(1);
}
