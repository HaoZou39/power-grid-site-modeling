import { useFilterCaseSource, type FilterCaseSource } from "../results/use_filter_case_source.js";
import { captureFilterSnapshot } from "../results/filter_snapshot.js";
import type { RankingStage } from "../results/ranking_pipeline.js";
import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { useDraggablePanel } from "../map/use_draggable_panel";
import { buildingClearanceText, lineCrossingText, showLineCrossings, finiteEntries, routeRankingValue, maxTurnText, formatFinite, routeTortuosity, routingFlowMatchingNotice, visibleSpanColumns } from "./routing_result";
import type { RoutingSolution, RoutingSortKey } from "./routing_result";
import { FILTERED_EMPTY_MESSAGE, HISTORICAL_FILTER_MESSAGE, LEGACY_PORTFOLIO_MESSAGE, ROUTING_MODES, ROUTING_PAGE_SIZE, routingModeContent } from "./routing_portfolio";
import type { RoutingDisplayMode, RoutingPortfolio } from "./routing_portfolio";
import type { RoutingController } from "./use_routing_controller";
import { RankingColumnHeader, RankingMapOptions, nextRankingDisplaySort, type RankingDisplaySort, type RankingField, type RankingMapMode } from "../results/ranking_controls.js";
import { RankingRangeHeader } from "../results/ranking_range_control.js";
import { useRankingPipeline } from "../results/use_ranking_pipeline.js";
import { useScopedState } from "../results/use_scoped_state.js";
import { hasRankingFilter, rankingMapIds, sortRankingRows } from "../results/ranking_pipeline.js";
import defaults from "../../../config/default_config.json";
import { corridorMapRouteIds, groupRoutingCorridors, readCorridorSnapshot } from "./corridor_groups.js";
import type { RoutingCorridorView } from "./routing_layer.js";
import { corridorColor } from "./corridor_colors.js";
import type { SceneFrameInfo } from "../map/site_frame.js";

type Results = Pick<RoutingController, "resultLoad" | "filterSnapshot" | "resultTask" | "bundle" | "front" | "catalog" | "routeNumbers" | "loadedExperimentId" | "resultSummary" | "resultStale" | "selected" | "selectedId" | "compared" | "toggleCompared" | "selectRoute" | "deselectRoute" | "closeInspection"
  | "portfolio" | "displayMode" | "setDisplayMode" | "paretoPage" | "setParetoPage" | "routeQuery" | "setRouteQuery">;
const LEGACY_FIELDS: readonly RankingField<RoutingSortKey>[] = [
  { key: "tortuosity_k", label: "绕行系数 K" },
  { key: "tower_count", label: "新增塔位" },
  { key: "length_3d_m", label: "线路长度 m" },
  { key: "bend_sum_rad", label: "转角总和 °" },
  { key: "crossing_3d_m", label: "跨越长度 m" },
];
const ENGINEERING_FIELDS = LEGACY_FIELDS.filter(field => field.key !== "bend_sum_rad");
const objectiveText = (value: unknown, digits = 1) => formatFinite(value, digits) || "不可用";

export function RoutingResults({ active = true, state, sceneName, frame, onDisplayedRoutesChange, onCorridorViewChange, onFilterSourceChange }: {
  active?: boolean;
  sceneName: string;
  frame: SceneFrameInfo | null;
  onFilterSourceChange?: (source: FilterCaseSource | null) => void;
  state: Results;
  onDisplayedRoutesChange: (ids: string[]) => void;
  onCorridorViewChange: (view: RoutingCorridorView | null) => void;
}) {
  const { front, resultSummary, resultStale, selected, selectedId, compared, toggleCompared, selectRoute } = state;
  const flowNotice = routingFlowMatchingNotice(resultSummary);
  const portfolio = state.portfolio?.status === "complete" ? state.portfolio : null;
  const content = useMemo(() => portfolio ? routingModeContent(portfolio, state.displayMode, {
    query: state.routeQuery, page: 0, sort: null, pinnedIds: [],
  }) : null, [portfolio, state.displayMode, state.routeQuery]);
  const sourceRoutes = content?.allRoutes ?? (state.filterSnapshot ? state.catalog : front);
  const legacy = sourceRoutes.some(route => route.objectives && "bend_sum_rad" in route.objectives);
  const building = sourceRoutes.some(route => route.objectives?.building_clearance_deficit_m !== undefined);
  const hasCrossings = showLineCrossings(sourceRoutes, state.resultTask?.existing_power_lines, state.bundle?.objective_names);
  const crossingObjective = state.bundle?.objective_names?.includes("existing_line_crossing_count")
    || sourceRoutes.some(route => route.objectives && "existing_line_crossing_count" in route.objectives);
  const defaultMetric = crossingObjective ? "existing_line_crossing_count" : "tortuosity_k";
  const fields: RankingField<RoutingSortKey>[] = [...(legacy ? LEGACY_FIELDS : ENGINEERING_FIELDS)];
  if (building) fields.push({ key: "building_clearance_deficit_m", label: "建筑退距缺口 m" });
  if (hasCrossings) fields.push({ key: "existing_line_crossing_count", label: "既有线路交叉次数" });
  fields.push({ key: "min_building_clearance_m", label: "最小建筑净距（m）" });
  const groupable = state.displayMode === "filtered" && sourceRoutes.length > 0;
  const corridorResult = useMemo(() => {
    if (!groupable) return { snapshot: null, error: null };
    try {
      return { snapshot: readCorridorSnapshot(state.filterSnapshot?.context?.corridor_grouping, sourceRoutes)
        ?? groupRoutingCorridors(sourceRoutes, defaults.routing_result), error: null };
    } catch (error) {
      return { snapshot: null, error: error instanceof Error ? error.message : String(error) };
    }
  }, [groupable, sourceRoutes, state.filterSnapshot]);
  const groups = corridorResult.snapshot?.groups ?? [];
  const resultKey = state.resultLoad;
  const initialMetric = state.filterSnapshot?.display_sort?.key ?? state.filterSnapshot?.stages.at(-1)?.key;
  const [{ mapMode, focusGroupId, focusMemberIds, cameraCommand, showAllCorridorRoutes }, updateView] = useScopedState<{
    mapMode: RankingMapMode; focusGroupId: string | null; focusMemberIds: string[];
    cameraCommand: RoutingCorridorView["cameraCommand"]; showAllCorridorRoutes: boolean;
  }>(resultKey, state.displayMode, { mapMode: groups.length ? "grouped" : "retained",
    focusGroupId: null, focusMemberIds: [], cameraCommand: undefined, showAllCorridorRoutes: false });
  const [{ displaySort, activeMetric, rangeExpanded }, updateGroupControls] = useScopedState<{
    displaySort: RankingDisplaySort<RoutingSortKey>; activeMetric: RoutingSortKey; rangeExpanded: boolean;
  }>(resultKey,
    `${state.displayMode}:${focusGroupId ?? "all"}`, {
      displaySort: state.filterSnapshot ? state.filterSnapshot.display_sort as RankingDisplaySort<RoutingSortKey> : { key: defaultMetric, direction: "ascending" },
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
  const setMapMode = (mapMode: RankingMapMode) => updateView((current) => ({ ...current, mapMode }));
  const setDisplaySort = (displaySort: RankingDisplaySort<RoutingSortKey>) => updateGroupControls((current) => ({ ...current, displaySort }));
  const setActiveMetric = (activeMetric: RoutingSortKey) => updateGroupControls((current) => ({ ...current, activeMetric }));
  const setRangeExpanded = (rangeExpanded: boolean) => updateGroupControls((current) => ({ ...current, rangeExpanded }));
  const sourceKey = `${state.loadedExperimentId ?? "current"}:${state.displayMode}:${state.routeQuery}:${activeFocusGroupId ?? "all"}:${rankingRoutes.map(routeId).join(",")}`;
  const ranking = useRankingPipeline(rankingRoutes,
    resultKey,
    fields.map(({ key }) => key), routeRankingValue, state.filterSnapshot?.stages as RankingStage<RoutingSortKey>[] | undefined,
    `${state.displayMode}:${activeFocusGroupId ?? "all"}`);
  const displayRows = useMemo(() => sortRankingRows(ranking.result.rows, displaySort?.key ?? null,
    displaySort?.direction ?? "ascending", routeRankingValue), [ranking.result.rows, displaySort]);
  const captureFilter = state.bundle && state.resultTask ? () => captureFilterSnapshot({
    problem_type: "routing", scene_name: state.bundle!.scene_name, source_experiment_id: state.loadedExperimentId,
    scene_version: state.filterSnapshot?.scene_version ?? state.bundle!.data_version ?? {},
    scope: { ...(state.filterSnapshot?.scope ?? { display_mode: state.displayMode, query: state.routeQuery }),
      ...(activeFocusGroupId ? { corridor_id: activeFocusGroupId } : {}) },
    context: { frame: state.bundle!.frame, task: state.resultTask, objective_names: state.bundle!.objective_names, metric_units: { min_building_clearance_m: "m",
      ...(hasCrossings ? { existing_line_crossing_count: "次" } : {}),
      ...(legacy ? { bend_sum_rad: "degree", bend_sum_rad_raw: "radian" } : { max_turn_deg: "degree" }) },
      ...(corridorResult.snapshot ? { corridor_grouping: corridorResult.snapshot } : {}) },
  }, rankingRoutes.map((route) => ({ id: route.id, original_number: state.routeNumbers[route.id], data: { ...route, number: state.routeNumbers[route.id] },
    geometry: { points: route.points }, metrics: { ...(legacy ? { bend_sum_rad_raw: route.objectives.bend_sum_rad ?? null } : { max_turn_deg: route.max_turn_deg ?? null }),
      ...Object.fromEntries(fields.map(({ key }) => [key, routeRankingValue(route, key)])) } })),
  displayRows, routeId, ranking.stages, ranking.result.retainedByStage, displaySort) : undefined;
  useFilterCaseSource(sourceKey, captureFilter ? { total: rankingRoutes.length, retained: ranking.result.active.length,
    hasFilter: hasRankingFilter(rankingRoutes, ranking.stages, routeRankingValue), capture: captureFilter } : null, onFilterSourceChange);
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
  useEffect(() => { state.setParetoPage(0); }, [sourceKey]);
  function focusCorridor(groupId: string) {
    const group = groups.find((item) => item.id === groupId);
    const members = new Set(group?.member_route_ids ?? []);
    const points = sourceRoutes.filter((route) => members.has(route.id)).flatMap((route) => route.points);
    cameraGeometry.current = { groupId, routes: sourceRoutes };
    if (selectedId && !members.has(selectedId)) state.deselectRoute();
    updateView((current) => ({ ...current, mapMode: "grouped", showAllCorridorRoutes: false,
      focusGroupId: groupId,
      focusMemberIds: [...members],
      cameraCommand: { kind: "focus", points } }));
    state.setParetoPage(0);
  }
  function overviewCorridors() {
    cameraGeometry.current = { groupId: null, routes: null };
    updateView((current) => ({ ...current, focusGroupId: null, focusMemberIds: [], mapMode: "grouped", showAllCorridorRoutes: false,
      cameraCommand: { kind: "overview" } }));
  }
  // Group IDs can change after a geometry edit; keep focus with the group's surviving routes.
  useEffect(() => {
    if (!focusGroupId || focusGroupId === activeFocusGroupId) return;
    const points = focusedGroup
      ? sourceRoutes.filter((route) => focusedGroup.member_route_ids.includes(route.id)).flatMap((route) => route.points)
      : [];
    cameraGeometry.current = { groupId: activeFocusGroupId, routes: sourceRoutes };
    updateView((current) => ({ ...current, focusGroupId: activeFocusGroupId,
      focusMemberIds: focusedGroup?.member_route_ids ?? [],
      cameraCommand: activeFocusGroupId && points.length ? { kind: "focus", points } : { kind: "overview" } }));
  }, [focusGroupId, activeFocusGroupId, focusedGroup, sourceRoutes]);
  const tableRows = displayRows;
  const pageCount = Math.max(1, Math.ceil(tableRows.length / ROUTING_PAGE_SIZE));
  const page = Math.min(state.paretoPage, pageCount - 1);
  const rows = tableRows.slice(page * ROUTING_PAGE_SIZE, (page + 1) * ROUTING_PAGE_SIZE);
  const activeIds = rankingMapIds(displayRows, routeId, "retained");
  const pendingRouteIds = rankingRoutes.filter((route) => route.manual_edit_pending_evaluation).map(routeId);
  const effectiveMapMode = groups.length > 0 && (activeFocusGroupId === null || showAllCorridorRoutes) ? "grouped" : mapMode;
  const allCorridorRouteIds = rankingRoutes.map(routeId);
  const rankedVisibleRouteIds = groups.length && showAllCorridorRoutes ? allCorridorRouteIds
    : effectiveMapMode === "grouped" && groups.length
      ? corridorMapRouteIds(groups, activeIds, selectedId, compared, activeFocusGroupId)
      : rankingMapIds(displayRows, routeId, effectiveMapMode);
  // Edited geometry remains visible while its dependent metrics await reevaluation.
  const visibleRouteIds = effectiveMapMode === "grouped"
    ? [...new Set([...rankedVisibleRouteIds, ...pendingRouteIds])]
    : rankedVisibleRouteIds;
  const visibleRouteKey = visibleRouteIds.join("\u001f");
  const activeIdsKey = activeIds.join("\u001f");
  const retainedSet = new Set(activeIds);
  const corridorView = useMemo<RoutingCorridorView | null>(() => {
    if (!groups.length || (effectiveMapMode !== "grouped" && activeFocusGroupId === null)) return null;
    const singletonRouteIds = groups.filter((group) => group.member_route_ids.length === 1)
      .map((group) => group.member_route_ids[0]);
    const active = new Set(showAllCorridorRoutes ? sourceRoutes.map(routeId) : [...activeIds, ...pendingRouteIds, ...singletonRouteIds]);
    const byId = new Map(sourceRoutes.map((route) => [route.id, route]));
    const bands = groups.filter((group) => !activeFocusGroupId || group.id === activeFocusGroupId).map((group) => ({ id: group.id, color: corridorColor(groups.indexOf(group)),
      routes: group.member_route_ids.filter((id) => active.has(id)).flatMap((id) => {
        const route = byId.get(id);
        return route ? [{ id, points: route.points }] : [];
      }) }));
    return { bands, paddingM: defaults.routing_result.corridor_visual_padding_m,
      focusedGroupId: activeFocusGroupId, showTowerDensity: false, cameraCommand };
  }, [effectiveMapMode, groups, activeIdsKey, sourceRoutes, pendingRouteIds.join("\u001f"), activeFocusGroupId, showAllCorridorRoutes, cameraCommand]);
  const spanColumns = selected ? visibleSpanColumns(selected.spans) : [];
  const turns = selected ? finiteEntries(selected.turns_deg) : [];
  const slopes = selected ? finiteEntries(selected.tower_slopes_deg) : [];
  const [minimized, setMinimized] = useState(false);
  const panelRef = useRef<HTMLElement>(null);
  const cameraGeometry = useRef<{ groupId: string | null; routes: RoutingSolution[] | null }>({ groupId: null, routes: null });
  const panelSizes = useRef<{ focused: boolean; overview: { width: number; height: number } | null; detail: { width: number; height: number } | null }>({ focused: false, overview: null, detail: null });
  const [fixedHeights, setFixedHeights] = useState({ overview: false, detail: false });
  const measuredOverviewWidth = useRef<number | null>(null);
  const panel = useDraggablePanel(panelRef, {
    defaultSize: { width: 820, height: 600 },
    minSize: { width: 320, height: 160 },
    manageSize: false,
    topInset: 180,
    margin: 0,
    resizeAnchor: "left",
    initialPosition: (bounds, size) => ({
      x: Math.max(0, bounds.width - size.width),
      y: 180,
    }),
  });
  useEffect(() => {
    const frame = panel.frame;
    const focused = activeFocusGroupId !== null;
    const sizes = panelSizes.current;
    if (!frame || sizes.focused === focused) return;
    const outgoing = focused ? "overview" : "detail";
    const target = focused ? "detail" : "overview";
    sizes[outgoing] = { width: frame.width, height: frame.height };
    const requestedWidth = focused
      ? (sizes.detail?.width ?? Math.max(560, Math.round(frame.width * 1.25)))
      : (sizes.overview?.width ?? frame.width * 2);
    const parent = panelRef.current?.offsetParent;
    const boundsWidth = parent instanceof HTMLElement ? parent.clientWidth : window.innerWidth;
    const nextWidth = Math.min(requestedWidth, Math.max(320, boundsWidth));
    const nextHeight = fixedHeights[target] ? (sizes[target]?.height ?? frame.height) : frame.height;
    sizes.focused = focused;
    panel.setFrame({ ...frame, x: Math.max(0, boundsWidth - nextWidth), width: nextWidth, height: nextHeight });
  }, [activeFocusGroupId, fixedHeights, panel.frame, panel.setFrame]);
  useEffect(() => {
    const frame = panel.frame;
    if (activeFocusGroupId || !frame) return;
    const previousWidth = measuredOverviewWidth.current;
    measuredOverviewWidth.current = frame.width;
    if (previousWidth !== null && previousWidth !== frame.width && !panel.dragging && !panel.resizing) {
      const parent = panelRef.current?.offsetParent;
      const boundsWidth = parent instanceof HTMLElement ? parent.clientWidth : window.innerWidth;
      panel.setFrame({ ...frame, x: Math.max(0, boundsWidth - frame.width) });
    }
  }, [activeFocusGroupId, panel.frame, panel.dragging, panel.resizing, panel.setFrame]);
  useEffect(() => {
    if (!panel.resizing || !panel.frame) return;
    const view = activeFocusGroupId ? "detail" : "overview";
    panelSizes.current[view] = { width: panel.frame.width, height: panel.frame.height };
  }, [activeFocusGroupId, panel.frame, panel.resizing]);
  useEffect(() => { onDisplayedRoutesChange(visibleRouteIds); }, [visibleRouteKey, onDisplayedRoutesChange]);
  useEffect(() => () => onDisplayedRoutesChange([]), [onDisplayedRoutesChange]);
  useEffect(() => { onCorridorViewChange(corridorView); }, [corridorView, onCorridorViewChange]);
  useEffect(() => () => onCorridorViewChange(null), [onCorridorViewChange]);
  useEffect(() => {
    if (!focusedGroup || !activeFocusGroupId) {
      cameraGeometry.current = { groupId: null, routes: null };
      return;
    }
    if (cameraGeometry.current.groupId === activeFocusGroupId && cameraGeometry.current.routes === sourceRoutes) return;
    cameraGeometry.current = { groupId: activeFocusGroupId, routes: sourceRoutes };
    const members = new Set(focusedGroup.member_route_ids);
    const points = sourceRoutes.filter((route) => members.has(route.id)).flatMap((route) => route.points);
    if (points.length) updateView((current) => ({ ...current, cameraCommand: { kind: "focus", points } }));
  }, [activeFocusGroupId, focusedGroup, sourceRoutes]);
  function toggleMinimized() {
    setMinimized((value) => !value);
  }
  const countText = focusedGroup
    ? `走廊 ${groups.findIndex((group) => group.id === activeFocusGroupId) + 1} · ${rankingRoutes.length} 条 · 筛选后 ${ranking.result.active.length} 条`
    : `${sourceRoutes.length} 条 · 筛选后 ${ranking.result.active.length} 条`;
  function toggleCorridorRoutes() {
    updateView((current) => ({ ...current, mapMode: "grouped", showAllCorridorRoutes: !current.showAllCorridorRoutes }));
  }
  const panelView = activeFocusGroupId ? "detail" : "overview";
  return <section ref={panelRef} className={["routing-results", panel.dragging ? "panel-dragging" : "", minimized ? "minimized" : ""].filter(Boolean).join(" ")}
    style={{ ...panel.style, ...(panel.frame ? { width: panel.frame.width, ...(fixedHeights[panelView] ? { height: panel.frame.height } : {}) } : {}), display: active ? undefined : "none" }} aria-label="选线结果">
      <div className="routing-results-head panel-drag-handle" title="拖动选线结果" {...panel.dragHandleProps}>
        {activeFocusGroupId && <button type="button" className="corridor-back-icon" aria-label="返回走廊列表" title="返回走廊列表" onClick={overviewCorridors}>←</button>}
        <h2>{groups.length ? "选线方案" : `选线方案 · ${portfolio ? modeCount(portfolio, state.displayMode) : `${front.length} 条线路}`}`}
          {groups.length > 0 && <> · <button type="button" className="corridor-count-toggle" aria-pressed={showAllCorridorRoutes}
            title={showAllCorridorRoutes ? "点击后地图仅显示筛选保留线路" : "点击后地图显示该范围内的全部线路；再次点击恢复筛选保留线路"}
            onClick={toggleCorridorRoutes}>{countText}</button></>}</h2>
      {!groups.length && <RankingMapOptions mode={mapMode} onChange={setMapMode} grouped={false} showTopTen={false}
        retainedCount={activeIds.length} totalCount={sourceRoutes.length} />}
        <button type="button" className="agent-min" aria-label={minimized ? "展开选线结果" : "最小化选线结果"} title={minimized ? "展开" : "最小化"}
          onClick={toggleMinimized}>{minimized ? "▢" : "–"}</button>
      </div>
      {!minimized && (portfolio || !state.filterSnapshot) && <div className="routing-mode-switch" role="group" aria-label="线路显示档">
        {ROUTING_MODES.map((mode) => {
          const count = portfolio ? countLabel(portfolio, mode.id) : "";
          return <button key={mode.id} type="button" aria-pressed={state.displayMode === mode.id}
            onClick={() => state.setDisplayMode(mode.id)}>{mode.label}{count ? `：${count}` : ""}</button>;
        })}
      </div>}
      {!minimized && !activeFocusGroupId && <div className="routing-scene-brief" title="当前场景信息">
        <strong>{sceneName}</strong>{frame && <span>{frame.width} × {frame.height} 格 · {Math.abs(frame.transform[0]).toFixed(2)} m/格 · {frame.crs}</span>}
      </div>}
      {!minimized && groups.length > 0 && !activeFocusGroupId && <section className="corridor-groups" aria-label="线路走廊分组">
        <div className="corridor-groups-head">
          <strong>走廊概览 · {groups.length} 组</strong>
        </div>
        <div className="corridor-group-list">{groups.map((group, index) => {
          const retained = group.member_route_ids.filter((id) => retainedSet.has(id)).length;
          const memberIds = new Set(group.member_route_ids);
          const members = sourceRoutes.filter((route) => memberIds.has(route.id) && retainedSet.has(route.id));
          const metrics = averageCorridorMetrics(members);
          const color = corridorColor(index);
          return <button key={group.id} type="button" className="corridor-group-button"
            title={`均值按当前保留方案计算：曲折系数、三维长度、塔数，以及每条线路最大跨越档距的组内平均值。待评价线路不计入长度和跨越平均。成员到代表最大走向差 ${group.max_member_distance_m.toFixed(1)} m`}
            style={{ "--corridor-color": color } as CSSProperties}
            aria-pressed={activeFocusGroupId === group.id} onClick={() => focusCorridor(group.id)}>
            <span className="corridor-group-label">走廊 {index + 1} · 代表线路 {state.routeNumbers[group.representative_route_id] ?? "—"}</span>
            <span>方案 {group.member_route_ids.length} 条 · 当前保留 {retained} 条</span>
            <span>平均绕行系数 {formatFinite(metrics.tortuosity, 3) || "—"} · 平均新增塔位 {formatFinite(metrics.towers, 1) || "—"}</span>
            <span>平均线路长度 {formatFinite(metrics.length) || "—"} m · 平均单线最大跨越长度 {formatFinite(metrics.maxCrossing) || "—"} m</span>
            <span>成员到代表最大偏差 {formatFinite(group.max_member_distance_m)} m</span>
            {group.max_member_distance_m > corridorResult.snapshot!.config.corridor_similarity_m && <span title="组数上限导致此组包含较宽的线路走向">跨度较大</span>}
          </button>;
        })}</div>
      </section>}
      {!minimized && (groups.length === 0 || activeFocusGroupId !== null) && <div className="routing-results-body">
      {!activeFocusGroupId && (state.displayMode === "all" ? <p>帕累托解显示完整线路列表；切换到「筛选方案」可查看走廊分组。</p>
        : state.filterSnapshot ? <p>筛选案例：已恢复候选快照与轮次，可继续调整后另存。</p> : portfolio ? <p>切换显示不重新优化。</p>
        : <p role="status">{state.portfolio?.status === "failed" && state.portfolio.message ? state.portfolio.message : LEGACY_PORTFOLIO_MESSAGE}</p>)}
      {portfolio && state.displayMode === "filtered" && portfolio.filteredRouteIds == null && <p role="status">{HISTORICAL_FILTER_MESSAGE}</p>}
      {portfolio && selectedId && outsideMode(portfolio, state.displayMode, selectedId) && <p role="status">所选线路不在当前显示档里，仍保持选中，对比列表没有移除。</p>}
      {!activeFocusGroupId && <div className="routing-sort-help"><span>地图随筛选实时更新，不受列表分页影响。</span>
        {portfolio && state.displayMode === "all" && <input aria-label="搜索线路编号" placeholder="线路序号或原始编号" value={state.routeQuery}
          onChange={(event) => state.setRouteQuery(event.target.value)} />}
      </div>}
      {corridorResult.error && <p role="status">走廊分组不可用：{corridorResult.error}，已显示原线路列表。</p>}
      {resultStale && <p role="status">当前接入点或配置已修改，显示的是修改前的线路结果；请重新选线。</p>}
      {!activeFocusGroupId && typeof resultSummary?.generation_count === "number" && <p aria-label="选线实际预算">
        实际完成 {resultSummary.generation_count} 代，搜索评价 {String(resultSummary.evaluation_count)} 次（其中初始化 {String(resultSummary.initialization_evaluations)} 次）。
      </p>}
      {!activeFocusGroupId && flowNotice && <p aria-label="选线算法选择">{flowNotice}</p>}
      {ranking.stages.length > 0 && <div className="routing-table-toolbar">
        <button type="button" onClick={undoRankingStage}>撤销上一轮</button>
        <button type="button" onClick={clearRanking}>清空筛选</button>
      </div>}
      <table className="ranking-results-table">
      <colgroup><col style={{ width: 26 }} /><col style={{ width: 58 }} />{fields.map(({ key }) => <col key={key} />)}</colgroup>
      <thead>
      <tr><th scope="col">对比</th><th scope="col"><div className="routing-number-header"><span>编号</span>
        <label title="地图只显示当前排序结果的前十条，少于十条时按实际条数显示"><input type="checkbox" checked={mapMode === "top-ten"}
          onChange={(event) => setMapMode(event.target.checked ? "top-ten" : groups.length ? "grouped" : "retained")} />只看前十</label></div></th>
        {fields.map(({ key, label }) => <th key={key} scope="col"><div className="ranking-header-stack">
          <RankingColumnHeader label={label} field={key} sort={displaySort} workflow={ranking}
            onSort={changeColumnSort} />
          {activeMetric === key && <RankingRangeHeader field={key} fields={fields} numericUnit={key === "min_building_clearance_m" ? "m" : key === "existing_line_crossing_count" ? "次" : undefined}
            valueOf={routeRankingValue} workflow={ranking} sort={displaySort}
            expanded={active && rangeExpanded} onExpandedChange={setRangeExpanded} />}
        </div></th>)}
      </tr></thead>
        <tbody>{rows.map(({ item: route, state: rowState, filteredAt }) => {
          const number = state.routeNumbers[route.id];
          return <tr key={route.id} className={rowState === "filtered" ? "ranking-filtered" : rowState === "unavailable" ? "ranking-unavailable" : undefined} aria-selected={route.id === selectedId}>
            <td><input type="checkbox" disabled={!route.is_feasible} aria-label={`对比线路 ${number}`} checked={compared.includes(route.id)} onChange={() => toggleCompared(route.id)} /></td>
            <td><button type="button" aria-label={`线路 ${number}`} onClick={() => selectRoute(route.id)}>{number}{route.is_feasible === false ? " · 不可行" : ""}</button>
              {rowState === "filtered" && <span>已筛除·第{filteredAt}轮</span>}
              {rowState === "unavailable" && <span>指标不可用</span>}
              {route.manual_edit_pending_evaluation && <span>几何已编辑·待评价</span>}
            </td>
            <td>{tortuosityText(route)}</td>
            <td>{objectiveText(route.objectives.tower_count, 0)}</td><td>{route.manual_edit_pending_evaluation ? "待评价" : objectiveText(route.objectives.length_3d_m)}</td>
            {legacy && <td>{route.manual_edit_pending_evaluation ? "待评价" : objectiveText(typeof route.objectives.bend_sum_rad === "number" ? route.objectives.bend_sum_rad * 180 / Math.PI : null)}</td>}<td>{route.manual_edit_pending_evaluation ? "待评价" : objectiveText(route.objectives.crossing_3d_m)}</td>
            {building && <td>{route.manual_edit_pending_evaluation ? "待评价" : objectiveText(route.objectives.building_clearance_deficit_m)}</td>}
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
      {!rows.length && portfolio && state.displayMode === "filtered" && portfolio.counts.filtered === 0 && <p>{state.resultTask?.building_clearance_filter_m != null ? `没有通过 ${state.resultTask.building_clearance_filter_m} m 净距门槛和线路筛选的方案，可查看原始帕累托解。` : FILTERED_EMPTY_MESSAGE}</p>}
      {!rows.length && !portfolio && <p>本次预算内未找到可行线路。可调整约束或计算预算后重试。</p>}
      {selected?.building_clearance && <p>建筑期望退距 {selected.building_clearance.target_m} m。
        {selected.building_clearance.status === "no_towers" ? "线路没有中间塔。" :
          selected.building_clearance.status === "no_buildings" ? "场景中没有已识别建筑。" :
          selected.building_clearance.status === "met" ? "全部塔基均已达标。" :
          `最近的是第 ${selected.building_clearance.nearest_tower} 基塔，塔基外缘距建筑 ${formatFinite(selected.building_clearance.capped_tower_gaps_m[selected.building_clearance.nearest_tower! - 1], 2)} m。`}
      </p>}
      {selected?.terrain_refinement && <div className="hud-note">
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
      {!minimized && <button type="button" className="panel-resize" aria-label="调整选线结果面板大小" title="拖动调整大小" {...panel.resizeHandleProps}
        onPointerDown={(event) => {
          setFixedHeights((current) => ({ ...current, [panelView]: true }));
          panel.resizeHandleProps.onPointerDown(event);
        }} />}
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
    tortuosity: average(routes.map((route) => routeTortuosity(route).k)),
    length: average(routes.filter((route) => !route.manual_edit_pending_evaluation).map((route) => route.objectives.length_3d_m)),
    towers: average(routes.map((route) => route.objectives.tower_count)),
    maxCrossing: average(routes.filter((route) => !route.manual_edit_pending_evaluation).map(maxCrossing)),
  };
}

function tortuosityText(route: RoutingSolution): string {
  const value = routeTortuosity(route);
  return value.status === "invalid" || value.k == null ? "数据异常" : value.k.toFixed(3);
}

function routeId(route: RoutingSolution): string { return route.id; }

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
