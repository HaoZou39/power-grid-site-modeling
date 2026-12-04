import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiRequestError, cancelJob, createJob, fetchRoutingArtifactText, getComputeInventory, getExperiment, getExperiments, getPlugins, resolveRoutingParameters } from "../api";
import type { ExperimentRecord, SceneRecord } from "../api";
import { shouldPoll } from "../run_status";
import { useBuildingClusters } from "./use_building_clusters";
import type { BuildingClusterPin } from "./building_cluster_types";
import { usePowerLines } from "../map/use_power_lines";
import { useJobPolling } from "../use_job_polling";
import { SolutionGeneration } from "../map/solution_generation";
import type { LocalPoint, SiteFrame } from "../map/site_frame";
import { RoutingEdit, commitExistingLine, workerAlgorithmDefaults, nextExistingLineId, routingRunCheck } from "./routing_edit";
import type { ComputeInventory, RoutingRegion } from "./routing_edit";
import { rectangleCorners } from "../map/site_edit";
import { routingBox, routingLoop, routingRectangle, routingRegionKind, routingStroke } from "./routing_interaction";
import type { RoutingTool } from "./routing_interaction";
import { readRoutingExperiment } from "./routing_experiment";
import type { FilterSnapshot } from "../results/filter_snapshot";
import type { FilterCaseSource } from "../results/use_filter_case_source";
import type { RoutingBundle } from "./routing_result";
import { retainedRoutingChoices, routingEndpointNotice, routingRouteNumbers, sameEvaluationValue } from "./routing_result";
import { DEFAULT_ROUTING_MODE, ROUTING_MODES, readRoutingPortfolio, routingModeContent, routingFileRoutes } from "./routing_portfolio";
import type { RoutingDisplayMode, RoutingPortfolio } from "./routing_portfolio";
import type { RoutingCorridorView, RoutingInspection, RoutingMapState } from "./routing_layer";
import { routingExperimentName } from "../experiment_name";
import defaultConfig from "../../../config/default_config.json";
import { addTower, moveTower } from "./routing_manual_edit";
import { clearRoutingRecovery, missingRoutingJob, rememberCompletedRouting, rememberRoutingJob, routingExperimentKey, routingExperimentMatches, routingJobKey } from "./routing_recovery";

type PickingMode = RoutingTool | null;

export interface RoutingWorkspaceProps {
  sceneRevision?: string;
  active: boolean; scene: SceneRecord | null; scenes: SceneRecord[]; frame: SiteFrame | null;
  onSceneChange: (id: string) => void; onFocus: () => void;
  onLayer: (state: RoutingMapState | null) => void; onBusy: (busy: boolean) => void;
  onDisplayedRoutesChange: (ids: string[]) => void;
  onCorridorViewChange: (view: RoutingCorridorView | null) => void;
  onFilterSourceChange?: (source: FilterCaseSource | null) => void;
  onBeginPick: () => void;
  onRegionErased: () => void;
  landuseBlocked: boolean;
  externalBusy: boolean;
}

export function useRoutingController({ active, scene, sceneRevision, frame, onLayer, onBusy, onBeginPick, onRegionErased, landuseBlocked, externalBusy }: RoutingWorkspaceProps) {
  const [edit, setEdit] = useState(new RoutingEdit());
  const reach = Math.max(Number(edit.values.tower_radius_m) || 0, Number(edit.existingLineBuffer || defaultConfig.routing.existing_line_crossing_buffer_m) || 0, 0);
  const sharedPower = usePowerLines(scene?.ready ? scene.id : null, scene?.frame?.frame_id, Number.isFinite(reach) ? reach : 0);
  const [computeInventory, setComputeInventory] = useState<ComputeInventory | null>(null);
  const [pick, setPick] = useState<PickingMode>(null);
  const [draft, setDraft] = useState<LocalPoint[]>([]);
  const [cursor, setCursor] = useState<LocalPoint | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [history, setHistory] = useState<ExperimentRecord[]>([]);
  const [bundle, setBundle] = useState<RoutingBundle | null>(null);
  const [resultTask, setResultTask] = useState<Record<string, unknown> | null>(null);
  const [resultSummary, setResultSummary] = useState<Record<string, unknown> | null>(null);
  const [editsStale, setResultStale] = useState(false);
  const historicalClusters = resultTask && resultTask.scene_name === scene?.id
    ? resultTask.building_cluster_zones as BuildingClusterPin | null ?? null : undefined;
  const clusters = useBuildingClusters(active && scene?.ready ? scene.id : null, sceneRevision ?? scene?.frame?.scene_revision, historicalClusters);
  const resultStale = editsStale || Boolean(resultTask && clusters.data && historicalClusters?.digest !== clusters.data.pin?.digest)
    || Boolean(resultTask && sharedPower.layer &&
    (sharedPower.layer.status === "choose" || !sameEvaluationValue(resultTask.shared_power_lines, sharedPower.layer.pin)));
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
  const historyGeneration = useRef(new SolutionGeneration());
  const importedJob = useRef<string | null>(null);
  const readingJob = useRef<string | null>(null);
  const liveJob = useRef<string | null>(null);
  const skipExperimentRestore = useRef(false);
  const boxAnchor = useRef<LocalPoint | null>(null);
  const erasedRegion = useRef<{ index: number; region: RoutingRegion } | null>(null);
  const { job, error: pollError, missing } = useJobPolling(jobId);
  const routingBusy = starting || (!!jobId && (!job || shouldPoll(job.status)));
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
    generation.current.advance(); historyGeneration.current.advance(); importedJob.current = null; readingJob.current = null; liveJob.current = null; skipExperimentRestore.current = false; setResultRead("idle");
    setBundle(null); setFilterSnapshot(null); setResultTask(null); setResultSummary(null); setResultStale(false); setLoadedExperimentId(null); setRegionVisibility({ no_tower: true, no_cross: true }); setSelectedId(null); setTowerEditRouteId(null); setAddingTowerRouteId(null); setInspection(null); setCompared([]); setPortfolio(null); setDisplayMode(DEFAULT_ROUTING_MODE); setParetoPage(0); setRouteQuery(""); setDraft([]); setCursor(null); setPick(null); setError("");
    boxAnchor.current = null;
    erasedRegion.current = null;
    setHistory([]); setNotice(""); setStarting(false);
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
    generation.current.advance(); setEdit(next); setError("");
    if (routingEndpointNotice(resultSummary)) setNotice("");
    if (bundle) setResultStale(true);
  }, [bundle, edit, endpointsLocked, resultSummary]);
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
  const catalog = (displayMode === "filtered" ? activePortfolio?.refinedCatalog : undefined) ?? activePortfolio?.routes ?? published;
  const routeNumbers = useMemo(() => routingRouteNumbers(catalog, filterSnapshot?.candidates), [catalog, filterSnapshot]);
  const fileRoutes = useMemo(() => routingFileRoutes(portfolio, bundle?.routes ?? []), [portfolio, bundle]);
  const saveCount = fileRoutes.length;
  const front = modeView?.mapRoutes ?? published;
  const selected = catalog.find((route) => route.id === selectedId) ?? null;
  const selectRoute = useCallback((id: string, target: RoutingInspection = { kind: "route" }) => {
    setTowerEditRouteId((current) => current === id ? current : null);
    setAddingTowerRouteId(null);
    setSelectedId(id);
    setInspection(target);
    setInspectionToken((token) => token + 1);
  }, []);
  const replaceRoute = useCallback((route: RoutingBundle["routes"][number]) => {
    const replaceIn = (rows: RoutingBundle["routes"]) => rows.map((item) => item.id === route.id ? route : item);
    if (!activePortfolio) setBundle((current) => current ? { ...current, routes: replaceIn(current.routes) } : current);
    else setPortfolio((current) => {
      if (!current) return current;
      if (!current.refinedCatalog) return { ...current, routes: replaceIn(current.routes) };
      const refinedCatalog = replaceIn(current.refinedCatalog);
      return { ...current, refinedCatalog, routes: displayMode === "all" ? replaceIn(current.routes) : current.routes };
    });
    setFilterSnapshot((current) => {
      if (!current) return current;
      const context = { ...current.context };
      delete context.corridor_grouping;
      return { ...current, context, candidates: current.candidates.map(item =>
        item.id === route.id ? { ...item, data: { ...route } } : item) };
    });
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
    if (!busy && route && frame?.inside(point)) replaceRoute(addTower(route, point));
  }, [busy, catalog, frame, replaceRoute]);
  const eraseRoute = useCallback((routeId: string) => {
    if (busy) return;
    const withoutErased = (routes: RoutingBundle["routes"]) => routes
      .map((item, index) => item.number === undefined ? { ...item, number: index + 1 } : item).filter((item) => item.id !== routeId);
    setBundle((current) => current ? { ...current, routes: withoutErased(current.routes) } : current);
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
      const context = { ...current.context };
      delete context.corridor_grouping;
      return { ...current, candidates: current.candidates.filter((item) => item.id !== routeId),
        retained_ids: current.retained_ids.filter((id) => id !== routeId), context };
    });
    if (selectedId === routeId) { setSelectedId(null); setInspection(null); }
    setTowerEditRouteId(null); setAddingTowerRouteId(null); setNotice("线路已从当前结果中删除。");
  }, [busy, selectedId]);
  const deselectRoute = useCallback(() => {
    setSelectedId(null);
    setInspection(null);
    setTowerEditRouteId(null);
    setAddingTowerRouteId(null);
  }, []);
  const layer = useMemo<RoutingMapState | null>(() => frame ? ({ active, picking: pick !== null, mode: pick,
    start: edit.localPoint("start", frame), end: edit.localPoint("end", frame), regions: edit.regions.map((region, index) => ({ ...region, index })).filter((region) => regionVisibility[region.kind]),
    existingLines: edit.existingLines, cursor, draft,
    clusters: clusters.overlay, clusterFocus: clusters.focus, inspectedCluster: clusters.preview ? clusters.inspected : undefined,
    onCluster: clusters.preview && !busy && !clusters.work && !landuseBlocked ? clusters.toggle : undefined,
    routes: front, selectedId, compared,
    routeNumbers,
    towerRouteIds: undefined,
    towerEditRouteId, addingTowerRouteId,
    resultStale,
    towerRadius: Number(resultTask?.tower_radius_m ?? edit.values.tower_radius_m) || 0,
    onPick, onCursor, onPreviewStroke, onFinishStroke, onBoxClick, onBoxMove, onMoveEndpoint, onMoveTower, onAddTower, onEraseRoute: eraseRoute,
    onEraseRegion: removeRegion, onSelect: selectRoute, onDeselect: deselectRoute }) : null,
  [frame, active, pick, edit, regionVisibility, clusters.overlay, clusters.focus, clusters.inspected, clusters.preview, clusters.work, clusters.toggle, busy, landuseBlocked, cursor, draft, front, routeNumbers, selectedId, compared, activePortfolio, resultTask, resultStale, towerEditRouteId, addingTowerRouteId, onPick, onCursor, onPreviewStroke, onFinishStroke, onBoxClick, onBoxMove, onMoveEndpoint, onMoveTower, onAddTower, eraseRoute, removeRegion, selectRoute, deselectRoute]);
  useEffect(() => { onLayer(layer); }, [layer, onLayer]);

  const loadExperiment = useCallback(async (record: ExperimentRecord) => {
    if (!scene) throw new Error("当前场景没有有效网格。");
    const token = generation.current.capture();
    const { bundle: parsed, task, edit: loaded, filterSnapshot: snapshot } = await readRoutingExperiment(record, scene, fetchRoutingArtifactText);
    if (!generation.current.isCurrent(token)) return false;
    const [algorithm, loadedPortfolio] = await Promise.all([
      resolveRoutingParameters(loaded.algorithm),
      snapshot ? null : readRoutingPortfolio(record, scene, fetchRoutingArtifactText),
    ]);
    if (!generation.current.isCurrent(token)) return false;
    const migrated = loaded.copy({ algorithm, algorithmDefaults: algorithm });
    const restored = defaults.current ? migrated.defaults(defaults.current) : migrated;
    erasedRegion.current = null;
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
    setTowerEditRouteId(null); setAddingTowerRouteId(null);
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
    if (landuseBlocked) { setError("请先保存或放弃土地类型修改，再开始选线。"); return; }
    if (clusters.blocked) { setError(clusters.error || "请等候楼群禁跨区状态刷新。"); return; }
    if (sharedPower.blocked) { setError(sharedPower.error || "请先确认共享电力线来源。"); return; }
    const token = generation.current.advance();
    onBeginPick();
    skipExperimentRestore.current = true;
    setError(""); setNotice(""); setResultRead("idle"); setJobId(null); sessionStorage.removeItem(routingJobKey(scene.id));
    importedJob.current = null; readingJob.current = null;
    setStarting(true); setPick(null); setDraft([]); setCursor(null); setTowerEditRouteId(null); setAddingTowerRouteId(null); boxAnchor.current = null;
    try {
      const rejected = routingRunCheck(edit.algorithm, computeInventory);
      if (rejected) throw new Error(rejected);
      const task = edit.task(scene.id, `${routingExperimentName(scene.title, {
        lng: Number(edit.start.lng), lat: Number(edit.start.lat),
      }, { lng: Number(edit.end.lng), lat: Number(edit.end.lat) })}_${Date.now()}`, frame);
      const created = await createJob({ plugin_id: "routing.nsga2", config: { ...task, shared_power_lines: sharedPower.layer?.pin ?? null, building_cluster_zones: clusters.data?.pin ?? null } });
      if (!generation.current.isCurrent(token)) return;
      liveJob.current = created.job_id;
      setJobId(created.job_id);
      rememberRoutingJob(sessionStorage, scene.id, created.job_id);
      skipExperimentRestore.current = false;
      setNotice("选线已提交；运行期间接入点与约束固定。");
    } catch (reason) {
      if (generation.current.isCurrent(token)) {
        if (reason instanceof ApiRequestError && reason.code === "building_clusters_changed") clusters.refresh();
        if (reason instanceof ApiRequestError && reason.code === "power_line_source_changed") sharedPower.refresh();
        setError(reason instanceof Error ? reason.message : String(reason));
      }
    } finally { if (generation.current.isCurrent(token)) setStarting(false); }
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
  function toggleCompared(id: string) { if (!catalog.find((route) => route.id === id)?.is_feasible) return; setCompared((current) => current.includes(id) ? current.filter((value) => value !== id) : [...current, id]); }
  function changeDisplayMode(mode: RoutingDisplayMode) {
    setTowerEditRouteId(null); setAddingTowerRouteId(null); setDisplayMode(mode); setParetoPage(0);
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
  function cancel() {
    const token = generation.current.capture();
    if (jobId) void cancelJob(jobId).catch((reason) => {
      if (generation.current.isCurrent(token)) setError(reason instanceof Error ? reason.message : String(reason));
    });
  }

  return { edit, sharedPower, clusters, beginClusterReview: () => { beginPick(null); onBeginPick(); setAddingTowerRouteId(null); setTowerEditRouteId(null); }, computeInventory, pick, draft, busy, endpointsLocked, jobId, job, error: jobId && !missing ? error || pollError : error, notice, history,
    bundle, resultTask, resultSummary, resultStale, loadedExperimentId, resultRead, filterSnapshot, saveCount, fileRoutes, regionVisibility, setRegionVisibility, front, catalog, routeNumbers, selected, selectedId, compared, portfolio, displayMode, setDisplayMode: changeDisplayMode, paretoPage, setParetoPage, routeQuery, setRouteQuery: (value: string) => { setRouteQuery(value); setParetoPage(0); }, update, beginPick, removeRegion, removeExistingLine, undoRegionErase,
    toggleCompared, clearCompared: () => setCompared([]), selectRoute, deselectRoute, inspection, inspectionToken,
    closeInspection: () => { setInspection(null); setTowerEditRouteId(null); setAddingTowerRouteId(null); }, resultLoad, layer, start, cancel, refreshHistory, loadHistory, clearRoutes, clearRoutesDisabled,
    towerEditRouteId, addingTowerRouteId, setTowerEditRouteId, setAddingTowerRouteId };
}

export type RoutingController = ReturnType<typeof useRoutingController>;
