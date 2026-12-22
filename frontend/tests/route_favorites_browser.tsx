import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import { useRoutingController } from "../src/routing/use_routing_controller";
import { useSceneRegions } from "../src/map/scene_regions";
import type { RoutingController, RoutingWorkspaceProps } from "../src/routing/use_routing_controller";
import { SiteFrame } from "../src/map/site_frame";
import type { RouteFavoriteDetail } from "../src/routing/route_favorites";
import type { ProfileUpdate } from "../src/routing/routing_engineering";
import type { RoutingSolution } from "../src/routing/routing_result";
import type { ExperimentRecord, SceneRecord, StoredSceneRegion } from "../src/api";
import defaults from "../../config/default_config.json";
import { RouteFavoritesList } from "../src/routing/route_favorite_details";
import { RoutingFavoriteAction } from "../src/routing/routing_favorite_action";
import { TerrainControls } from "../src/routing/terrain_controls";
import { RoutingAlgorithmControls } from "../src/routing/routing_algorithm_controls";

const output = document.querySelector("#result")!;
window.addEventListener("error", (event) => { output.textContent += `\nERROR: ${event.message}\n${event.error?.stack}`; });
const frame = new SiteFrame(221000, 3046000, 1, -1, 32, 32, "EPSG:32651");
const reviewVersion = { frame_id: "review-grid", scene_revision: "current" };
const reviewFrame = { ...reviewVersion, crs: "EPSG:32651", transform: [1, 0, 221000, 0, -1, 3046000], width: 32, height: 32 };
const database = new Map<string, RouteFavoriteDetail[]>();
let failWrite = false, delayWrite: (() => void) | null = null, delayList: (() => void) | null = null;
let delayedScene = "", posts = 0;
const patches: { as_existing_line: boolean }[] = [];
let prepareStart: (() => Promise<void>) | undefined;
const submitted: Record<string, unknown>[] = [];
const { profiles, rules_version, icing_thresholds_m, icing_map_version, icing_cost_multipliers } = defaults.routing_engineering;
const { relief_factors, default_valley_strength } = defaults.routing_terrain_classification;
const terrain = { mountain_slope_deg: defaults.routing_tower_pricing.mountain_slope_deg,
  terrain_options: { relief_factor: relief_factors[0], valley_strength: default_valley_strength, method: "slope_support" as const } };
const archivedOptions = { relief_factor: relief_factors[1], valley_strength: "conservative" as const };
const customTerrain = { ...terrain, terrain_options: { ...archivedOptions, method: terrain.terrain_options.method } };
let savedProfile: ProfileUpdate | undefined;
const savedEngineering = new Map<string, ProfileUpdate>();
let submittedJob: Record<string, unknown> | null = null;
let currentReviewRegions: StoredSceneRegion[] = [], reviewConfig: Record<string, unknown> = {};
const cluster = { id: "0123456789abcdef", kind: "building_cluster", area_m2: 96, coverage: 0.6, patches: 3,
  rings: [[[5,5],[15,5],[15,15],[5,15],[5,5]], [[7,7],[7,9],[9,9],[9,7],[7,7]]] };
const pinInfo = { digest: "1".repeat(64), source: reviewVersion, parameters: defaults.data.building_clusters };
let groupActive = false;
window.fetch = async (input, init) => {
  const url = String(input), method = init?.method ?? "GET";
  if (url.endsWith("/routing-engineering")) {
    const scene = /\/scenes\/([^/]+)\/routing-engineering$/.exec(url)?.[1] ?? "";
    if (method === "PUT") {
      const body = JSON.parse(String(init?.body)) as ProfileUpdate;
      if (body.voltage_kv) {
        savedEngineering.set(scene, body);
        if (scene === "start") savedProfile = body;
      }
    }
    const saved = savedEngineering.get(scene);
    return Response.json({ rules_version, profiles: saved ? { ...profiles, [saved.voltage_kv]: saved.profile } : profiles,
      icing_return_period_years: saved?.icing_return_period_years ?? null,
      selected_voltage_kv: saved?.voltage_kv ?? null, terrain: saved?.terrain ?? terrain });
  }
  if (url.endsWith("/regions?catalog=true")) {
    const reviewing = url.includes("/review/regions"), group = reviewing && groupActive;
    return Response.json({ regions: reviewing ? [...currentReviewRegions, ...(group ? [cluster] : [])] : [],
      cluster_frame_id: group ? reviewVersion.frame_id : null,
      building_review: { pin: group ? pinInfo : null, needs_review: false, revision: group ? "reviewed" : null, defaults: defaults.data.building_clusters } });
  }
  if (url.includes("/power-lines?")) return Response.json({ status: "empty_catalog", pin: null, selected: null, sources: [], features: { type: "FeatureCollection", features: [] } });
  if (url.endsWith("/routing/resolve-parameters")) return Response.json(JSON.parse(String(init?.body)));
  if (url.includes("/review-fixture/")) return Response.json(reviewArtifacts[String(new URL(url).pathname.split("/").at(-1))]);
  if (url.endsWith("/jobs") && method === "POST") {
    const payload = JSON.parse(String(init?.body));
    if (payload.plugin_id === "routing.reevaluate_routes") {
      reviewPosts++;
      reviewConfig = payload.config;
      if (restoredReport) return Response.json({ job_id: "restored-route", config: payload.config, status: "queued" }, { status: 202 });
      return Response.json({ job_id: "lost-review", config: payload.config, status: "queued" }, { status: 202 });
    }
    submitted.push(payload.config);
    submittedJob = { job_id: "workflow-job", plugin_id: payload.plugin_id, config: payload.config, status: "queued", progress: 0 };
    return Response.json(submittedJob, { status: 202 });
  }
  if (url.endsWith("/jobs/restored-route")) return Response.json({ job_id: "restored-route", config: reviewConfig, status: "succeeded", result: { data: { data_version: reviewVersion, routes: [restoredReport] } } });
  if (url.endsWith("/jobs/lost-review")) return Response.json({ detail: "job not found" }, { status: 404 });
  if (url.includes("/jobs/workflow-job")) return Response.json(submittedJob);
  const match = /scenes\/([^/]+)\/route-favorites(?:\/(.*))?$/.exec(url);
  if (match) {
    const [, scene, id] = match;
    if (method === "GET" && scene === delayedScene) await new Promise<void>((resolve) => { delayList = resolve; });
    if (method !== "GET" && failWrite) return Response.json({ detail: { message: "模拟写入失败" } }, { status: 500 });
    if (method === "POST") {
      posts++;
      const {points, snapshot, ...source} = JSON.parse(String(init?.body));
      const saved = { id: `favorite-${posts}`, scene_id: scene, points, snapshot, ...source, created_at: "2026-12-03", as_existing_line: false };
      database.set(scene, [...database.get(scene) ?? [], saved]);
      if (delayWrite) await new Promise<void>((resolve) => { delayWrite = resolve; });
      return Response.json(saved, { status: 201 });
    }
    if (method === "PATCH") {
      const body = JSON.parse(String(init?.body));
      patches.push(body);
      const row = database.get(scene)?.find((item) => item.id === id);
      if (!row) return Response.json({ detail: { message: "收藏线路不存在" } }, { status: 404 });
      row.as_existing_line = body.as_existing_line;
      const { snapshot: _snapshot, ...summary } = row;
      return Response.json(summary);
    }
    if (method === "DELETE") { database.set(scene, (database.get(scene) ?? []).filter((item) => item.id !== id)); return new Response(null, { status: 204 }); }
    if (id) return Response.json(database.get(scene)?.find(item => item.id === id));
    return Response.json((database.get(scene) ?? []).map(({snapshot, ...summary}) => summary));
  }
  if (url.endsWith("/plugins")) {
    const fields = { ...defaults.routing_constraints, ...defaults.routing_tower_pricing };
    const properties = Object.fromEntries(Object.entries(fields).map(([k, v]) => [k, { default: v }]));
    return Response.json({ items: [{ id: "routing.nsga2",
      config_schema: { properties: { ...properties, algorithm: { default: defaults.routing } } } }] });
  }
  return Response.json({ cuda: false, logical_cpus: 4, available_cpus: 4, cpu_quota: null, gpus: [] });
};
let controller: RoutingController;
const noop = () => {};
function Harness({ sceneId, blockStart, readOnly = false }: { sceneId: string; blockStart?: boolean; readOnly?: boolean }) {
  const sceneRegions = useSceneRegions(sceneId, reviewVersion.frame_id, frame);
  controller = useRoutingController({ active: true, scene: { id: sceneId, title: sceneId, ready: true, frame: sceneId === "review" ? reviewFrame : null } as unknown as SceneRecord,
    sceneVersion: sceneId === "review" ? reviewVersion : undefined,
    sceneRegions, requestRegionRemoval: noop, scenes: [], frame, onBusy: noop, onBeginPick: noop,
    onSceneChange: noop, onFocus: noop, onDisplayedRoutesChange: noop, onCorridorViewChange: noop,
    externalBusy: false, landuseBlocked: Boolean(prepareStart), landuseStartBlocked: blockStart, beforeStart: prepareStart } satisfies RoutingWorkspaceProps);
  const favorites = controller.routeFavorites;
  const favoriteId = favorites.findFavorite(route)?.id ?? null;
  return <div>{favorites.favorites.length}<RoutingFavoriteAction key={`${route.id}:${favoriteId}`} favoriteId={favoriteId}
    busy={!favorites.ready} saving={favorites.saving} onSave={() => void favorites.save(route)} onRemove={(id) => void favorites.remove(id)} />
    <TerrainControls state={controller} visible={false} toggle={noop} preparing={false} error="" />
    <RouteFavoritesList favorites={favorites} readOnly={readOnly} />
    <RoutingAlgorithmControls edit={controller.edit} update={controller.update} inventory={controller.computeInventory} /></div>;
}
const route: RoutingSolution = { id: "candidate", is_feasible:false, is_pareto:false, violations:{forbidden_crossing_count:1},
  points: [{x:2,y:8,z:1,role:"start"}, {x:16,y:12,z:2,role:"tower"}, {x:28,y:8,z:3,role:"end"}],
  objectives:{tower_investment_wan:65,length_3d_m:27.375,crossing_3d_m:4.25}, existing_line_crossing_count:0,
  violation_details:[{kind:"forbidden_crossing",span:2}], tower_ranges_m:[0.73], tower_slopes_deg:[4], turns_deg:[9],
  spans:[{horizontal_m:14.56,length_3d_m:14.6,crossing_3d_m:2},{horizontal_m:12.65,length_3d_m:12.775,crossing_3d_m:2.25}] };
const reviewArtifacts: Record<string, unknown> = {};
let reviewPosts = 0;
let restoredReport: RoutingSolution | undefined;
const root = createRoot(document.querySelector("#root")!);
function check(value: unknown, message: string) { if (!value) throw new Error(message); }
async function until(condition: () => boolean) {
  for (let i = 0; i < 200; i++) { if (condition()) return; await new Promise((resolve) => setTimeout(resolve, 10)); }
  throw new Error(`等待界面状态超时 ${condition}，${controller?.error || controller?.notice || ""}`);
}
async function run() {
  flushSync(() => root.render(<Harness sceneId="a" />));
  await until(() => !!controller?.routeFavorites.ready);
  await controller.routeFavorites.save(route);
  await until(() => controller.routeFavorites.favorites.length === 1);
  check(controller.routeFavorites.isFavorite(route), "保存后未识别已收藏");
  check(controller.routeFavorites.selectedId === null, "收藏成功不应自动打开收藏详情");
  check(!controller.layer?.existingLines?.length && controller.layer?.referenceFavorites?.length === 1, "新收藏默认只画虚线参考，不作为既有线路");
  flushSync(() => document.querySelector<HTMLButtonElement>("[aria-label='已收藏线路'] button[aria-expanded]")!.click());
  const toggle = () => document.querySelector<HTMLInputElement>("[aria-label='已收藏线路'] input[type=checkbox]");
  await until(() => Boolean(toggle() && !toggle()!.disabled));
  check(!toggle()!.checked, "收藏的既有线路勾选框应默认未勾选");
  flushSync(() => toggle()!.click());
  await until(() => controller.layer?.existingLines?.length === 1 && !controller.routeFavorites.saving);
  check(!controller.layer?.referenceFavorites?.length && toggle()!.checked && patches.length === 1 && patches[0].as_existing_line,
    "勾选后收藏应作为既有线路进入地图和评价口径");
  flushSync(() => controller.routeFavorites.select(null));
  await controller.routeFavorites.save(route);
  check(posts === 1, "重复收藏产生重复写入");
  controller.clearRoutes();
  await until(() => controller.bundle === null);
  check(controller.routeFavorites.favorites.length === 1, "清空删除了收藏");
  failWrite = true;
  await controller.routeFavorites.remove(controller.routeFavorites.favorites[0].id);
  await until(() => !!controller.routeFavorites.error);
  check(controller.routeFavorites.favorites.length === 1, "删除失败丢失已确认收藏");
  failWrite = false;
  flushSync(() => root.render(<Harness key="refresh" sceneId="a" readOnly />));
  await until(() => controller.routeFavorites.ready && controller.routeFavorites.favorites.length === 1);
  const list = document.querySelector("[aria-label='已收藏线路']")!;
  const saved = list.querySelector<HTMLButtonElement>("button[aria-expanded]")!;
  check(!saved.disabled && saved.textContent === "收藏线路 1", "只读场景也应能展开收藏线路");
  saved.click();
  await until(() => !!document.querySelector("[aria-label='收藏线路工程属性']"));
  const report = document.querySelector("[aria-label='收藏线路工程属性']")!;
  check(["不可行","27.38 m","4.25 m","0 次","0.73 m","第2档","逐塔指标","逐档指标"].every(t => report.textContent?.includes(t)),
    "刷新及清空后应能查看完整属性与不可行原因");
  check(report.textContent!.includes("杆塔造价估算（万元）65") && report.textContent!.includes("不含导线地线、两端接入点的终端塔或构架"),
    "收藏详情应标明杆塔造价估算及其不含项");
  check([...list.querySelectorAll("button")].find(b => b.textContent === "取消收藏")?.disabled, "只读场景禁止删除收藏");
  const readOnlyToggle = list.querySelector<HTMLInputElement>("input[type=checkbox]");
  check(readOnlyToggle?.checked && readOnlyToggle.disabled, "刷新后保留勾选，只读场景禁止切换");
  delayedScene = "b";
  flushSync(() => root.render(<Harness key="refresh" sceneId="b" />));
  await until(() => !!delayList);
  flushSync(() => root.render(<Harness key="refresh" sceneId="a" />));
  await until(() => controller.routeFavorites.ready && controller.routeFavorites.favorites.length === 1);
  delayList!();
  await new Promise((resolve) => setTimeout(resolve, 30));
  check(controller.routeFavorites.favorites[0].scene_id === "a", "旧场景列表污染当前收藏");
  delayWrite = noop;
  const second = { ...route, points: [...route.points.slice(0, 1), { x: 15, y: 15 }, ...route.points.slice(2)] } as RoutingSolution;
  const saving = controller.routeFavorites.save(second);
  await until(() => posts === 2);
  flushSync(() => root.render(<Harness key="refresh" sceneId="c" />));
  await until(() => controller.routeFavorites.ready && controller.routeFavorites.favorites.length === 0);
  delayWrite!(); await saving;
  check(controller.routeFavorites.favorites.length === 0, "旧写响应污染新场景");
  delayedScene = ""; delayWrite = null;
  flushSync(() => root.render(<Harness key="refresh" sceneId="a" />));
  await until(() => controller.routeFavorites.ready && controller.routeFavorites.favorites.length === 2);
  await controller.routeFavorites.remove(controller.routeFavorites.favorites[0].id);
  await until(() => controller.routeFavorites.favorites.length === 1);
  const button = (text: string) => [...document.querySelectorAll<HTMLButtonElement>("#root button")].find((item) => item.textContent === text);
  async function click(text: string) {
    await until(() => Boolean(button(text) && !button(text)!.disabled));
    flushSync(() => button(text)!.click());
  }
  await click("收藏线路");
  await until(() => controller.routeFavorites.favorites.length === 2);
  await click("取消收藏");
  check(controller.routeFavorites.favorites.length === 2, "第一次点击不应删除收藏");
  check(Boolean(button("确认取消")), "应原地显示确认取消");
  await click("取消");
  check(Boolean(button("取消收藏")), "取消应恢复取消收藏");
  await click("取消收藏");
  failWrite = true;
  await click("确认取消");
  await until(() => Boolean(controller.routeFavorites.error) && !controller.routeFavorites.saving);
  check(controller.routeFavorites.favorites.length === 2 && Boolean(button("确认取消")), "删除失败应保留收藏及确认状态");
  failWrite = false;
  await click("确认取消");
  await until(() => controller.routeFavorites.favorites.length === 1 && Boolean(button("收藏线路")));
  check(!document.querySelector("#root")!.textContent!.includes("CD-RL"), "界面不应显示 CD-RL");
  check(!document.querySelector("#root")!.textContent!.includes("CD-QL"), "界面不应显示 CD-QL");
  check(!document.querySelector("#root")!.textContent!.includes("局部流匹配（FM-Steer）"), "界面不应显示 FM 模式选择");
  check(!document.querySelector("#root")!.textContent!.includes("支持 CPU 参考执行"), "界面不应显示执行说明");
  check(!document.querySelector('[aria-label="已启用选线机制"]'), "界面不应显示机制列表");
  check(!document.querySelector("#root")!.textContent!.includes("随机种子"), "界面不应显示随机种子");
  const device = document.querySelector('[aria-label="计算设备"]');
  const advanced = document.querySelector("details.routing-algorithm");
  check(device && !device.closest("details") && advanced && Boolean(device.compareDocumentPosition(advanced) & Node.DOCUMENT_POSITION_FOLLOWING), "计算设备应位于算法折叠区之前和外部");
  prepareStart = async () => { throw new Error("模拟土地保存失败"); };
  flushSync(() => root.render(<Harness key="start" sceneId="start" />));
  await until(() => controller.routeFavorites.ready && !controller.clusters.blocked && !controller.sharedPower.blocked && Boolean(controller.computeInventory) && Object.keys(controller.edit.algorithm).length > 0);
  await until(() => Boolean(controller.engineering.settings) && controller.engineering.voltage === 110 && controller.engineering.period === 30);
  check(controller.edit.voltage === 110 && controller.edit.values.flat_straight_wan === String(profiles[110].flat_straight_wan)
    && controller.edit.highriseClearance === String(profiles[110].highrise_clearance_m)
    && controller.edit.values.parallel_line_clearance_m === String(profiles[110].parallel_line_clearance_m),
    "场景载入后应按 110 kV 档位同步工程参数");
  flushSync(() => controller.selectVoltage(220));
  await until(() => controller.engineering.voltage === 220 && controller.edit.voltage === 220);
  check(controller.edit.values.flat_straight_wan === String(profiles[220].flat_straight_wan)
    && controller.edit.highriseClearance === String(profiles[220].highrise_clearance_m)
    && controller.edit.values.parallel_line_clearance_m === String(profiles[220].parallel_line_clearance_m),
    "改选 220 kV 后应按该电压档位同步工程参数");
  await controller.saveProfile();
  await until(() => savedProfile?.voltage_kv === 220);
  flushSync(() => root.render(<Harness key="start-reload" sceneId="start" />));
  await until(() => Boolean(controller.engineering.settings) && controller.engineering.voltage === 220 && controller.edit.voltage === 220);
  check(controller.edit.values.flat_straight_wan === String(profiles[220].flat_straight_wan)
    && controller.edit.highriseClearance === String(profiles[220].highrise_clearance_m)
    && controller.edit.values.parallel_line_clearance_m === String(profiles[220].parallel_line_clearance_m),
    "刷新后应恢复已保存的 220 kV 及对应工程参数");
  flushSync(() => root.render(<Harness key="other-scene" sceneId="other" />));
  await until(() => Boolean(controller.engineering.settings) && controller.engineering.voltage === 110 && controller.edit.voltage === 110);
  check(controller.edit.values.flat_straight_wan === String(profiles[110].flat_straight_wan), "未保存电压的场景应默认 110 kV");
  flushSync(() => root.render(<Harness key="start" sceneId="start" />));
  await until(() => Boolean(controller.engineering.settings) && controller.engineering.voltage === 220 && controller.edit.voltage === 220);
  flushSync(() => controller.selectVoltage(110));
  await until(() => controller.engineering.voltage === 110 && controller.edit.voltage === 110);
  flushSync(() => controller.selectPeriod(50));
  flushSync(() => controller.update(controller.edit.withTerrain(customTerrain).picked("start", { x: 2, y: 8 }, frame).picked("end", { x: 28, y: 8 }, frame)
    .copy({ values: { ...controller.edit.values, max_span_m: "30", tower_radius_m: "1", max_turn_deg: "90", road_setback_m: "0", highway_setback_m: "0", water_setback_m: "0" }, existingLineBuffer: "0" }).algorithmParameter("devices", ["cpu"])));
  await until(() => !controller.clusters.blocked && !controller.sharedPower.blocked && !controller.busy);
  flushSync(() => root.render(<Harness key="start" sceneId="start" blockStart />));
  await controller.start();
  await until(() => controller.error.includes("处理土地类型修改"));
  check(submitted.length === 0, "土地发布被阻止时不得提交选线");
  flushSync(() => root.render(<Harness key="start" sceneId="start" />));
  await controller.start();
  await until(() => controller.error.includes("模拟土地保存失败"));
  check(submitted.length === 0, "土地保存失败不得提交选线");
  let releasePublish: (() => void) | null = null;
  prepareStart = () => new Promise<void>((resolve) => { releasePublish = resolve; });
  flushSync(() => root.render(<Harness key="start" sceneId="start" />));
  const pendingStart = controller.start();
  await until(() => releasePublish !== null);
  check(submitted.length === 0, "保存未完成不得提前提交选线");
  releasePublish!(); await pendingStart;
  await until(() => submitted.length === 1);
  check(controller.engineering.voltage === 110 && controller.engineering.period === 50, "提交后应保留本次电压和覆冰重现期");
  check(savedProfile?.voltage_kv === 110 && savedProfile.icing_return_period_years === 50 &&
    JSON.stringify(savedProfile.terrain) === JSON.stringify(customTerrain), "场景未保存本次电压、覆冰重现期和地形参数");
  check(submitted[0].voltage_kv === 110 && submitted[0].icing_return_period_years === 50 &&
    JSON.stringify(submitted[0].terrain_options) === JSON.stringify(customTerrain.terrain_options), "选线任务未沿用场景工程参数");
  prepareStart = undefined;
  flushSync(() => root.render(<Harness key="review" sceneId="review" />));
  await until(() => controller.routeFavorites.ready && !controller.sharedPower.blocked && !controller.clusters.blocked);
  const task = { ...submitted[0], terrain_options: archivedOptions, scene_name: "review", icing_map_version, icing_thresholds_m, icing_cost_multipliers: icing_cost_multipliers[110] };
  const routes = ["old", "current"].map((id, i) => ({ ...route, id, number: i + 1, is_feasible: true, is_pareto: false,
    points: route.points.map((p, j) => ({ ...p, z: 0, role: ["start", "tower", "end"][j] })),
    objectives: { tower_count: 1, length_3d_m: 30, crossing_3d_m: 0 }, spans: [], turns_deg: [], tower_slopes_deg: [] }));
  reviewArtifacts["routes.json"] = { schema_version: 1, problem_type: "routing", scene_name: "review", frame: reviewFrame, data_version: reviewVersion, routes };
  reviewArtifacts["resolved_config.json"] = task;
  const movedRoute = { ...routes[1], is_feasible: false, points: routes[1].points.map((p, j) => j === 1 ? { ...p, x: p.x + 1 } : p),
    violation_details: [{ kind: "forbidden_crossing", span: 2 }] };
  reviewArtifacts["routes_edited.json"] = { schema_version: 1, experiment_id: "review-case", ...reviewVersion, workspace_revision: 2,
    evaluation: task, evaluation_hash: "new", deleted_route_ids: [], routes: Object.fromEntries(routes.map((report, i) =>
      [report.id, { report: i ? movedRoute : report, scene_revision: "current", evaluation_hash: i ? "new" : "old" }])) };
  const reviewCase: ExperimentRecord = {
    id: "review-case", name: "线路重评", algorithm: "routing.nsga2", modified_at: "2026-12-06T00:00:00Z", summary: { is_case: true },
    artifacts: Object.keys(reviewArtifacts).map(name => ({ id: name, name, kind: "json", media_type: "application/json",
      size_bytes: new Blob([JSON.stringify(reviewArtifacts[name])]).size, url: "/review-fixture/" + name })),
  };
  await controller.loadHistory(reviewCase);
  await until(() => controller.catalog.length === 2 && !controller.sharedPower.blocked && !controller.clusters.blocked);
  check(!savedEngineering.has("review") && controller.edit.voltage === 110, "加载历史案例不得改写场景已保存的电压等级");
  await new Promise(resolve => setTimeout(resolve, 20));
  const [older, latest] = controller.catalog;
  check(older.constraint_review_pending && !latest.constraint_review_pending, "重新打开时须逐条核对工程约束版本");
  let joined: boolean[] | undefined;
  void Promise.all([controller.reviewRoutes([older]), controller.reviewRoutes([older])]).then(results => { joined = results; });
  await until(() => controller.notice.includes("已中断"));
  check(!reviewConfig.fork_engineering_version && JSON.stringify(reviewConfig.terrain_options) === JSON.stringify(archivedOptions),
    "历史重评应保持原判定和案例地形参数");
  check(reviewPosts === 1, "同时等待同一次重评只能提交一个任务");
  await until(() => joined !== undefined);
  check(joined!.every(ok => !ok), "任务丢失须结束所有等待中的操作");
  const retry = await controller.reviewRoutes([older]);
  check(!retry && Number(reviewPosts) === 2, "任务丢失后应能重新提交评价");
  await until(() => !controller.reviewJobId && !controller.reviewing);
  flushSync(() => controller.selectRoute(latest.id));
  check(controller.selected?.is_feasible === false && controller.selected.points[1].x === movedRoute.points[1].x, "应从移塔后的不可行线路恢复");
  restoredReport = { ...latest, points: latest.baseline_points!, is_feasible: true, violation_details: [] };
  await controller.restoreSelected();
  await until(() => !controller.reviewJobId && !controller.reviewing);
  check(controller.selected?.is_feasible === true && !controller.selected.manual_edit_pending_evaluation && controller.selected.points[1].x === routes[1].points[1].x,
    "恢复初始塔位后应显示本次重评的可行结果");
  check(controller.catalog.find(r => r.id === older.id)?.constraint_review_pending, "恢复一条线路应保留其他线路的待评状态");
  groupActive = true;
  window.dispatchEvent(new Event("focus"));
  await until(() => controller.clusters.data?.pin?.digest === pinInfo.digest && controller.catalog.every(r => r.constraint_review_pending));
  check(controller.resultTask?.building_cluster_zones == null && controller.layer?.clusters?.length === 1,
    "旧案例保留原快照，地图按当前场景显示已确认楼群");
  await controller.reviewRoutes([controller.catalog[0]]);
  const pinned = reviewConfig.building_cluster_zones as { zones: { rings: unknown[] }[]; digest: string };
  check(pinned?.digest === pinInfo.digest && pinned.zones[0].rings.length === 2, "重评使用当前楼群和内部空地");
  groupActive = false;
  window.dispatchEvent(new Event("focus"));
  await until(() => !controller.layer?.clusters?.length && !controller.savedRegions.length && !controller.reviewing);
  const archive = [[2,2],[9,2],[9,9]];
  const live: [number,number][] = [[15,2],[23,2],[23,9]];
  currentReviewRegions = [{ id:"current-cross", kind:"no_cross", frame_id:reviewVersion.frame_id, points:live,
    geographic_points:live.map(([x,y]) => {const {lng,lat}=frame.localToLngLat({x,y});return [lng,lat];}) }];
  window.dispatchEvent(new Event("focus"));
  await until(() => controller.savedRegions.length === 1);
  reviewArtifacts["resolved_config.json"] = { ...task, no_cross_zones:[archive] };
  await controller.loadHistory(reviewCase);
  await until(() => JSON.stringify(controller.resultTask?.no_cross_zones) === JSON.stringify([archive])
    && controller.catalog.length === 2 && controller.catalog.every(r => r.constraint_review_pending));
  check(JSON.stringify(controller.resultTask?.no_cross_zones) === JSON.stringify([archive]), "保留原案例的禁止跨越区域");
  await controller.reviewRoutes([controller.catalog[0]]);
  check(JSON.stringify(reviewConfig.no_cross_zones) === JSON.stringify([live]), "重新评价使用当前场景禁止跨越区");
  check(reviewConfig.building_cluster_zones == null, "已删除楼群不能回到新提交的重评任务");
  await until(() => !controller.reviewing && !controller.reviewJobId);
  flushSync(() => controller.selectVoltage(110));
  flushSync(() => controller.selectPeriod(50));
  check(!controller.edit.terrainOptions?.method, "选择原电压不应升级旧方案");
  await click("切换新版判定");
  await until(() => controller.edit.terrainOptions?.method === "slope_support");
  restoredReport = undefined;
  await controller.reviewRoutes([controller.catalog[0]]);
  check(reviewConfig.fork_engineering_version && (reviewConfig.routes as unknown[]).length === 2 &&
    JSON.stringify(reviewConfig.terrain_options) === JSON.stringify(customTerrain.terrain_options), "升级应保留参数并另存全部线路");
  check(JSON.stringify(controller.resultTask?.terrain_options) === JSON.stringify(archivedOptions), "切换新版不能覆盖原案例");
  output.textContent = "PASS: historic geometry compared with current scene regions, favorites, lookup by review context, interrupted review, retry, and restore of an infeasible route";
  output.setAttribute("data-result", "PASS");
}
void run().catch((error) => { output.textContent = output.textContent + String(error.stack ?? error) + JSON.stringify({ ready: controller?.routeFavorites.ready, error: controller?.routeFavorites.error, records: controller?.routeFavorites.favorites, posts }); output.setAttribute("data-result", "FAIL"); });
