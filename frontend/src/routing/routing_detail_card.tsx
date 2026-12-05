import type { SchemeProjection, SchemeScreenRect } from "../map/scheme_panel_geometry";
import { SchemeConnector } from "../map/scheme_connector";
import type { WorkspaceBounds } from "../map/scheme_connector";
import { useRef } from "react";
import type { RefObject } from "react";
import type { SchemePanelPlacement } from "../map/use_scheme_panel";
import type { SiteFrame } from "../map/site_frame";
import { useSchemePanel } from "../map/use_scheme_panel";
import { routingHoverText, towerEngineeringDetails, towerReadings } from "./routing_hover";
import type { RoutingInspection, RoutingMapState } from "./routing_layer";
import { formatFinite, maxTurnText, routeMetricsPending, visibleSpanColumns } from "./routing_result";
import type { RoutingSolution } from "./routing_result";
import { RoutingFavoriteAction } from "./routing_favorite_action";

export function RoutingDetailCard({ positionRef, obstacles, projection, workspaceBounds, selectionKey, route, target, state, frame, busy, towerEdit, addingTower, outsideFilter = false,
  onToggleTowerEdit, onAddTower, onRetry, onReview, compared, onToggleCompare, onAsk, onClose, zIndex, onBringToFront, onFavorite, onRemoveFavorite, favoriteSaving, favoriteId, favoriteDisabled, favoriteError }: {
  onFavorite: () => void; onRemoveFavorite: (id: string) => void; favoriteSaving: boolean; favoriteId: string | null; favoriteDisabled: boolean; favoriteError: string;
  positionRef: RefObject<SchemePanelPlacement | null>;
  obstacles: readonly SchemeScreenRect[] | null;
  projection: SchemeProjection | null; workspaceBounds: WorkspaceBounds | null;
  selectionKey: string;
  route: RoutingSolution; target: RoutingInspection; state: RoutingMapState; frame: SiteFrame;
  busy: boolean; towerEdit: boolean; addingTower: boolean; outsideFilter?: boolean; onToggleTowerEdit: () => void; onAddTower: () => void;
  onRetry: () => void; onReview: () => void;
  compared: boolean; onToggleCompare: () => void; onAsk: () => void; onClose: () => void;
  zIndex: number; onBringToFront: () => void;
}) {
  const panelRef = useRef<HTMLElement>(null);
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
  const spanSource = pending
    ? route.spans.map((span) => ({ horizontal_m: span.horizontal_m, length_3d_m: null, crossing_3d_m: null }))
    : route.spans;
  const spanColumns = visibleSpanColumns(spanSource);
  const spanTable = spanColumns.length > 0 && <table><thead><tr><th>档</th>{spanColumns.map(column => <th key={column.key}>{column.label}</th>)}</tr></thead><tbody>
    {spanSource.map((span, index) => <tr key={index}><td>{index + 1}</td>{spanColumns.map(column => <td key={column.key}>{formatFinite(span[column.key])}</td>)}</tr>)}
  </tbody></table>;
  const routeMetrics = <>{routeSummary && <p className="routing-inspection-text">{routeSummary}</p>}{maxTurn && <p>{maxTurn}</p>}</>;
  return <><SchemeConnector target={currentProjection?.target ?? null} cardBounds={panel.bounds} workspaceBounds={workspaceBounds} visible={true} /><aside ref={panelRef} aria-label="线路详情"
    className={["scheme-card scheme-detail-panel routing-detail-card", tower ? "routing-tower-card" : "", panel.dragging ? "panel-dragging" : "", panel.resizing ? "panel-resizing" : ""].filter(Boolean).join(" ")}
    style={{ ...panel.style, zIndex, visibility: panel.placed ? undefined : "hidden" }} onPointerDownCapture={onBringToFront} onFocusCapture={onBringToFront}
    onWheel={(event) => event.stopPropagation()}>
    <div className="scheme-card-head panel-drag-handle" {...panel.dragHandleProps}>
      <strong>{number ? `线路 ${number}` : "线路详情"}{tower && ` · 塔位 ${tower.number}`}</strong><button type="button" className="drawer-close" onClick={onClose}>关闭</button>
    </div>
    <div className="scheme-card-content">
      {tower ? <>
        <dl className="tower-terrain" aria-label="塔基地形">
          <div><dt>地面海拔</dt><dd>{tower.elevation ?? "—"}{pending && tower.elevation && <small>上次评价</small>}</dd></div>
          <div><dt title="塔基范围内最高与最低地面的高差，越小越平坦">塔基高差</dt><dd>{tower.relief ?? "—"}</dd></div>
          <div><dt title="塔基范围内最陡处的地形坡度">最大坡度</dt><dd>{tower.slope ?? "—"}</dd></div>
        </dl>
        <p className="tower-coordinates"><span>经度 {tower.longitude}</span><span>纬度 {tower.latitude}</span></p>
        {!pending && (!tower.elevation || !tower.relief || !tower.slope) && <p className="hud-note">— 表示暂无地形数据。</p>}
        {!pending && route.is_feasible === false && <p className="hud-evaluation">本线路不可行。</p>}
        {state.resultStale && !pending && <p className="hud-evaluation">当前显示上次配置的结果。</p>}
        <details key={`${route.id}-${tower.number}`}><summary>更多指标</summary>
          <p className="hud-note">塔基高差是塔基范围内最高与最低地面的高程差，越小越平坦。</p>
          {towerEngineeringDetails(route, tower.number - 1).map(line => <p key={line}>{line}</p>)}
          {routeMetrics}
          {spanTable && <><p className="hud-kicker">逐档指标</p>{spanTable}</>}
        </details>
      </> : <>
        <p className="hud-kicker">{target.kind === "endpoint" ? "接入点信息" : "线路信息"}</p>
        {detail && <p className="routing-inspection-text">{detail}</p>}
        {routeSummary && <p className="hud-kicker">线路指标</p>}{routeMetrics}
      </>}
      {towerEdit && <p className="hud-note">{addingTower ? "点击线路档段放置新塔位。" : "拖动塔位可调整位置。"}结束编辑后重新评价。</p>}
      {route.evaluation_error && <p className="hud-evaluation error">重新评价失败：{route.evaluation_error} <button type="button" onClick={onRetry}>重试</button></p>}
      {!towerEdit && route.constraint_review_pending && <p className="hud-evaluation">当前工程约束已修改，本线路指标待重新评价。 <button type="button" onClick={onReview}>重新评价旧方案</button></p>}
      {!towerEdit && route.manual_edit_pending_evaluation && !route.constraint_review_pending && !route.evaluation_error && <p className="hud-evaluation">工程指标待重新评价。</p>}
      {outsideFilter && <p className="hud-evaluation">已超出当前筛选条件</p>}
      <div className="hud-actions">
        <RoutingFavoriteAction key={`${route.id}:${favoriteId ?? ""}`} favoriteId={favoriteId} busy={favoriteDisabled}
          saving={favoriteSaving} onSave={onFavorite} onRemove={onRemoveFavorite} />
        <button type="button" disabled={pending || !route.is_feasible} onClick={onToggleCompare}>{compared ? "移出对比" : "加入对比"}</button>
        <button type="button" onClick={onAsk}>问 AI</button>
        <button type="button" aria-pressed={towerEdit} disabled={busy} onClick={onToggleTowerEdit}>{towerEdit ? "结束塔位编辑" : "拖动塔位"}</button>
        {(towerEdit || !tower) && <button type="button" aria-pressed={addingTower} disabled={busy || !towerEdit} onClick={onAddTower}>{addingTower ? "取消添加" : "添加塔位"}</button>}
      </div>
      {favoriteError && <p className="hud-evaluation error" role="alert">{favoriteError}</p>}
      {!tower && spanTable && <details><summary>逐档指标</summary>{spanTable}</details>}
    </div>
    <button type="button" className="panel-resize" aria-label="调整线路详情面板大小" title="调整大小" {...panel.resizeHandleProps} />
  </aside></>;
}
