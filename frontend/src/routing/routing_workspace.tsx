import type { SchemeProjection, SchemeScreenRect } from "../map/scheme_panel_geometry";
import type { WorkspaceBounds } from "../map/scheme_connector";
import { RoutingControls } from "./routing_controls";
import { RoutingResults } from "./routing_results";
import { RoutingDetailCard } from "./routing_detail_card";
import { RoutingComparePanel } from "./routing_compare_panel";
import type { ReactNode, RefObject } from "react";
import type { SchemePanelPlacement } from "../map/use_scheme_panel";
import type { RoutingController, RoutingWorkspaceProps } from "./use_routing_controller";
import "./routing.css";

export function RoutingWorkspace(props: RoutingWorkspaceProps & { state: RoutingController; buildingMaskControl: ReactNode; resizeHandle?: ReactNode; children?: ReactNode;
  obstacles: readonly SchemeScreenRect[] | null;
  positionRef: RefObject<SchemePanelPlacement | null>;
  projection: SchemeProjection | null; workspaceBounds: WorkspaceBounds | null;
  onAsk: () => void; zIndex: number; onBringToFront: () => void; compareZIndex: number; onCompareBringToFront: () => void }) {
  const { state } = props;
  return <div style={{ display: props.active ? "contents" : "none" }}>
    <RoutingControls buildingMaskControl={props.buildingMaskControl} state={state} scene={props.scene} landuseBlocked={props.landuseBlocked} resizeHandle={props.resizeHandle}>{props.children}</RoutingControls>
    {state.bundle && <RoutingResults key={state.resultLoad} active={props.active} state={state}
      sceneName={props.scene?.title ?? "当前场景"} frame={props.scene?.frame ?? null}
      onDisplayedRoutesChange={props.onDisplayedRoutesChange} onCorridorViewChange={props.onCorridorViewChange}
      onFilterSourceChange={props.onFilterSourceChange} />}
    {props.active && state.compared.length > 0 && <RoutingComparePanel routes={state.catalog} existingLines={state.resultTask?.existing_power_lines} routeNumbers={state.routeNumbers} compared={state.compared}
      stale={state.resultStale} onClear={state.clearCompared} onSelect={state.selectRoute}
      zIndex={props.compareZIndex} onBringToFront={props.onCompareBringToFront} />}
    {props.active && props.frame && state.selected && state.inspection && state.layer && <RoutingDetailCard
      positionRef={props.positionRef} obstacles={props.obstacles} projection={props.projection} workspaceBounds={props.workspaceBounds}
      route={state.selected} target={state.inspection} state={state.layer} frame={props.frame}
      selectionKey={`routing:${state.selected.id}:${state.inspectionToken}`}
      busy={state.busy} towerEdit={state.towerEditRouteId === state.selected.id} addingTower={state.addingTowerRouteId === state.selected.id}
      onToggleTowerEdit={() => { state.setTowerEditRouteId(state.towerEditRouteId === state.selected!.id ? null : state.selected!.id); state.setAddingTowerRouteId(null); }}
      onAddTower={() => { state.setTowerEditRouteId(state.selected!.id); state.setAddingTowerRouteId(state.addingTowerRouteId === state.selected!.id ? null : state.selected!.id); }}
      compared={state.compared.includes(state.selected.id)} onToggleCompare={() => state.toggleCompared(state.selected!.id)}
      onAsk={props.onAsk} onClose={state.closeInspection} zIndex={props.zIndex} onBringToFront={props.onBringToFront} />}
  </div>;
}
