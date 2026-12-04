import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiRequestError, cancelJob, createJob, fetchArtifactText, getComputeInventory, getExperiment, getExperiments, getPlugins, resolveRoutingParameters } from "../api";
import type { ExperimentRecord, SceneRecord } from "../api";
import { shouldPoll } from "../run_status";
import { useJobPolling } from "../use_job_polling";
import { SolutionGeneration } from "../map/solution_generation";
import type { LocalPoint, SiteFrame } from "../map/site_frame";
import { RoutingEdit, commitExistingLine, defaultCpuThreads, nextExistingLineId, routingRunCheck } from "./routing_edit";
import type { ComputeInventory, RoutingRegion } from "./routing_edit";
import { rectangleCorners } from "../map/site_edit";
import { routingBox, routingLoop, routingRectangle, routingRegionKind, routingSketchPending, routingStroke } from "./routing_interaction";
import type { RoutingTool } from "./routing_interaction";
import { readRoutingExperiment } from "./routing_experiment";
import type { FilterSnapshot } from "../results/filter_snapshot";
import type { FilterCaseSource } from "../results/use_filter_case_source";
import type { RoutingBundle } from "./routing_result";
import { retainedRoutingChoices, routingEndpointNotice, routingRouteNumbers } from "./routing_result";
import { DEFAULT_ROUTING_MODE, ROUTING_MODES, readRoutingPortfolio, routingModeContent, routingFileRoutes } from "./routing_portfolio";
import type { RoutingDisplayMode, RoutingPortfolio } from "./routing_portfolio";
import type { RoutingCorridorView, RoutingInspection, RoutingMapState } from "./routing_layer";
import { routingExperimentName } from "../experiment_name";
import defaultConfig from "../../../config/default_config.json";
import { addTower, moveTower } from "./routing_manual_edit";
import { useRouteFavorites } from "./use_route_favorites";
import { FAVORITE_ROUTE_PREFIX } from "./route_favorites";

import { markConstraintReview, mergeRouteReports, routeGeometryKey, withPareto } from "./routing_review";
import { pruneCorridorMembers, type CorridorSnapshot } from "./corridor_groups";
import { dropRouteReview, rememberRouteReviews, routeMetricsPending, routingCandidateRecord, routingSaveNeedsReevaluation } from "./routing_result";
import { clearRoutingRecovery, missingRoutingJob, rememberCompletedRouting, rememberRoutingJob, routingExperimentKey, routingExperimentMatches, routingJobKey } from "./routing_recovery";

type PickingMode = RoutingTool | null;

export interface RoutingWorkspaceProps {
  active: boolean; scene: SceneRecord | null; scenes: SceneRecord[]; frame: SiteFrame | null;
  onSceneChange: (id: string) => void; onFocus: () => void;
  onLayer: (state: RoutingMapState | null) => void; onBusy: (busy: boolean) => void;
  onDisplayedRoutesChange: (ids: string[]) => void;
  onCorridorViewChange: (view: RoutingCorridorView | null) => void;
  onFilterSourceChange?: (source: FilterCaseSource | null) => void;
  onBeginPick: () => void;
  onRegionErased: () => void;
  landuseBlocked: boolean;
  beforeStart?: () => Promise<void>;
  landuseStartBlocked?: boolean;
  externalBusy: boolean;
  sceneVersion?: { frame_id?: string | null; scene_revision?: string } | null;
}

export function useRoutingController({ active, scene, frame, onLayer, onBusy, onBeginPick, onRegionErased, landuseBlocked, beforeStart, externalBusy, sceneVersion }: RoutingWorkspaceProps) {
  const [storedEdit, setEdit] = useState(new RoutingEdit());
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
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [history, setHistory] = useState<ExperimentRecord[]>([]);
  const [bundle, setBundle] = useState<RoutingBundle | null>(null);
  const [resultTask, setResultTask] = useState<Record<string, unknown> | null>(null);
  const [resultSummary, setResultSummary] = useState<Record<string, unknown> | null>(null);
  const [resultStale, setResultStale] = useState(false);
  const favoritesChanged = useCallback(() => setResultStale(true), []);
  const routeFavorites = useRouteFavorites(scene?.id, frame, favoritesChanged);
  const edit = useMemo(() => storedEdit.copy({ existingLines: [
    ...storedEdit.existingLines.filter((line) => !line.id.startsWith(FAVORITE_ROUTE_PREFIX)), ...routeFavorites.lines,
  ] }), [storedEdit, routeFavorites.lines]);
  useEffect(() => {
    if (!resultTask || !routeFavorites.ready) return;
    const saved = (resultTask.existing_power_lines ?? []) as { id: string; points: number[][] }[];
    const previous = saved.filter((line) => line.id.startsWith(FAVORITE_ROUTE_PREFIX));
    const current = routeFavorites.local;
    if (previous.length !== current.length || current.some((line) => {
      const old = previous.find((item) => item.id === line.id);
      return !old || old.points.length !== line.points.length || line.points.some((point, index) =>
        Math.abs(point.x - old.points[index][0]) > 1e-6 || Math.abs(point.y - old.points[index][1]) > 1e-6);
    })) {
      setResultStale(true);
      reviewGeneration.current.advance(); setSavedReviewJobId(null); setTrustedReviews([]);
      writeRoutes(markConstraintReview(routesRef.current, true));
    }
  }, [resultTask, routeFavorites.ready, routeFavorites.local]);
  const [loadedExperimentId, setLoadedExperimentId] = useState<string | null>(null);
  const [resultRead, setResultRead] = useState<"idle" | "loading" | "ready" | "failed">("idle");
  const [filterSnapshot, setFilterSnapshot] = useState<FilterSnapshot | null>(null);
  const [resultLoad, setResultLoad] = useState(0);
  const [regionVisibility, setRegionVisibility] = useState({ no_tower: true, no_cross: true });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [towerEditRouteId, setTowerEditRouteId] = useState<string | null>(null);
  const [addingTowerRouteId, setAddingTowerRouteId] = useState<string | null>(null);
  const [inspection, setInspection] = useState<RoutingInspection | null>(null);
  const [inspectionToken, setInspectionToken] = useState(0);
  const [compared, setCompared] = useState<string[]>([]);
  const [portfolio, setPortfolio] = useState<RoutingPortfolio | null>(null);
  const [displayMode, setDisplayMode] = useState<RoutingDisplayMode>(DEFAULT_ROUTING_MODE);
  const [paretoPage, setParetoPage] = useState(0);
  const [routeQuery, setRouteQuery] = useState("");
  const defaults = useRef<Parameters<RoutingEdit["defaults"]>[0] | null>(null);
  const generation = useRef(new SolutionGeneration());
  const reviewGeneration = useRef(new SolutionGeneration());
  const routesRef = useRef<RoutingBundle["routes"]>([]);
  const towerBaseline = useRef<string | null>(null);
  const reviewRequest = useRef<{ keys: Record<string, string>; task: Record<string, unknown>; token: number } | null>(null);
  const finishTowerEditRef = useRef<() => void>(() => {});
  const historyGeneration = useRef(new SolutionGeneration());
  const importedJob = useRef<string | null>(null);
  const readingJob = useRef<string | null>(null);
  const liveJob = useRef<string | null>(null);
  const skipExperimentRestore = useRef(false);
  const boxAnchor = useRef<LocalPoint | null>(null);
  const erasedRegion = useRef<{ index: number; region: RoutingRegion } | null>(null);
  const { job, error: pollError, missing } = useJobPolling(jobId);
  const { job: reviewJob, error: reviewPollError, missing: reviewMissing } = useJobPolling(reviewJobId);
  const routingBusy = starting || reviewing || (!!jobId && (!job || shouldPoll(job.status))) || (!!reviewJobId && (!reviewJob || shouldPoll(reviewJob.status)));
  const busy = externalBusy || routingBusy;
  const endpointsLocked = (bundle?.routes.length ?? 0) > 0;
  const clearRoutesDisabled = routingBusy || !endpointsLocked;
  useEffect(() => { onBusy(routingBusy); }, [routingBusy, onBusy]);
  useEffect(() => {
    if (job && job.job_id === jobId && shouldPoll(job.status)) liveJob.current = job.job_id;
  }, [job, jobId]);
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
    reviewGeneration.current.advance();
    reviewRequest.current = null;
    setReviewing(false);
    setReviewJobId(null);
    setNotice("评价任务已中断，可重试。");
  }, [reviewMissing, reviewJobId]);

  useEffect(() => {
    let stopped = false;
    void getPlugins().then((catalog) => {
      const schema = catalog.items.find((item) => item.id === "routing.nsga2")?.config_schema;
      if (!schema) throw new Error("后端尚未提供选线插件，请更新后端。");
      const properties = { ...(schema.properties ?? {}), existing_line_crossing_buffer_m: {
        ...(schema.properties?.existing_line_crossing_buffer_m ?? {}),
        default: defaultConfig.routing.existing_line_crossing_buffer_m } };
      const resolved = { ...schema, properties };
      if (!stopped) { defaults.current = resolved; setEdit((current) => current.defaults(resolved)); }
    }).catch((reason) => { if (!stopped) setError(String(reason.message ?? reason)); });
    return () => { stopped = true; };
  }, []);

  useEffect(() => {
    let stopped = false;
    void getComputeInventory().then((inventory) => { if (!stopped) setComputeInventory(inventory); })
      .catch((reason) => { if (!stopped) setError(reason instanceof Error ? reason.message : String(reason)); });
    return () => { stopped = true; };
  }, []);

  const configuredThreads = Number(edit.algorithmDefaults.cpu_threads);
  useEffect(() => {
    if (!computeInventory || loadedExperimentId || !Number.isInteger(configuredThreads)) return;
    const allowed = defaultCpuThreads(configuredThreads, computeInventory.available_cpus);
    if (allowed === configuredThreads) return;
    setEdit((current) => current.algorithm.cpu_threads === configuredThreads
      ? current.algorithmParameter("cpu_threads", allowed) : current);
  }, [computeInventory, loadedExperimentId, configuredThreads]);

  useEffect(() => {
    generation.current.advance(); historyGeneration.current.advance(); reviewGeneration.current.advance(); importedJob.current = null; readingJob.current = null; liveJob.current = null; skipExperimentRestore.current = false; setResultRead("idle");
    setBundle(null); setFilterSnapshot(null); setResultTask(null); setResultSummary(null); setResultStale(false); setLoadedExperimentId(null); setRegionVisibility({ no_tower: true, no_cross: true }); setSelectedId(null); setTowerEditRouteId(null); setAddingTowerRouteId(null); setInspection(null); setCompared([]); setPortfolio(null); setDisplayMode(DEFAULT_ROUTING_MODE); setParetoPage(0); setRouteQuery(""); setDraft([]); setCursor(null); setPick(null); setError("");
    boxAnchor.current = null;
    erasedRegion.current = null;
    setHistory([]); setNotice(""); setStarting(false); setReviewJobId(null); setReviewing(false); setSavedReviewJobId(null); setTrustedReviews([]); reviewRequest.current = null; towerBaseline.current = null;
    const next = new RoutingEdit(); setEdit(defaults.current ? next.defaults(defaults.current) : next);
    setJobId(scene ? sessionStorage.getItem(routingJobKey(scene.id)) : null);
  }, [scene?.id]);
  useEffect(() => () => {
    generation.current.advance();
    historyGeneration.current.advance();
  }, []);

  const update = useCallback((next: RoutingEdit) => {
    if (endpointsLocked && (next.start.lng !== edit.start.lng || next.start.lat !== edit.start.lat
      || next.end.lng !== edit.end.lng || next.end.lat !== edit.end.lat)) {
      setError("当前线路已绑定起终点，请先清空线路后再修改。"); return;
    }
    setEdit(next); setError("");
    if (routingEndpointNotice(resultSummary)) setNotice("");
    if (!bundle || !frame || !scene) return;
    let task: Record<string, unknown> | null = null;
    try { task = next.task(scene.id, "reevaluation", frame); } catch { task = null; }
    const pending = routingSaveNeedsReevaluation(task, resultTask, bundle.data_version, sceneVersion ?? null);
    if (pending === routesRef.current.some((route) => route.constraint_review_pending)) return;
    reviewGeneration.current.advance();
    reviewRequest.current = null;
    setSavedReviewJobId(null);
    setTrustedReviews([]);
    const reviewed = pending ? markConstraintReview(bundle.routes, true) : withPareto(markConstraintReview(bundle.routes, false));
    const byId = new Map(reviewed.map((route) => [route.id, route]));
    const stamp = (routes: RoutingBundle["routes"]) => routes.map((route) => byId.get(route.id) ?? route);
    setBundle((current) => current ? { ...current, routes: stamp(current.routes) } : current);
    setPortfolio((current) => current ? { ...current, routes: stamp(current.routes) } : current);
    setFilterSnapshot((current) => current ? { ...current, candidates: current.candidates.map((item) => {
      const route = byId.get(item.id);
      return route ? { ...item, ...routingCandidateRecord(route, item.original_number) } : item;
    }) } : current);
  }, [bundle, edit, endpointsLocked, frame, resultSummary, resultTask, scene, sceneVersion]);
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
    if (endpointsLocked || (pick !== "start" && pick !== "end")) return;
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
      update(edit.copy({ regions: [...edit.regions, { kind, points: ring }] }));
      setNotice("区域已创建。");
    } catch (reason) { setNotice(""); setError(reason instanceof Error ? reason.message : String(reason)); }
    setDraft([]);
  }, [pick, busy, edit, update, draft, frame]);
  const onBoxClick = useCallback((point: LocalPoint) => {
    const kind = routingRegionKind(pick);
    if (!kind || !routingBox(pick) || !frame || busy) return;
    if (!frame.inside(point)) { setError("请在当前场景范围内绘制。"); return; }
    if (!boxAnchor.current) { boxAnchor.current = point; setDraft([point]); setNotice("已确定第一个角点，请单击对角点完成方框。"); return; }
    try {
      const ring = routingRectangle(boxAnchor.current, point);
      update(edit.copy({ regions: [...edit.regions, { kind, points: ring }] }));
      boxAnchor.current = null; setDraft([]); setNotice("区域已创建。");
    } catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)); }
  }, [pick, frame, busy, edit, update]);
  const onBoxMove = useCallback((point: LocalPoint) => {
    if (!frame || !frame.inside(point) || !boxAnchor.current || !routingBox(pick)) return;
    const ring = rectangleCorners(boxAnchor.current, point);
    setDraft([...ring, ring[0]]);
  }, [frame, pick]);
  const removeRegion = useCallback((index: number) => {
    const region = edit.regions[index];
    if (busy || !region) return;
    erasedRegion.current = { index, region };
    onRegionErased();
    update(edit.copy({ regions: edit.regions.filter((_, i) => i !== index) }));
    setNotice("已擦除区域，按 Ctrl+Z 可以恢复。");
  }, [busy, edit, update, onRegionErased]);

  function undoRegionErase(): boolean {
    const erased = erasedRegion.current;
    if (busy || !erased) return false;
    const regions = [...edit.regions];
    regions.splice(Math.min(erased.index, regions.length), 0, erased.region);
    erasedRegion.current = null;
    update(edit.copy({ regions }));
    setNotice("已恢复刚刚擦除的区域。");
    return true;
  }

  const published = useMemo(() => retainedRoutingChoices(bundle, resultSummary), [bundle, resultSummary]);

  const activePortfolio = portfolio?.status === "complete" ? portfolio : null;
  const modeView = useMemo(() => activePortfolio ? routingModeContent(activePortfolio, displayMode, {
    query: routeQuery, page: paretoPage, sort: null, pinnedIds: [...compared, ...(selectedId ? [selectedId] : [])],
  }) : null, [activePortfolio, displayMode, routeQuery, paretoPage, compared, selectedId]);
  const catalog = activePortfolio?.routes ?? published;
  routesRef.current = catalog;
  const routeNumbers = useMemo(() => routingRouteNumbers(catalog, filterSnapshot?.candidates), [catalog, filterSnapshot]);
  const fileRoutes = useMemo(() => routingFileRoutes(portfolio, bundle?.routes ?? []), [portfolio, bundle]);
  const saveCount = fileRoutes.length;
  const front = modeView?.mapRoutes ?? published;
  const selected = catalog.find((route) => route.id === selectedId) ?? null;
  const selectRoute = useCallback((id: string, target: RoutingInspection = { kind: "route" }) => {
    if (towerEditRouteId && towerEditRouteId !== id) finishTowerEditRef.current();
    setAddingTowerRouteId(null);
    setSelectedId(id);
    setInspection(target);
    setInspectionToken((token) => token + 1);
  }, [towerEditRouteId]);
  const replaceRoute = useCallback((route: RoutingBundle["routes"][number]) => {
    setBundle((current) => current ? { ...current, routes: current.routes.map((item) => item.id === route.id ? route : item) } : current);
    setPortfolio((current) => current ? { ...current, routes: current.routes.map((item) => item.id === route.id ? route : item) } : current);
    setFilterSnapshot((current) => current ? {
      ...current,
      candidates: current.candidates.map((item) => item.id === route.id
        ? { ...item, ...routingCandidateRecord(route, item.original_number) } : item),
    } : current);
    setSavedReviewJobId(null);
    setTrustedReviews((current) => dropRouteReview(current, route.id));
    reviewRequest.current = null;
    setNotice("塔位几何已修改；高程、跨越及工程指标待重新评价。");
  }, []);
  const onMoveTower = useCallback((routeId: string, pointIndex: number, point: LocalPoint) => {
    const route = catalog.find((item) => item.id === routeId);
    if (!busy && route && frame?.inside(point)) replaceRoute(moveTower(route, pointIndex, point));
  }, [busy, catalog, frame, replaceRoute]);
  const onAddTower = useCallback((routeId: string, point: LocalPoint) => {
    const route = catalog.find((item) => item.id === routeId);
    if (!busy && route && frame?.inside(point)) replaceRoute(addTower(route, point));
  }, [busy, catalog, frame, replaceRoute]);
  const eraseRoute = useCallback((routeId: string) => {
    if (busy) return;
    setBundle((current) => current ? { ...current, routes: current.routes.filter((item) => item.id !== routeId) } : current);
    setPortfolio((current) => current ? { ...current, routes: current.routes.filter((item) => item.id !== routeId),
      filteredRouteIds: current.filteredRouteIds?.filter((id) => id !== routeId) ?? null,
      counts: { all: Math.max(0, (current.counts.all ?? current.routes.length) - 1),
        filtered: current.filteredRouteIds ? Math.max(0, current.filteredRouteIds.length - 1) : null } } : current);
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
    setTowerEditRouteId(null); setAddingTowerRouteId(null); setNotice("线路已从当前结果中删除。");
  }, [busy, selectedId]);
  const deselectRoute = useCallback(() => {
    finishTowerEditRef.current();
    setSelectedId(null);
    setInspection(null);
    setAddingTowerRouteId(null);
  }, []);
  const layer = useMemo<RoutingMapState | null>(() => frame ? ({ active, picking: pick !== null, mode: pick,
    start: edit.localPoint("start", frame), end: edit.localPoint("end", frame), regions: edit.regions.map((region, index) => ({ ...region, index })).filter((region) => regionVisibility[region.kind]),
    existingLines: [...edit.existingLines.filter((line) => !line.id.startsWith(FAVORITE_ROUTE_PREFIX)), ...routeFavorites.lines],
    onSelectFavorite: (id: string) => {
      const favoriteId = id.slice(FAVORITE_ROUTE_PREFIX.length);
      const route = catalog.find((item) => routeFavorites.findFavorite(item)?.id === favoriteId);
      if (route) { routeFavorites.select(null); selectRoute(route.id); }
      else routeFavorites.select(favoriteId);
    }, cursor, draft,
    routes: front, selectedId, compared,
    routeNumbers,
    towerRouteIds: undefined,
    towerEditRouteId, addingTowerRouteId,
    resultStale,
    towerRadius: Number(resultTask?.tower_radius_m ?? edit.values.tower_radius_m) || 0,
    onPick, onCursor, onPreviewStroke, onFinishStroke, onBoxClick, onBoxMove, onMoveEndpoint, onMoveTower, onAddTower, onEraseRoute: eraseRoute,
    onEraseRegion: removeRegion, onSelect: selectRoute, onDeselect: deselectRoute }) : null,
  [frame, active, pick, edit, catalog, routeFavorites.lines, regionVisibility, cursor, draft, front, routeNumbers, selectedId, compared, activePortfolio, resultTask, resultStale, towerEditRouteId, addingTowerRouteId, onPick, onCursor, onPreviewStroke, onFinishStroke, onBoxClick, onBoxMove, onMoveEndpoint, onMoveTower, onAddTower, eraseRoute, removeRegion, selectRoute, deselectRoute]);
  useEffect(() => { onLayer(layer); }, [layer, onLayer]);

  const loadExperiment = useCallback(async (record: ExperimentRecord) => {
    if (!scene) throw new Error("当前场景没有有效网格。");
    const token = generation.current.capture();
    const { bundle: parsed, task, edit: loaded, filterSnapshot: snapshot } = await readRoutingExperiment(record, scene, fetchArtifactText);
    if (!generation.current.isCurrent(token)) return false;
    const [algorithm, loadedPortfolio] = await Promise.all([
      resolveRoutingParameters(loaded.algorithm),
      snapshot ? null : readRoutingPortfolio(record, scene, fetchArtifactText),
    ]);
    if (!generation.current.isCurrent(token)) return false;
    const migrated = loaded.copy({ algorithm, algorithmDefaults: algorithm });
    const restored = defaults.current ? migrated.defaults(defaults.current) : migrated;
    erasedRegion.current = null;
    boxAnchor.current = null;
    towerBaseline.current = null;
    reviewRequest.current = null;
    reviewGeneration.current.advance();
    setPick(null); setDraft([]); setCursor(null);
    setTowerEditRouteId(null); setAddingTowerRouteId(null);
    setReviewJobId(null); setReviewing(false); setSavedReviewJobId(null); setTrustedReviews([]);
    const scope = snapshot?.scope as { display_mode?: RoutingDisplayMode; query?: string } | undefined;
    const mode = scope?.display_mode && ROUTING_MODES.some((item) => item.id === scope.display_mode)
      ? scope.display_mode : DEFAULT_ROUTING_MODE;
    setBundle(parsed); setPortfolio(loadedPortfolio); setDisplayMode(mode); setParetoPage(0);
    setRouteQuery(typeof scope?.query === "string" ? scope.query : "");
    setResultTask({ ...task, algorithm }); setResultSummary(record.summary); setResultStale(false); setInspection(null); setCompared([]);
    setLoadedExperimentId(record.id);
    setResultRead("ready");
    setFilterSnapshot(snapshot);
    setResultLoad((value) => value + 1);
    setSelectedId(null);
    setEdit(restored);
    setError("");
    setNotice(snapshot
      ? `已恢复筛选案例：${snapshot.candidates.length} 个候选，保留 ${snapshot.retained_ids.length} 个。`
      : routingEndpointNotice(record.summary));
    return true;
  }, [scene?.id, scene?.frame]);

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

  async function start() {
    if (!scene?.ready || scene.read_only || !frame || busy) return;
    if (!routeFavorites.ready || routeFavorites.saving) { setError("请等待收藏线路加载或保存完成后再开始选线。"); return; }
    if (landuseBlocked && !beforeStart) { setError("请先保存或放弃土地类型修改，再开始选线。"); return; }
    const token = generation.current.advance();
    skipExperimentRestore.current = true;
    setError(""); setNotice(""); setResultRead("idle"); setJobId(null); sessionStorage.removeItem(routingJobKey(scene.id));
    importedJob.current = null; readingJob.current = null;
    setStarting(true); setPick(null); setDraft([]); setCursor(null); setTowerEditRouteId(null); setAddingTowerRouteId(null); boxAnchor.current = null;
    try {
      const rejected = routingRunCheck(edit.algorithm, computeInventory);
      if (rejected) throw new Error(rejected);
      const task = edit.searchTask(scene.id, `${routingExperimentName(scene.title, {
        lng: Number(edit.start.lng), lat: Number(edit.start.lat),
      }, { lng: Number(edit.end.lng), lat: Number(edit.end.lat) })}_${Date.now()}`, frame);
      if (beforeStart) { setNotice("正在保存土地类型修改…"); await beforeStart(); }
      if (!generation.current.isCurrent(token)) return;
      onBeginPick();
      const created = await createJob({ plugin_id: "routing.nsga2", config: task });
      if (!generation.current.isCurrent(token)) return;
      liveJob.current = created.job_id;
      setJobId(created.job_id);
      rememberRoutingJob(sessionStorage, scene.id, created.job_id);
      skipExperimentRestore.current = false;
      setNotice("选线已提交；运行期间接入点与约束固定。");
    } catch (reason) { if (generation.current.isCurrent(token)) setError(reason instanceof Error ? reason.message : String(reason)); }
    finally { if (generation.current.isCurrent(token)) setStarting(false); }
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
    if (next) finishTowerEditRef.current();
    if (endpointsLocked && (next === "start" || next === "end" || next === "adjust-endpoints")) {
      setError("当前线路已绑定起终点，请先清空线路后再修改。"); return;
    }
    if (next) onBeginPick();
    const kind = routingRegionKind(next);
    if (kind) setRegionVisibility((current) => ({ ...current, [kind]: true }));
    boxAnchor.current = null;
    setDraft([]); setCursor(null); setPick(next);
  }
  function removeExistingLine(id: string) {
    if (busy) return;
    update(edit.copy({ existingLines: edit.existingLines.filter((line) => line.id !== id) }));
    setNotice("已删除既有线路。");
  }
  useEffect(() => {
    if (pick !== "existing_line") return;
    const onKey = (event: KeyboardEvent) => {
      const target = event.target;
      if (target instanceof HTMLElement && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.tagName === "SELECT" || target.isContentEditable)) return;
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
    setBundle(null); setFilterSnapshot(null); setPortfolio(null); setResultTask(null); setResultSummary(null); setResultStale(false); setLoadedExperimentId(null); setSelectedId(null); setTowerEditRouteId(null); setAddingTowerRouteId(null); setInspection(null); setCompared([]);
    setNotice("已清空当前线路，历史选线结果已保留。");
  }
  function toggleCompared(id: string) {
    const route = catalog.find((item) => item.id === id);
    if (!route) return;
    if (compared.includes(id)) { setCompared((current) => current.filter((value) => value !== id)); return; }
    if (routeMetricsPending(route) || !route.is_feasible) return;
    setCompared((current) => [...current, id]);
  }
  function changeDisplayMode(mode: RoutingDisplayMode) { setDisplayMode(mode); setParetoPage(0); }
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
  function writeRoutes(routes: RoutingBundle["routes"], version?: Record<string, unknown>, task?: Record<string, unknown>) {
    const byId = new Map(routes.map((route) => [route.id, route]));
    setBundle((current) => current ? { ...current, ...(version ? { data_version: version } : {}), routes: current.routes.map((route) => byId.get(route.id) ?? route) } : current);
    setPortfolio((current) => current ? { ...current, routes: current.routes.map((route) => byId.get(route.id) ?? route) } : current);
    setFilterSnapshot((current) => {
      if (!current) return current;
      return { ...current, ...(version ? { scene_version: version } : {}),
        context: task ? { ...current.context, task } : current.context,
        candidates: current.candidates.map((item) => {
          const route = byId.get(item.id);
          return route ? { ...item, ...routingCandidateRecord(route, item.original_number) } : item;
        }) };
    });
  }
  async function reviewRoutes(routes: RoutingBundle["routes"]) {
    if (!scene?.ready || scene.read_only || !frame || !bundle || reviewing || routingBusy) return;
    if (landuseBlocked) { setError("请先保存或放弃土地类型修改，再重新评价。"); return; }
    if (routingSketchPending(pick, draft.length, boxAnchor.current != null)) { setError("请先完成或取消当前绘制"); return; }
    if (pick) beginPick(null);
    const revision = sceneVersion?.scene_revision;
    const frameId = sceneVersion?.frame_id;
    if (typeof revision !== "string" || !revision || typeof frameId !== "string" || !frameId) { setError("场景版本尚未加载，请稍后重试。"); return; }
    const numbered = routes.map((route) => ({ ...route, number: routeNumbers[route.id] ?? route.number }));
    if (numbered.some((route) => typeof route.number !== "number")) { setError("线路显示编号无效，无法评价。"); return; }
    const keys = Object.fromEntries(numbered.map((route) => [route.id, routeGeometryKey(route)]));
    const token = reviewGeneration.current.capture();
    setReviewing(true); setError("");
    try {
      const task = edit.task(scene.id, "reevaluation", frame);
      const created = await createJob({ plugin_id: "routing.reevaluate_routes", config: { ...task, expected_revision: revision, expected_frame_id: frameId,
        routes: numbered.map((route) => ({ id: route.id, number: route.number, points: route.points.map(({ x, y, z, role }) => ({ x, y, z, role })) })) } });
      if (!reviewGeneration.current.isCurrent(token)) { void cancelJob(created.job_id); return; }
      reviewRequest.current = { keys, task, token };
      setReviewJobId(created.job_id);
      setNotice(numbered.length === 1 ? "正在重新评价目标与约束…" : "正在重新评价已有线路…");
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : String(reason);
      writeRoutes(routesRef.current.map((route) => keys[route.id] === routeGeometryKey(route) ? { ...route, evaluation_error: message, manual_edit_pending_evaluation: true } : route));
      setError(`重新评价失败：${message}`);
    } finally { setReviewing(false); }
  }
  function finishTowerEdit() {
    const id = towerEditRouteId;
    const baseline = towerBaseline.current;
    towerBaseline.current = null;
    setTowerEditRouteId(null); setAddingTowerRouteId(null);
    if (!id || baseline == null) return;
    const route = routesRef.current.find((item) => item.id === id);
    if (!route || routeGeometryKey(route) === baseline || route.constraint_review_pending) return;
    void reviewRoutes([route]);
  }
  finishTowerEditRef.current = finishTowerEdit;
  function beginTowerEdit(id: string) {
    if (towerEditRouteId === id) return;
    if (towerEditRouteId) finishTowerEdit();
    const route = routesRef.current.find((item) => item.id === id);
    if (!route) return;
    towerBaseline.current = routeGeometryKey(route);
    setTowerEditRouteId(id); setAddingTowerRouteId(null);
  }
  useEffect(() => { if (!active) finishTowerEditRef.current(); }, [active]);
  useEffect(() => {
    if (!bundle?.data_version?.scene_revision || !sceneVersion?.scene_revision || bundle.data_version.scene_revision === sceneVersion.scene_revision) return;
    if (routesRef.current.some((route) => route.constraint_review_pending)) return;
    reviewGeneration.current.advance();
    setSavedReviewJobId(null);
    setTrustedReviews([]);
    writeRoutes(markConstraintReview(routesRef.current, true));
  }, [bundle?.data_version?.scene_revision, sceneVersion?.scene_revision]);
  useEffect(() => {
    const request = reviewRequest.current;
    if (!reviewJob || reviewJob.job_id !== reviewJobId || !request || shouldPoll(reviewJob.status)) return;
    reviewRequest.current = null;
    if (!reviewGeneration.current.isCurrent(request.token)) { setReviewJobId(null); return; }
    if (reviewJob.status === "cancelled") { setNotice("已取消重评，线路仍待评价。"); setReviewJobId(null); return; }
    if (reviewJob.status !== "succeeded") {
      const message = String(reviewJob.error?.message ?? "重新评价失败");
      writeRoutes(routesRef.current.map((route) => request.keys[route.id] === routeGeometryKey(route) ? { ...route, evaluation_error: message, manual_edit_pending_evaluation: true } : route));
      setError(`重新评价失败：${message}`);
      setReviewJobId(null);
      return;
    }
    const data = reviewJob.result?.data as { routes?: RoutingBundle["routes"]; data_version?: Record<string, unknown> } | undefined;
    const revision = data?.data_version?.scene_revision;
    if (!data?.routes || revision !== sceneVersion?.scene_revision) { setError("场景版本已变化，评价结果未采用。"); setReviewJobId(null); return; }
    const merged = withPareto(mergeRouteReports(routesRef.current, data.routes, request.keys));
    if (data.routes.every((route) => request.keys[route.id] !== routeGeometryKey(merged.find((item) => item.id === route.id) ?? route))) { setReviewJobId(null); return; }
    writeRoutes(merged, data.data_version, request.task);
    setResultTask(request.task);
    setSavedReviewJobId(reviewJob.job_id);
    setTrustedReviews((current) => rememberRouteReviews(current, reviewJob.job_id, data.routes!.map((route) => route.id)));
    const feasible = data.routes.filter((route) => route.is_feasible).length;
    setNotice(data.routes.length === 1 ? "目标与约束已重新评价" : `重新评价完成：${data.routes.length}条线路，其中${feasible}条可行、${data.routes.length - feasible}条不可行。`);
    if (feasible === 0) setNotice((current) => `${current} 当前没有可行线路，可继续调整或重新选线。`);
    setReviewJobId(null);
  }, [reviewJob, reviewJobId, sceneVersion?.scene_revision]);
  function cancel() {
    const token = generation.current.capture();
    const activeJob = reviewJobId && reviewJob && shouldPoll(reviewJob.status) ? reviewJobId : jobId;
    if (activeJob) void cancelJob(activeJob).catch((reason) => {
      if (generation.current.isCurrent(token)) setError(reason instanceof Error ? reason.message : String(reason));
    });
  }

  return { routeFavorites, edit, computeInventory, pick, draft, busy, endpointsLocked, jobId, job, error: [jobId && !missing ? error || pollError : error, reviewJobId && !reviewMissing ? reviewPollError : ""].filter(Boolean).join(" "), notice, history,
    bundle, resultTask, resultSummary, resultStale, loadedExperimentId, resultRead, filterSnapshot, saveCount, fileRoutes, regionVisibility, setRegionVisibility, front, catalog, routeNumbers, selected, selectedId, compared, portfolio, displayMode, setDisplayMode: changeDisplayMode, paretoPage, setParetoPage, routeQuery, setRouteQuery: (value: string) => { setRouteQuery(value); setParetoPage(0); }, update, beginPick, removeRegion, removeExistingLine, undoRegionErase,
    toggleCompared, clearCompared: () => setCompared([]), selectRoute, deselectRoute, inspection, inspectionToken,
    closeInspection: () => { finishTowerEditRef.current(); setInspection(null); }, resultLoad, layer, start, cancel, refreshHistory, loadHistory, clearRoutes, clearRoutesDisabled,
    towerEditRouteId, addingTowerRouteId, setTowerEditRouteId, setAddingTowerRouteId, beginTowerEdit, finishTowerEdit, reviewRoutes,
    reviewJob, reviewJobId, reviewing, savedReviewJobId, trustedReviews, constraintsPending: catalog.some((route) => route.constraint_review_pending === true),
    sketchPending: routingSketchPending(pick, draft.length, boxAnchor.current != null) };
}

export type RoutingController = ReturnType<typeof useRoutingController>;
