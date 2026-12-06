import type { ToolbarCommand } from "../map/toolbar_commands.js";
import type { RoutingTool } from "./routing_interaction.js";

export type RoutingToolbar = {
  busy: boolean;
  editDisabled: boolean;
  editBlockedReason?: string;
  endpointsLocked?: boolean;
  allowStopPrepare?: boolean;
  picking: RoutingTool | null;
  beginPick: (kind: RoutingTool) => void;
};

/** Keep shared scene tools, but never expose station-specific edits in routing mode. */
export function routingToolbarCommands(commands: ToolbarCommand[], routing: RoutingToolbar): ToolbarCommand[] {
  const stationOnly = new Set(["exclusion", "exclusion-box", "feasible", "feasible-box", "origin", "pose-add", "adjust"]);
  const mapEdits = new Set(["erase", "landuse-field", "landuse-building", "landuse-road", "landuse-water", "landuse-clear-class"]);
  const locked = new Set(["new-scene", "import-data", "prepare-scene", "import-case", ...mapEdits]);
  const labels: Record<string, string> = {
    "focus-site": "定位选线区",
    "export-solutions-csv": "导出筛选方案 CSV",
    "export-solutions-json": "导出筛选方案 JSON",
  };
  const shared = commands.filter((item) => !stationOnly.has(item.id)).map((item) => {
    const lockedDuringTask = routing.busy && locked.has(item.id) && !(item.id === "prepare-scene" && routing.allowStopPrepare);
    const reason = mapEdits.has(item.id) ? routing.editBlockedReason : undefined;
    return { ...item, label: labels[item.id] ?? item.label,
      active: item.id === "pan" ? item.active && routing.picking === null : item.active,
      disabled: item.disabled || lockedDuringTask || !!reason || (item.id.startsWith("landuse-") && routing.editDisabled), title: reason ?? item.title };
  });
  const picks = ([
    ["start", "点选起点"], ["end", "点选终点"],
    ["adjust-endpoints", "调整起终点"],
    ["no_tower", "画圈"], ["no_tower-box", "方框"],
    ["no_cross", "画圈"], ["no_cross-box", "方框"],
    ["existing_line", "既有输电线路"],
  ] as const).map(([kind, label]): ToolbarCommand => ({
    id: `routing-${kind}`, group: "编辑", label, active: routing.picking === kind,
    quick: false, disabled: routing.busy || routing.editDisabled || !!routing.editBlockedReason
      || (!!routing.endpointsLocked && ["start", "end", "adjust-endpoints"].includes(kind)),
    title: routing.editBlockedReason, run: () => routing.beginPick(kind),
  }));
  return [...shared, ...picks];
}
