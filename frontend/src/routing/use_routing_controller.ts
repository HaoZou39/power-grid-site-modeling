import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiRequestError, cancelJob, createJob, deleteRoutingEdit, fetchRoutingArtifactText, getComputeInventory, getExperiment, getExperiments, getPlugins, isPowerLineSourceChanged, resolveRoutingParameters } from "../api";
import type { ExperimentRecord, SceneRecord } from "../api";
import { shouldPoll } from "../run_status";
import { useBuildingClusters } from "./use_building_clusters";
import type { BuildingClusterPin } from "./building_cluster_types";
import { usePowerLines } from "../map/use_power_lines";
import { useJobPolling } from "../use_job_polling";
import { SolutionGeneration } from "../map/solution_generation";
import { canonicalFrameId, type LocalPoint, type SiteFrame } from "../map/site_frame";
import { PRICING_LABELS, RoutingEdit, commitExistingLine, workerAlgorithmDefaults, nextExistingLineId, routingRunCheck } from "./routing_edit";
import type { ComputeInventory, SavedRoutingRegion } from "./routing_edit";
import { rectangleCorners } from "../map/site_edit";
import { acceptsMapShortcut } from "../map/map_shortcuts";
import { routingBox, routingLoop, routingRectangle, routingRegionKind, routingSketchPending, routingStroke } from "./routing_interaction";
import type { RoutingTool } from "./routing_interaction";
import { readRoutingExperiment } from "./routing_experiment";
import type { FilterSnapshot } from "../results/filter_snapshot";
import type { FilterCaseSource } from "../results/use_filter_case_source";
import type { RoutingBundle, RoutingSolution, TowerType } from "./routing_result";
import { retainedRoutingChoices, routingOutcomeNotice, routingRouteNumbers, sameEvaluationValue } from "./routing_result";
import { DEFAULT_ROUTING_MODE, mergePortfolioEdits, readRoutingPortfolio, routingModeContent, routingFileRoutes, routingBatchReviewRoutes } from "./routing_portfolio";
import type { RoutingDisplayMode, RoutingPortfolio } from "./routing_portfolio";
import type { RoutingCorridorView, RoutingInspection, RoutingMapState } from "./routing_layer";
import { routingExperimentName } from "../experiment_name";
import defaultConfig from "../../../config/default_config.json";
import { AdjustmentBook, routeSide } from "../results/adjustment_round";
import { addTower, deleteTower, moveTower, restoreInitialGeometry, setTowerType } from "./routing_manual_edit";
import { regionId, type SceneRegions } from "../map/scene_regions";
import type { RequestRegionRemoval } from "../map/scene_region_controls";
import { useRouteFavorites } from "./use_route_favorites";
import { FAVORITE_ROUTE_PREFIX } from "./route_favorites";

import { refreshConstraintStatus, reportGeometryId, mergeRouteReports, routeGeometryKey } from "./routing_review";
import { pruneCorridorMembers, type CorridorSnapshot } from "./corridor_groups";
import { dropRouteReview, rememberRouteReviews, routeMetricsPending, routingCandidateRecord } from "./routing_result";
import { changedFavoriteLines, routingEvaluation, type RoutingEvaluation } from "./routing_evaluation";
import { clearRoutingRecovery, missingRoutingJob, rememberCompletedRouting, rememberRoutingJob, routingExperimentKey, routingExperimentMatches, routingJobKey } from "./routing_recovery";

type PickingMode = RoutingTool | null;

export interface RoutingWorkspaceProps {
  sceneRevision?: string;
  active: boolean; scene: SceneRecord | null; scenes: SceneRecord[]; frame: SiteFrame | null;
  onSceneChange: (id: string) => void; onFocus: () => void;
  onBusy: (busy: boolean) => void;
  onDisplayedRoutesChange: (ids: string[]) => void;
  onCorridorViewChange: (view: RoutingCorridorView | null) => void;
  onFilterSourceChange?: (source: FilterCaseSource | null) => void;
  onBeginPick: () => void;
  sceneRegions: SceneRegions;
  requestRegionRemoval: RequestRegionRemoval;
  landuseBlocked: boolean;
  beforeStart?: () => Promise<void>;
  landuseStartBlocked?: boolean;
  externalBusy: boolean;
  sceneVersion?: { frame_id?: string | null; scene_revision?: string } | null;
}

import { useSceneEngineering } from "./use_scene_engineering";
import { currentTerrain, sceneVoltage, terrainMethodChanged, type Voltage, type IcingPeriod } from "./routing_engineering";

export function useRoutingController({ active, scene, sceneRevision, sceneVersion, frame, onBusy, onBeginPick, sceneRegions, requestRegionRemoval, landuseBlocked, landuseStartBlocked: landusePublishBlocked = false, beforeStart, externalBusy }: RoutingWorkspaceProps) {
  const engineering = useSceneEngineering(active && scene?.ready ? scene.id : null);
  const [storedEdit, setEdit] = useState(new RoutingEdit());
  const experimentIdRef = useRef<string | null>(null);
  const routeFavorites = useRouteFavorites(scene?.id, frame, experimentIdRef);
  const { routing: savedRegions, manualRouting, outside: outsideRegions } = sceneRegions.snapshot();
  const regionProblem = sceneRegions.blocked("routing");
  const edit = useMemo(() => storedEdit.copy({ regions: manualRouting, existingLines: [
    ...storedEdit.existingLines.filter(line => !line.id.startsWith(FAVORITE_ROUTE_PREFIX)), ...routeFavorites.lines,
  ] }), [storedEdit, manualRouting, routeFavorites.lines]);
  const reach = Math.max(Number(edit.values.tower_radius_m) || 0, Number(edit.values.parallel_line_clearance_m || defaultConfig.routing_constraints.parallel_line_clearance_m) || 0,
    Number(edit.existingLineBuffer || defaultConfig.routing.existing_line_crossing_buffer_m) || 0, 0);
  const sharedPower = usePowerLines(scene?.ready ? scene.id : null, scene?.frame?.frame_id, Number.isFinite(reach) ? reach : 0);
  const refreshPower = sharedPower.refresh;
  const [computeInventory, setComputeInventory] = useState<ComputeInventory | null>(null);
  const [pick, setPick] = useState<PickingMode>(null);
  const [draft, setDraft] = useState<LocalPoint[]>([]);
  const [cursor, setCursor] = useState<LocalPoint | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [reviewJobId, setReviewJobId] = useState<string | null>(null);
  const [reviewing, setReviewing] = useState(false);
  const [savedReviewJobId, setSavedReviewJobId] = useState<string | null>(null);
  const [trustedReviews, setTrustedReviews] = useState<{ jobId: string; routeIds: string[] }[]>([]);
  const [starting, setStarting] = useState(false);
  const submitting = useRef<number | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [history, setHistory] = useState<ExperimentRecord[]>([]);
  const [bundle, setBundle] = useState<RoutingBundle | null>(null);
  const [resultTask, setResultTask] = useState<Record<string, unknown> | null>(null);
  useEffect(() => {
    const terrain = engineering.settings?.terrain;
    if (terrain && !resultTask) setEdit(current => currentTerrain(current, terrain));
  }, [engineering.settings?.terrain, resultTask]);
  const [resultSummary, setResultSummary] = useState<Record<string, unknown> | null>(null);
  const [referenceIndex, setReferenceIndex] = useState<number | null>(0);
  const archivedEvaluation = useRef<RoutingEvaluation | null>(null);
  const reviewedGeometry = useRef(new Map<string, RoutingEvaluation | null>());
  const historicalClusters = resultTask && resultTask.scene_name === scene?.id
    ? resultTask.building_cluster_zones as BuildingClusterPin | null ?? null : undefined;
  const [focus, setFocus] = useState<{ scene: SceneRegions; points: LocalPoint[]; token: number } | null>(null);
  const regionFocusToken = useRef(0);
  const locateRegion = useCallback((points: LocalPoint[]) => {
    regionFocusToken.current += 1;
    setFocus({ scene: sceneRegions, points, token: regionFocusToken.current });
  }, [sceneRegions]);
  const clusters = useBuildingClusters(sceneRegions, locateRegion, active && scene?.ready ? scene.id : null, sceneRevision ?? scene?.frame?.scene_revision);
  const sharedContextStale = Boolean(resultTask && clusters.data && historicalClusters?.digest !== clusters.data.pin?.digest)
    || Boolean(resultTask && sharedPower.layer &&
      !sameEvaluationValue(resultTask.shared_power_lines, sharedPower.layer.pin));
  const [loadedExperimentId, setLoadedExperimentId] = useState<string | null>(null);
  experimentIdRef.current = loadedExperimentId;
  const [editRevision, setEditRevision] = useState(0);
  const editRevisionRef = useRef(0);
  const reviewWait = useRef<((ok: boolean) => void) | null>(null);
  const settleReviewWait = useCallback((ok: boolean) => {
    const done = reviewWait.current;
    reviewWait.current = null;
    done?.(ok);
  }, []);
  const workspaceEpoch = useRef(0);
  const [resultRead, setResultRead] = useState<"idle" | "loading" | "ready" | "failed">("idle");
  const [filterSnapshot, setFilterSnapshot] = useState<FilterSnapshot | null>(null);
  const [resultLoad, setResultLoad] = useState(0);
  const [regionVisibility, setRegionVisibility] = useState({ no_tower: true, no_cross: true });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [towerEditRouteId, setTowerEditRouteId] = useState<string | null>(null);
  const [addingTowerRouteId, setAddingTowerRouteId] = useState<string | null>(null);
  const [deletingTowerRouteId, setDeletingTowerRouteId] = useState<string | null>(null);
  const [inspection, setInspection] = useState<RoutingInspection | null>(null);
  const [inspectionToken, setInspectionToken] = useState(0);
  const [compared, setCompared] = useState<string[]>([]);
  const [portfolio, setPortfolio] = useState<RoutingPortfolio | null>(null);
  const [displayMode, setDisplayMode] = useState<RoutingDisplayMode>(DEFAULT_ROUTING_MODE);
  const [paretoPage, setParetoPage] = useState(0);
  const [routeQuery, setRouteQuery] = useState("");
  const landuseStartBlocked = landusePublishBlocked || (landuseBlocked && !beforeStart);
  const sourceReady = active && !regionProblem && !clusters.blocked && !sharedPower.blocked && routeFavorites.ready && !routeFavorites.saving;
  const liveTask = useMemo(() => {
    if (!sourceReady || !scene || !frame) return null;
    try { return { ...(edit.voltage ? {icing_map_version: defaultConfig.routing_engineering.icing_map_version, icing_thresholds_m: defaultConfig.routing_engineering.icing_thresholds_m} : {}),
      ...edit.task(scene.id, "reevaluation", frame), building_cluster_zones: clusters.data?.pin ?? null,
      shared_power_lines: sharedPower.layer?.pin ?? null }; } catch { return null; }
  }, [sourceReady, edit, scene, frame, clusters.data?.pin, sharedPower.layer?.pin]);
  const liveEvaluation = useMemo(() => routingEvaluation(liveTask, sceneVersion), [liveTask, sceneVersion?.scene_revision, sceneVersion?.frame_id]);
  const liveEvaluationRef = useRef(liveEvaluation);
  liveEvaluationRef.current = liveEvaluation;
  // 与服务端一致：只有已作为既有线路的收藏才会在评价自己的线路时被排除。
  const ownFavorites = useMemo(() => new Map(routeFavorites.favorites.flatMap(item =>
    loadedExperimentId && item.as_existing_line && item.experiment_id === loadedExperimentId && item.route_id ? [[item.route_id, FAVORITE_ROUTE_PREFIX + item.id] as const] : [])),
    [routeFavorites.favorites, loadedExperimentId]);
  const defaults = useRef<Parameters<RoutingEdit["defaults"]>[0] | null>(null);
  const generation = useRef(new SolutionGeneration());
  const reviewGeneration = useRef(new SolutionGeneration());
  const routesRef = useRef<RoutingBundle["routes"]>([]);
  const towerBaseline = useRef<string | null>(null);
  const reviewRequest = useRef<{ keys: Record<string, string>; task: Record<string, unknown>; token: number; catalog: RoutingBundle["routes"] } | null>(null);
  const historyGeneration = useRef(new SolutionGeneration());
  const importedJob = useRef<string | null>(null);
  const readingJob = useRef<string | null>(null);
  const liveJob = useRef<string | null>(null);
  const skipExperimentRestore = useRef(false);
  const boxAnchor = useRef<LocalPoint | null>(null);
  const { job, error: pollError, missing } = useJobPolling(jobId);
  const { job: reviewJob, error: reviewPollError, missing: reviewMissing } = useJobPolling(reviewJobId);
  const routingBusy = starting || reviewing || (!!jobId && (!job || shouldPoll(job.status))) || (!!reviewJobId && (!reviewJob || shouldPoll(reviewJob.status)));
  const busy = externalBusy || routingBusy;
  const endpointsLocked = (bundle?.routes.length ?? 0) > 0;
  const clearRoutesDisabled = routingBusy || (!endpointsLocked && !bundle?.references?.length);
  useEffect(() => { onBusy(routingBusy); }, [routingBusy, onBusy]);
  useEffect(() => {
    if (!job || job.job_id !== jobId || job.plugin_id !== "routing.nsga2" || job.config.scene_name !== scene?.id
      || !shouldPoll(job.status) || liveJob.current === jobId) return;
    liveJob.current = job.job_id;
    try {
      const restored = RoutingEdit.fromTask(job.config);
      setEdit(defaults.current ? restored.defaults(defaults.current) : restored);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "无法恢复选线任务的输入。");
    }
  }, [job, jobId, scene?.id]);
  useEffect(() => {
    if (!missing || !scene || !jobId) return;
    const key = routingJobKey(scene.id);
    const observedLive = liveJob.current === jobId;
    if (sessionStorage.getItem(key) !== jobId && !observedLive) return;
    sessionStorage.removeItem(key);
    const decision = missingRoutingJob(observedLive);
    liveJob.current = null;
    if (decision.message) skipExperimentRestore.current = true;
    setJobId(null);
    if (decision.message) setError(decision.message);
  }, [missing, jobId, scene?.id]);
  useEffect(() => {
    if (!reviewMissing || !reviewJobId) return;
    settleReviewWait(false);
    reviewGeneration.current.advance();
    reviewRequest.current = null;
    setReviewing(false);
    setReviewJobId(null);
    setNotice("评价任务已中断，可重试。");
  }, [reviewMissing, reviewJobId, settleReviewWait]);

  useEffect(() => {
    let stopped = false;
    void Promise.all([getPlugins(), getComputeInventory()]).then(([catalog, inventory]) => {
      const schema = catalog.items.find((item) => item.id === "routing.nsga2")?.config_schema;
      if (!schema) throw new Error("后端尚未提供选线插件，请更新后端。");
      const properties = { ...(schema.properties ?? {}), existing_line_crossing_buffer_m: {
        ...(schema.properties?.existing_line_crossing_buffer_m ?? {}),
        default: defaultConfig.routing.existing_line_crossing_buffer_m } };
      const algorithmSchema = schema.properties?.algorithm;
      const resolved = { ...schema, properties: { ...properties, algorithm: { ...algorithmSchema,
        default: workerAlgorithmDefaults(algorithmSchema?.default as Record<string, unknown>, inventory) } } };
      if (!stopped) setComputeInventory(inventory);
      if (!stopped) { defaults.current = resolved; setEdit((current) => current.defaults(resolved)); }
    }).catch((reason) => { if (!stopped) setError(String(reason.message ?? reason)); });
    return () => { stopped = true; };
  }, []);

  useEffect(() => {
    generation.current.advance(); historyGeneration.current.advance(); reviewGeneration.current.advance(); settleReviewWait(false); importedJob.current = null; readingJob.current = null; liveJob.current = null; skipExperimentRestore.current = false; setResultRead("idle");
    setBundle(null); setFilterSnapshot(null); setResultTask(null); setResultSummary(null); setLoadedExperimentId(null); setRegionVisibility({ no_tower: true, no_cross: true }); setSelectedId(null); setTowerEditRouteId(null); setAddingTowerRouteId(null); setDeletingTowerRouteId(null); setInspection(null); setCompared([]); setPortfolio(null); setDisplayMode(DEFAULT_ROUTING_MODE); setParetoPage(0); setRouteQuery(""); setDraft([]); setCursor(null); setPick(null); setError(""); editRevisionRef.current = 0; setEditRevision(0); workspaceEpoch.current += 1;
    boxAnchor.current = null;
    submitting.current = null;
    setHistory([]); setNotice(""); setStarting(false); setReviewJobId(null); setReviewing(false); setSavedReviewJobId(null); setTrustedReviews([]); reviewRequest.current = null; towerBaseline.current = null;
    const next = new RoutingEdit(); setEdit(defaults.current ? next.defaults(defaults.current) : next);
    setJobId(scene ? sessionStorage.getItem(routingJobKey(scene.id)) : null);
  }, [scene?.id]);
  useEffect(() => () => {
    generation.current.advance();
    historyGeneration.current.advance();
    reviewGeneration.current.advance();
    settleReviewWait(false);
  }, [settleReviewWait]);

  const update = useCallback((next: RoutingEdit) => {
    const checkpointChanged = JSON.stringify(next.checkpoint ?? null) !== JSON.stringify(edit.checkpoint ?? null);
    if (endpointsLocked && (next.start.lng !== edit.start.lng || next.start.lat !== edit.start.lat
      || next.end.lng !== edit.end.lng || next.end.lat !== edit.end.lat || checkpointChanged)) {
      setError("当前线路已绑定起终点与卡口，请先清空线路后再修改。"); return;
    }
    setEdit(next); setError("");
    if (routingOutcomeNotice(resultSummary)) setNotice("");
  }, [edit, endpointsLocked, resultSummary]);
  function selectVoltage(value: Voltage) {
    try {
      const resolved = engineering.select(edit, value);
      const selected = resultTask && (resultTask.voltage_kv !== value || !resultTask.icing_cost_multipliers)
        ? currentTerrain(resolved, engineering.settings?.terrain) : resolved;
      if (resultTask?.voltage_kv === value && edit.voltage !== value) {
        const archived = RoutingEdit.fromTask(resultTask);
        update(selected.copy({icingSnapshot: archived.icingSnapshot, icingMultipliers: archived.icingMultipliers}));
      } else update(selected);
    }
    catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)); }
  }
  function selectPeriod(value: IcingPeriod | null) {
    engineering.setPeriod(value);
    if (engineering.voltage) update(edit.copy({icingPeriod: value}));
  }
  useEffect(() => {
    if (!engineering.settings || engineering.voltage || resultTask) return;
    selectVoltage(sceneVoltage(engineering.settings.selected_voltage_kv));
  }, [engineering.settings, engineering.voltage, engineering.period, resultTask, edit]);
  async function saveTerrain() {
    const scope = workspaceEpoch.current;
    try {
      await engineering.saveTerrain(edit);
      if (scope === workspaceEpoch.current) { setNotice("本场景山地判定已保存。"); setError(""); }
    } catch (reason) { if (scope === workspaceEpoch.current) setError(reason instanceof Error ? reason.message : String(reason)); }
  }
  async function saveProfile() {
    const scope = workspaceEpoch.current;
    try { await engineering.save(engineering.resolve(edit)); if (scope === workspaceEpoch.current) setNotice("已保存本场景工程参数。"); }
    catch (reason) { if (scope === workspaceEpoch.current) setError(reason instanceof Error ? reason.message : String(reason)); }
  }
  const onPick = useCallback((point: LocalPoint) => {
    if (!frame || busy) return;
    if (pick === "existing_line") {
      if (!frame.inside(point)) { setError("请在当前场景范围内绘制既有线路。"); return; }
      setDraft((current) => {
        const last = current.at(-1);
        if (last && last.x === point.x && last.y === point.y) return current;
        return [...current, point];
      });
      setCursor(null);
      setError("");
      return;
    }
    if (endpointsLocked) return;
    if (pick === "checkpoint-entry" || pick === "checkpoint-exit") {
      if (!frame.inside(point)) { setError("请在当前场景范围内点选。"); return; }
      update(edit.pickedCheckpoint(pick === "checkpoint-entry" ? "entry" : "exit", point, frame)); setPick(null);
      return;
    }
    if (pick !== "start" && pick !== "end") return;
    if (!frame.inside(point)) { setError("请在当前场景范围内点选。"); return; }
    update(edit.picked(pick, point, frame)); setPick(null);
  }, [frame, busy, endpointsLocked, pick, edit, update]);
  const onCursor = useCallback((point: LocalPoint) => {
    if (pick !== "existing_line") return;
    setCursor((current) => current && Math.hypot(current.x - point.x, current.y - point.y) < 1 ? current : point);
  }, [pick]);

  const onMoveEndpoint = useCallback((which: "start" | "end", point: LocalPoint) => {
    if (!frame || busy || endpointsLocked || pick !== "adjust-endpoints" || !frame.inside(point)) return;
    update(edit.picked(which, point, frame));
  }, [frame, busy, endpointsLocked, pick, edit, update]);

  const onPreviewStroke = useCallback((points: LocalPoint[]) => { setDraft(points); }, []);
  const onFinishStroke = useCallback((points: LocalPoint[]) => {
    if (pick === "existing_line") {
      if (!frame || busy) return;
      try {
        const line = commitExistingLine(draft, frame);
        update(edit.copy({ existingLines: [...edit.existingLines, { id: nextExistingLineId(edit.existingLines), points: line }] }));
        setDraft([]); setCursor(null); setNotice("既有线路已创建。");
      } catch (reason) { setNotice(""); setError(reason instanceof Error ? reason.message : String(reason)); }
      return;
    }
    const kind = routingRegionKind(pick);
    if (!kind || !routingLoop(pick) || busy) return;
    try {
      const ring = routingStroke(points);
      void sceneRegions.change([{ id: regionId(), kind, points: ring }], [], () => setNotice("场景区域已保存。"))
        .catch(reason => { if (sceneRegions.current) setError(reason.message); });
    } catch (reason) { setNotice(""); setError(reason instanceof Error ? reason.message : String(reason)); }
    setDraft([]);
  }, [pick, busy, edit, update, draft, frame, sceneRegions]);
  const onBoxClick = useCallback((point: LocalPoint) => {
    const kind = routingRegionKind(pick);
    if (!kind || !routingBox(pick) || !frame || busy) return;
    if (!frame.inside(point)) { setError("请在当前场景范围内绘制。"); return; }
    if (!boxAnchor.current) { boxAnchor.current = point; setDraft([point]); setNotice("已确定第一个角点，请单击对角点完成方框。"); return; }
    try {
      const ring = routingRectangle(boxAnchor.current, point);
      void sceneRegions.change([{ id: regionId(), kind, points: ring }], [], () => setNotice("场景区域已保存。"))
        .catch(reason => { if (sceneRegions.current) setError(reason.message); });
      boxAnchor.current = null; setDraft([]);
    } catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)); }
  }, [pick, frame, busy, sceneRegions]);
  const onBoxMove = useCallback((point: LocalPoint) => {
    if (!frame || !frame.inside(point) || !boxAnchor.current || !routingBox(pick)) return;
    const ring = rectangleCorners(boxAnchor.current, point);
    setDraft([...ring, ring[0]]);
  }, [frame, pick]);
  const removeRegion = useCallback((id: string, kind: SavedRoutingRegion["kind"]) => {
    const region = sceneRegions.snapshot().routing.find(item => item.id === id && item.kind === kind);
    if (busy || scene?.read_only || clusters.work || sceneRegions.snapshot().saving || !region) return;
    requestRegionRemoval(region, () => setNotice("已删除场景区域。"));
  }, [busy, scene?.read_only, clusters.work, sceneRegions, requestRegionRemoval]);

  const removeExistingLine = useCallback((id: string) => {
    if (busy || id.startsWith(FAVORITE_ROUTE_PREFIX)) return;
    const remaining = edit.existingLines.filter((line) => line.id !== id);
    if (remaining.length === edit.existingLines.length) return;
    update(edit.copy({ existingLines: remaining }));
    setNotice("已删除既有线路。");
  }, [busy, edit, update]);

  const published = useMemo(() => retainedRoutingChoices(bundle, resultSummary), [bundle, resultSummary]);

  const activePortfolio = portfolio?.status === "complete" ? portfolio : null;
  const modeView = useMemo(() => activePortfolio ? routingModeContent(activePortfolio, displayMode, {
    query: routeQuery, page: paretoPage, sort: null, pinnedIds: [...compared, ...(selectedId ? [selectedId] : [])],
  }) : null, [activePortfolio, displayMode, routeQuery, paretoPage, compared, selectedId]);
  const catalog = (displayMode === "filtered" ? activePortfolio?.refinedCatalog : undefined) ?? activePortfolio?.routes ?? published;
  routesRef.current = catalog;
  useEffect(() => {
    if (!active || !loadedExperimentId) return;
    const stamp = (rows: RoutingBundle["routes"]) => refreshConstraintStatus(rows, liveEvaluation, archivedEvaluation.current, reviewedGeometry.current, ownFavorites);
    setBundle(current => {
      if (!current) return current;
      const routes = stamp(current.routes);
      return routes === current.routes ? current : { ...current, routes };
    });
    setPortfolio(current => {
      if (!current) return current;
      const routes = stamp(current.routes), refinedCatalog = current.refinedCatalog && stamp(current.refinedCatalog);
      return routes === current.routes && refinedCatalog === current.refinedCatalog ? current : { ...current, routes, refinedCatalog };
    });
    setFilterSnapshot(current => {
      if (!current) return current;
      const previous = current.candidates.map(item => item.data as unknown as RoutingBundle["routes"][number]);
      const rows = stamp(previous);
      if (rows === previous) return current;
      return { ...current, candidates: current.candidates.map((item, i) => ({ ...item, ...routingCandidateRecord(rows[i], item.original_number) })) };
    });
  }, [active, liveEvaluation, resultLoad, loadedExperimentId, ownFavorites]);

  const routeNumbers = useMemo(() => routingRouteNumbers(catalog, filterSnapshot?.candidates), [catalog, filterSnapshot]);
  const fileRoutes = useMemo(() => routingFileRoutes(portfolio, bundle?.routes ?? []), [portfolio, bundle]);
  const batchReviewRoutes = useMemo(() => routingBatchReviewRoutes(portfolio, bundle?.routes ?? [], catalog), [portfolio, bundle, catalog]);
  const constraintsPending = batchReviewRoutes.some((route) => route.constraint_review_pending === true);
  const resultStale = constraintsPending || sharedContextStale;
  const saveCount = fileRoutes.length;
  const front = modeView?.mapRoutes ?? published;
  const selected = catalog.find((route) => route.id === selectedId) ?? null;
  const adjustmentBook = useMemo(() => new AdjustmentBook(), [scene?.id, loadedExperimentId, resultLoad]);
  function adjustmentSide(route: RoutingSolution) {
    if (!liveTask || typeof sceneVersion?.scene_revision !== "string") return null;
    const [stamped] = refreshConstraintStatus([route], liveEvaluation, archivedEvaluation.current, reviewedGeometry.current, ownFavorites);
    return routeSide(stamped, sceneVersion.scene_revision, liveTask, !landuseBlocked, ownFavorites.get(route.id));
  }
  const rememberAdjustment = useRef((_: RoutingSolution) => {});
  rememberAdjustment.current = route => {
    const before = adjustmentSide(route);
    if (before && loadedExperimentId) adjustmentBook.begin(JSON.stringify([loadedExperimentId, route.id]), before);
  };
  const selectRoute = useCallback((id: string, target: RoutingInspection = { kind: "route" }) => {
    if (towerEditRouteId) {
      if (id !== towerEditRouteId) return;
      setInspection(target);
      setInspectionToken((token) => token + 1);
      return;
    }
    setAddingTowerRouteId(null);
    setSelectedId(id);
    setInspection(target);
    setInspectionToken((token) => token + 1);
  }, [towerEditRouteId]);
  const replaceRoute = useCallback((route: RoutingBundle["routes"][number]) => {
    const previous = routesRef.current.find(row => row.id === route.id);
    if (previous) rememberAdjustment.current(previous);
    const replaceIn = (rows: RoutingBundle["routes"]) => rows.map((item) => item.id === route.id ? route : item);
    // Restoring starts a review in this event, before React renders the new geometry.
    routesRef.current = replaceIn(routesRef.current);
    if (!activePortfolio) setBundle((current) => current ? { ...current, routes: replaceIn(current.routes) } : current);
    else setPortfolio((current) => {
      if (!current) return current;
      if (displayMode === "filtered" && current.refinedCatalog) return { ...current, refinedCatalog: replaceIn(current.refinedCatalog) };
      return { ...current, routes: replaceIn(current.routes) };
    });
    setFilterSnapshot((current) => current ? {
      ...current,
      candidates: current.candidates.map((item) => item.id === route.id
        ? { ...item, ...routingCandidateRecord(route, item.original_number) } : item),
    } : current);
    setSavedReviewJobId(null);
    setTrustedReviews((current) => dropRouteReview(current, route.id));
    setNotice(activePortfolio && !activePortfolio.filteredRouteIds?.includes(route.id)
      ? "这条线路只在原始前沿中。可在本档另存筛选版，普通文件操作使用筛选方案清单。"
      : "塔位几何已修改，高程、跨越及工程指标待重新评价。");
  }, [activePortfolio, displayMode]);
  const onMoveTower = useCallback((routeId: string, pointIndex: number, point: LocalPoint) => {
    const route = catalog.find((item) => item.id === routeId);
    if (!busy && route && frame?.inside(point)) replaceRoute(moveTower(route, pointIndex, point));
  }, [busy, catalog, frame, replaceRoute]);
  const onAddTower = useCallback((routeId: string, point: LocalPoint) => {
    const route = catalog.find((item) => item.id === routeId);
    if (busy || !route || !frame?.inside(point)) return;
    const next = addTower(route, point);
    if (next === route) { setNotice("固定卡口档内不能加塔，请选择卡口以外的档段。"); return; }
    replaceRoute(next);
  }, [busy, catalog, frame, replaceRoute]);
  const onDeleteTower = useCallback((routeId: string, pointIndex: number) => {
    const route = catalog.find((item) => item.id === routeId);
    if (busy || !route || deletingTowerRouteId !== routeId) return;
    const next = deleteTower(route, pointIndex);
    if (next === route) return;
    replaceRoute(next);
    setInspection((current) => {
      if (current?.kind !== "tower" || current.pointIndex == null) return current;
      if (current.pointIndex === pointIndex) return { kind: "route" };
      return current.pointIndex > pointIndex ? { ...current, pointIndex: current.pointIndex - 1 } : current;
    });
  }, [busy, catalog, deletingTowerRouteId, replaceRoute]);
  const eraseRoute = useCallback((routeId: string) => {
    if (busy) return;
    const frameId = sceneVersion?.frame_id;
    if (!loadedExperimentId || !scene || typeof frameId !== "string" || !frameId) { setError("当前实验还不能保存删除。"); return; }
    const revision = editRevisionRef.current;
    void deleteRoutingEdit(loadedExperimentId, { route_id: routeId, expected_edit_revision: revision, scene_name: scene.id, frame_id: frameId }).then((result) => {
      editRevisionRef.current = result.workspace_revision;
      setEditRevision(result.workspace_revision);
      const withoutErased = (routes: RoutingBundle["routes"]) => routes
        .map((item, index) => item.number === undefined ? { ...item, number: index + 1 } : item).filter((item) => item.id !== routeId);
      setBundle((current) => current ? { ...current, edited: true, routes: withoutErased(current.routes) } : current);
      setPortfolio((current) => {
        if (!current) return current;
        const routes = withoutErased(current.routes);
        const filteredRouteIds = current.filteredRouteIds?.filter((id) => id !== routeId) ?? null;
        return { ...current, routes, refinedCatalog: current.refinedCatalog && withoutErased(current.refinedCatalog),
          filteredRouteIds, counts: { all: current.counts.all === null ? null : routes.length, filtered: filteredRouteIds?.length ?? null } };
      });
      setCompared((current) => current.filter((id) => id !== routeId));
      setFilterSnapshot((current) => {
        if (!current) return current;
        const remaining = current.candidates.filter((item) => item.id !== routeId);
        const grouping = current.context.corridor_grouping;
        const snapshot = grouping && typeof grouping === "object" && (grouping as CorridorSnapshot).version === 2
          && Array.isArray((grouping as CorridorSnapshot).groups) ? grouping as CorridorSnapshot : null;
        return { ...current, candidates: remaining, retained_ids: current.retained_ids.filter((id) => id !== routeId),
          context: snapshot ? { ...current.context, corridor_grouping: pruneCorridorMembers(snapshot, remaining.map((item) => item.id)) } : current.context };
      });
      if (selectedId === routeId) { setSelectedId(null); setInspection(null); }
      setTowerEditRouteId(null); setAddingTowerRouteId(null); setDeletingTowerRouteId(null); setNotice("线路已从当前结果中删除。");
    }).catch((reason) => setError(reason instanceof Error ? reason.message : "删除线路未能保存。"));
  }, [busy, selectedId, loadedExperimentId, scene, sceneVersion?.frame_id]);
  const deselectRoute = useCallback(() => {
    if (towerEditRouteId) return;
    setSelectedId(null);
    setInspection(null);
    setAddingTowerRouteId(null);
  }, [towerEditRouteId]);
  const routeFavoritesLive = useRef(routeFavorites);
  routeFavoritesLive.current = routeFavorites;
  const referenceStale = Boolean(bundle?.references?.length && (resultStale || landuseBlocked
    || changedFavoriteLines(archivedEvaluation.current, liveEvaluation)?.size !== 0));
  const reference = referenceStale || referenceIndex === null || routingBusy ? null : bundle?.references?.[referenceIndex];
  const layer = useMemo<RoutingMapState | null>(() => frame ? ({ active, reference, picking: pick !== null, mode: pick,
    start: edit.localPoint("start", frame), end: edit.localPoint("end", frame),
    checkpoint: edit.checkpoint ? { entry: edit.checkpointLocalPoint("entry", frame), exit: edit.checkpointLocalPoint("exit", frame) } : null,
    regions: manualRouting.map((region, index) => ({ ...region, index })).filter((region) => regionVisibility[region.kind]),
    existingLines: edit.existingLines, referenceFavorites: routeFavorites.references, cursor, draft,
    onSelectFavorite: (id: string) => {
      const favoriteId = id.slice(FAVORITE_ROUTE_PREFIX.length);
      const route = catalog.find((item) => routeFavorites.findFavorite(item)?.id === favoriteId);
      if (route) { routeFavorites.select(null); selectRoute(route.id); }
      else routeFavorites.select(favoriteId);
    },
    highriseClearance: Number(edit.highriseClearance) || 0,
    clusters: regionVisibility.no_tower || regionVisibility.no_cross ? clusters.overlay : clusters.overlay.filter(item => item.selectable), regionFocus: focus?.scene === sceneRegions ? focus : null, inspectedCluster: clusters.preview ? clusters.inspected : undefined,
    onCluster: clusters.preview && !busy && !clusters.work && !landuseBlocked ? clusters.toggle : undefined,
    routes: front, selectedId, compared,
    routeNumbers,
    towerRouteIds: undefined,
    towerEditRouteId, addingTowerRouteId, deletingTowerRouteId,
    towerRadius: Number(resultTask?.tower_radius_m ?? edit.values.tower_radius_m) || 0,
    onPick, onCursor, onPreviewStroke, onFinishStroke, onBoxClick, onBoxMove, onMoveEndpoint, onMoveTower, onAddTower, onDeleteTower, onEraseRoute: eraseRoute,
    onEraseRegion: removeRegion, onEraseExistingLine: removeExistingLine,
    onEraseFavoriteRoute: (lineId: string) => {
      const favorites = routeFavoritesLive.current;
      const id = lineId.startsWith(FAVORITE_ROUTE_PREFIX) ? lineId.slice(FAVORITE_ROUTE_PREFIX.length) : "";
      if (!id || favorites.saving) return;
      void favorites.remove(id);
    },
    onSelect: selectRoute, onDeselect: deselectRoute }) : null,
  [frame, active, reference, pick, edit, routeFavorites.references, manualRouting, catalog, regionVisibility, clusters.overlay, focus, sceneRegions, clusters.inspected, clusters.preview, clusters.work, clusters.toggle, busy, landuseBlocked, cursor, draft, front, routeNumbers, selectedId, compared, activePortfolio, resultTask, towerEditRouteId, addingTowerRouteId, deletingTowerRouteId, onPick, onCursor, onPreviewStroke, onFinishStroke, onBoxClick, onBoxMove, onMoveEndpoint, onMoveTower, onAddTower, onDeleteTower, eraseRoute, removeRegion, removeExistingLine, selectRoute, deselectRoute]);

  const loadExperiment = useCallback(async (record: ExperimentRecord) => {
    if (!scene) throw new Error("当前场景没有有效网格。");
    const token = generation.current.capture();
    const { bundle: parsed, task, edit: loaded, filterSnapshot: snapshot, editRevision: loadedRevision, edited } = await readRoutingExperiment(record, scene, fetchRoutingArtifactText);
    if (!generation.current.isCurrent(token)) return false;
    const [algorithm, loadedPortfolio] = await Promise.all([
      resolveRoutingParameters(loaded.algorithm),
      snapshot ? null : readRoutingPortfolio(record, scene, fetchRoutingArtifactText),
    ]);
    if (!generation.current.isCurrent(token)) return false;
    const migrated = loaded.copy({ algorithm, algorithmDefaults: algorithm });
    const restored = defaults.current ? migrated.defaults(defaults.current) : migrated;
    boxAnchor.current = null;
    towerBaseline.current = null;
    reviewRequest.current = null;
    reviewGeneration.current.advance();
    settleReviewWait(false);
    setPick(null); setDraft([]); setCursor(null);
    setTowerEditRouteId(null); setAddingTowerRouteId(null);
    setReviewJobId(null); setReviewing(false); setSavedReviewJobId(null); setTrustedReviews([]);
    const scope = snapshot?.scope as { display_mode?: RoutingDisplayMode; query?: string } | undefined;
    const mode = DEFAULT_ROUTING_MODE;
    setReferenceIndex(0);
    setBundle(parsed); setPortfolio(loadedPortfolio ? mergePortfolioEdits(loadedPortfolio, edited) : null); setDisplayMode(mode); setParetoPage(0);
    setRouteQuery(typeof scope?.query === "string" ? scope.query : "");
    // Remember the initial panel values when an old report predates typed tower prices.
    const restoredPricing = Object.fromEntries(Object.keys(PRICING_LABELS).map(key =>
      [key, Number(restored.values[key as keyof typeof PRICING_LABELS])]));
    archivedEvaluation.current = routingEvaluation({ ...restoredPricing, ...task }, parsed.data_version && { ...parsed.data_version,
      frame_id: canonicalFrameId(parsed.data_version.frame_id as string | undefined, scene.frame) });
    reviewedGeometry.current.clear();
    if (edited) {
      const contexts = new Map<string, RoutingEvaluation | null>();
      for (const row of Object.values(edited.routes)) {
        if (!row.report) continue;
        let context = null;
        if (row.scene_revision && edited.evaluation && edited.evaluation_hash && edited.evaluation_hash === row.evaluation_hash) {
          if (!contexts.has(row.scene_revision)) contexts.set(row.scene_revision, routingEvaluation({ ...restoredPricing, ...task, ...edited.evaluation },
            { frame_id: canonicalFrameId(edited.frame_id, scene.frame), scene_revision: row.scene_revision }));
          context = contexts.get(row.scene_revision) ?? null;
        }
        reviewedGeometry.current.set(reportGeometryId(row.report), context);
      }
    }
    editRevisionRef.current = loadedRevision;
    setEditRevision(loadedRevision);
    workspaceEpoch.current += 1;
    setResultTask({ ...task, algorithm }); setResultSummary(record.summary); setInspection(null); setCompared([]);
    setLoadedExperimentId(record.id);
    setResultRead("ready");
    setFilterSnapshot(snapshot);
    setResultLoad((value) => value + 1);
    setTowerEditRouteId(null); setAddingTowerRouteId(null);
    engineering.adopt(restored.voltage, restored.icingPeriod);
    setSelectedId(null);
    setEdit(restored);
    routeFavoritesLive.current.retry();
    refreshPower();
    setError("");
    const restoredNotice = snapshot
      ? `已恢复筛选案例：${snapshot.candidates.length} 个候选，保留 ${snapshot.retained_ids.length} 个。`
      : routingOutcomeNotice(record.summary);
    const current = sceneRegions.snapshot();
    const regionChanged = current.ready && ["no_tower", "no_cross"].some(kind => {
      const rings = (items: RoutingEdit["regions"]) => items.filter(r => r.kind === kind).map(r => r.points);
      return !sameEvaluationValue(rings(loaded.regions), rings(current.manualRouting));
    });
    setNotice(regionChanged ? [restoredNotice, "场景区域已变化，重新评价将使用当前场景区域。"].filter(Boolean).join(" ") : restoredNotice);
    return true;
  }, [scene?.id, scene?.frame, refreshPower, sceneRegions]);

  useEffect(() => {
    if (!scene?.frame || jobId || skipExperimentRestore.current) return;
    const experimentId = sessionStorage.getItem(routingExperimentKey(scene.id));
    if (!experimentId) return;
    const token = generation.current.capture();
    const sceneId = scene.id;
    void (async () => {
      try {
        const record = await getExperiment(experimentId);
        if (!generation.current.isCurrent(token) || skipExperimentRestore.current || sessionStorage.getItem(routingJobKey(sceneId))) return;
        if (sessionStorage.getItem(routingExperimentKey(sceneId)) !== experimentId) return;
        if (!routingExperimentMatches(record, sceneId, experimentId)) {
          if (sessionStorage.getItem(routingExperimentKey(sceneId)) === experimentId) sessionStorage.removeItem(routingExperimentKey(sceneId));
          return;
        }
        await loadExperiment(record);
      } catch (reason) {
        if (!generation.current.isCurrent(token)) return;
        if (reason instanceof ApiRequestError && (reason.status === 404 || reason.code === "experiment_not_found")) {
          if (sessionStorage.getItem(routingExperimentKey(sceneId)) === experimentId) sessionStorage.removeItem(routingExperimentKey(sceneId));
          return;
        }
        setError(reason instanceof Error ? reason.message : String(reason));
      }
    })();
  }, [scene?.id, scene?.frame, jobId, loadExperiment]);

  useEffect(() => {
    if (!job || job.job_id !== jobId || job.config.scene_name !== scene?.id || importedJob.current === job.job_id || readingJob.current === job.job_id) return;
    if (job.status === "succeeded") {
      const token = generation.current.capture();
      const experimentId = (job.result?.data as { experiment_id?: string } | undefined)?.experiment_id;
      if (!experimentId) {
        setResultRead("failed");
        setError("任务完成，但未返回实验 ID。");
        return;
      }
      readingJob.current = job.job_id;
      setResultRead("loading");
      setError("");
      void (async () => {
        try {
          let record: ExperimentRecord | null = null;
          for (let attempt = 0; attempt < 3; attempt += 1) {
            if (!generation.current.isCurrent(token)) return;
            try {
              record = await getExperiment(experimentId);
              break;
            } catch (reason) {
              const missing = reason instanceof ApiRequestError && reason.code === "experiment_not_found";
              if (!missing || attempt === 2) throw reason;
              await new Promise((resolve) => window.setTimeout(resolve, 1000));
            }
          }
          if (!record || !scene || !generation.current.isCurrent(token)) return;
          if (!routingExperimentMatches(record, scene.id, experimentId)) {
            setResultRead("failed");
            setError("任务完成，但实验不属于当前场景。");
            return;
          }
          const loaded = await loadExperiment(record);
          if (!generation.current.isCurrent(token) || !loaded) return;
          importedJob.current = job.job_id;
          rememberCompletedRouting(sessionStorage, scene.id, experimentId);
        } catch (reason) {
          if (!generation.current.isCurrent(token)) return;
          setResultRead("failed");
          setError(reason instanceof ApiRequestError && reason.code === "experiment_not_found"
            ? "任务完成，但尚未找到实验产物；可刷新页面重试读取。"
            : String(reason instanceof Error ? reason.message : reason));
        } finally {
          const ownsFlight = readingJob.current === job.job_id;
          if (ownsFlight) readingJob.current = null;
          if (ownsFlight && !generation.current.isCurrent(token)) setResultRead((current) => current === "loading" ? "idle" : current);
        }
      })();
    } else if (job.status === "failed") {
      setResultRead("idle");
      setNotice("");
      setError(String(job.error?.message ?? "选线任务失败"));
    }
  }, [job, jobId, scene?.id, loadExperiment]);

  function startBlockedReason(): string | null {
    if (!active || !scene?.ready || !frame) return "请先打开已就绪的选线场景。";
    if (scene.read_only) return "当前场景为只读，不能启动选线。";
    if (!engineering.settings || engineering.saving) return engineering.error || "正在读取或保存场景工程参数。";
    if (regionProblem) return regionProblem;
    if (busy || submitting.current !== null || resultRead === "loading") return "正在处理其他任务，请稍后再开始选线。";
    if (!routeFavorites.ready || routeFavorites.saving) return "请等待收藏线路加载或保存完成后再开始选线。";
    if (landuseStartBlocked) return "请先处理土地类型修改，再开始选线。";
    if (clusters.blocked) return clusters.error || (clusters.data?.needs_review ? "请先重新核对楼群禁跨区。" : "请等候楼群禁跨区状态刷新。");
    if (sharedPower.blocked) return sharedPower.error || "正在读取既有电力线，请稍候。";
    return routingRunCheck(edit.algorithm, computeInventory);
  }

  async function submitRouting(editInput = edit, voltage: Voltage | null = engineering.voltage, extra: Record<string, unknown> = {}): Promise<string> {
    const blocked = startBlockedReason();
    if (blocked || !scene || !frame) throw new Error(blocked ?? "选线场景尚未准备完成。");
    // A relaxation repeats the loaded source task, so the voltage chosen for the next run and the scene's saved profiles stay out of it.
    const relaxing = Boolean(extra.relaxation);
    const next = currentTerrain(relaxing ? editInput : engineering.resolve(editInput, voltage), engineering.settings?.terrain);
    const task = { ...next.copy({ regions: sceneRegions.snapshot().manualRouting }).searchTask(scene.id, `${routingExperimentName(scene.title, {
      lng: Number(next.start.lng), lat: Number(next.start.lat),
    }, { lng: Number(next.end.lng), lat: Number(next.end.lat) })}${relaxing ? "_relax" : ""}_${Date.now()}`, frame), ...extra };
    const token = generation.current.advance();
    submitting.current = token;
    skipExperimentRestore.current = true;
    setError(""); setNotice(""); setResultRead("idle"); setJobId(null); sessionStorage.removeItem(routingJobKey(scene.id));
    importedJob.current = null; readingJob.current = null;
    setStarting(true); setPick(null); setDraft([]); setCursor(null); setTowerEditRouteId(null); setAddingTowerRouteId(null); boxAnchor.current = null;
    try {
      if (beforeStart) { setNotice("正在保存土地类型修改…"); await beforeStart(); }
      if (!generation.current.isCurrent(token)) throw new Error("选线工作区已切换。");
      await sceneRegions.verify("routing");
      const currentReview = sceneRegions.snapshot().clusterState;
      if (!currentReview || currentReview.needs_review) throw new Error("场景建筑数据已变化，请先重新核对楼群禁区。");
      const buildingPin = currentReview.pin;
      if (!generation.current.isCurrent(token)) throw new Error("选线工作区已切换。");
      if (!relaxing) await engineering.save(next);
      if (!generation.current.isCurrent(token)) throw new Error("选线工作区已切换。");
      onBeginPick();
      const created = await createJob({ plugin_id: "routing.nsga2", config: { ...task, shared_power_lines: sharedPower.layer?.pin ?? null, building_cluster_zones: buildingPin } });
      if (!generation.current.isCurrent(token)) throw new Error("选线工作区已切换。");
      if (next !== edit) setEdit(next);
      if (!sameEvaluationValue(sharedPower.layer?.pin, created.config.shared_power_lines)) refreshPower();
      liveJob.current = created.job_id;
      setJobId(created.job_id);
      rememberRoutingJob(sessionStorage, scene.id, created.job_id);
      skipExperimentRestore.current = false;
      setNotice("选线已提交；运行期间接入点与约束固定。");
      return created.job_id;
    } catch (reason) {
      if (generation.current.isCurrent(token)) {
        if (reason instanceof ApiRequestError && reason.code === "building_clusters_changed") clusters.refresh();
        if (isPowerLineSourceChanged(reason)) sharedPower.refresh();
      }
      throw reason;
    } finally {
      if (submitting.current === token) { submitting.current = null; setStarting(false); }
    }
  }

  async function start() {
    const scope = workspaceEpoch.current;
    try { await submitRouting(); }
    catch (reason) {
      if (scope === workspaceEpoch.current) setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  const relaxationBlockedReason = !bundle?.references?.length || !loadedExperimentId ? "仅在没有工程可行线的结果上可用。"
    : edit.checkpoint ? "放宽探索暂不支持长线路卡口任务。" : startBlockedReason();
  async function startRelaxation() {
    const scope = workspaceEpoch.current;
    try {
      if (relaxationBlockedReason || !loadedExperimentId) throw new Error(relaxationBlockedReason ?? "缺少来源结果。");
      await submitRouting(edit, edit.voltage, { relaxation: { source_experiment_id: loadedExperimentId } });
    } catch (reason) {
      if (scope === workspaceEpoch.current) setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  async function refreshHistory() {
    const token = generation.current.capture();
    const historyToken = historyGeneration.current.advance();
    try {
      const records = await getExperiments(true);
      if (!generation.current.isCurrent(token) || !historyGeneration.current.isCurrent(historyToken)) return;
      setHistory(records.filter((item) => item.summary.problem_type === "routing" && item.summary.scene_name === scene?.id));
    } catch (reason) {
      if (generation.current.isCurrent(token) && historyGeneration.current.isCurrent(historyToken)) {
        setError(reason instanceof Error ? reason.message : String(reason));
      }
    }
  }

  function beginPick(next: PickingMode) {
    if (towerEditRouteId) return;
    if (endpointsLocked && (next === "start" || next === "end" || next === "checkpoint-entry" || next === "checkpoint-exit" || next === "adjust-endpoints")) {
      setError("当前线路已绑定起终点与卡口，请先清空线路后再修改。"); return;
    }
    if (next) onBeginPick();
    const kind = routingRegionKind(next);
    if (kind) setRegionVisibility((current) => ({ ...current, [kind]: true }));
    boxAnchor.current = null;
    setDraft([]); setCursor(null); setPick(next);
  }
  useEffect(() => {
    if (pick !== "existing_line") return;
    const onKey = (event: KeyboardEvent) => {
      if (!acceptsMapShortcut(event)) return;
      if (event.key === "Escape") { event.preventDefault(); setDraft([]); setCursor(null); setPick(null); setError(""); }
      if (event.key === "Enter") { event.preventDefault(); onFinishStroke([]); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [pick, onFinishStroke]);
  function clearRoutes() {
    if (busy) return;
    generation.current.advance();
    importedJob.current = null; readingJob.current = null; liveJob.current = null; skipExperimentRestore.current = true;
    if (scene) clearRoutingRecovery(sessionStorage, scene.id);
    setJobId(null); setResultRead("idle"); setError("");
    setBundle(null); setFilterSnapshot(null); setPortfolio(null); setResultTask(null); setResultSummary(null); setLoadedExperimentId(null); setSelectedId(null); setTowerEditRouteId(null); setAddingTowerRouteId(null); setDeletingTowerRouteId(null); setInspection(null); setCompared([]); editRevisionRef.current = 0; setEditRevision(0); workspaceEpoch.current += 1;
    setNotice("已清空当前线路，历史选线结果已保留。");
  }
  function toggleCompared(id: string) {
    const route = catalog.find((item) => item.id === id);
    if (!route) return;
    if (compared.includes(id)) { setCompared((current) => current.filter((value) => value !== id)); return; }
    if (routeMetricsPending(route) || !route.is_feasible) return;
    setCompared((current) => [...current, id]);
  }
  function changeDisplayMode(mode: RoutingDisplayMode) {
    if (towerEditRouteId) return;
    setDisplayMode(mode); setParetoPage(0);
  }
  function loadHistory(record: ExperimentRecord): Promise<boolean> {
    const token = generation.current.advance();
    setError("");
    return loadExperiment(record).then((loaded) => {
      if (loaded && scene) sessionStorage.removeItem(routingExperimentKey(scene.id));
      return loaded;
    }).catch((reason) => {
      if (!generation.current.isCurrent(token)) return false;
      const message = reason instanceof Error ? reason.message : String(reason);
      setError(message);
      throw reason instanceof Error ? reason : new Error(message);
    });
  }
  function writeRoutes(routes: RoutingBundle["routes"], version?: Record<string, unknown>, task?: Record<string, unknown>, objectiveNames?: string[]) {
    const byGeometry = new Map(routes.map((route) => [reportGeometryId(route), route]));
    const replace = (row: RoutingBundle["routes"][number]) => byGeometry.get(reportGeometryId(row)) ?? row;
    setBundle((current) => current ? { ...current, edited: true, ...(version ? { data_version: version } : {}), ...(objectiveNames ? { objective_names: objectiveNames, building_clearance_filter_m: task?.building_clearance_filter_m as number | null } : {}), routes: current.routes.map(replace) } : current);
    setPortfolio((current) => current ? { ...current, routes: current.routes.map(replace), refinedCatalog: current.refinedCatalog?.map(replace) } : current);
    setFilterSnapshot((current) => {
      if (!current) return current;
      return { ...current, ...(version ? { scene_version: version } : {}),
        context: task ? { ...current.context, task } : current.context,
        candidates: current.candidates.map((item) => {
          const route = byGeometry.get(reportGeometryId(item.data as unknown as RoutingBundle["routes"][number]));
          return route ? { ...item, ...routingCandidateRecord(route, item.original_number) } : item;
        }) };
    });
  }
  const forkEngineering = Boolean(resultTask && engineering.voltage && (
    resultTask.engineering_rules_version !== 1 || resultTask.voltage_kv !== engineering.voltage ||
    !resultTask.icing_cost_multipliers || (!engineering.legacyTerrainApi && !resultTask.terrain_options) ||
    terrainMethodChanged(resultTask.terrain_options, edit.terrainOptions)));
  async function reviewRoutes(routes: RoutingBundle["routes"]): Promise<boolean> {
    if (reviewWait.current) return new Promise((resolve) => {
      const previous = reviewWait.current;
      reviewWait.current = (ok) => { previous?.(ok); resolve(ok); };
    });
    if (!scene?.ready || scene.read_only || !frame || !bundle || reviewing || routingBusy) return false;
    if (!loadedExperimentId) { setError("当前结果还没有实验编号，评价不能保存。"); return false; }
    if (landuseBlocked) { setError("请先保存或放弃土地类型修改，再重新评价。"); return false; }
    if (!liveTask || !liveEvaluation) { setError(clusters.error || sharedPower.error || "请等待场景与工程约束加载完成。"); return false; }
    if (routingSketchPending(pick, draft.length, boxAnchor.current != null)) { setError("请先完成或取消当前绘制"); return false; }
    if (pick) beginPick(null);
    const revision = sceneVersion?.scene_revision;
    const frameId = sceneVersion?.frame_id;
    if (typeof revision !== "string" || !revision || typeof frameId !== "string" || !frameId) { setError("场景版本尚未加载，请稍后重试。"); return false; }
    const fork = forkEngineering;
    const numbered = (fork ? catalog : routes).map((route) => ({ ...route, number: routeNumbers[route.id] ?? route.number }));
    if (numbered.some((route) => typeof route.number !== "number")) { setError("线路显示编号无效，无法评价。"); return false; }
    const keys = Object.fromEntries(numbered.map((route) => [route.id, routeGeometryKey(route)]));
    const submittedCatalog = routesRef.current;
    const token = reviewGeneration.current.capture();
    const pending = new Promise<boolean>((resolve) => { reviewWait.current = resolve; });
    setReviewing(true); setError("");
    try {
      await sceneRegions.verify("routing");
      if (!reviewGeneration.current.isCurrent(token)) return false;
      const task = liveTask;
      if (fork) await engineering.save(engineering.resolve(edit));
      if (!reviewGeneration.current.isCurrent(token)) return false;
      const created = await createJob({ plugin_id: "routing.reevaluate_routes", config: { ...task, expected_revision: revision, expected_frame_id: frameId,
        ...(fork ? { fork_engineering_version: true, terrain_classification_mode: "dem_semantic_fusion" } : {}), source_experiment_id: loadedExperimentId, expected_edit_revision: editRevisionRef.current,
        routes: numbered.map((route) => ({ id: route.id, number: route.number, adjustment_point_ids: route.adjustment_point_ids, points: route.points.map(({ x, y, z, role, tower_type_override }) => ({ x, y, z, role, tower_type_override })) })) } });
      if (!reviewGeneration.current.isCurrent(token)) { void cancelJob(created.job_id); return false; }
      if (!sameEvaluationValue(task.shared_power_lines, created.config.shared_power_lines)) refreshPower();
      reviewRequest.current = { keys, task: { ...task, shared_power_lines: created.config.shared_power_lines }, token, catalog: submittedCatalog };
      setReviewJobId(created.job_id);
      setNotice(numbered.length === 1 ? "正在重新评价目标与约束…" : "正在重新评价已有线路…");
    } catch (reason) {
      if (!reviewGeneration.current.isCurrent(token)) return false;
      settleReviewWait(false);
      const message = reason instanceof Error ? reason.message : String(reason);
      if (reason instanceof ApiRequestError && reason.code === "building_clusters_changed") clusters.refresh();
      if (isPowerLineSourceChanged(reason)) sharedPower.refresh();
      writeRoutes(submittedCatalog.map((route) => keys[route.id] === routeGeometryKey(route) ? { ...route, evaluation_error: message, manual_edit_pending_evaluation: true } : route));
      setError(`重新评价失败：${message}`);
      return false;
    } finally { if (reviewGeneration.current.isCurrent(token)) setReviewing(false); }
    return pending;
  }
  function finishTowerEdit() {
    const id = towerEditRouteId;
    const baseline = towerBaseline.current;
    towerBaseline.current = null;
    setTowerEditRouteId(null); setAddingTowerRouteId(null); setDeletingTowerRouteId(null);
    if (!id || baseline == null) return;
    const route = routesRef.current.find((item) => item.id === id);
    if (!route || routeGeometryKey(route) === baseline || route.constraint_review_pending) return;
    void reviewRoutes([route]);
  }
  function beginTowerEdit(id: string) {
    if (towerEditRouteId === id) return;
    if (towerEditRouteId) finishTowerEdit();
    const route = routesRef.current.find((item) => item.id === id);
    if (!route) return;
    onBeginPick();
    towerBaseline.current = routeGeometryKey(route);
    boxAnchor.current = null;
    setDraft([]); setCursor(null); setPick(null);
    setTowerEditRouteId(id); setAddingTowerRouteId(null); setDeletingTowerRouteId(null);
  }
  useEffect(() => {
    const request = reviewRequest.current;
    if (!active || !sourceReady || !reviewJob || reviewJob.job_id !== reviewJobId || !request || shouldPoll(reviewJob.status)) return;
    reviewRequest.current = null;
    const settle = (ok: boolean) => {
      settleReviewWait(ok);
      setReviewJobId(null);
    };
    if (!reviewGeneration.current.isCurrent(request.token)) { settle(false); return; }
    if (reviewJob.status === "cancelled") { setNotice("已取消重评，线路仍待评价。"); settle(false); return; }
    if (reviewJob.status !== "succeeded") {
      const message = String(reviewJob.error?.message ?? "重新评价失败");
      writeRoutes(request.catalog.map((route) => request.keys[route.id] === routeGeometryKey(route) ? { ...route, evaluation_error: message, manual_edit_pending_evaluation: true } : route));
      setError(`重新评价失败：${message}`);
      settle(false);
      return;
    }
    const data = reviewJob.result?.data as { objective_names?: string[]; evaluation?: Record<string, unknown>; shared_power_layer?: unknown; routes?: RoutingBundle["routes"]; data_version?: Record<string, unknown>; workspace_revision?: number; synced_favorites?: { route_id: string; geometry_hash: string }[] } | undefined;
    if (reviewJob.config.fork_engineering_version) {
      const newId = (reviewJob.result?.data as Record<string, unknown> | undefined)?.experiment_id;
      if (typeof newId !== "string") { setError("重评结果缺少新案例编号。"); settle(false); return; }
      setReviewing(true);
      const scope = workspaceEpoch.current;
      void getExperiment(newId).then(record => {
        if (scope === workspaceEpoch.current) return loadExperiment(record);
      }).then(loaded => {
        if (loaded) { setNotice("已按新规则另存评价，原案例仍可打开。"); void refreshHistory(); }
      }).catch(reason => { if (scope === workspaceEpoch.current) setError(`新案例已保存，读取失败：${String(reason.message ?? reason)}`); })
        .finally(() => {
          if (reviewGeneration.current.isCurrent(request.token)) { setReviewing(false); settle(false); }
        });
      return;
    }
    const revision = data?.data_version?.scene_revision;
    if (!data?.routes || revision !== sceneVersion?.scene_revision) { setError("场景版本已变化，评价结果未采用。"); settle(false); return; }
    const evaluatedTask = { ...request.task, ...data.evaluation };
    const key = routingEvaluation(evaluatedTask, data.data_version);
    if (!key || changedFavoriteLines(key, liveEvaluation)?.size !== 0) { routeFavorites.retry(); setError("工程约束已变化，请重新评价。"); settle(false); return; }
    const geometries = new Set([...(bundle?.routes ?? []), ...(portfolio?.routes ?? []), ...(portfolio?.refinedCatalog ?? [])].map(reportGeometryId));
    const accepted = data.routes.filter(report => request.keys[report.id] === routeGeometryKey(report) && geometries.has(reportGeometryId(report)));
    if (!accepted.length) { settle(false); return; }
    for (const route of accepted) {
      const geometryId = reportGeometryId(route);
      reviewedGeometry.current.set(geometryId, key);
    }
    if (typeof data.workspace_revision === "number") { editRevisionRef.current = data.workspace_revision; setEditRevision(data.workspace_revision); }
    const updated = new Map(key.favorites);
    for (const favorite of data.synced_favorites ?? []) {
      const report = data.routes.find(route => route.id === favorite.route_id);
      if (!report) continue;
      routeFavorites.noteGeometry(favorite.route_id, favorite.geometry_hash, report.points);
      if (report.excluded_favorite_line_id) updated.set(report.excluded_favorite_line_id, report.points.map(point => [point.x, point.y]));
    }
    liveEvaluationRef.current = { ...key, favorites: updated };
    const merged = mergeRouteReports(request.catalog, accepted, request.keys).map((route) => ({ ...route, is_pareto: false, pareto_origin: "historical" as const }));
    const displayTask = { ...evaluatedTask, shared_power_layer: data.shared_power_layer };
    routesRef.current = merged;
    writeRoutes(merged, data.data_version, displayTask, data.objective_names);
    setResultTask(displayTask);
    setSavedReviewJobId(reviewJob.job_id);
    setTrustedReviews((current) => rememberRouteReviews(current, reviewJob.job_id, accepted.map(route => route.id)));
    const feasible = accepted.filter((route) => route.is_feasible).length;
    setNotice(accepted.length === 1 ? "目标与约束已重新评价" : `重新评价完成：${accepted.length}条线路，其中${feasible}条可行、${accepted.length - feasible}条不可行。`);
    if (feasible === 0) setNotice((current) => `${current} 当前没有可行线路，可继续调整或重新选线。`);
    settle(true);
  }, [active, sourceReady, reviewJob, reviewJobId, sceneVersion?.scene_revision, liveEvaluation]);
  async function changeTowerType(index: number, type: TowerType | null) {
    const route = routesRef.current.find(item => item.id === selectedId);
    if (!route || busy || reviewing || reviewWait.current || towerEditRouteId) return;
    const next = setTowerType(route, index, type);
    if (next === route) return;
    const before = routeMetricsPending(route) ? null : route.objectives.tower_investment_wan;
    replaceRoute(next);
    if (!await reviewRoutes([next])) return;
    const after = routesRef.current.find(item => item.id === route.id)?.objectives.tower_investment_wan;
    if (after != null && before != null) {
      const delta = Number((after - before).toFixed(8));
      setNotice(`第 ${index} 基塔已重评，整线投资预算 ${after} 万元（变化 ${delta > 0 ? "+" : ""}${delta} 万元）。`);
    }
  }

  async function restoreSelected() {
    const route = routesRef.current.find((item) => item.id === selectedId);
    if (!route || busy || reviewing || reviewJobId) return;
    if (!route.baseline_points || routeGeometryKey(route) === routeGeometryKey({ points: route.baseline_points })) return;
    const restored = restoreInitialGeometry(route);
    replaceRoute(restored);
    await reviewRoutes([{ ...restored, number: routeNumbers[restored.id] ?? restored.number }]);
  }
  async function ensureReviewed(routes: RoutingBundle["routes"]): Promise<RoutingBundle["routes"] | null> {
    if (!sourceReady || !liveEvaluation || landuseBlocked) return null;
    const epoch = workspaceEpoch.current;
    const experimentId = experimentIdRef.current;
    for (let guard = 0; guard < 4; guard += 1) {
      if (workspaceEpoch.current !== epoch || experimentIdRef.current !== experimentId) return null;
      const current = routes.flatMap((route) => {
        const latest = routesRef.current.find((item) => item.id === route.id);
        return latest ? [latest] : [];
      });
      if (current.length !== routes.length || current.some((row, i) => routeGeometryKey(row) !== routeGeometryKey(routes[i]))) return null;
      const checked = refreshConstraintStatus(current, liveEvaluationRef.current, archivedEvaluation.current, reviewedGeometry.current, ownFavorites);
      const pending = checked.filter((route) => route.manual_edit_pending_evaluation || route.constraint_review_pending || route.evaluation_error);
      if (!pending.length) return checked;
      const ok = await reviewRoutes(pending);
      if (!ok || workspaceEpoch.current !== epoch || experimentIdRef.current !== experimentId) return null;
    }
    return null;
  }

  function cancel() {
    const token = generation.current.capture();
    const activeJob = reviewJobId && reviewJob && shouldPoll(reviewJob.status) ? reviewJobId : jobId;
    if (activeJob) void cancelJob(activeJob).catch((reason) => {
      if (generation.current.isCurrent(token)) setError(reason instanceof Error ? reason.message : String(reason));
    });
  }

  const checkpointLineDistanceM = frame ? edit.lineDistanceM(frame) : null;
  const checkpointEligible = frame ? edit.checkpointEligible(frame) : false;
  return { engineering, forkEngineering, selectVoltage, selectPeriod, saveProfile, saveTerrain, historicalRules: resultTask && resultTask.engineering_rules_version !== 1, adjustmentBook, adjustmentSide, routeFavorites, favoriteParameters: bundle?.relaxation && resultTask?.relaxation && liveTask ? { ...liveTask, relaxation: resultTask.relaxation } : liveTask ?? resultTask, edit, checkpointLineDistanceM, checkpointEligible, savedRegions, locateRegion, outsideRegions, regionProblem, landuseStartBlocked, sharedPower, clusters, beginClusterReview: () => { beginPick(null); onBeginPick(); setAddingTowerRouteId(null); setTowerEditRouteId(null); }, computeInventory, pick, draft, busy, endpointsLocked, jobId, job, error: [jobId && !missing ? error || pollError : error, reviewJobId && !reviewMissing ? reviewPollError : ""].filter(Boolean).join(" "), notice, history,
    bundle, resultTask, resultSummary, resultStale, referenceStale, referenceIndex, setReferenceIndex, loadedExperimentId, resultRead, filterSnapshot, saveCount, fileRoutes, batchReviewRoutes, regionVisibility, setRegionVisibility, front, catalog, routeNumbers, selected, selectedId, compared, portfolio, displayMode, setDisplayMode: changeDisplayMode, paretoPage, setParetoPage, routeQuery, setRouteQuery: (value: string) => { setRouteQuery(value); setParetoPage(0); }, update, beginPick, removeRegion, removeExistingLine,
    toggleCompared, clearCompared: () => setCompared([]), selectRoute, deselectRoute, inspection, inspectionToken,
    closeInspection: () => { if (towerEditRouteId) return; setInspection(null); }, resultLoad, layer, start, startRelaxation, relaxationBlockedReason, submitRouting, startBlockedReason, cancel, refreshHistory, loadHistory, clearRoutes, clearRoutesDisabled,
    towerEditRouteId, addingTowerRouteId, deletingTowerRouteId, setTowerEditRouteId, setAddingTowerRouteId, setDeletingTowerRouteId, beginTowerEdit, finishTowerEdit, reviewRoutes, changeTowerType, restoreSelected, ensureReviewed, editRevision,
    reviewJob, reviewJobId, reviewing, savedReviewJobId, trustedReviews, constraintsPending,
    sketchPending: routingSketchPending(pick, draft.length, boxAnchor.current != null) };
}

export type RoutingController = ReturnType<typeof useRoutingController>;
