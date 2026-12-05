import type { RoutingTool } from "../routing/routing_interaction.js";
import type { MapToolName } from "./toolbar_commands.js";

export const FINISH_TOWER_EDIT_NOTICE = "请先结束塔位编辑。";

export type MapInteraction =
  | { kind: "map"; tool: MapToolName }
  | { kind: "routing"; tool: RoutingTool }
  | { kind: "tower"; routeId: string; action: "move" | "add" | "delete" };

export function resolveMapInteraction(tool: MapToolName, routing: {
  pick: RoutingTool | null;
  towerEditRouteId: string | null;
  addingTowerRouteId: string | null;
  deletingTowerRouteId: string | null;
} | null): MapInteraction {
  if (routing?.towerEditRouteId) {
    const routeId = routing.towerEditRouteId;
    const action = routing.addingTowerRouteId === routeId ? "add" : routing.deletingTowerRouteId === routeId ? "delete" : "move";
    return { kind: "tower", routeId, action };
  }
  if (routing?.pick) return { kind: "routing", tool: routing.pick };
  return { kind: "map", tool };
}
