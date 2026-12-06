import { createRoot } from "react-dom/client";
import maplibre from "maplibre-gl";
import { MapWorkspace } from "../src/map/map_workspace";
import { worldBasemap } from "../src/map/basemap";
import { siteFrameFromInfo } from "../src/map/site_frame";
import type { LanduseEdit, SceneRegionEdit, StoredSceneRegion } from "../src/api";
import defaults from "../../config/default_config.json";
import "maplibre-gl/dist/maplibre-gl.css";
import "../src/styles.css";
import "../src/routing/routing.css";

const grid = { crs: "EPSG:3857", transform: [1, 0, 13400000, 0, -1, 3150000] as [number, number, number, number, number, number], width: 1800, height: 1800, frame_id: "grid" };
const frame = siteFrameFromInfo(grid);
const blankTile = document.createElement("canvas").toDataURL();
worldBasemap.tiles = [blankTile];
const scene = { id: "landuse-test", title: "土地分类测试", ready: true, frame: grid };
// Only the fixture API survives the page reload. The real workspace rebuilds its draft from GET.
const savedBatch = sessionStorage.getItem("landuse-browser-batch");
let revision = savedBatch ? "v2" : "v1";
const field: LanduseEdit = { id: "field", class_id: 1, points: [[100, 100], [200, 100], [200, 200], [100, 200]] };
const water: LanduseEdit = { id: "water", class_id: 5, points: [[1200, 400], [1300, 400], [1300, 500], [1200, 500]] };
let published: LanduseEdit[] = savedBatch ? JSON.parse(savedBatch) : [field, water];
let regions: StoredSceneRegion[] = [];
let reads = 0;
const writes: string[] = [];
const fetchReal = window.fetch;
window.fetch = async (input, init) => {
  const path = new URL(input instanceof Request ? input.url : String(input), location.href).pathname;
  if (!path.startsWith("/api/")) return fetchReal(input, init);
  const method = init?.method ?? (input instanceof Request ? input.method : "GET");
  if (path.includes("/landuse-edits") && method !== "GET") writes.push(method + " " + path);
  if (path === "/api/v1/scenes") return Response.json([scene]);
  if (path === "/api/v1/plugins") return Response.json({ items: [{ id: "site.guided_search", config_schema: { properties: {
    rect_w_m: { default: 30 }, rect_h_m: { default: 30 }, include_demand: { default: false },
    road_setback_m: { default: 5 }, water_setback_m: { default: 5 }, highway_setback_m: { default: 15 },
  } } }] });
  if (path.endsWith("/regions")) {
    if (method === "PATCH") {
      const edit: SceneRegionEdit = JSON.parse(String(init?.body));
      regions = [...regions.filter(region => !edit.remove?.includes(region.id)), ...(edit.add ?? []).map(region => ({
        ...region, frame_id: grid.frame_id, geographic_points: region.points.map(([x, y]): [number, number] => {
          const { lng, lat } = frame.localToLngLat({ x, y });
          return [lng, lat];
        }),
      }))];
    }
    return Response.json({ regions, cluster_frame_id: null, building_review: {
      pin: null, revision: null, needs_review: false, defaults: defaults.data.building_clusters,
    } });
  }
  if (path.endsWith("/map-layers")) return Response.json({
    scene_id: scene.id, data_version: { frame_id: grid.frame_id, scene_revision: revision },
    landuse: { field: true, building: true, road: true, water: true }, roads: { available: false },
    dem: { available: false }, protected_farmland: { available: false },
  });
  if (path.endsWith("/landuse-edits/batch") && method === "POST") {
    const body = JSON.parse(String(init?.body));
    check(body.expected_scene_revision === revision, "batch submitted with a stale revision");
    published = body.items;
    sessionStorage.setItem("landuse-browser-batch", JSON.stringify(published));
    revision = "v2";
    return Response.json({ items: published, scene_revision: revision, changed: true });
  }
  if (path.endsWith("/landuse-edits") && method === "GET") {
    reads++;
    return Response.json({ items: published, scene_revision: revision });
  }
  if (path === "/api/v1/experiments" || path.endsWith("/favorites") || path.endsWith("/route-favorites")) return Response.json([]);
  return Response.json({}, { status: 404 });
};

let map: maplibre.Map;
const listen = maplibre.Map.prototype.on;
const mapLoaded = new Promise<void>(resolve => {
  maplibre.Map.prototype.on = function(this: maplibre.Map, ...args: Parameters<typeof listen>) {
    if (args[0] === "load") {
      map = this;
      map.setTransformRequest(url => ({ url: url.includes("/landuse-overlay/") ? blankTile : url }));
      this.once("load", () => resolve());
    }
    return Reflect.apply(listen, this, args);
  } as typeof listen;
});
const root = createRoot(document.getElementById("root")!);
const wait = () => new Promise(resolve => setTimeout(resolve, 80));
function check(value: unknown, message: string): asserts value {
  if (!value) throw new Error(message);
}
async function mount() {
  root.render(<MapWorkspace health="ok" />);
  await mapLoaded;
  for (let i = 0; i < 90 && !reads; i++) await wait();
  check(reads && map?.getSource("landuse-preview"), "fixture scene did not load");
  await click("编辑");
}
async function click(label: string, scope: ParentNode = document) {
  const button = [...scope.querySelectorAll<HTMLButtonElement>("button")].find(el => el.textContent?.trim() === label);
  check(button && !button.disabled, "missing or disabled button: " + label);
  button.click();
  await wait();
}
async function choose(menu: "目标类别" | "操作方式", item: string) {
  const toggle = document.querySelector<HTMLButtonElement>(`button[aria-label^="${menu}，"]`);
  check(toggle && !toggle.disabled, "unavailable landuse menu: " + menu);
  toggle.click();
  await wait();
  const popup = document.querySelector(`[role="menu"][aria-label="${menu}"]`);
  check(popup, "expected open menu: " + menu);
  await click(item, popup);
}
async function features(source: string) {
  const data = await map.getSource<maplibre.GeoJSONSource>(source)!.getData();
  check(data.type === "FeatureCollection", "expected map feature collection: " + source);
  return data.features;
}
function mouse(type: string, x: number, y: number) {
  const lngLat = frame.localToLngLat({ x, y });
  map.fire(type, { lngLat, point: map.project(lngLat), originalEvent: new MouseEvent(type, { button: 0, buttons: 1 }) });
}
async function draw(x: number) {
  mouse("mousedown", x, 700);
  mouse("mousemove", x + 80, 700);
  mouse("mousemove", x + 80, 780);
  mouse("mousemove", x, 780);
  window.dispatchEvent(new MouseEvent("mouseup", { button: 0 }));
  await wait();
}
async function erase(x: number, y: number) {
  await click("橡皮擦");
  mouse("click", x, y);
  await wait();
}
async function checkUnboundKeys(regionSource: string, target: EventTarget = map.getCanvas()) {
  const snapshot = async () => JSON.stringify(await Promise.all(
    ["landuse-preview", "landuse-corrections", regionSource].map(features),
  ));
  const before = await snapshot();
  for (const modifier of ["ctrlKey", "metaKey"] as const) {
    for (const key of ["z", "y", "Z"]) {
      const event = new KeyboardEvent("keydown", { key, [modifier]: true, shiftKey: key === "Z", bubbles: true, cancelable: true });
      target.dispatchEvent(event);
      check(!event.defaultPrevented, `${modifier}+${key} was intercepted`);
      await wait();
      check(await snapshot() === before, `${modifier}+${key} changed ${regionSource} or landuse edits`);
    }
  }
}
async function run() {
  await mount();
  await click("选线");
  await click("既有输电线路");
  for (const key of ["Enter", "Escape"]) {
    const event = new KeyboardEvent("keydown", { key, ctrlKey: true, bubbles: true, cancelable: true });
    map.getCanvas().dispatchEvent(event);
    check(!event.defaultPrevented, "line drawing intercepted Ctrl+" + key);
  }
  const cancel = new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true });
  map.getCanvas().dispatchEvent(cancel);
  check(cancel.defaultPrevented, "plain Escape did not cancel line drawing");
  await wait();
  const nest = [...document.querySelectorAll(".tool-nest")].find(el => el.firstElementChild?.textContent === "禁跨越区域");
  check(nest, "missing routing tool group");
  await click("方框", nest);
  mouse("click", 300, 300);
  await wait();
  mouse("click", 400, 400);
  await wait();
  const zones = () => features("routing").then(items => items.filter(f => f.properties?.kind === "zone"));
  const completedZones = await zones();
  check(completedZones.length === 1, "expected a completed routing region");
  await click("画圈", nest);
  mouse("mousedown", 420, 420);
  mouse("mousemove", 460, 420);
  await wait();
  check((await zones()).length === 2, "expected the unfinished routing stroke");
  await choose("目标类别", "建筑");
  await draw(600);
  const building = await features("landuse-preview");
  check(building.length === 1 && building[0].properties?.class_id === 2, "stroke did not create one building");
  check(JSON.stringify(await zones()) === JSON.stringify(completedZones), "tool switch kept the unfinished stroke or altered completed regions");

  await checkUnboundKeys("routing");
  const longitude = document.querySelector<HTMLInputElement>('input[aria-label="起点经度"]')!;
  await checkUnboundKeys("routing", longitude);

  await click("点选起点");
  const latitude = document.querySelector<HTMLInputElement>('input[aria-label="起点纬度"]')!;
  const previousStart = [longitude.value, latitude.value];
  await choose("操作方式", "清除指定类别");
  mouse("click", 900, 700);
  await draw(900);
  check(longitude.value === previousStart[0] && latitude.value === previousStart[1], "landuse tool moved the route start");
  const cleared = await features("landuse-preview");
  check(cleared.length === 2 && cleared[1].properties?.label === "清除建筑", "expected a separate clear-building patch");
  await click("选址");
  check(JSON.stringify(await features("landuse-preview")) === JSON.stringify(cleared), "site mode lost the routing draft");
  await choose("目标类别", "道路");
  await draw(1050);
  const siteEdits = await features("landuse-preview");
  check(siteEdits.length === 3 && siteEdits[2].properties?.label === "清除道路", "new site edit has wrong class");
  await checkUnboundKeys("forbidden-zones");
  await erase(1090, 740);
  check(JSON.stringify(await features("landuse-preview")) === JSON.stringify(cleared), "eraser did not remove just the new site edit");
  await erase(150, 150);
  const deletion = await features("landuse-preview");
  check(deletion.some(f => f.properties?.status === "removed" && f.properties.class_id === 1), "published field was not marked for deletion");
  await checkUnboundKeys("forbidden-zones");
  await click("选线");
  check(JSON.stringify(await features("landuse-preview")) === JSON.stringify(deletion), "routing mode lost the site deletion");

  window.confirm = () => true;
  await click("放弃未保存修改");
  await click("橡皮擦");
  const restored = await features("landuse-corrections");
  check(restored.length === 2 && restored[0].properties?.class_id === 1 && restored[1].properties?.class_id === 5, "discard did not restore the published edits");
  check(!(await features("landuse-preview")).length && writes.length === 0, "discard left a draft or wrote to the scene");

  const regionRow = [...document.querySelectorAll(".routing-region-row")].find(el => el.textContent?.includes("禁跨越区域"));
  check(regionRow, "missing completed routing region");
  await click("删除", regionRow);
  await click("确认删除");
  check(!(await zones()).length, "routing region was not deleted");
  await checkUnboundKeys("routing");
  await erase(150, 150);
  const pending = await features("landuse-preview");
  check(pending.length === 1 && pending[0].properties?.status === "removed" && pending[0].properties?.class_id === 1, "routing eraser affected more than the field");
  await checkUnboundKeys("routing");
  check(writes.length === 0, "editing, discarding or switching mode wrote to the scene");
  await click("保存土地分类修改");
  check(writes.join() === "POST /api/v1/scenes/landuse-test/landuse-edits/batch", "expected exactly one batch");
  check(published.length === 1 && published[0].id === water.id && published[0].class_id === water.class_id
    && JSON.stringify(published[0].points) === JSON.stringify(water.points), "batch did not retain exactly the untouched water patch");
  location.reload();
}
async function verifyReload() {
  await mount();
  await click("橡皮擦");
  const remaining = await features("landuse-corrections");
  check(remaining.length === 1 && remaining[0].properties?.class_id === water.class_id, "reopened site should only show the retained water patch");
  await click("选线");
  await click("橡皮擦");
  check(JSON.stringify(await features("landuse-corrections")) === JSON.stringify(remaining), "reopened routing shows different edits");
  check(!(await features("landuse-preview")).length && writes.length === 0, "reload produced a draft or another write");
  sessionStorage.removeItem("landuse-browser-batch");
  document.body.dataset.result = "PASS";
}
void (savedBatch ? verifyReload() : run()).catch(error => {
  document.body.dataset.result = "FAIL";
  document.body.dataset.error = String(error);
});
