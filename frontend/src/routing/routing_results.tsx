import { useFilterCaseSource, type FilterCaseSource } from "../results/use_filter_case_source.js";
import { RelaxationNotice, RoutingReferences } from "./routing_references";
import { TortuosityLimit } from "./tortuosity_limit.js";
import { applyGlobalLimit, captureRoutingWorkspace, withinGlobalLimit } from "./routing_filter_snapshot.js";
import type { RankingStage } from "../results/ranking_pipeline.js";
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { useDraggablePanel } from "../map/use_draggable_panel";
import { ROUTING_DISPLAY_FIELDS, investmentText, buildingClearanceText, lineCrossingText, showLineCrossings, finiteEntries, routeRankingValue, protectDisplayedRoutes, routeMetricsPending, routingMetricValue, routingViewScope, maxTurnText, formatFinite, routingOutcomeNotice, routingFlowMatchingNotice, visibleSpanColumns } from "./routing_result";
import type { RoutingSolution, RoutingSortKey } from "./routing_result";
import { FILTERED_EMPTY_MESSAGE, HISTORICAL_FILTER_MESSAGE, LEGACY_PORTFOLIO_MESSAGE, ROUTING_MODES, ROUTING_PAGE_SIZE, routingModeContent } from "./routing_portfolio";
import type { RoutingDisplayMode, RoutingPortfolio } from "./routing_portfolio";
import type { RoutingController } from "./use_routing_controller";
import { RankingColumnHeader, RankingMapOptions, nextRankingDisplaySort, type RankingDisplaySort, type RankingField, type RankingMapMode } from "../results/ranking_controls.js";
import { RankingRangeHeader } from "../results/ranking_range_control.js";
import { useRankingPipeline } from "../results/use_ranking_pipeline.js";
import { useScopedState } from "../results/use_scoped_state.js";
import { comparisonDisabled, hasRankingFilter, rankThroughThresholds, rankingMapIds, sortRankingRows } from "../results/ranking_pipeline.js";
import defaults from "../../../config/default_config.json";
import { groupRoutingCorridors, pruneCorridorMembers, refreshCorridorDistances, restoreCorridorMembership } from "./corridor_groups.js";
import type { CorridorSnapshot } from "./corridor_groups.js";
import type { RoutingCorridorView } from "./routing_layer.js";
import { corridorColor } from "./corridor_colors.js";
import type { SceneFrameInfo } from "../map/site_frame.js";

type Results = Pick<RoutingController, "referenceIndex" | "referenceStale" | "startRelaxation" | "relaxationBlockedReason" | "setReferenceIndex" | "locateRegion" | "filterSnapshot" | "resultTask" | "bundle" | "front" | "catalog" | "routeNumbers" | "loadedExperimentId" | "resultLoad" | "resultSummary" | "resultStale" | "constraintsPending" | "selected" | "selectedId" | "compared" | "toggleCompared" | "selectRoute" | "deselectRoute" | "closeInspection" | "towerEditRouteId"
  | "portfolio" | "displayMode" | "setDisplayMode" | "paretoPage" | "setParetoPage" | "routeQuery" | "setRouteQuery">;
const DEFAULT_DETAIL_WIDTH = 400;
const DEFAULT_OVERVIEW_WIDTH = 560;
const objectiveText = (value: unknown, digits = 1) => formatFinite(value, digits) || "不可用";

export function RoutingResults({ active = true, open = true, topInset = 0, onClose, state, sceneName, frame, onDisplayedRoutesChange, onCorridorViewChange, onFilterSourceChange, onOutsideFilterChange, comparisonFrozen = false }: {
  active?: boolean;
  open?: boolean;
  topInset?: number;
  onClose?: () => void;
  sceneName: string;
  frame: SceneFrameInfo | null;
  onFilterSourceChange?: (source: FilterCaseSource | null) => void;
  state: Results;
  onDisplayedRoutesChange: (ids: string[]) => void;
  onCorridorViewChange: (view: RoutingCorridorView | null) => void;
  onOutsideFilterChange?: (routeId: string | null) => void;
  comparisonFrozen?: boolean;
}) {
  const { front, resultSummary, resultStale, selected, selectedId, compared, toggleCompared, selectRoute } = state;
  const flowNotice = routingFlowMatchingNotice(resultSummary);
  const outcome = routingOutcomeNotice(resultSummary);
  const references = state.bundle?.references;
  const hasReferences = Boolean(references?.length);
  const portfolio = state.portfolio?.status === "complete" ? state.portfolio : null;
  const content = useMemo(() => portfolio ? routingModeContent(portfolio, state.displayMode, {
    query: "", page: 0, sort: null, pinnedIds: [],
  }) : null, [portfolio, state.displayMode, state.routeQuery]);
  const sourceRoutes = content?.allRoutes ?? (state.filterSnapshot ? state.catalog : front);
  const legacy = sourceRoutes.some(route => route.objectives && "bend_sum_rad" in route.objectives);
  const building = sourceRoutes.some(route => route.objectives?.building_clearance_deficit_m !== undefined);
  const hasCrossings = showLineCrossings(sourceRoutes, state.resultTask?.existing_power_lines, state.bundle?.objective_names);
  const crossingObjective = state.bundle?.objective_names?.includes("existing_line_crossing_count")
    || sourceRoutes.some(route => route.objectives && "existing_line_crossing_count" in route.objectives);
  const defaultMetric = crossingObjective ? "existing_line_crossing_count" : "tortuosity_k";
  const fields: RankingField<RoutingSortKey>[] = [...ROUTING_DISPLAY_FIELDS];
  if (building) fields.push({ key: "building_clearance_deficit_m", label: "建筑退距缺口 m" });
  if (hasCrossings) fields.push({ key: "existing_line_crossing_count", label: "既有线路交叉次数" });
  fields.push({ key: "min_building_clearance_m", label: "最小建筑净距（m）" });
  const rankingKeys = fields.map(({ key }) => key);
  if (sourceRoutes.some(route => "tower_count" in route.objectives)) rankingKeys.push("tower_count");
  if (legacy) rankingKeys.push("bend_sum_rad");
  const groupable = sourceRoutes.length > 0;
  // 成员关系属于这次结果。塔位、重评和筛选会换线路对象，但不能因此重新聚类。
  const stableCorridors = useRef<CorridorSnapshot | null>(null);
  const corridorResult = useMemo(() => {
    if (!groupable) return { snapshot: null as CorridorSnapshot | null, error: null as string | null };
    try {
      const ids = sourceRoutes.map((route) => route.id);
      const base = stableCorridors.current
        ? pruneCorridorMembers(stableCorridors.current, ids)
        : restoreCorridorMembership(state.filterSnapshot?.context?.corridor_grouping, sourceRoutes)
          ?? groupRoutingCorridors(sourceRoutes, defaults.routing_result);
      const snapshot = refreshCorridorDistances(base, sourceRoutes);
      stableCorridors.current = snapshot;
      return { snapshot, error: null };
    } catch (error) {
      return { snapshot: null, error: error instanceof Error ? error.message : String(error) };
    }
  }, [groupable, sourceRoutes, state.filterSnapshot]);
  const groups = corridorResult.snapshot?.groups ?? [];
  const holding = state.towerEditRouteId != null || (selected != null && routeMetricsPending(selected));
  const frozenVisibleIds = useRef<string[] | null>(null);
  if (!holding) frozenVisibleIds.current = null;
  // 工作区身份是 resultLoad。塔位、重评和约束会换 bundle 引用，不能据此清空筛选。
  const resultKey = routingViewScope(state.resultLoad);
  const savedLimit = state.filterSnapshot?.scope.max_tortuosity;
  const [{ limit }, changeLimit] = useScopedState<{ limit: number | null }>(resultKey, "global-k",
    { limit: typeof savedLimit === "number" ? savedLimit : null });
  const [{ mapMode, focusGroupId, focusMemberIds, cameraCommand, showAllCorridorRoutes, manualRouteIds }, updateView] = useScopedState<{
    mapMode: RankingMapMode; focusGroupId: string | null; focusMemberIds: string[];
    cameraCommand: RoutingCorridorView["cameraCommand"]; showAllCorridorRoutes: boolean; manualRouteIds: string[] | null;
  }>(resultKey, state.displayMode, { mapMode: groups.length ? "grouped" : "retained",
    focusGroupId: typeof state.filterSnapshot?.scope.corridor_id === "string" ? state.filterSnapshot.scope.corridor_id : null,
    focusMemberIds: [], cameraCommand: undefined, showAllCorridorRoutes: false, manualRouteIds: null });
  const restoredRanking = state.filterSnapshot?.ranking_scopes?.[focusGroupId ?? "all"];
  const restoredStages = restoredRanking?.stages ?? (state.filterSnapshot?.ranking_scopes ? [] : state.filterSnapshot?.stages);
  const restoredSort = restoredRanking ? restoredRanking.display_sort : state.filterSnapshot?.ranking_scopes ? undefined : state.filterSnapshot?.display_sort;
  const initialMetric = restoredSort?.key ?? restoredStages?.at(-1)?.key;
  const [{ displaySort, activeMetric, rangeExpanded }, updateGroupControls, storedControls] = useScopedState<{
    displaySort: RankingDisplaySort<RoutingSortKey>; activeMetric: RoutingSortKey; rangeExpanded: boolean;
  }>(resultKey,
    `${state.displayMode}:${focusGroupId ?? "all"}`, {
      displaySort: restoredSort === undefined ? { key: defaultMetric, direction: "ascending" } : restoredSort as RankingDisplaySort<RoutingSortKey>,
      activeMetric: fields.some(({ key }) => key === initialMetric) ? initialMetric as RoutingSortKey : defaultMetric,
      rangeExpanded: false,
    });
  const focusedGroup = groups.find((group) => group.id === focusGroupId)
    ?? (focusGroupId ? groups.reduce<(typeof groups)[number] | null>((best, group) => {
      const overlap = group.member_route_ids.filter((id) => focusMemberIds.includes(id)).length;
      const bestOverlap = best?.member_route_ids.filter((id) => focusMemberIds.includes(id)).length ?? 0;
      return overlap > bestOverlap ? group : best;
    }, null) : null);
  const activeFocusGroupId = focusedGroup?.id ?? null;
  const rankingRoutes = focusedGroup
    ? sourceRoutes.filter((route) => focusedGroup.member_route_ids.includes(route.id))
    : sourceRoutes;
  const setMapMode = (mapMode: RankingMapMode) => updateView((current) => ({ ...current, mapMode, manualRouteIds: null }));
  const setDisplaySort = (displaySort: RankingDisplaySort<RoutingSortKey>) => updateGroupControls((current) => ({ ...current, displaySort }));
  const setActiveMetric = (activeMetric: RoutingSortKey) => updateGroupControls((current) => ({ ...current, activeMetric }));
  const setRangeExpanded = (rangeExpanded: boolean) => updateGroupControls((current) => ({ ...current, rangeExpanded }));
  const sourceKey = `${state.loadedExperimentId ?? "current"}:${state.displayMode}:${state.routeQuery}:${activeFocusGroupId ?? "all"}:${rankingRoutes.map(routeId).join(",")}`;
  const ranking = useRankingPipeline(rankingRoutes,
    resultKey,
    rankingKeys, routeRankingValue, restoredStages as RankingStage<RoutingSortKey>[] | undefined,
    `${state.displayMode}:${activeFocusGroupId ?? "all"}`);
  const hiddenTurnStageIndex = ranking.stages.findIndex(({ key }) => key === "bend_sum_rad");
  const hasHiddenTurnCondition = hiddenTurnStageIndex >= 0 || displaySort?.key === "bend_sum_rad";
  const displayRows = useMemo(() => sortRankingRows(applyGlobalLimit(ranking.result.rows, limit), displaySort?.key ?? null,
    displaySort?.direction ?? "ascending", routeRankingValue), [ranking.result.rows, displaySort, limit]);
  const workspaceScopes = (groups.length ? groups.map(group => ({ id: group.id,
    routes: sourceRoutes.filter(route => group.member_route_ids.includes(route.id)) })) : [{ id: "all", routes: sourceRoutes }]).map(scope => {
    const key = `${state.displayMode}:${scope.id}`;
    const saved = state.filterSnapshot?.ranking_scopes?.[scope.id];
    return { ...scope,
      stages: ranking.scopes[key]?.stages ?? (saved?.stages as RankingStage<RoutingSortKey>[] | undefined)
        ?? (!state.filterSnapshot?.ranking_scopes ? state.filterSnapshot?.stages as RankingStage<RoutingSortKey>[] | undefined : undefined) ?? [],
      sort: storedControls[key] ? storedControls[key].displaySort : saved ? saved.display_sort as RankingDisplaySort<RoutingSortKey>
        : !state.filterSnapshot?.ranking_scopes && state.filterSnapshot ? state.filterSnapshot.display_sort as RankingDisplaySort<RoutingSortKey>
        : { key: defaultMetric, direction: "ascending" } as RankingDisplaySort<RoutingSortKey> };
  });
  const captureFilter = state.bundle && state.resultTask ? () => captureRoutingWorkspace({
    problem_type: "routing", scene_name: state.bundle!.scene_name, source_experiment_id: state.loadedExperimentId,
    scene_version: { ...(state.filterSnapshot?.scene_version ?? {}), ...(state.bundle!.data_version ?? {}) },
    scope: { display_mode: "filtered", corridor_id: activeFocusGroupId, save_all_candidates: true, max_tortuosity: limit },
    context: { frame: state.bundle!.frame, task: state.resultTask, objective_names: state.bundle!.objective_names,
      metric_units: { min_building_clearance_m: "m", existing_line_crossing_count: "次", bend_sum_rad: "degree", max_turn_deg: "degree" },
      ...(corridorResult.snapshot ? { corridor_grouping: corridorResult.snapshot } : {}) },
  }, sourceRoutes, state.routeNumbers, workspaceScopes) : undefined;
  const localRows = workspaceScopes.flatMap(scope => rankThroughThresholds(scope.routes, scope.stages, routeRankingValue).rows);
  const workspaceRows = applyGlobalLimit(localRows, limit);
  const excludedByLimit = new Set(sourceRoutes.filter(route => !withinGlobalLimit(route, limit)).map(routeId));
  const selectable = (ids: readonly string[]) => showAllCorridorRoutes ? ids : ids.filter(id => !excludedByLimit.has(id));
  const workspaceRetainedIds = workspaceRows.filter(row => row.state === "active").map(row => row.item.id);
  const filteredSelection = workspaceRows.some(row => row.item.id === selectedId && row.state === "filtered") ? selectedId : null;
  useFilterCaseSource(String(resultKey), captureFilter ? { total: sourceRoutes.length, retained: workspaceRetainedIds.length,
    hasFilter: limit !== null || workspaceScopes.some(scope => hasRankingFilter(scope.routes, scope.stages, routeRankingValue)), capture: captureFilter } : null, onFilterSourceChange);
  function changeColumnSort(field: RoutingSortKey) {
    const next = nextRankingDisplaySort(displaySort, field);
    setDisplaySort(next);
    setActiveMetric(field);
    const direction = next?.direction ?? "original";
    ranking.open(field, direction);
    ranking.setStageDirection(field, direction);
  }
  function undoRankingStage() {
    const stage = ranking.stages.at(-1);
    ranking.undo();
    if (stage && displaySort?.key === stage.key) setDisplaySort(null);
  }
  function clearRanking() {
    ranking.clear();
    setDisplaySort(null);
  }
  function clearHiddenTurnCondition() {
    if (hiddenTurnStageIndex >= 0) ranking.remove(hiddenTurnStageIndex);
    if (displaySort?.key === "bend_sum_rad") setDisplaySort(null);
    if (activeMetric === "bend_sum_rad") setActiveMetric("tortuosity_k");
  }
  useEffect(() => { state.setParetoPage(0); }, [sourceKey]);
  function focusCorridor(groupId: string) {
    const group = groups.find((item) => item.id === groupId);
    const members = new Set(group?.member_route_ids ?? []);
    const points = sourceRoutes.filter((route) => members.has(route.id)).flatMap((route) => route.points);
    if (selectedId && !members.has(selectedId)) state.deselectRoute();
    updateView((current) => ({ ...current, mapMode: "grouped", showAllCorridorRoutes: false,
      focusGroupId: groupId,
      focusMemberIds: [...members],
      cameraCommand: { kind: "focus", points } }));
    state.setParetoPage(0);
  }
  function overviewCorridors() {
    updateView((current) => ({ ...current, focusGroupId: null, focusMemberIds: [], mapMode: "grouped", showAllCorridorRoutes: false,
      cameraCommand: { kind: "overview" } }));
  }
  // Group IDs can change after a geometry edit; keep the current view and only retarget the focus id.
  useEffect(() => {
    if (!focusGroupId || focusGroupId === activeFocusGroupId) return;
    updateView((current) => ({ ...current, focusGroupId: activeFocusGroupId,
      focusMemberIds: focusedGroup?.member_route_ids ?? [] }));
  }, [focusGroupId, activeFocusGroupId, focusedGroup]);
  const tableRows = displayRows;
  const pageCount = Math.max(1, Math.ceil(tableRows.length / ROUTING_PAGE_SIZE));
  const page = Math.min(state.paretoPage, pageCount - 1);
  const rows = tableRows.slice(page * ROUTING_PAGE_SIZE, (page + 1) * ROUTING_PAGE_SIZE);
  const activeIds = activeFocusGroupId || !groups.length ? rankingMapIds(displayRows, routeId, "retained") : workspaceRetainedIds;
  const pendingRouteIds = rankingRoutes.filter((route) => routeMetricsPending(route)).map(routeId);
  const effectiveMapMode = groups.length > 0 && (activeFocusGroupId === null || showAllCorridorRoutes) ? "grouped" : mapMode;
  const allCorridorRouteIds = rankingRoutes.map(routeId);
  const sourceIdSet = new Set(sourceRoutes.map(routeId));
  const corridorIds = new Set(allCorridorRouteIds);
  const manualShownIds = manualRouteIds?.filter((id) => sourceIdSet.has(id));
  const autoRankedIds = groups.length && showAllCorridorRoutes ? allCorridorRouteIds
    : effectiveMapMode === "grouped" && groups.length
      ? groupedMemberRouteIds(groups, activeIds, compared, activeFocusGroupId)
      : rankingMapIds(displayRows, routeId, effectiveMapMode);
  const rankedVisibleRouteIds = (manualShownIds?.filter((id) => corridorIds.has(id)) ?? autoRankedIds)
    .filter(id => showAllCorridorRoutes || !excludedByLimit.has(id));
  const computedVisibleIds = effectiveMapMode === "grouped" && manualRouteIds === null
    ? [...new Set([...rankedVisibleRouteIds, ...pendingRouteIds])]
    : rankedVisibleRouteIds;
  if (holding && frozenVisibleIds.current == null) frozenVisibleIds.current = computedVisibleIds;
  const protectedDisplay = protectDisplayedRoutes(computedVisibleIds, {
    holding, selectedId, retainedIds: activeIds, frozenVisibleIds: frozenVisibleIds.current,
  });
  const visibleRouteIds = protectedDisplay.ids;
  const visibleRouteKey = visibleRouteIds.join("\u001f");
  const retainedSet = new Set(activeIds);
  const shownIds = new Set(rankedVisibleRouteIds);
  function commitShown(next: Set<string>) {
    updateView((current) => ({ ...current, manualRouteIds: [...next], showAllCorridorRoutes: false,
      mapMode: current.mapMode === "top-ten" ? (groups.length ? "grouped" : "retained") : current.mapMode }));
  }
  function toggleDisplayed(scope: readonly string[]) {
    const otherCorridors = focusedGroup && !manualShownIds
      ? groupedMemberRouteIds(groups, workspaceRetainedIds, compared, null).filter((id) => !corridorIds.has(id))
      : [];
    const shown = new Set(manualShownIds ?? [...shownIds, ...otherCorridors, ...excludedByLimit]);
    const allOn = scope.length > 0 && scope.every((id) => shown.has(id));
    if (allOn) for (const id of scope) shown.delete(id);
    else for (const id of scope) shown.add(id);
    commitShown(shown);
  }
  const corridorView = useMemo<RoutingCorridorView | null>(() => {
    if (!groups.length || (effectiveMapMode !== "grouped" && activeFocusGroupId === null)) return null;
    const active = new Set(visibleRouteIds);
    const byId = new Map(sourceRoutes.map((route) => [route.id, route]));
    const bands = groups.filter((group) => !activeFocusGroupId || group.id === activeFocusGroupId).map((group) => ({ id: group.id, color: corridorColor(groups.indexOf(group)),
      routes: group.member_route_ids.filter((id) => active.has(id)).flatMap((id) => {
        const route = byId.get(id);
        return route ? [{ id, points: route.points }] : [];
      }) }));
    return { bands, paddingM: defaults.routing_result.corridor_visual_padding_m,
      focusedGroupId: activeFocusGroupId, showTowerDensity: false, cameraCommand };
  }, [effectiveMapMode, groups, visibleRouteKey, sourceRoutes, activeFocusGroupId, cameraCommand]);
  const spanColumns = selected ? visibleSpanColumns(selected.spans) : [];
  const turns = selected ? finiteEntries(selected.turns_deg) : [];
  const slopes = selected && !routeMetricsPending(selected) ? finiteEntries(selected.tower_slopes_deg) : [];
  const panelRef = useRef<HTMLElement>(null);
  // A restored case may start in detail view; never record that first frame as overview.
  const panelSizes = useRef<{ focused: boolean; overview: { width: number; height: number } | null; detail: { width: number; height: number } | null }>({ focused: activeFocusGroupId !== null, overview: null, detail: null });
  const [fixedHeights, setFixedHeights] = useState({ overview: false, detail: false });
  const panelView = activeFocusGroupId ? "detail" : "overview";
  const panel = useDraggablePanel(panelRef, {
    defaultSize: { width: DEFAULT_DETAIL_WIDTH, height: 600 },
    minSize: { width: 320, height: 160 },
    manageSize: false,
    topInset,
    margin: 0,
    resizeAnchor: "left",
    pinToRight: true,
    dockBottom: fixedHeights[panelView] ? undefined : 18,
    positionKey: panelView,
    initialPosition: (bounds, size) => ({
      x: Math.max(0, bounds.width - size.width),
      y: bounds.height - size.height - 18,
    }),
  });
  useLayoutEffect(() => {
    const frame = panel.frame;
    const focused = activeFocusGroupId !== null;
    const sizes = panelSizes.current;
    if (!frame || sizes.focused === focused) return;
    const outgoing = focused ? "overview" : "detail";
    const target = focused ? "detail" : "overview";
    sizes[outgoing] = { width: frame.width, height: frame.height };
    const requestedWidth = focused
      ? (sizes.detail?.width ?? DEFAULT_DETAIL_WIDTH)
      : (sizes.overview?.width ?? DEFAULT_OVERVIEW_WIDTH);
    const parent = panelRef.current?.offsetParent;
    const boundsWidth = parent instanceof HTMLElement ? parent.clientWidth : window.innerWidth;
    const nextWidth = Math.min(requestedWidth, Math.max(320, boundsWidth));
    const nextHeight = fixedHeights[target] ? (sizes[target]?.height ?? frame.height) : frame.height;
    sizes.focused = focused;
    panel.setFrame({ ...frame, x: Math.max(0, boundsWidth - nextWidth), width: nextWidth, height: nextHeight });
  }, [activeFocusGroupId, fixedHeights, panel.frame, panel.setFrame]);
  useEffect(() => {
    if (!panel.resizing || !panel.frame) return;
    const view = activeFocusGroupId ? "detail" : "overview";
    panelSizes.current[view] = { width: panel.frame.width, height: panel.frame.height };
  }, [activeFocusGroupId, panel.frame, panel.resizing]);
  useEffect(() => { onDisplayedRoutesChange(visibleRouteIds); }, [visibleRouteKey, onDisplayedRoutesChange]);
  useLayoutEffect(() => { onOutsideFilterChange?.(filteredSelection); }, [filteredSelection, onOutsideFilterChange]);
  useLayoutEffect(() => () => onOutsideFilterChange?.(null), [onOutsideFilterChange]);
  useEffect(() => () => onDisplayedRoutesChange([]), [onDisplayedRoutesChange]);
  useEffect(() => { onCorridorViewChange(corridorView); }, [corridorView, onCorridorViewChange]);
  useEffect(() => () => onCorridorViewChange(null), [onCorridorViewChange]);
  const countText = focusedGroup
    ? `走廊 ${groups.findIndex((group) => group.id === activeFocusGroupId) + 1} · ${rankingRoutes.length} 条 · 筛选后 ${activeIds.length} 条`
    : `${sourceRoutes.length} 条 · 筛选后 ${workspaceRetainedIds.length} 条`;
  function toggleCorridorRoutes() {
    updateView((current) => ({ ...current, mapMode: "grouped", showAllCorridorRoutes: !current.showAllCorridorRoutes, manualRouteIds: null }));
  }
  return <section ref={panelRef} className={["routing-results", panel.dragging ? "panel-dragging" : ""].filter(Boolean).join(" ")}
    style={{ ...panel.style, "--routing-panel-width": `${panel.frame?.width ?? DEFAULT_DETAIL_WIDTH}px`, width: hasReferences && !fixedHeights.overview ? DEFAULT_DETAIL_WIDTH : !activeFocusGroupId && !fixedHeights.overview ? "max-content" : panel.frame?.width ?? DEFAULT_DETAIL_WIDTH, ...(panel.frame && fixedHeights[panelView] ? { height: panel.frame.height } : {}), display: active && open ? undefined : "none" } as CSSProperties} aria-label="选线结果">
      <div className="routing-results-head panel-drag-handle" title="拖动选线结果" {...panel.dragHandleProps}>
        {activeFocusGroupId && <button type="button" className="corridor-back-icon" aria-label="返回走廊列表" title="返回走廊列表" onClick={overviewCorridors}>←</button>}
        <h2>{hasReferences ? "选线参考 · 未找到可行线" : groups.length ? "选线方案" : `选线方案 · ${portfolio ? modeCount(portfolio, state.displayMode) : `${front.length} 条线路}`}`}
          {groups.length > 0 && <> · <button type="button" className="corridor-count-toggle" aria-pressed={showAllCorridorRoutes}
            title={showAllCorridorRoutes ? "点击后地图仅显示筛选保留线路" : "点击后地图显示该范围内的全部线路；再次点击恢复筛选保留线路"}
            onClick={toggleCorridorRoutes}>{countText}</button></>}</h2>
      {!hasReferences && !groups.length && <RankingMapOptions mode={mapMode} onChange={setMapMode} grouped={false} showTopTen={false}
        retainedCount={activeIds.length} totalCount={sourceRoutes.length} />}
        <button type="button" className="agent-min" aria-label="关闭选线结果" title="关闭" onClick={onClose}>×</button>
      </div>

      {!activeFocusGroupId && <div className="routing-scene-brief" title="当前场景信息">
        <strong>{sceneName}</strong>{frame && <span>{frame.width} × {frame.height} 格 · {Math.abs(frame.transform[0]).toFixed(2)} m/格 · {frame.crs}</span>}
      </div>}
      {portfolio?.maxTortuosity != null && <p>旧版结果已按 K ≤ {portfolio.maxTortuosity} 筛选，仅显示原清单保存的方案。</p>}
      {groups.length > 0 && (!activeFocusGroupId || limit !== null) && <TortuosityLimit
        routes={sourceRoutes} value={limit} remaining={workspaceRetainedIds.length}
        onChange={next => {
          changeLimit(() => ({ limit: next }));
          updateView(current => ({ ...current, showAllCorridorRoutes: false }));
        }} />}
      {hasReferences && <RoutingReferences items={references!} state={state} />}
      {state.bundle?.relaxation && <RelaxationNotice relaxation={state.bundle.relaxation} selectedId={selectedId} />}
      {!hasReferences && (resultStale || state.constraintsPending) && <p role="status">{state.constraintsPending
        ? "当前工程约束已更新，线路指标待重新评价。" : "当前输入已变化，线路指标来自上次评价。"}</p>}
      {groups.length > 0 && !activeFocusGroupId && <section className="corridor-groups" aria-label="线路走廊分组">
        <div className="corridor-groups-head">
          <strong>走廊概览 · {groups.length} 组</strong>
          <label className="corridor-display-all"><DisplayCheck label="全选线路" title="取消后地图不再显示这些线路，再勾选要看的走廊或线路" scope={selectable(sourceRoutes.map(routeId))} shown={shownIds} onToggle={toggleDisplayed} />全选</label>
        </div>
        <div className="corridor-group-list">{groups.map((group, index) => {
          const retained = group.member_route_ids.filter((id) => retainedSet.has(id)).length;
          const memberIds = new Set(group.member_route_ids);
          const members = sourceRoutes.filter((route) => memberIds.has(route.id) && retainedSet.has(route.id));
          const metrics = averageCorridorMetrics(members);
          const representative = members.find(route => route.id === group.representative_route_id) ?? members[0];
          const color = corridorColor(index);
          return <div key={group.id} className="corridor-group-card" style={{ "--corridor-color": color } as CSSProperties}>
            <DisplayCheck label={`显示走廊 ${index + 1}`} title="勾选后显示该走廊的线路" scope={selectable(group.member_route_ids)} shown={shownIds} onToggle={toggleDisplayed} />
            <button type="button" className="corridor-group-button"
              title={`均值按当前保留方案计算：三维长度、投资预算，以及每条线路最大跨越档距的组内平均值。待评价线路不计入长度和跨越平均。成员到代表最大走向差 ${group.max_member_distance_m.toFixed(1)} m`}
              aria-pressed={activeFocusGroupId === group.id} onClick={() => focusCorridor(group.id)}>
              <span className="corridor-group-label">走廊 {index + 1} · 代表线路 {representative ? state.routeNumbers[representative.id] : "—"}</span>
              <span>方案 {group.member_route_ids.length} 条 · 当前保留 {retained} 条</span>
              <span>代表线路曲折系数 K {representative ? tortuosityText(representative) : "—"} · 平均投资预算 {formatFinite(metrics.budget, 2) || "—"} 万元</span>
              <span>平均线路长度 {formatFinite(metrics.length) || "—"} m · 平均单线最大跨越长度 {formatFinite(metrics.maxCrossing) || "—"} m</span>
              <span>成员到代表最大偏差 {formatFinite(group.max_member_distance_m)} m</span>
              {group.max_member_distance_m > corridorResult.snapshot!.config.corridor_similarity_m && <span title="组数上限导致此组包含较宽的线路走向">跨度较大</span>}
            </button>
          </div>;
        })}</div>
      </section>}
      {!hasReferences && (groups.length === 0 || activeFocusGroupId !== null) && <div className="routing-results-body">
      {!activeFocusGroupId && state.filterSnapshot && <p>已恢复筛选案例，可继续调整后另存。</p>}
      {!activeFocusGroupId && !state.filterSnapshot && !portfolio && <p role="status">
        {state.portfolio?.status === "failed" && state.portfolio.message ? state.portfolio.message : LEGACY_PORTFOLIO_MESSAGE}
      </p>}
      {portfolio && state.displayMode === "filtered" && portfolio.filteredRouteIds == null && <p role="status">{HISTORICAL_FILTER_MESSAGE}</p>}
      {portfolio && selectedId && outsideMode(portfolio, state.displayMode, selectedId) && <p role="status">所选线路不在当前显示档里，仍保持选中，对比列表没有移除。</p>}
      {!activeFocusGroupId && <div className="routing-sort-help"><span>地图随筛选实时更新，不受列表分页影响。</span>
        {portfolio && state.displayMode === "all" && <input aria-label="搜索线路编号" placeholder="线路序号或原始编号" value={state.routeQuery}
          onChange={(event) => state.setRouteQuery(event.target.value)} />}
      </div>}
      {corridorResult.error && <p role="status">走廊分组不可用：{corridorResult.error}，已显示原线路列表。</p>}
      {!activeFocusGroupId && typeof resultSummary?.generation_count === "number" && <p aria-label="选线实际预算">
        实际完成 {resultSummary.generation_count} 代，搜索评价 {String(resultSummary.evaluation_count)} 次（其中初始化 {String(resultSummary.initialization_evaluations)} 次）。
      </p>}
      {!activeFocusGroupId && flowNotice && <p aria-label="选线算法选择">{flowNotice}</p>}
      {(groups.length === 0 || activeFocusGroupId !== null) && (ranking.stages.length > 0 || hasHiddenTurnCondition) && <div className="routing-table-toolbar">
        {hasHiddenTurnCondition && <button type="button" onClick={clearHiddenTurnCondition}>清除旧转角条件</button>}
        <button type="button" disabled={!ranking.stages.length} onClick={undoRankingStage}>撤销上一轮</button>
        <button type="button" onClick={clearRanking}>清空筛选</button>
      </div>}
      <table className="ranking-results-table">
      <colgroup><col style={{ width: 26 }} /><col style={{ width: 76 }} />{fields.map(({ key }) => <col key={key} />)}</colgroup>
      <thead>
      <tr><th scope="col">对比</th><th scope="col"><div className="routing-number-header"><span>编号</span>
        <label title="取消后地图不再显示当前列表中的线路，再勾选要看的线路"><DisplayCheck label="全选线路" scope={selectable(rankingRoutes.map(routeId))} shown={shownIds} onToggle={toggleDisplayed} />全选</label>
        <label title="地图只显示当前排序结果的前十条，少于十条时按实际条数显示"><input type="checkbox" checked={mapMode === "top-ten"}
          onChange={(event) => updateView((current) => ({ ...current, manualRouteIds: null, mapMode: event.target.checked ? "top-ten" : groups.length ? "grouped" : "retained" }))} />只看前十</label></div></th>
        {fields.map(({ key, label }) => <th key={key} scope="col"><div className="ranking-header-stack">
          <RankingColumnHeader label={label} field={key} sort={displaySort} workflow={ranking}
            onSort={changeColumnSort} />
          {activeMetric === key && <RankingRangeHeader field={key} fields={fields} numericUnit={key === "min_building_clearance_m" ? "m" : key === "existing_line_crossing_count" ? "次" : undefined}
            valueOf={routeRankingValue} workflow={ranking} sort={displaySort}
            expanded={active && open && rangeExpanded} onExpandedChange={setRangeExpanded} />}
        </div></th>)}
      </tr></thead>
        <tbody>{rows.map(({ item: route, state: rowState, filteredAt }) => {
          const number = state.routeNumbers[route.id];
          return <tr key={route.id} className={rowState === "filtered" ? "ranking-filtered" : rowState === "unavailable" ? "ranking-unavailable" : undefined} aria-selected={route.id === selectedId}>
            <td><input type="checkbox" disabled={comparisonFrozen || comparisonDisabled(route.is_feasible === true && !routeMetricsPending(route), rowState === "filtered", compared.includes(route.id))} aria-label={`对比线路 ${number}`} checked={compared.includes(route.id)} onChange={() => toggleCompared(route.id)} /></td>
            <td><span className="routing-route-id"><DisplayCheck label={`显示线路 ${number}`} scope={selectable([route.id])} shown={shownIds} onToggle={toggleDisplayed} /><button type="button" aria-label={`线路 ${number}`} onClick={() => selectRoute(route.id)}>{number}{routeMetricsPending(route) ? " · 待评价" : route.is_feasible ? "" : " · 不可行"}</button></span>
              {rowState === "filtered" && <span>{filteredAt === null ? "超出全局 K 上限" : `已筛除·第${filteredAt}轮`}</span>}
              {rowState === "unavailable" && <span>指标不可用</span>}
              {routeMetricsPending(route) && <span>待评价</span>}
              {protectedDisplay.outsideFilter && route.id === selectedId && <span>已超出当前筛选条件</span>}
            </td>
            <td>{tortuosityText(route)}</td>
            <td>{investmentText(route)}</td><td>{routeMetricsPending(route) ? "待评价" : objectiveText(route.objectives.length_3d_m)}</td>
            <td>{routeMetricsPending(route) ? "待评价" : objectiveText(route.objectives.crossing_3d_m)}</td>
            {building && <td>{routeMetricsPending(route) ? "待评价" : objectiveText(route.objectives.building_clearance_deficit_m)}</td>}
            {hasCrossings && <td>{lineCrossingText(route)}</td>}
            <td>{buildingClearanceText(route)}</td>
          </tr>;
        })}
        </tbody></table>
      {pageCount > 1 && <div className="routing-sort-help">
        <button type="button" disabled={page === 0} onClick={() => state.setParetoPage(page - 1)}>上一页</button>
        <span>第 {page + 1} / {pageCount} 页，共 {tableRows.length} 条</span>
        <button type="button" disabled={page + 1 >= pageCount} onClick={() => state.setParetoPage(page + 1)}>下一页</button>
      </div>}
      {!rows.length && portfolio && state.displayMode === "filtered" && portfolio.counts.filtered === 0 && <p>
        {outcome || FILTERED_EMPTY_MESSAGE}
        {!outcome && state.resultTask?.building_clearance_filter_m != null && `。该任务设置了 ${state.resultTask.building_clearance_filter_m} m 建筑净距筛选。`}
      </p>}
      {!rows.length && !portfolio && <p>{outcome || "本次预算内未找到可行线路。可调整约束或计算预算后重试。"}</p>}
      {selected?.building_clearance && <p>建筑期望退距 {selected.building_clearance.target_m} m。
        {selected.building_clearance.status === "no_towers" ? "线路没有中间塔。" :
          selected.building_clearance.status === "no_buildings" ? "场景中没有已识别建筑。" :
          selected.building_clearance.status === "met" ? "全部塔基均已达标。" :
          `最近的是第 ${selected.building_clearance.nearest_tower} 基塔，塔基外缘距建筑 ${formatFinite(selected.building_clearance.capped_tower_gaps_m[selected.building_clearance.nearest_tower! - 1], 2)} m。`}
      </p>}
      {selected?.terrain_refinement && !routeMetricsPending(selected) && <div className="hud-note">
        <p>生成时微调 {selected.terrain_refinement.moved_towers} / {selected.points.length - 2} 基塔。
          三维线长变化 {formatFinite(selected.terrain_refinement.length_3d_m_delta, 2)} m，
          跨越长度变化 {formatFinite(selected.terrain_refinement.crossing_3d_m_delta, 2)} m。</p>
        {selected.terrain_refinement.max_slope_before_deg != null && selected.terrain_refinement.max_slope_after_deg != null && <p>
          最陡塔基 {formatFinite(selected.terrain_refinement.max_slope_before_deg)}° → {formatFinite(selected.terrain_refinement.max_slope_after_deg)}°。
        </p>}
        {selected.terrain_refinement.mean_range_before_m != null && <p>塔基平均高差 {formatFinite(selected.terrain_refinement.mean_range_before_m, 2)} m → {formatFinite(selected.terrain_refinement.mean_range_after_m, 2)} m。</p>}
      </div>}
      {selected && maxTurnText(selected) && <p>{maxTurnText(selected)}</p>}
      {selected && (spanColumns.length > 0 || turns.length > 0 || slopes.length > 0) && <details open><summary>当前线路：逐档与塔基指标</summary>
        {spanColumns.length > 0 && <table><thead><tr><th>档</th>{spanColumns.map((column) => <th key={column.key}>{column.label}</th>)}</tr></thead><tbody>
          {selected.spans.map((span, index) => <tr key={index}><td>{index + 1}</td>{spanColumns.map((column) => <td key={column.key}>{formatFinite(span[column.key])}</td>)}</tr>)}
        </tbody></table>}
        {turns.length > 0 && <p>塔位水平转角（°）：{turns.map((item) => `${item.index}：${item.text}`).join("、")}</p>}
        {slopes.length > 0 && <p>塔基最大坡度（°）：{slopes.map((item) => `${item.index}：${item.text}`).join("、")}</p>}
      </details>}
      </div>}
      <button type="button" className="panel-resize" aria-label="调整选线结果面板大小" title="拖动调整大小" {...panel.resizeHandleProps}
        onPointerDown={(event) => {
          setFixedHeights((current) => ({ ...current, [panelView]: true }));
          panel.resizeHandleProps.onPointerDown(event);
        }} />
    </section>;
}

function averageCorridorMetrics(routes: readonly RoutingSolution[]) {
  const average = (values: (number | null)[]) => {
    const valid = values.filter((value): value is number => value !== null && Number.isFinite(value));
    return valid.length ? valid.reduce((sum, value) => sum + value, 0) / valid.length : null;
  };
  const maxCrossing = (route: RoutingSolution) => {
    const values = route.spans.flatMap((span) => span.crossing_3d_m == null || !Number.isFinite(span.crossing_3d_m) ? [] : [span.crossing_3d_m]);
    return values.length ? Math.max(...values) : null;
  };
  return {
    length: average(routes.map((route) => routingMetricValue(route, "length_3d_m"))),
    budget: average(routes.map((route) => routingMetricValue(route, "tower_investment_wan"))),
    maxCrossing: average(routes.map((route) => routeMetricsPending(route) ? null : maxCrossing(route))),
  };
}

function tortuosityText(route: RoutingSolution): string {
  const value = routingMetricValue(route, "tortuosity_k");
  return value == null ? "数据异常" : value.toFixed(3);
}

function routeId(route: RoutingSolution): string { return route.id; }

function groupedMemberRouteIds(groups: readonly { id: string; member_route_ids: readonly string[] }[], activeIds: readonly string[],
  comparedIds: readonly string[], focusedGroupId: string | null): string[] {
  const active = new Set(activeIds);
  const scoped = focusedGroupId ? groups.filter((group) => group.id === focusedGroupId) : groups;
  const visible = scoped.flatMap((group) => {
    const members = group.member_route_ids.filter((id) => active.has(id));
    if (!focusedGroupId && !members.length && group.member_route_ids.length === 1) return [...group.member_route_ids];
    return members;
  });
  if (!focusedGroupId) for (const id of comparedIds) if (active.has(id) && !visible.includes(id)) visible.push(id);
  return visible;
}

function DisplayCheck({ label, title, scope, shown, onToggle }: {
  label: string; title?: string; scope: readonly string[]; shown: ReadonlySet<string>;
  onToggle: (ids: readonly string[]) => void;
}) {
  const count = scope.reduce((sum, id) => sum + (shown.has(id) ? 1 : 0), 0);
  return <input type="checkbox" aria-label={label} title={title} disabled={!scope.length} checked={scope.length > 0 && count === scope.length}
    ref={(node) => { if (node) node.indeterminate = count > 0 && count < scope.length; }}
    onPointerDown={(event) => event.stopPropagation()}
    onClick={(event) => event.stopPropagation()}
    onChange={() => onToggle(scope)} />;
}

function outsideMode(portfolio: RoutingPortfolio, mode: RoutingDisplayMode, selectedId: string): boolean {
  if (mode === "all") return !portfolio.routes.some((route) => route.id === selectedId);
  if (portfolio.filteredRouteIds == null) return false;
  return !portfolio.filteredRouteIds.includes(selectedId);
}

function countLabel(portfolio: RoutingPortfolio, mode: RoutingDisplayMode): string {
  if (mode === "filtered") return portfolio.counts.filtered == null ? "" : `${portfolio.counts.filtered} 条`;
  return `${portfolio.counts.all ?? 0} 条`;
}

function modeCount(portfolio: RoutingPortfolio, mode: RoutingDisplayMode): string {
  return `${ROUTING_MODES.find((item) => item.id === mode)?.label} ${countLabel(portfolio, mode)}`;
}
