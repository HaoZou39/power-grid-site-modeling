import { createRoot } from "react-dom/client";
import maplibre from "maplibre-gl";
import { MapWorkspace } from "../src/map/map_workspace";
import type { SceneRegionEdit, StoredSceneRegion } from "../src/api";
import { siteFrameFromInfo } from "../src/map/site_frame";
import defaults from "../../config/default_config.json";
import "maplibre-gl/dist/maplibre-gl.css";
import "../src/styles.css";
import "../src/routing/routing.css";

const eraserCheck = location.search === "?routing-eraser";
const grid = { crs: eraserCheck ? "EPSG:32651" : "EPSG:3857",
  transform: (eraserCheck ? [1, 0, 221000, 0, -1, 3046000] : [1, 0, 13400000, 0, -1, 3150000]) as [number, number, number, number, number, number],
  width: 1800, height: 1800, frame_id: "grid" };
const frame = siteFrameFromInfo(grid);
const scene = { id: "sample", title: "选址重评测试", ready: true, frame: grid };
const version = { scene_revision: "v2", frame_id: "grid" };
const oldVersion = { ...version, scene_revision: "v1" };
const ownerCheck = location.search === "?review-owner";
let releaseOlderJob: (() => void) | undefined;
const secondScene = { ...scene, id: "second", title: "第二个场景" };
const historyCheck = location.search === "?history-regions";
const archivePoints: [number, number][] = [[420,450],[500,450],[500,530]];
const livePoints: [number, number][] = [[600,500],[680,500],[680,580]];
const form = { scene_name: "sample", rect_w_m: 30, rect_h_m: 30, field_policy: "allowed", field_cost: 0.5,
  mountain_policy: "allowed", exclusion_zones: historyCheck ? [{points:archivePoints}] : [], feasible_zones: [], include_demand: false, diagonal_access: true,
  road_setback_m: 5, water_setback_m: 5, highway_setback_m: 15, max_elevation_m: null };
const metrics = { dem_soft: 0.1, offroad_haul_m: 15, haul_rise_m: 1, road_haul_m: "", road_distance: 15,
  demand_distance: 0, obstacle_hard_count: 0, is_feasible: true };
const a = { id:"a", x:780, y:850, theta:0, manual:false, pareto_layer:1 };
const b = { ...a, id:"b", x:1080, y:920 };
const artifacts = ["data_metadata.json", "workspace_solutions.json", "site_form_snapshot.json", "site_poses_edited.json", "resolved_config.json"]
  .map(name => ({ name, url: "/fixtures/" + name }));
const experiment = {id:"source", name:"source", algorithm:"workspace_snapshot", summary:{scene_name:"sample"}, artifacts};
const routePoints = [
  { x: 820, y: 660, z: 0, role: "start" },
  { x: 900, y: 900, z: 0, role: "tower" },
  { x: 1040, y: 1100, z: 0, role: "end" },
];
const eraserArtifacts = {
  "routes.json": { schema_version: 1, problem_type: "routing", scene_name: scene.id, frame: grid, data_version: version,
    routes: [{ id: "test-route", number: 1, is_feasible: true, is_pareto: true, points: routePoints,
      objectives: { tower_count: 1, length_3d_m: 500, crossing_3d_m: 0 }, spans: [], turns_deg: [], tower_slopes_deg: [] }] },
  "resolved_config.json": { scene_name: scene.id, start: frame.localToLngLat(routePoints[0]), end: frame.localToLngLat(routePoints[2]),
    max_span_m: 500, tower_radius_m: 8, max_turn_deg: 90, road_setback_m: 0, highway_setback_m: 0, algorithm: {} },
};
const eraserExperiment = { id: "eraser-case", name: "手绘区域擦除", algorithm: "routing.nsga2",
  summary: { scene_name: scene.id, problem_type: "routing" },
  artifacts: Object.keys(eraserArtifacts).map(name => ({ name, url: "/eraser-fixtures/" + name })) };
function rectangle(x: number, y: number, w: number, h: number): [number, number][] {
  return [[x,y], [x+w,y], [x+w,y+h], [x,y+h]];
}
function sceneRegion(id: string, kind: StoredSceneRegion["kind"], points: [number, number][]): StoredSceneRegion {
  return { id, kind, points, frame_id: grid.frame_id, geographic_points: points.map(([x,y]) => {
    const {lng,lat} = frame.localToLngLat({x,y}); return [lng,lat];
  }) };
}
const eraserRegions = [
  sceneRegion("site-feasible", "feasible", rectangle(815, 675, 65, 65)),
  sceneRegion("site-zone", "exclusion", rectangle(670,720,100,80)),
  sceneRegion("cross-zone", "no_cross", rectangle(780,950,100,80)),
  sceneRegion("tower-zone", "no_tower", rectangle(970,720,100,80)),
  sceneRegion("overlap-zone", "no_cross", rectangle(980,950,100,80)),
];
const clusterZone = { kind: "building_cluster" as const, id: "cluster-zone",
  rings: [rectangle(700, 860, 70, 65)], area_m2: 4550, coverage: 0.6, patches: 3 };
let confirmedCluster = eraserCheck;
const regionRequests: SceneRegionEdit[] = [];
let failRegionWrite = false;
let job: Record<string, unknown> | null = null;
let jobNumber = 0;
let interruptReviewLookup = false;
const autoRequests: {poses: {id: string}[]; exclusion_zones: unknown[]; source_experiment_id: string}[] = [];
let request: {config: {exclusion_zones: unknown[]; poses: {id: string}[]; source_experiment_id: string}} | null = null;
let regionWrites = 0;
let savedRegions: StoredSceneRegion[] = historyCheck ? [{ id:"live", kind:"exclusion", frame_id:grid.frame_id,
  points:livePoints, geographic_points:livePoints.map(([x,y]) => {const {lng,lat}=frame.localToLngLat({x,y});return [lng,lat];}) }]
  : eraserCheck ? [...eraserRegions] : [];
let map: maplibre.Map;
const listen = maplibre.Map.prototype.on;
maplibre.Map.prototype.on = function(this: maplibre.Map, ...args: Parameters<typeof listen>) {
  if (args[0] === "load") map = this;
  return Reflect.apply(listen, this, args);
} as typeof listen;
const fetchReal = window.fetch;
let csv: Blob | undefined;
const createObjectURL = URL.createObjectURL;
URL.createObjectURL = (value) => {
  if (value instanceof Blob && value.type.startsWith("text/csv")) csv = value;
  return createObjectURL(value);
};
const clickAnchor = HTMLAnchorElement.prototype.click;
HTMLAnchorElement.prototype.click = function() {
  if (!this.download || !this.href.startsWith("blob:")) clickAnchor.call(this);
};
window.fetch = async (input, init) => {
  const url = new URL(typeof input === "string" ? input : input instanceof Request ? input.url : input.toString(), location.href);
  const path = url.pathname;
  let data: unknown;
  if (url.hostname.includes("arcgisonline.com")) return new Response("", {status:404});
  if (path === "/api/v1/scenes") data = ownerCheck ? [scene, secondScene] : [scene];
  else if (path === "/api/v1/experiments") data = [experiment];
  else if (path === "/api/v1/experiments/source") data = experiment;
  else if (path === "/api/v1/experiments/eraser-case") data = eraserExperiment;
  else if (path.startsWith("/eraser-fixtures/")) data = eraserArtifacts[path.split("/").at(-1) as keyof typeof eraserArtifacts];
  else if (path.endsWith("/routing/resolve-parameters")) data = JSON.parse(String(init?.body));
  else if (path.endsWith("/power-lines")) data = { status: "empty_catalog", pin: null, selected: null, sources: [], features: { type: "FeatureCollection", features: [] } };
  else if (path.endsWith("/landuse-edits")) data = { items: eraserCheck ? [{ id: "landuse-patch", class_id: 2, points: rectangle(990,960,75,55) }] : [], scene_revision: version.scene_revision };
  else if (path === "/api/v1/plugins") data = {items:[{id:"site.guided_search", config_schema:{properties:
    Object.fromEntries(Object.entries(form).map(([name, value]) => [name, {default:value}]))}}]};
  else if (path.endsWith("/map-layers")) data = {scene_id:path.split("/")[4], data_version:version, dem:{available:false}, landuse:{available:eraserCheck,building:eraserCheck}, roads:{available:false}, protected_farmland:{available:false}};
  else if (path.endsWith("/data_metadata.json")) data = {frame:grid, data_version:oldVersion};
  else if (path.endsWith("/workspace_solutions.json")) data = {format:"workspace-solutions-v1", solutions:[{...a,...metrics},{...b,...metrics}]};
  else if (path.endsWith("/site_form_snapshot.json")) data = form;
  else if (path.endsWith("/resolved_config.json")) data = {modeling:{rect_w_m:30,rect_h_m:30}};
  else if (path.endsWith("/site_poses_edited.json")) data = {format:1, scene_name:"sample", frame_id:"grid", form, records:{
    a:{pose:a,form,metrics,data_version:version},
  }};
  else if (path.endsWith("/pose-objectives")) {
    autoRequests.push(JSON.parse(String(init?.body)));
    return Response.json({detail:"Failed to fetch"}, {status:503});
  }
  else if (path === "/api/v1/jobs" && init?.method === "POST") {
    request = JSON.parse(String(init.body));
    job = {job_id:`job-${++jobNumber}`, plugin_id:"site.reevaluate_poses", status:"queued", config:request!.config,
      progress:0, stage:"queued", message:"已排队", error:null, result:null};
    data = job;
  } else if (path === "/api/v1/jobs/older-job" && ownerCheck) {
    await new Promise<void>(resolve => { releaseOlderJob = resolve; });
    data = {job_id:"older-job", plugin_id:"site.reevaluate_poses", status:"succeeded", config:form,
      result:{data:{coordinate_context:{scene_id:scene.id,frame:grid}, data_version:version, items:[{id:"a",metrics}]}}};
  } else if (path.startsWith("/api/v1/jobs/job-")) {
    if (interruptReviewLookup) throw new TypeError("Failed to fetch");
    data = job;
  }
  else if (path.endsWith("/regions")) {
    if (init?.method === "PATCH") {
      regionWrites++;
      const change: SceneRegionEdit = JSON.parse(String(init.body));
      regionRequests.push(change);
      if (failRegionWrite) {
        failRegionWrite = false;
        return Response.json({ detail: "test region save failure" }, { status: 503 });
      }
      savedRegions = [...savedRegions.filter(r => !change.remove?.includes(r.id)),
        ...(change.add ?? []).map(r => sceneRegion(r.id, r.kind, r.points))];
      if (change.erase_cluster?.id === clusterZone.id) confirmedCluster = false;
    }
    const parameters = defaults.data.building_clusters;
    data = { regions: confirmedCluster ? [...savedRegions, clusterZone] : savedRegions, cluster_frame_id: grid.frame_id,
      building_review: { pin: confirmedCluster ? { digest: "confirmed", source: version, parameters } : null,
        needs_review: false, revision: confirmedCluster ? "cluster-v1" : null, defaults: parameters } };
  }
  else if (path.endsWith("/favorites") || path.endsWith("/route-favorites")) data = [];
  else if (path.startsWith("/api/")) return Response.json({}, {status:404});
  else return fetchReal(input, init);
  return Response.json(data);
};
if (eraserCheck) {
  sessionStorage.removeItem("site-open-result");
  sessionStorage.removeItem("routing-workspace-scene");
  localStorage.removeItem("site-pending-reevaluation");
  sessionStorage.setItem("routing-experiment:sample", "eraser-case");
} else {
  sessionStorage.setItem("site-open-result", JSON.stringify({sceneId:"sample", experimentId:"source"}));
  localStorage.setItem("site-pending-reevaluation", JSON.stringify({format:2, jobId:"older-job", sceneId:"sample",
    experimentId:"older-case", context:{scene_id:"sample", frame_id:"grid", frame:grid},
    inputs:{...form, ...version}, poses:[a,b], diversityLevel:1, generation:1}));
}
createRoot(document.getElementById("root")!).render(<MapWorkspace health="ok" />);
const wait = (ms = 80) => new Promise(resolve => setTimeout(resolve, ms));
function check(condition: unknown, message: string) { if (!condition) throw new Error(message); }
function button(label: string) { return [...document.querySelectorAll<HTMLButtonElement>("button")].find(el => el.textContent!.trim().startsWith(label)); }
async function until(condition: () => unknown, message: string) {
  for (let i = 0; i < 80 && !condition(); i++) await wait(50);
  check(condition(), message);
}

async function moveSelectedSite() {
  const longitude = document.querySelector<HTMLInputElement>(".scheme-card form input")!;
  const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
  setValue.call(longitude, String(Number(longitude.value) + 0.00001));
  longitude.dispatchEvent(new Event("input", {bubbles:true}));
  await wait();
  document.querySelector<HTMLButtonElement>(".scheme-card form button[type=submit]")!.click();
}
function settingsShortcut(mode: "site" | "routing") {
  const quick = document.querySelector<HTMLElement>('[role="group"][aria-label="地图快捷工具"]')!;
  check(quick && !quick.closest(".map-toolbar"), "shortcuts sit outside the ribbon");
  const settings = quick.querySelector<HTMLButtonElement>(`[aria-controls="${mode}-controls-body"]`)!;
  const locate = [...quick.querySelectorAll("button")].find(el => el.textContent === (mode === "site" ? "定位选址区" : "定位选线区"))!;
  check(settings?.textContent === "优化参数设置" && locate, "settings and location are available");
  const box = settings.getBoundingClientRect();
  const area = document.querySelector(".map-app")!.getBoundingClientRect();
  const middle = area.left + area.width / 2;
  check(box.right < middle && locate.getBoundingClientRect().left > middle, "settings belong on the left and location on the right");
  const panel = document.getElementById(`${mode}-controls-body`)!.closest("aside")!;
  if (panel.getClientRects().length) {
    const panelBox = panel.getBoundingClientRect();
    check(Math.abs(panelBox.left - box.left) < 1 && panelBox.top > box.bottom, "the open panel sits below its left shortcut");
  }
  for (const control of [settings, locate]) {
    check(getComputedStyle(control).backgroundColor === "rgba(0, 0, 0, 0)", "settings and location must remain transparent");
  }
  return settings;
}

async function checkRoutingControls() {
  const modes = document.querySelector<HTMLElement>(".workspace-mode")!;
  const site = settingsShortcut("site");
  const siteOpen = site.getAttribute("aria-expanded");
  const siteBox = site.getBoundingClientRect();
  modes.querySelectorAll("button")[1].click();
  await wait();
  const launcher = settingsShortcut("routing");
  const panel = document.getElementById("routing-controls-body")!.closest("aside")!;
  check(siteBox.x === launcher.getBoundingClientRect().x && siteBox.y === launcher.getBoundingClientRect().y, "switching modes keeps the settings in place");
  check(launcher.getAttribute("aria-expanded") === "true" && panel.getClientRects().length, "the routing workspace first opens with its parameters");
  panel.querySelector<HTMLButtonElement>('[aria-label="收起优化参数设置"]')!.click();
  await wait();
  check(!panel.getClientRects().length && document.activeElement === launcher, "closing the panel returns focus to its shortcut");
  for (const modifier of ["ctrlKey", "metaKey", "altKey"] as const) {
    const event = new KeyboardEvent("keydown", { key: "p", [modifier]: true, bubbles: true, cancelable: true });
    map.getCanvas().dispatchEvent(event);
    await wait();
    check(!event.defaultPrevented && !panel.getClientRects().length, modifier + "+P started routing");
  }
  map.getCanvas().dispatchEvent(new KeyboardEvent("keydown", { key: "p", bubbles: true }));
  await wait();
  check(launcher.getAttribute("aria-expanded") === "true", "plain P opens the routing controls");
  launcher.click();
  await wait();
  modes.querySelectorAll("button")[0].click();
  await wait();
  check(settingsShortcut("site").getAttribute("aria-expanded") === siteOpen, "site settings keep their own state");
  modes.querySelectorAll("button")[1].click();
  await wait();
  check(settingsShortcut("routing").getAttribute("aria-expanded") === "false", "routing settings stay collapsed across mode switches");
  launcher.click();
  await wait();
  check(launcher.getAttribute("aria-expanded") === "true" && panel.getClientRects().length, "settings reopen from the map");
}

async function checkRoutingEraser() {
  const center = { x: 900, y: 880 };
  const site = { x: 710, y: 755 };
  const cross = { x: 825, y: 985 };
  const tower = { x: 1010, y: 760 };
  const overlap = { x: 1030, y: 985 };
  function at(point: typeof center) { return map.project(frame.localToLngLat(point)); }
  function hits(point: typeof center, layer: string, property: string, value: string) {
    return map?.getLayer(layer) && map.queryRenderedFeatures(at(point), { layers: [layer] }).some(f => f.properties?.[property] === value);
  }
  function mouse(type: "mousemove" | "click", point: typeof center) {
    const canvas = map.getCanvas(), rect = canvas.getBoundingClientRect(), pixel = at(point);
    canvas.dispatchEvent(new MouseEvent(type, { bubbles: true, button: 0, clientX: rect.left + pixel.x, clientY: rect.top + pixel.y }));
  }
  function focusMap() { map.stop(); map.jumpTo({ center: frame.localToLngLat(center), zoom: 16 }); }
  function dialogAction(title: string, action: string) {
    const dialog = [...document.querySelectorAll('[role="dialog"]')].find(el => el.querySelector("h2")?.textContent === title);
    return [...dialog?.querySelectorAll("button") ?? []].find(el => el.textContent === action);
  }
  async function checkDeleted(point: typeof center, id: string, layer = "routing-fill", property = "region_id") {
    const count = regionRequests.length;
    for (const modifier of ["ctrlKey", "metaKey"] as const) {
      for (const key of ["z", "y", "Z"]) {
        const event = new KeyboardEvent("keydown", { key, [modifier]: true, shiftKey: key === "Z", bubbles: true, cancelable: true });
        map.getCanvas().dispatchEvent(event);
        check(!event.defaultPrevented, modifier + "+" + key + " was intercepted");
      }
    }
    await wait();
    check(regionRequests.length === count && !hits(point, layer, property, id), "shortcut changed a confirmed deletion");
  }
  const ribbon = () => document.querySelector(".ribbon-commands")!;
  const eraser = () => [...ribbon().querySelectorAll("button")].find(el => el.textContent === "橡皮擦")!;
  const hint = () => document.querySelector(".erase-tip")?.textContent;
  async function clickRegion(point: typeof center, kind: string) {
    mouse("mousemove", point);
    await until(() => hint() === "点击删除" + kind, "eraser hover identifies " + kind);
    mouse("click", point);
    await until(() => dialogAction("删除" + kind, "确认删除"), "map opens confirmation for " + kind);
  }

  await until(() => map?.getSource("footprints")
    && document.querySelector(".site-constraints")?.textContent?.includes("禁区 1"), "scene regions and map ready");
  button("编辑")!.click();
  await wait();
  eraser().click();
  focusMap();
  await until(() => hits(site, "forbidden-fill", "id", "site-zone"), "site region rendered");
  mouse("click", site);
  await until(() => dialogAction("删除选址禁区", "确认删除"), "site eraser opens the shared confirmation");
  dialogAction("删除选址禁区", "取消")!.click();
  check(!regionRequests.length, "cancelling site removal sends no writes");
  for (const [point, kind, id] of [[site, "选址禁区", "site-zone"], [{ x: 845, y: 705 }, "选址可行域", "site-feasible"]] as const) {
    await until(() => hits(point, "forbidden-fill", "id", id), "site area ready to erase: " + kind);
    mouse("click", point);
    await until(() => dialogAction("删除" + kind, "确认删除"), "site area has a confirmation: " + kind);
    dialogAction("删除" + kind, "确认删除")!.click();
    await until(() => !hits(point, "forbidden-fill", "id", id), "confirmed site area disappears: " + kind);
    await checkDeleted(point, id, "forbidden-fill", "id");
  }
  const siteWrites = regionRequests.length;
  check(siteWrites === 2, "each confirmed site deletion sends one write");

  const modes = document.querySelector(".workspace-mode")!;
  modes.querySelectorAll("button")[1].click();
  await until(() => map.getLayer("routing-lines"), "routing layer ready");
  focusMap();
  await until(() => hits({ x: 900, y: 900 }, "routing-lines", "route_id", "test-route")
    && hits(cross, "routing-fill", "region_id", "cross-zone"), "route and constraints rendered");
  mouse("click", { x: 900, y: 900 });
  await until(() => button("编辑塔位"), "route details open");
  eraser().click();
  await wait();
  mouse("mousemove", cross);
  await until(hint, "eraser highlighted before tower editing");
  button("编辑塔位")!.click();
  await wait();
  const lockedGeometry = map.getSource<maplibre.GeoJSONSource>("routing")!;
  const originalGeometry = await lockedGeometry.getData();
  for (const action of ["拖动塔位", "添加塔位", "删除塔位"]) {
    button(action)!.click();
    await wait();
    check(eraser().disabled && !eraser().classList.contains("active"), action + " disables and deselects the eraser");
    check(eraser().title.includes("请先结束塔位编辑"), "disabled eraser explains how to finish");
    check(ribbon().querySelector('[role="status"]')?.textContent === "请先结束塔位编辑。", "the reason is visible in the edit ribbon");
    check(map.dragPan.isEnabled() && map.scrollZoom.isEnabled(), "tower editing keeps pan and zoom available");
    eraser().click();
    mouse("mousemove", cross);
    if (action !== "添加塔位") mouse("click", cross);
    check(!hint() && !map.getCanvas().style.cursor.startsWith("url("), "tower mode owns hover and cursor");
    check(!dialogAction("删除禁止跨越区", "确认删除") && regionRequests.length === siteWrites, "tower mode starts no erase");
  }
  check(JSON.stringify(await lockedGeometry.getData()) === JSON.stringify(originalGeometry), "mode changes leave the route geometries intact");
  button("结束塔位编辑")!.click();
  await until(() => !eraser().disabled && !eraser().classList.contains("active"), "exit returns to pan");
  eraser().click();
  await wait();

  for (const [point, kind, id] of [[cross, "禁止跨越区", "cross-zone"], [tower, "禁止建塔区", "tower-zone"]] as const) {
    const before = regionRequests.length;
    await clickRegion(point, kind);
    dialogAction("删除" + kind, "取消")!.click();
    await wait();
    check(regionRequests.length === before, "cancel sends no write");
    await clickRegion(point, kind);
    failRegionWrite = id === "cross-zone";
    dialogAction("删除" + kind, "确认删除")!.click();
    if (id === "cross-zone") {
      await until(() => document.querySelector(".scene-region-status button"), "failed save exposes retry");
      check(hits(point, "routing-fill", "region_id", id), "failed write keeps the region visible");
      document.querySelector<HTMLButtonElement>(".scene-region-status button")!.click();
    }
    await until(() => !hits(point, "routing-fill", "region_id", id), "confirmed region disappears from map");
    const writes = regionRequests.slice(before);
    check(writes.length === (id === "cross-zone" ? 2 : 1)
      && writes.every(write => write.remove?.length === 1 && write.remove[0] === id && write.operation_id === writes[0].operation_id),
      "only the hit region is written and retry uses the original operation");
    await checkDeleted(point, id);
    check(eraser().classList.contains("active"), "confirmation keeps the selected eraser");
  }

  const cluster = { x: 735, y: 890 };
  const clusterRow = () => [...document.querySelectorAll(".routing-region-row")].find(row => row.textContent?.includes("楼群识别"));
  check(clusterRow()?.textContent?.includes("禁止建塔、禁止跨越"), "one confirmed cluster supplies both rules");
  await clickRegion(cluster, "楼群禁区");
  const count = regionRequests.length;
  dialogAction("删除楼群禁区", "取消")!.click();
  await wait();
  check(regionRequests.length === count && hits(cluster, "routing-fill", "region_id", clusterZone.id), "cancel keeps the confirmed cluster");
  await clickRegion(cluster, "楼群禁区");
  dialogAction("删除楼群禁区", "确认删除")!.click();
  await until(() => !hits(cluster, "routing-fill", "region_id", clusterZone.id), "confirmed cluster disappears");
  check(regionRequests.length === count + 1 && regionRequests.at(-1)?.erase_cluster?.id === clusterZone.id
    && regionRequests.at(-1)?.erase_cluster?.expected_revision === "cluster-v1", "only the selected cluster revision is erased");
  await checkDeleted(cluster, clusterZone.id);
  check(!clusterRow(), "both cluster rules remain absent from the list");

  mouse("mousemove", overlap);
  await until(() => hint() === "点击删除土地类型图斑", "overlap retains landuse hit priority");
  const overlapIndex = savedRegions.filter(region => region.kind === "no_cross" || region.kind === "no_tower").findIndex(region => region.id === "overlap-zone");
  const overlapRow = [...document.querySelectorAll(".routing-region-row")].find(el => el.textContent?.startsWith("禁跨越区域 " + (overlapIndex + 1)));
  check(overlapRow, "overlapping region is listed");
  [...overlapRow!.querySelectorAll("button")].find(button => button.textContent === "删除")!.click();
  await until(() => dialogAction("删除禁止跨越区", "确认删除"), "sidebar opens the shared confirmation");
  dialogAction("删除禁止跨越区", "确认删除")!.click();
  await until(() => !hits(overlap, "routing-fill", "region_id", "overlap-zone"), "sidebar removes the overlapping region");
  check(regionRequests.at(-1)?.remove?.[0] === "overlap-zone", "sidebar uses the overlapping region's exact ID");
}

async function run() {
  if (eraserCheck) return checkRoutingEraser();
  if (ownerCheck) {
    await until(() => button("1 个方案待重评"), "original site workspace restored");
    check(!button("恢复重评工作区") && !button("放弃恢复"), "recovery controls are hidden");
    const selector = document.querySelector<HTMLButtonElement>(".scene-selector-current")!;
    selector.click();
    await until(() => button(secondScene.title), "second scene option available");
    button(secondScene.title)!.click();
    await until(() => selector.textContent?.includes(secondScene.title), "second workspace opened");
    check(selector.textContent?.includes(secondScene.title) && !document.querySelector(".site-results tbody tr"),
      "switching scenes does not restore solutions from a different workspace");
    check(JSON.parse(localStorage.getItem("site-pending-reevaluation")!).jobId === "older-job", "the recovery record remains saved");
    return;
  }
  if (historyCheck) {
    for (let i=0; i<90 && !button("2 个方案待重评"); i++) await wait();
    const stale = button("2 个方案待重评");
    check(stale, "both historic candidates must be re-evaluated against the saved scene region");
    stale!.click(); await wait();
    button("重评全部待评方案（2）")!.click();
    for (let i=0; i<40 && !request; i++) await wait();
    check(JSON.stringify(request?.config.exclusion_zones) === JSON.stringify([{points:livePoints}]),
      "re-opening a site case evaluates with the current scene polygon");
    check(regionWrites === 0 && form.exclusion_zones[0].points === archivePoints, "opening a case cannot rewrite scene or archive");
    return;
  }
  for (let i = 0; i < 70 && (!button("1 个方案待重评") || !map?.getSource("footprints")); i++) await wait();
  check(button("1 个方案待重评"), "restored results show the pending count");
  check(!document.querySelector(".site-results .site-review-actions"), "map actions are outside the results table");
  button("1 个方案待重评")!.click();
  await wait();
  check(document.querySelector(".map-app.panel-minimized"), "restored results open with the left panel collapsed");
  check(button("重评全部待评方案（1）"), "one unreviewed candidate retains its old version");
  map.stop();
  map.jumpTo({center:frame.localToLngLat({x:900,y:900}),zoom:16});
  await wait(450);
  check(!document.querySelector(".site-review-dialog"), "review has no popup");
  button("编辑")!.click();
  await wait();
  check(!button("框选重评方案"), "the edit toolbar has no site selection tool");
  const zone = [...document.querySelectorAll(".tool-nest")].find(group => group.firstElementChild?.textContent === "禁区");
  [...zone!.querySelectorAll("button")].find(item => item.textContent === "方框")!.click();
  await wait();
  const drawCanvas = map.getCanvas();
  const drawRect = drawCanvas.getBoundingClientRect();
  for (const location of [{x:720,y:750},{x:810,y:815}]) {
    const point = map.project(frame.localToLngLat(location));
    drawCanvas.dispatchEvent(new MouseEvent("click", {bubbles:true, button:0, clientX:drawRect.left + point.x, clientY:drawRect.top + point.y}));
    await wait();
  }
  check(button("重评全部待评方案（2）"), "committing a zone opens the dialog and marks all candidates pending");
  const siteSettings = settingsShortcut("site");
  check(siteSettings.getAttribute("aria-expanded") === "false", "the restored case keeps its parameter panel collapsed");
  siteSettings.click();
  const panel = document.getElementById("site-controls-body")!.closest("aside")!;
  await wait();
  check(panel.textContent?.includes("重新评价旧方案"), "shared constraints expose the left-panel review action");
  check(autoRequests.length === 0, "drawing the zone does not start evaluation");
  document.querySelector<HTMLButtonElement>(".site-results tbody tr td:nth-child(2) button")!.click();
  await wait();
  await moveSelectedSite();
  for (let i = 0; i < 30 && !button("重试本方案"); i++) await wait();
  check(autoRequests.length === 1 && autoRequests[0].poses.length === 1 && autoRequests[0].poses[0].id === "a"
    && autoRequests[0].source_experiment_id === "source" && autoRequests[0].exclusion_zones.length === 1,
    "moving a pending site evaluates only that site with the new zone and correct source");
  check(button("重评全部待评方案（2）"), "the failed move and the untouched pending site both count");
  check(button("加入对比")?.disabled && [...document.querySelectorAll<HTMLInputElement>(".site-results tbody input[type=checkbox]")].every(input => input.disabled),
    "The failed site and the site awaiting review cannot enter comparison from the card or table");
  map.stop();
  map.jumpTo({center:frame.localToLngLat({x:900,y:900}),zoom:16});
  button("文件")!.click();
  await wait();
  for (const action of ["导出 CSV", "导出 PNG", "另存当前实验"]) {
    button(action)!.click();
    await wait();
    check(document.body.textContent?.includes("全部候选需有完整精度的有效指标"),
      `${action} requires completed evaluation`);
  }
  check(!csv, "CSV is not created while evaluation is pending");
  check(button("重评全部待评方案")?.closest(".scheme-card"), "the all-pending action is in the site detail");
  const source = map.getSource<maplibre.GeoJSONSource>("footprints")!;
  button("重试本方案")!.click();
  for (let i = 0; i < 20 && !jobNumber; i++) await wait();
  check(request?.config.source_experiment_id === "source" && request.config.poses.length === 1 && request.config.poses[0].id === "a",
    "detail retry submits only the failed site and its source experiment");
  check(document.querySelector(".scheme-card [role=status]"), "review progress stays visible in the details");
  Object.assign(job!, {status:"failed", message:"失败", error:{message:"Failed to fetch"}});
  await wait(1500);
  const rows = [...document.querySelectorAll<HTMLButtonElement>(".site-results tbody tr td:nth-child(2) button")];
  rows[0].click();
  await wait();
  const error = document.querySelector(".scheme-card .hud-evaluation.error");
  check(error?.textContent?.includes("重新评价失败") && !error?.textContent?.includes("Failed to fetch"), "failed details use Chinese feedback");
  check(button("重试本方案") && !button("恢复重评工作区")
    && localStorage.getItem("site-pending-reevaluation"), "failed review retains its recovery record and offers a retry");
  rows[1].click();
  await wait();
  const afterSwitch = await source.getData();
  check(afterSwitch.type === "FeatureCollection" && afterSwitch.features.some(feature =>
    feature.properties?.id === "a" && feature.properties?.review_status === "failed"), "failed pose remains on the map after selection changes");
  button("重评全部待评方案（2）")!.click();
  for (let i = 0; i < 20 && jobNumber < 2; i++) await wait();
  check(request?.config.poses.length === 2, "the all-pending action submits both candidates");
  Object.assign(job!, {status:"failed", message:"失败", error:{message:"Failed to fetch"}});
  await wait(1500);
  rows[0].click();
  await wait(450);
  const retryAll = button("重评所有失败方案（2）");
  check(retryAll?.closest(".scheme-card"), "retry-all belongs in the failed detail card");
  interruptReviewLookup = true;
  retryAll!.click();
  await until(() => document.querySelector(".scheme-card [role=alert]")?.textContent?.includes("无法连接重评服务"),
    "a recovery lookup failure is explained in the detail card");
  check(jobNumber === 2, "the failed lookup does not start duplicate work");
  interruptReviewLookup = false;
  await until(() => button("重评所有失败方案（2）"), "the retry action becomes available again");
  button("重评所有失败方案（2）")!.click();
  for (let i = 0; i < 20 && jobNumber < 3; i++) await wait();
  check(jobNumber === 3 && request?.config.poses.length === 2, "retry-all submits the two failed IDs");
  Object.assign(job!, {status:"succeeded", message:"已完成", error:null, result:{data:{
    coordinate_context:{scene_id:"sample",frame_id:"grid",frame:grid}, data_version:version,
    items:[{id:"a",metrics},{id:"b",metrics}],
  }}});
  await wait(1500);
  const finished = await source.getData();
  check(finished.type === "FeatureCollection" && finished.features.length === 2
    && finished.features.every(feature => !feature.properties?.review_status), "successful review clears the status colors");
  button("导出 CSV")!.click();
  await wait();
  check((await csv?.text())?.includes("可行"), "CSV can be created after all candidates are evaluated");
  check(!document.querySelector(".site-review-dialog"), "all completed sites dismiss the review dialog");
  const compareBoxes = [...document.querySelectorAll<HTMLInputElement>(".site-results tbody input[type=checkbox]")];
  compareBoxes.forEach(box => box.click());
  await until(() => document.querySelectorAll(".compare-panel polyline").length === 2, "two sites appear in the comparison chart");
  const beforeReview = [...document.querySelectorAll(".compare-panel polyline")].map(line => line.getAttribute("points"));
  await moveSelectedSite();
  for (let i = 0; i < 30 && !button("重试本方案"); i++) await wait();
  check(autoRequests.length === 2 && button("重试本方案") && !panel.textContent?.includes("重新评价旧方案"),
    "a site-only failure offers detail retry without the left-panel review action");
  check(document.querySelector(".compare-panel")?.textContent?.includes("暂显示修改前的对比结果"),
    "the comparison explains why its values are frozen");
  check(JSON.stringify([...document.querySelectorAll(".compare-panel polyline")].map(line => line.getAttribute("points"))) === JSON.stringify(beforeReview),
    "the existing comparison chart is preserved while reevaluation fails");
  check(compareBoxes.every(box => box.disabled), "comparison selection is disabled while a site requires review");
  button("重试本方案")!.click();
  await until(() => jobNumber === 4, "retry the failed site");
  Object.assign(job!, {status:"succeeded", message:"已完成", error:null, result:{data:{
    coordinate_context:{scene_id:"sample",frame_id:"grid",frame:grid}, data_version:version,
    items:[{id:"a",metrics:{...metrics,dem_soft:0.5}}],
  }}});
  await until(() => !document.querySelector(".compare-panel")?.textContent?.includes("暂显示修改前的对比结果"),
    "successful reevaluation releases the comparison");
  check(compareBoxes.every(box => !box.disabled), "successful reevaluation restores comparison controls");
  check(JSON.stringify([...document.querySelectorAll(".compare-panel polyline")].map(line => line.getAttribute("points"))) !== JSON.stringify(beforeReview),
    "the comparison chart updates with the new evaluated result");
  await checkRoutingControls();
}
void run().then(() => document.body.dataset.result = "PASS").catch(reason => {
  document.body.dataset.result = "FAIL"; document.body.dataset.error = String(reason);
});
