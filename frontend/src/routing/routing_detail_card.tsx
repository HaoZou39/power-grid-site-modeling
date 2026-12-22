import { comparisonDisabled } from "../results/ranking_pipeline.js";
import type { SchemeProjection, SchemeScreenRect } from "../map/scheme_panel_geometry";
import { SchemeConnector } from "../map/scheme_connector";
import type { WorkspaceBounds } from "../map/scheme_connector";
import { useEffect, useRef } from "react";
import type { RefObject } from "react";
import type { SchemePanelPlacement } from "../map/use_scheme_panel";
import type { SiteFrame } from "../map/site_frame";
import { useSchemePanel } from "../map/use_scheme_panel";
import { routingHoverText, towerEngineeringDetails, towerReadings, worstTowerRelief } from "./routing_hover";
import type { RoutingInspection, RoutingMapState } from "./routing_layer";
import { TOWER_COST_SCOPE, formatFinite, maxTurnText, provisionalBudgetNote, routeMetricsPending, routingViolationLines, visibleSpanColumns } from "./routing_result";
import type { RoutingSolution, TowerType } from "./routing_result";
import { RoutingSpanTable } from "./routing_span_table";
import { RoutingFavoriteAction } from "./routing_favorite_action";

export function RoutingDetailCard({ adjustmentPanel, positionRef, obstacles, projection, workspaceBounds, selectionKey, route, target, state, frame, busy, towerEdit, addingTower, deletingTower, canRestore, task, outsideFilter = false, comparisonFrozen = false,
  onChangeTowerType, towerTypeDisabled, onToggleTowerEdit, onDragTower, onAddTower, onDeleteTower, onRestore, onRetry, onReview, compared, onToggleCompare, onAsk, onClose, zIndex, onBringToFront, onFavorite, onRemoveFavorite, favoriteSaving, favoriteId, favoriteDisabled, favoriteError }: {
  adjustmentPanel: React.ReactNode;
  onFavorite: () => void; onRemoveFavorite: (id: string) => void; favoriteSaving: boolean; favoriteId: string | null; favoriteDisabled: boolean; favoriteError: string;
  positionRef: RefObject<SchemePanelPlacement | null>;
  obstacles: readonly SchemeScreenRect[] | null;
  projection: SchemeProjection | null; workspaceBounds: WorkspaceBounds | null;
  selectionKey: string;
  route: RoutingSolution; target: RoutingInspection; state: RoutingMapState; frame: SiteFrame;
  busy: boolean; towerEdit: boolean; addingTower: boolean; deletingTower: boolean; canRestore: boolean; task?: Record<string, unknown> | null; outsideFilter?: boolean; comparisonFrozen?: boolean; onToggleTowerEdit: () => void; onDragTower: () => void; onAddTower: () => void; onDeleteTower: () => void; onRestore: () => void;
  onChangeTowerType: (index: number, type: TowerType | null) => void; towerTypeDisabled: boolean;
  onRetry: () => void; onReview: () => void;
  compared: boolean; onToggleCompare: () => void; onAsk: () => void; onClose: () => void;
  zIndex: number; onBringToFront: () => void;
}) {
  const panelRef = useRef<HTMLElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  const currentProjection = projection?.target.schemeId === route.id ? projection : null;
  const anchor = currentProjection?.anchor ?? null;
  const panel = useSchemePanel(panelRef, {
    defaultSize: { width: 360, height: target.kind === "tower" ? 285 : 460 }, minSize: { width: 300, height: target.kind === "tower" ? 240 : 280 },
    anchor, obstacles, positionRef, selectionKey, waitForAnchor: true,
  });
  const tower = target.kind === "tower" && target.pointIndex !== undefined ? towerReadings(route, target.pointIndex, frame) : null;
  const properties = target.kind === "endpoint" ? { kind: "endpoint", route_id: route.id, endpoint: target.endpoint }
    : { kind: "route", route_id: route.id };
  const detail = target.kind === "tower" ? null : routingHoverText(properties, state, frame, target.spanIndex ?? null);
  const routeSummary = target.kind !== "route" && routingHoverText({ kind: "route", route_id: route.id }, state, frame);
  const maxTurn = maxTurnText(route);
  const number = state.routeNumbers?.[route.id];
  const pending = routeMetricsPending(route);
  const radius = task?.tower_radius_m;
  const footprint = typeof radius === "number" && Number.isFinite(radius) && radius > 0 ? `本塔半径 ${radius} m 内` : "本塔占地范围内";
  const worst = target.kind === "route" ? worstTowerRelief(route) : null;
  const infeasible = !pending && route.is_feasible === false;
  const violationLines = routingViolationLines(route, task);
  useEffect(() => {
    if (infeasible && contentRef.current) contentRef.current.scrollTop = 0;
  }, [infeasible, selectionKey]);
  const spanSource = pending
    ? route.spans.map((span) => ({ horizontal_m: span.horizontal_m, length_3d_m: null, crossing_3d_m: null }))
    : route.spans;
  const spanTable = visibleSpanColumns(spanSource).length > 0 && <RoutingSpanTable spans={spanSource} />;
  const routeMetrics = <>{routeSummary && <p className="routing-inspection-text">{routeSummary}</p>}{maxTurn && <p>{maxTurn}</p>}</>;
  return <><SchemeConnector target={currentProjection?.target ?? null} cardBounds={panel.bounds} workspaceBounds={workspaceBounds} visible={true} /><aside ref={panelRef} aria-label="线路详情"
    className={["scheme-card scheme-detail-panel routing-detail-card", tower ? "routing-tower-card" : "", panel.dragging ? "panel-dragging" : "", panel.resizing ? "panel-resizing" : ""].filter(Boolean).join(" ")}
    style={{ ...panel.style, zIndex, visibility: panel.placed ? undefined : "hidden" }} onPointerDownCapture={onBringToFront} onFocusCapture={onBringToFront}
    onWheel={(event) => event.stopPropagation()}>
    <div className="scheme-card-head panel-drag-handle" {...panel.dragHandleProps}>
      <strong>{number ? `线路 ${number}` : "线路详情"}{tower && ` · ${tower.name}`}</strong><button type="button" className="drawer-close" disabled={towerEdit} onClick={onClose}>关闭</button>
    </div>
    <div className="scheme-card-content" ref={contentRef}>
      {infeasible && <section className="hud-evaluation error routing-infeasibility" aria-label="线路不可行原因">
        <strong>线路不可行</strong>
        {violationLines.length > 0
          ? <ul>{violationLines.map((line, index) => <li key={index}>{line}</li>)}</ul>
          : <p>这份评价报告没有记录具体原因。</p>}
      </section>}
      {tower ? <>
        <label>计价塔型 <select aria-label="计价塔型" disabled={busy || towerEdit || towerTypeDisabled}
          value={route.points[tower.number].tower_type_override ?? ""}
          onChange={event => onChangeTowerType(tower.number, event.target.value as TowerType || null)}>
          <option value="">自动判定</option><option value="straight">普通直塔</option>
          <option value="turn">转角塔</option><option value="steel_pipe">钢管塔</option>
        </select></label>
        <dl className="tower-terrain" aria-label="塔基地形">
          <div><dt>地面海拔</dt><dd>{tower.elevation ?? "—"}{pending && tower.elevation && <small>上次评价</small>}</dd></div>
          <div><dt title="塔基范围内最高与最低地面的高差，越小越平坦">塔基高差</dt><dd>{tower.relief ?? "—"}</dd></div>
          <div><dt title="塔基范围内最陡处的地形坡度">最大坡度</dt><dd>{tower.slope ?? "—"}</dd></div>
        </dl>
        {tower.cost && <p>水平转角 {formatFinite(tower.cost.turn_deg, 2)}° · 基础单价 {tower.cost.base_wan ?? "—"} 万元/基{typeof tower.cost.icing_cost_multiplier === "number" && ` × ${tower.cost.icing_cost_multiplier}`} · 计入造价 {tower.cost.investment_wan ?? "—"} 万元{tower.cost.icing_cost_provisional && "（暂估）"}</p>}
        {tower.cost && <><p>整线杆塔造价 {route.objectives.tower_investment_wan ?? "—"} 万元{provisionalBudgetNote(route)}</p><p className="hud-note">{TOWER_COST_SCOPE}</p></>}
        <p className="hud-note">塔基高差取{footprint}最高点与最低点的高度差。</p>
        {tower.generation && <p className="hud-note" aria-label="生成时塔位微调">
          生成时塔基高差 {formatFinite(tower.generation.before, 2)} → {formatFinite(tower.generation.after, 2)} m
          <br />{tower.generation.displacement === null ? "水平位移未记录" : `距原位 ${formatFinite(tower.generation.displacement, 2)} m（水平）`}
        </p>}
        <p className="tower-coordinates"><span>经度 {tower.longitude}</span><span>纬度 {tower.latitude}</span></p>
        {!pending && (!tower.elevation || !tower.relief || !tower.slope) && <p className="hud-note">— 表示暂无地形数据。</p>}
        <details key={`${route.id}-${tower.number}`}><summary>更多指标</summary>
          {towerEngineeringDetails(route, tower.number - 1).map(line => <p key={line}>{line}</p>)}
          {routeMetrics}
          {spanTable && <><p className="hud-kicker">逐档指标</p>{spanTable}</>}
        </details>
      </> : <>
        <p className="hud-kicker">{target.kind === "endpoint" ? "接入点信息" : "线路信息"}</p>
        {detail && <p className="routing-inspection-text">{detail}</p>}
        {target.kind === "route" && "tower_investment_wan" in route.objectives && <p className="hud-note">{TOWER_COST_SCOPE}</p>}
        {!pending && (route.existing_line_crossing_count ?? 0) > 0 && <p className="hud-note">与既有线路的平面交叉处仍需校核垂直净空。</p>}
        {target.kind === "route" && !pending && route.points.length > 2 && (worst
          ? <div className="hud-actions" aria-label="线路塔基高差"><span>{worst.partial ? "已评价塔位中最大高差" : "最大塔基高差"} {formatFinite(worst.rangeM, 2)} m</span>
            <button type="button" disabled={towerEdit} onClick={() => state.onSelect(route.id, { kind: "tower", pointIndex: worst.number })}>查看 {worst.number} 号塔</button>
          </div> : <p className="hud-note">塔基高差暂无数据。</p>)}
        {routeSummary && <p className="hud-kicker">线路指标</p>}{routeMetrics}
      </>}
      {task && <p className="hud-note">{task.engineering_rules_version === 1
        ? `${String(task.voltage_kv)} kV · 规划中心线筛查 · 边导线净距待核` : "历史规则评价"}</p>}
      {route.evaluation_error && <p className="hud-evaluation error">重新评价失败：{route.evaluation_error} {!towerEdit && <button type="button" onClick={onRetry}>重试</button>}</p>}
      {!towerEdit && route.constraint_review_pending && <p className="hud-evaluation">当前工程约束已修改，本线路指标待重新评价。 <button type="button" onClick={onReview}>重新评价旧方案</button></p>}
      {!towerEdit && route.manual_edit_pending_evaluation && !route.constraint_review_pending && !route.evaluation_error &&
        <p className="hud-evaluation">工程指标待重新评价。 <button type="button" disabled={busy} onClick={onRetry}>重新评价本线路</button></p>}
      {outsideFilter && <p className="hud-evaluation">已超出当前筛选条件</p>}
      <div className="hud-actions">
        <RoutingFavoriteAction key={`${route.id}:${favoriteId ?? ""}`} favoriteId={favoriteId} busy={favoriteDisabled}
          saving={favoriteSaving} onSave={onFavorite} onRemove={onRemoveFavorite} />
        <button type="button" disabled={comparisonFrozen || comparisonDisabled(route.is_feasible === true && !pending, outsideFilter, compared)} onClick={onToggleCompare}>{compared ? "移出对比" : "加入对比"}</button>
        <button type="button" onClick={onAsk}>问 AI</button>
      </div>
      {adjustmentPanel}
      {favoriteError && <p className="hud-evaluation error" role="alert">{favoriteError}</p>}
      <div className="hud-actions">
        <button type="button" disabled={busy} onClick={onToggleTowerEdit}>{towerEdit ? "结束塔位编辑" : "编辑塔位"}</button>
        {towerEdit && <>
          <button type="button" aria-pressed={!addingTower && !deletingTower} disabled={busy} onClick={onDragTower}>拖动塔位</button>
          <button type="button" aria-pressed={addingTower} disabled={busy} onClick={onAddTower}>添加塔位</button>
          <button type="button" aria-pressed={deletingTower} disabled={busy} onClick={onDeleteTower}>删除塔位</button>
        </>}
        {canRestore && <button type="button" disabled={busy || towerEdit} onClick={onRestore}>恢复初始线路</button>}
      </div>
      {towerEdit && <p className="hud-note">{deletingTower ? "点击当前线路的中间塔位即可删除，起点和终点不能删除。" : addingTower ? "点击地图，在最近档段插入塔位。" : "拖动当前线路上的塔位。地图仍可平移和缩放。"}</p>}
      {!tower && spanTable && <details><summary>逐档指标</summary>{spanTable}</details>}
    </div>
    <button type="button" className="panel-resize" aria-label="调整线路详情面板大小" title="调整大小" {...panel.resizeHandleProps} />
  </aside></>;
}
