import type { SchemeProjection, SchemeScreenRect } from "../map/scheme_panel_geometry";
import type { WorkspaceBounds } from "../map/scheme_connector";
import { AdjustmentPanel } from "../results/adjustment_panel";
import { RoutingControls } from "./routing_controls";
import { RoutingResults } from "./routing_results";
import { RoutingDetailCard } from "./routing_detail_card";
import { RoutingComparePanel } from "./routing_compare_panel";
import { useState, type ReactNode, type RefObject } from "react";
import type { SchemePanelPlacement } from "../map/use_scheme_panel";
import type { RoutingController, RoutingWorkspaceProps } from "./use_routing_controller";
import { routeGeometryKey } from "./routing_review";
import { routeMetricsPending } from "./routing_result";
import "./routing.css";

export function RoutingWorkspace(props: RoutingWorkspaceProps & { state: RoutingController; buildingMaskControl: ReactNode; terrainControl: ReactNode; resizeHandle?: ReactNode; children?: ReactNode;
  controlsOpen: boolean; onCloseControls: () => void; resultsTopInset: number; resultsOpen: boolean; onCloseResults: () => void;
  obstacles: readonly SchemeScreenRect[] | null;
  positionRef: RefObject<SchemePanelPlacement | null>;
  projection: SchemeProjection | null; workspaceBounds: WorkspaceBounds | null;
  onAsk: () => void; zIndex: number; onBringToFront: () => void; compareZIndex: number; onCompareBringToFront: () => void }) {
  const { state } = props;
  const favorites = state.routeFavorites;
  const comparisonFrozen = props.landuseBlocked || state.resultStale || state.reviewing || !!state.reviewJobId
    || state.catalog.some(routeMetricsPending);

  const [outsideFilterId, setOutsideFilterId] = useState<string | null>(null);
  return <div style={{ display: props.active ? "contents" : "none" }}>
    <RoutingControls open={props.controlsOpen} onClose={props.onCloseControls} buildingMaskControl={props.buildingMaskControl} terrainControl={props.terrainControl} state={state} scene={props.scene} landuseBlocked={props.landuseBlocked} resizeHandle={props.resizeHandle}>{props.children}</RoutingControls>
    {state.bundle && <RoutingResults key={state.resultLoad} active={props.active} open={props.resultsOpen} topInset={props.resultsTopInset} onClose={props.onCloseResults} state={state}
      sceneName={props.scene?.title ?? "当前场景"} frame={props.scene?.frame ?? null}
      onDisplayedRoutesChange={props.onDisplayedRoutesChange} onCorridorViewChange={props.onCorridorViewChange}
      onFilterSourceChange={props.onFilterSourceChange} onOutsideFilterChange={setOutsideFilterId} comparisonFrozen={comparisonFrozen} />}
    {props.active && state.compared.length > 0 && <RoutingComparePanel routes={state.catalog} existingLines={state.resultTask?.existing_power_lines} routeNumbers={state.routeNumbers} compared={state.compared}
      frozen={comparisonFrozen} onClear={state.clearCompared} onSelect={state.selectRoute}
      zIndex={props.compareZIndex} onBringToFront={props.onCompareBringToFront} />}
    {props.active && props.frame && state.selected && state.inspection && state.layer && <RoutingDetailCard
      positionRef={props.positionRef} obstacles={props.obstacles} projection={props.projection} workspaceBounds={props.workspaceBounds}
      adjustmentPanel={state.loadedExperimentId && props.scene?.frame && <AdjustmentPanel
        key={JSON.stringify([props.scene.id, state.loadedExperimentId, state.selected.id, state.resultLoad])}
        book={state.adjustmentBook} current={state.adjustmentSide(state.selected)}
        frozen={state.filterSnapshot?.candidates.find(c => c.id === state.selected!.id)?.adjustments}
        identity={{ scene_name: props.scene.id, frame_id: String(props.sceneVersion?.frame_id ?? props.scene.frame?.frame_id ?? ""),
          grid: props.scene.frame, problem_type: "routing", workspace_id: state.loadedExperimentId, candidate_id: state.selected.id,
          source_experiment_id: state.loadedExperimentId }} />}
      route={state.selected} target={state.inspection} state={state.layer} frame={props.frame}
      selectionKey={`routing:${state.selected.id}:${state.inspectionToken}`}
      busy={state.busy} towerEdit={state.towerEditRouteId === state.selected.id} addingTower={state.addingTowerRouteId === state.selected.id}
      deletingTower={state.deletingTowerRouteId === state.selected.id}
      canRestore={!!state.selected.baseline_points && routeGeometryKey(state.selected) !== routeGeometryKey({ points: state.selected.baseline_points })}
      task={state.resultTask}
      outsideFilter={outsideFilterId === state.selected.id}
      comparisonFrozen={comparisonFrozen}
      onToggleTowerEdit={() => { state.towerEditRouteId === state.selected!.id ? state.finishTowerEdit() : state.beginTowerEdit(state.selected!.id); }}
      onDragTower={() => { state.setAddingTowerRouteId(null); state.setDeletingTowerRouteId(null); }}
      onAddTower={() => { state.setDeletingTowerRouteId(null); state.setAddingTowerRouteId(state.selected!.id); }}
      onDeleteTower={() => { state.setAddingTowerRouteId(null); state.setDeletingTowerRouteId(state.selected!.id); }}
      towerTypeDisabled={!!props.scene?.read_only || props.landuseBlocked || !props.scene?.ready}
      onChangeTowerType={(index, type) => void state.changeTowerType(index, type)}
      onRestore={() => void state.restoreSelected()}
      onRetry={() => void state.reviewRoutes([state.selected!])}
      onReview={() => void state.reviewRoutes(state.batchReviewRoutes)}
      compared={state.compared.includes(state.selected.id)} onToggleCompare={() => state.toggleCompared(state.selected!.id)}
      onFavorite={() => void (async () => {
        const route = state.selected!;
        const current = route.manual_edit_pending_evaluation || route.constraint_review_pending || route.evaluation_error
          ? (await state.ensureReviewed([route]))?.[0] : route;
        if (current) await favorites.save(current, state.favoriteParameters, props.sceneVersion ?? state.bundle?.data_version);
      })()} favoriteSaving={favorites.saving}
      favoriteId={favorites.findFavorite(state.selected)?.id ?? null} onRemoveFavorite={(id) => void favorites.remove(id)} favoriteError={favorites.error} favoriteDisabled={state.busy || !favorites.ready || props.scene?.read_only === true || state.towerEditRouteId === state.selected.id}
      onAsk={props.onAsk} onClose={state.closeInspection} zIndex={props.zIndex} onBringToFront={props.onBringToFront} />}
  </div>;
}
