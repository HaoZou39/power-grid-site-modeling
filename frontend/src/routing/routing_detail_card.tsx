import type { SchemeProjection, SchemeScreenRect } from "../map/scheme_panel_geometry";
import { SchemeConnector } from "../map/scheme_connector";
import type { WorkspaceBounds } from "../map/scheme_connector";
import { useRef } from "react";
import type { RefObject } from "react";
import type { SchemePanelPlacement } from "../map/use_scheme_panel";
import type { SiteFrame } from "../map/site_frame";
import { useSchemePanel } from "../map/use_scheme_panel";
import { routingHoverText } from "./routing_hover";
import type { RoutingInspection, RoutingMapState } from "./routing_layer";
import { formatFinite, maxTurnText, routeMetricsPending, routingViolationLines, visibleSpanColumns } from "./routing_result";
import type { RoutingSolution } from "./routing_result";
import { RoutingFavoriteAction } from "./routing_favorite_action";

export function RoutingDetailCard({ positionRef, obstacles, projection, workspaceBounds, selectionKey, route, target, state, frame, busy, towerEdit, addingTower, deletingTower, canRestore, task, outsideFilter = false,
  onToggleTowerEdit, onDragTower, onAddTower, onDeleteTower, onRestore, onRetry, onReview, compared, onToggleCompare, onAsk, onClose, zIndex, onBringToFront, onFavorite, onRemoveFavorite, favoriteSaving, favoriteId, favoriteDisabled, favoriteError }: {
  onFavorite: () => void; onRemoveFavorite: (id: string) => void; favoriteSaving: boolean; favoriteId: string | null; favoriteDisabled: boolean; favoriteError: string;
  positionRef: RefObject<SchemePanelPlacement | null>;
  obstacles: readonly SchemeScreenRect[] | null;
  projection: SchemeProjection | null; workspaceBounds: WorkspaceBounds | null;
  selectionKey: string;
  route: RoutingSolution; target: RoutingInspection; state: RoutingMapState; frame: SiteFrame;
  busy: boolean; towerEdit: boolean; addingTower: boolean; deletingTower: boolean; canRestore: boolean; task?: Record<string, unknown> | null; outsideFilter?: boolean; onToggleTowerEdit: () => void; onDragTower: () => void; onAddTower: () => void; onDeleteTower: () => void; onRestore: () => void;
  onRetry: () => void; onReview: () => void;
  compared: boolean; onToggleCompare: () => void; onAsk: () => void; onClose: () => void;
  zIndex: number; onBringToFront: () => void;
}) {
  const panelRef = useRef<HTMLElement>(null);
  const currentProjection = projection?.target.schemeId === route.id ? projection : null;
  const anchor = currentProjection?.anchor ?? null;
  const panel = useSchemePanel(panelRef, {
    defaultSize: { width: 360, height: 460 }, minSize: { width: 300, height: 280 },
    anchor, obstacles, positionRef, selectionKey, waitForAnchor: true,
  });
  const properties = target.kind === "tower" ? { kind: "tower", route_id: route.id, point_index: target.pointIndex }
    : target.kind === "endpoint" ? { kind: "endpoint", endpoint: target.endpoint }
    : { kind: "route", route_id: route.id };
  const detail = routingHoverText(properties, state, frame, target.spanIndex ?? null);
  const routeSummary = target.kind === "route" ? null : routingHoverText({ kind: "route", route_id: route.id }, state, frame);
  const maxTurn = maxTurnText(route);
  const number = state.routeNumbers?.[route.id];
  const spanSource = routeMetricsPending(route)
    ? route.spans.map((span) => ({ horizontal_m: span.horizontal_m, length_3d_m: null, crossing_3d_m: null }))
    : route.spans;
  const spanColumns = visibleSpanColumns(spanSource);
  return <><SchemeConnector target={currentProjection?.target ?? null} cardBounds={panel.bounds} workspaceBounds={workspaceBounds} visible={true} /><aside ref={panelRef} aria-label="线路详情"
    className={["scheme-card scheme-detail-panel routing-detail-card", panel.dragging ? "panel-dragging" : "", panel.resizing ? "panel-resizing" : ""].filter(Boolean).join(" ")}
    style={{ ...panel.style, zIndex, visibility: panel.placed ? undefined : "hidden" }} onPointerDownCapture={onBringToFront} onFocusCapture={onBringToFront}
    onWheel={(event) => event.stopPropagation()}>
    <div className="scheme-card-head panel-drag-handle" {...panel.dragHandleProps}>
      <strong>{number ? `线路 ${number}` : "线路详情"}</strong><button type="button" className="drawer-close" disabled={towerEdit} onClick={onClose}>关闭</button>
    </div>
    <div className="scheme-card-content">
      <p className="hud-kicker">{target.kind === "tower" ? "塔位信息" : target.kind === "endpoint" ? "接入点信息" : "线路信息"}</p>
      {detail && <p className="routing-inspection-text">{detail}</p>}
      {routeSummary && <><p className="hud-kicker">线路指标</p><p className="routing-inspection-text">{routeSummary}</p></>}
      {maxTurn && <p>{maxTurn}</p>}
      {towerEdit && <p className="hud-evaluation">结束塔位编辑后重新评价。</p>}
      {route.evaluation_error && <p className="hud-evaluation error">重新评价失败：{route.evaluation_error} {!towerEdit && <button type="button" onClick={onRetry}>重试</button>}</p>}
      {!towerEdit && route.constraint_review_pending && <p className="hud-evaluation">当前工程约束已修改，本线路指标待重新评价。 <button type="button" onClick={onReview}>重新评价旧方案</button></p>}
      {!towerEdit && route.manual_edit_pending_evaluation && !route.evaluation_error && <p className="hud-evaluation">工程指标待重新评价。</p>}
      {outsideFilter && <p className="hud-evaluation">已超出当前筛选条件</p>}
      {!routeMetricsPending(route) && route.is_feasible === false && <div>
        <p className="hud-kicker">工程约束违反原因</p>
        {routingViolationLines(route, task).map((line, index) => <p key={`${index}:${line}`} className="routing-inspection-text">{line}</p>)}
      </div>}
      <div className="hud-actions">
        <RoutingFavoriteAction key={`${route.id}:${favoriteId ?? ""}`} favoriteId={favoriteId} busy={favoriteDisabled}
          saving={favoriteSaving} onSave={onFavorite} onRemove={onRemoveFavorite} />
        <button type="button" disabled={routeMetricsPending(route) || !route.is_feasible} onClick={onToggleCompare}>{compared ? "移出对比" : "加入对比"}</button>
        <button type="button" onClick={onAsk}>问 AI</button>
      </div>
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
      {spanColumns.length > 0 && <details><summary>逐档指标</summary>
        <table><thead><tr><th>档</th>{spanColumns.map((column) => <th key={column.key}>{column.label}</th>)}</tr></thead><tbody>
          {spanSource.map((span, index) => <tr key={index}><td>{index + 1}</td>{spanColumns.map((column) => <td key={column.key}>{formatFinite(span[column.key])}</td>)}</tr>)}
        </tbody></table>
      </details>}
    </div>
    <button type="button" className="panel-resize" aria-label="调整线路详情面板大小" title="调整大小" {...panel.resizeHandleProps} />
  </aside></>;
}
