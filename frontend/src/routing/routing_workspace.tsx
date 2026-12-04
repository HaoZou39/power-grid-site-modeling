import type { SchemeProjection, SchemeScreenRect } from "../map/scheme_panel_geometry";
import type { WorkspaceBounds } from "../map/scheme_connector";
import { RoutingControls } from "./routing_controls";
import { RoutingResults } from "./routing_results";
import { RoutingDetailCard } from "./routing_detail_card";
import { RoutingComparePanel } from "./routing_compare_panel";
import { useState, type ReactNode, type RefObject } from "react";
import type { SchemePanelPlacement } from "../map/use_scheme_panel";
import type { RoutingController, RoutingWorkspaceProps } from "./use_routing_controller";
import "./routing.css";

export function RoutingWorkspace(props: RoutingWorkspaceProps & { state: RoutingController; buildingMaskControl: ReactNode; resizeHandle?: ReactNode; children?: ReactNode;
  obstacles: readonly SchemeScreenRect[] | null;
  positionRef: RefObject<SchemePanelPlacement | null>;
  projection: SchemeProjection | null; workspaceBounds: WorkspaceBounds | null;
  onAsk: () => void; zIndex: number; onBringToFront: () => void; compareZIndex: number; onCompareBringToFront: () => void }) {
  const { state } = props;
  const favorites = state.routeFavorites;
  const selectedFavorite = favorites.favorites.find((item) => item.id === favorites.selectedId);

  const [outsideFilterId, setOutsideFilterId] = useState<string | null>(null);
  return <div style={{ display: props.active ? "contents" : "none" }}>
    <RoutingControls buildingMaskControl={props.buildingMaskControl} state={state} scene={props.scene} landuseBlocked={props.landuseBlocked} resizeHandle={props.resizeHandle}>{props.children}</RoutingControls>
    {props.active && selectedFavorite && <aside className="scheme-card" aria-label="收藏线路详情" style={{ position: "absolute", right: 24, top: 110, zIndex: props.zIndex + 1, width: 340 }}>
      <div className="scheme-card-head"><strong>收藏线路</strong><button type="button" onClick={() => favorites.select(null)}>关闭</button></div>
      <div className="scheme-card-content">
        <p>已永久保存 · 自动作为既有输电线路参与后续计算</p>
        <p>{selectedFavorite.points.length} 个顶点{favorites.local.find((item) => item.id.endsWith(selectedFavorite.id))?.outside ? " · 当前范围外" : ""}</p>
        <details><summary>线路坐标</summary>{selectedFavorite.points.map((point, i) => <p key={i}>{i === 0 ? "起点" : i === selectedFavorite.points.length - 1 ? "终点" : `塔位 ${i}`}：{point.lng.toFixed(7)}, {point.lat.toFixed(7)}</p>)}</details>
        <button type="button" disabled={state.busy || favorites.saving || props.scene?.read_only} onClick={() => favorites.confirmDelete ? void favorites.remove(selectedFavorite.id) : favorites.setConfirmDelete(true)}>{favorites.confirmDelete ? "确认删除收藏线路" : "删除收藏线路"}</button>
        {favorites.confirmDelete && <button type="button" onClick={() => favorites.setConfirmDelete(false)}>取消</button>}
      </div>
    </aside>}
    {state.bundle && <RoutingResults key={state.resultLoad} active={props.active} state={state}
      sceneName={props.scene?.title ?? "当前场景"} frame={props.scene?.frame ?? null}
      onDisplayedRoutesChange={props.onDisplayedRoutesChange} onCorridorViewChange={props.onCorridorViewChange}
      onFilterSourceChange={props.onFilterSourceChange} onOutsideFilterChange={setOutsideFilterId} />}
    {props.active && state.compared.length > 0 && <RoutingComparePanel routes={state.catalog} existingLines={state.resultTask?.existing_power_lines} routeNumbers={state.routeNumbers} compared={state.compared}
      stale={state.resultStale} onClear={state.clearCompared} onSelect={state.selectRoute}
      zIndex={props.compareZIndex} onBringToFront={props.onCompareBringToFront} />}
    {props.active && props.frame && state.selected && state.inspection && state.layer && <RoutingDetailCard
      positionRef={props.positionRef} obstacles={props.obstacles} projection={props.projection} workspaceBounds={props.workspaceBounds}
      route={state.selected} target={state.inspection} state={state.layer} frame={props.frame}
      selectionKey={`routing:${state.selected.id}:${state.inspectionToken}`}
      busy={state.busy} towerEdit={state.towerEditRouteId === state.selected.id} addingTower={state.addingTowerRouteId === state.selected.id}
      outsideFilter={outsideFilterId === state.selected.id}
      onToggleTowerEdit={() => { state.towerEditRouteId === state.selected!.id ? state.finishTowerEdit() : state.beginTowerEdit(state.selected!.id); }}
      onAddTower={() => { state.beginTowerEdit(state.selected!.id); state.setAddingTowerRouteId(state.addingTowerRouteId === state.selected!.id ? null : state.selected!.id); }}
      onRetry={() => void state.reviewRoutes([state.selected!])}
      onReview={() => void state.reviewRoutes(state.catalog)}
      compared={state.compared.includes(state.selected.id)} onToggleCompare={() => state.toggleCompared(state.selected!.id)}
      onFavorite={() => void favorites.save(state.selected!)} favoriteSaving={favorites.saving}
      isFavorite={favorites.isFavorite(state.selected)} favoriteDisabled={state.busy || !favorites.ready || props.scene?.read_only === true}
      onAsk={props.onAsk} onClose={state.closeInspection} zIndex={props.zIndex} onBringToFront={props.onBringToFront} />}
  </div>;
}
