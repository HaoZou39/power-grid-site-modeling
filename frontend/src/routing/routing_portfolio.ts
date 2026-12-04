import type { SceneFrameInfo } from "../map/site_frame.js";
import { overlayEditedRoutes } from "./routing_experiment.js";
import { parseRoutingResult } from "./routing_result.js";
import type { RoutingBundle, RoutingSolution, RoutingSort } from "./routing_result.js";
import { routingRouteNumbers, sortRoutingSolutions } from "./routing_result.js";

export const ROUTING_PAGE_SIZE = 50;
export type RoutingDisplayMode = "filtered" | "all";

export type RoutingGroup = {
  group_id: string;
  representative_route_id: string;
  member_route_ids: string[];
  member_count: number;
  group_risk_flags: string[];
  engineering_review_status: string;
  max_tower_offset_m: number | null;
};

export type RoutingRecommendation = {
  route_id: string;
  recommendation_tags: string[];
  recommendation_reasons: string;
  recommendation_rank: number;
  review_flags: string[];
  group_id: string;
};

export type RoutingPortfolio = {
  status: "complete" | "legacy_published_only" | "failed";
  message: string | null;
  routes: RoutingSolution[];
  refinedCatalog?: RoutingSolution[];
  groups: RoutingGroup[];
  filteredRouteIds: string[] | null;
  maxTortuosity: number | null;
  counts: { all: number | null; filtered: number | null };
};

export const ROUTING_MODES = [
  { id: "filtered", label: "筛选方案" },
  { id: "all", label: "帕累托解" },
] as const satisfies readonly { id: RoutingDisplayMode; label: string }[];

export const DEFAULT_ROUTING_MODE: RoutingDisplayMode = "filtered";

/** All four file actions use this recorded subset, never the current table or map view. */
export function routingFileRoutes(portfolio: RoutingPortfolio | null, published: readonly RoutingSolution[]): RoutingSolution[] {
  const source = portfolio?.status === "complete" ? (portfolio.refinedCatalog ?? portfolio.routes) : published;
  const ids = !portfolio || portfolio.status === "legacy_published_only" ? published.map((route) => route.id)
    : portfolio.status === "complete" ? portfolio.filteredRouteIds ?? [] : [];
  const numbers = routingRouteNumbers(source);
  const byId = new Map(source.map((route) => [route.id, route]));
  return ids.map((id) => {
    const route = byId.get(id);
    if (!route) throw new Error("筛选方案引用的线路缺失。");
    return { ...route, number: numbers[id] };
  });
}
export const LEGACY_PORTFOLIO_MESSAGE = "该历史任务未保存完整非支配解，无法使用全部结果展示功能。";
export const FILTERED_EMPTY_MESSAGE = "当前条件下无符合要求的线路";
export const HISTORICAL_FILTER_MESSAGE = "该结果保存时没有曲折系数筛选清单，不能把当时的相似线路组当作筛选方案。";

export function groupNeedsReview(group: RoutingGroup | undefined): boolean {
  return !!group && group.group_risk_flags.some((flag) => flag === "TOWER_OFFSET" || flag === "CROSSING_TYPE_REVIEW" || flag === "HIGH_TOWER_OFFSET");
}

export function parseRoutingPortfolio(
  manifestText: string,
  allText: string | null,
  groupsText: string | null,
  _recommendationsText: string | null,
  sceneName: string,
  frame: SceneFrameInfo,
): RoutingPortfolio {
  const manifest = JSON.parse(manifestText) as {
    schema_version?: number;
    status?: RoutingPortfolio["status"];
    message?: string;
    all_pareto_count?: number | null;
    a5_group_count?: number | null;
    filtered_count?: number | null;
    filtered_route_ids?: string[];
    max_tortuosity?: number | null;
    clearance_screen?: { threshold_m: number };
    terrain_refinement?: { seconds: number };
  };
  if (manifest.schema_version !== 1) throw new Error("结果清单版本无法读取。");
  if (manifest.status !== "complete") {
    const failed = manifest.status === "failed";
    return {
      status: failed ? "failed" : "legacy_published_only",
      message: failed ? (manifest.message || "结果清单没有生成。") : LEGACY_PORTFOLIO_MESSAGE,
      routes: [], groups: [], filteredRouteIds: null, maxTortuosity: null,
      counts: { all: null, filtered: null },
    };
  }
  if (!allText) throw new Error("完整帕累托文件缺失。");
  const bundle = parseRoutingResult(allText, sceneName, frame);
  const groups = groupsText ? (JSON.parse(groupsText) as { groups?: RoutingGroup[] }).groups ?? [] : [];
  const routes = bundle.routes;
  let catalog = routes;
  if (manifest.clearance_screen) {
    if (!Array.isArray(bundle.screened_routes) || manifest.clearance_screen.threshold_m !== bundle.building_clearance_filter_m) {
      throw new Error("建筑净距筛选产物缺失或门槛不一致。");
    }
    catalog = parseRoutingResult({ ...bundle, routes: bundle.screened_routes }, sceneName, frame).routes;
  }
  const ids = new Set(catalog.map((route) => route.id));
  const seen = new Set<string>();
  for (const group of groups) {
    if (!ids.has(group.representative_route_id) || group.member_count !== group.member_route_ids.length) {
      throw new Error("筛选追溯与完整前沿不一致。");
    }
    for (const member of group.member_route_ids) {
      if (!ids.has(member) || seen.has(member)) throw new Error("筛选追溯成员无法对应到唯一原始线路。");
      seen.add(member);
    }
  }
  if (manifest.all_pareto_count !== routes.length || (groupsText != null && manifest.a5_group_count != null && manifest.a5_group_count !== groups.length)) {
    throw new Error("帕累托数量与清单不一致。");
  }
  const hasFilter = Array.isArray(manifest.filtered_route_ids);
  const filteredRouteIds = hasFilter ? manifest.filtered_route_ids ?? [] : null;
  if (filteredRouteIds) {
    if (new Set(filteredRouteIds).size !== filteredRouteIds.length || filteredRouteIds.some((id) => !ids.has(id))) {
      throw new Error("筛选线路无法对应到原始帕累托线路。");
    }
    if (manifest.filtered_count !== filteredRouteIds.length) throw new Error("筛选数量与清单不一致。");
  }
  let refinedCatalog: RoutingSolution[] | undefined;
  if (manifest.terrain_refinement !== undefined) {
    if (!filteredRouteIds) throw new Error("塔基微调缺少对应的筛选清单。");
    const required = new Set(filteredRouteIds);
    const refined = catalog.map((route: RoutingSolution & { terrain_variant?: RoutingSolution }) => {
      const variant = route.terrain_variant;
      delete route.terrain_variant;
      if (manifest.clearance_screen || required.has(route.id)) {
        if (!variant || variant.id !== route.id || !variant.is_feasible || !variant.terrain_refinement
          || variant.points?.length !== route.points.length) throw new Error("筛选线路的塔基微调产物不完整。");
        return { ...variant, number: route.number };
      }
      if (variant) throw new Error("额外的微调线路无法对应筛选清单。");
      return route;
    });
    refinedCatalog = parseRoutingResult({ ...bundle, routes: refined }, sceneName, frame).routes;
  }
  const maxTortuosity = typeof manifest.max_tortuosity === "number" && Number.isFinite(manifest.max_tortuosity) ? manifest.max_tortuosity : null;
  return {
    status: "complete",
    message: null,
    routes: routes.map(withRouteBaseline), refinedCatalog: refinedCatalog?.map(withRouteBaseline), groups, filteredRouteIds, maxTortuosity,
    counts: { all: routes.length, filtered: filteredRouteIds ? filteredRouteIds.length : null },
  };
}

function withRouteBaseline(route: RoutingSolution): RoutingSolution {
  return { ...route, baseline_points: route.points.map((point) => ({ ...point })) };
}

/** Saved edits replace the current geometry. Each route keeps the baseline taken from its own source file. */
export function mergePortfolioEdits(portfolio: RoutingPortfolio, edited: { deleted_route_ids: readonly string[]; routes: Readonly<Record<string, { report?: RoutingSolution }>> } | null): RoutingPortfolio {
  if (!edited || portfolio.status !== "complete") return portfolio;
  const routes = overlayEditedRoutes(portfolio.routes, edited);
  const refinedCatalog = portfolio.refinedCatalog ? overlayEditedRoutes(portfolio.refinedCatalog, edited) : undefined;
  const visible = new Set((refinedCatalog ?? routes).map((route) => route.id));
  const filteredRouteIds = portfolio.filteredRouteIds?.filter((id) => visible.has(id)) ?? null;
  return { ...portfolio, routes, refinedCatalog, filteredRouteIds,
    counts: { all: routes.length, filtered: filteredRouteIds ? filteredRouteIds.length : portfolio.counts.filtered } };
}

export async function readRoutingPortfolio(
  record: { artifacts: readonly { name: string; url: string }[] },
  scene: { id: string; frame: SceneFrameInfo | null },
  readText: (url: string) => Promise<string>,
): Promise<RoutingPortfolio | null> {
  if (!scene.frame) return null;
  const find = (name: string) => record.artifacts.find((item) => item.name === name)?.url;
  const manifestUrl = find("routing_portfolio_manifest.json");
  if (!manifestUrl) return {
    status: "legacy_published_only",
    message: LEGACY_PORTFOLIO_MESSAGE,
    routes: [], groups: [], filteredRouteIds: null, maxTortuosity: null,
    counts: { all: null, filtered: null },
  };
  const manifestText = await readText(manifestUrl);
  const status = (JSON.parse(manifestText) as { status?: string }).status;
  if (status !== "complete") return parseRoutingPortfolio(manifestText, null, null, null, scene.id, scene.frame);
  const groupsUrl = find("routing_a5_groups.json");
  const [allText, groupsText] = await Promise.all([
    readText(required(find("routes_all_pareto.json"), "完整帕累托")),
    groupsUrl ? readText(groupsUrl) : Promise.resolve(null),
  ]);
  return parseRoutingPortfolio(manifestText, allText, groupsText, null, scene.id, scene.frame);
}

function required(url: string | undefined, label: string): string {
  if (!url) throw new Error(`${label}文件缺失。`);
  return url;
}

export function routingModeContent(
  portfolio: RoutingPortfolio,
  mode: RoutingDisplayMode,
  options: { query: string; page: number; sort: RoutingSort | null; pinnedIds: readonly string[] },
) {
  const catalog = mode === "filtered" ? portfolio.refinedCatalog ?? portfolio.routes : portfolio.routes;
  const byId = new Map(catalog.map((route) => [route.id, route]));
  const query = options.query.trim();
  const numberQuery = /^(?:线路\s*)?(\d+)$/.exec(query);
  const numbers = routingRouteNumbers(catalog);
  const source = mode === "filtered"
    ? (portfolio.filteredRouteIds ?? []).flatMap((id) => {
      const route = byId.get(id);
      return route ? [route] : [];
    })
    : portfolio.routes.filter((route) => !query || (numberQuery ? numbers[route.id] === Number(numberQuery[1]) : route.id.includes(query)));
  const matched = sortRoutingSolutions(source, options.sort).map((row) => row.route);
  const pageCount = Math.max(1, Math.ceil(matched.length / ROUTING_PAGE_SIZE));
  const page = Math.min(Math.max(options.page, 0), pageCount - 1);
  const pageRows = matched.slice(page * ROUTING_PAGE_SIZE, (page + 1) * ROUTING_PAGE_SIZE);
  const visible = new Set(pageRows.map((route) => route.id));
  const pinned = [...new Set(options.pinnedIds)].flatMap((id) => {
    if (visible.has(id)) return [];
    const route = byId.get(id);
    return route ? [route] : [];
  });
  return {
    allRoutes: matched,
    rows: [...pinned, ...pageRows],
    mapRoutes: uniqueRoutes([...pinned, ...pageRows]),
    page, pageCount, matchedCount: matched.length,
  };
}

function uniqueRoutes(routes: RoutingSolution[]): RoutingSolution[] {
  const seen = new Set<string>();
  return routes.filter((route) => seen.has(route.id) ? false : (seen.add(route.id), true));
}

export function sameRouteGeometry(left: RoutingSolution, right: RoutingSolution): boolean {
  return JSON.stringify(left.objectives) === JSON.stringify(right.objectives)
    && JSON.stringify(left.points) === JSON.stringify(right.points);
}

export function publishedBundleUnchanged(bundle: RoutingBundle, publishedIds: readonly string[]): boolean {
  return bundle.routes.every((route, index) => route.id === publishedIds[index]);
}
