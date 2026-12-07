import type { SceneFrameInfo } from "../map/site_frame.js";
import { RoutingEdit } from "./routing_edit.js";
import { parseRoutingResult } from "./routing_result.js";
import type { RoutingBundle, RoutingSolution } from "./routing_result.js";
import { readFilterSnapshot } from "../results/filter_snapshot.js";
import type { FilterSnapshot } from "../results/filter_snapshot.js";
import { pruneCorridorMembers, type CorridorSnapshot } from "./corridor_groups.js";

type EditedDocument = {
  schema_version: number; experiment_id: string; frame_id?: string; workspace_revision: number;
  scene_revision?: string | null; evaluation?: Record<string, unknown> | null;
  evaluation_hash?: string;
  routes: Record<string, { report?: RoutingSolution; evaluation_hash?: string; scene_revision?: string }>; deleted_route_ids: string[];
};

async function readEditedDocument(record: { artifacts: readonly { name: string; url: string }[] }, readText: (url: string) => Promise<string>): Promise<EditedDocument | null> {
  const url = record.artifacts.find((item) => item.name === "routes_edited.json")?.url;
  if (!url) return null;
  let document: EditedDocument;
  try { document = JSON.parse(await readText(url)) as EditedDocument; }
  catch { throw new Error("线路修改记录无法读取。"); }
  if (!document || document.schema_version !== 1 || typeof document.workspace_revision !== "number" || !document.routes || !Array.isArray(document.deleted_route_ids)) {
    throw new Error("线路修改记录版本不兼容。");
  }
  return document;
}

/** Original geometry is the route's own points before any saved edit. A shared id does not share this copy. */
export function overlayEditedRoute(route: RoutingSolution, edited: { deleted_route_ids: readonly string[]; routes: Readonly<Record<string, { report?: RoutingSolution }>> } | null): RoutingSolution | null {
  if (edited?.deleted_route_ids.includes(route.id)) return null;
  const baseline = (route.baseline_points ?? route.points).map((point) => ({ ...point }));
  const report = edited?.routes[route.id]?.report;
  const terrain = report && route.terrain_refinement && route.points.length === report.points.length
    && route.points.every((p, i) => p.x === report.points[i].x && p.y === report.points[i].y)
    ? route.terrain_refinement : undefined;
  const current = report ? { ...report, terrain_refinement: report.terrain_refinement ?? terrain,
    number: route.number, is_pareto: false, pareto_origin: "historical" as const } : route;
  return { ...current, baseline_points: baseline };
}

export function overlayEditedRoutes(routes: readonly RoutingSolution[], edited: { deleted_route_ids: readonly string[]; routes: Readonly<Record<string, { report?: RoutingSolution }>> } | null): RoutingSolution[] {
  return routes.flatMap((route) => {
    const next = overlayEditedRoute(route, edited);
    return next ? [next] : [];
  });
}

function applyEdits(bundle: RoutingBundle, edited: EditedDocument | null): RoutingBundle {
  return { ...bundle, routes: overlayEditedRoutes(bundle.routes, edited), edited: edited != null };
}

/** Parse both artifacts before the workspace replaces its current result. */
export async function readRoutingExperiment(
  record: { id: string; artifacts: readonly { name: string; url: string }[] },
  scene: { id: string; frame: SceneFrameInfo | null },
  readText: (url: string) => Promise<string>,
) {
  if (!scene.frame) throw new Error("当前场景没有有效网格。");
  const edited = await readEditedDocument(record, readText);
  if (edited && edited.experiment_id !== record.id) throw new Error("线路修改记录不属于该实验。");
  const filterSnapshot = await readFilterSnapshot(record, readText);
  if (filterSnapshot) {
    if (filterSnapshot.problem_type !== "routing" || filterSnapshot.scene_name !== scene.id) throw new Error("筛选案例不属于当前选线场景。");
    const task = filterSnapshot.context.task as Record<string, unknown>;
    if (!task || task.scene_name !== scene.id) throw new Error("筛选案例任务与场景不一致。");
    const bundle = applyEdits(parseRoutingResult(JSON.stringify({ schema_version: 1, problem_type: "routing", scene_name: filterSnapshot.scene_name,
      frame: filterSnapshot.context.frame, data_version: filterSnapshot.scene_version,
      building_clearance_filter_m: task.building_clearance_filter_m,
      routes: filterSnapshot.candidates.map((item) => ({ ...item.data, number: item.original_number })) }), scene.id, scene.frame), edited);
    const byId = new Map(bundle.routes.map((route) => [route.id, route]));
    const grouping = filterSnapshot.context.corridor_grouping;
    const corridor = grouping && typeof grouping === "object" && (grouping as CorridorSnapshot).version === 2 ? grouping as CorridorSnapshot : null;
    const restored: FilterSnapshot = { ...filterSnapshot,
      candidates: filterSnapshot.candidates.flatMap((item) => byId.has(item.id) ? [{ ...item, data: byId.get(item.id)! }] : []),
      retained_ids: filterSnapshot.retained_ids.filter((id) => byId.has(id)),
      context: corridor ? { ...filterSnapshot.context, corridor_grouping: pruneCorridorMembers(corridor, [...byId.keys()]) } : filterSnapshot.context };
    return { bundle, task, edit: RoutingEdit.fromTask(task), filterSnapshot: restored, editRevision: edited?.workspace_revision ?? 0, edited };
  }
  const find = (name: string) => record.artifacts.find((item) => item.name === name)?.url;
  const routeUrl = find("routes.json");
  const configUrl = find("resolved_config.json");
  if (!routeUrl || !configUrl) throw new Error("选线产物不完整。");
  const [routeText, configText] = await Promise.all([readText(routeUrl), readText(configUrl)]);
  const bundle = applyEdits(parseRoutingResult(routeText, scene.id, scene.frame), edited);
  const task = JSON.parse(configText) as Record<string, unknown>;
  if (!task || typeof task !== "object" || Array.isArray(task) || task.scene_name !== scene.id) {
    throw new Error("选线配置与当前场景不一致。");
  }
  const edit = RoutingEdit.fromTask(task);
  return { bundle, task, edit, filterSnapshot: null, editRevision: edited?.workspace_revision ?? 0, edited };
}
