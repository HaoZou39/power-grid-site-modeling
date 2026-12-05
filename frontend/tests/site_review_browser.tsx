import { createRoot } from "react-dom/client";
import maplibre from "maplibre-gl";
import { MapWorkspace } from "../src/map/map_workspace";
import { siteFrameFromInfo } from "../src/map/site_frame";
import "maplibre-gl/dist/maplibre-gl.css";
import "../src/styles.css";
import "../src/routing/routing.css";

const grid = { crs: "EPSG:3857", transform: [1, 0, 13400000, 0, -1, 3150000] as [number, number, number, number, number, number], width: 1800, height: 1800, frame_id: "grid" };
const frame = siteFrameFromInfo(grid);
const scene = { id: "sample", title: "框选测试", ready: true, frame: grid };
const version = { scene_revision: "v2", frame_id: "grid" };
const oldVersion = { ...version, scene_revision: "v1" };
const form = { scene_name: "sample", rect_w_m: 30, rect_h_m: 30, field_policy: "allowed", field_cost: 0.5,
  mountain_policy: "allowed", exclusion_zones: [], feasible_zones: [], include_demand: false, diagonal_access: true,
  road_setback_m: 5, water_setback_m: 5, highway_setback_m: 15, max_elevation_m: null };
const metrics = { dem_soft: 0.1, offroad_haul_m: 15, haul_rise_m: 1, road_haul_m: "", road_distance: 15,
  demand_distance: 0, obstacle_hard_count: 0, is_feasible: true };
const a = { id:"a", x:780, y:850, theta:0, manual:false, pareto_layer:1 };
const b = { ...a, id:"b", x:1080, y:920 };
const artifacts = ["data_metadata.json", "workspace_solutions.json", "site_form_snapshot.json", "site_poses_edited.json", "resolved_config.json"]
  .map(name => ({ name, url: "/fixtures/" + name }));
const experiment = {id:"source", name:"source", algorithm:"workspace_snapshot", summary:{scene_name:"sample"}, artifacts};
let job: Record<string, unknown> | null = null;
let jobNumber = 0;
const autoRequests: {poses: {id: string}[]; exclusion_zones: unknown[]; source_experiment_id: string}[] = [];
let request: {config: {poses: {id: string}[]; source_experiment_id: string}} | null = null;
let map: maplibre.Map;
const listen = maplibre.Map.prototype.on;
maplibre.Map.prototype.on = function(...args: Parameters<typeof listen>) {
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
  if (path === "/api/v1/scenes") data = [scene];
  else if (path === "/api/v1/experiments") data = [experiment];
  else if (path === "/api/v1/experiments/source") data = experiment;
  else if (path === "/api/v1/plugins") data = {items:[{id:"site.guided_search", config_schema:{properties:
    Object.fromEntries(Object.entries(form).map(([name, value]) => [name, {default:value}]))}}]};
  else if (path.endsWith("/map-layers")) data = {scene_id:"sample", data_version:version, dem:{available:false}, landuse:{available:false}, roads:{available:false}, protected_farmland:{available:false}};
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
  } else if (path.startsWith("/api/v1/jobs/job-")) data = job;
  else if (path.endsWith("/favorites") || path.endsWith("/route-favorites")) data = [];
  else if (path.startsWith("/api/")) return Response.json({}, {status:404});
  else return fetchReal(input, init);
  return Response.json(data);
};
sessionStorage.setItem("site-open-result", JSON.stringify({sceneId:"sample", experimentId:"source"}));
localStorage.setItem("site-pending-reevaluation", JSON.stringify({format:2, jobId:"older-job", sceneId:"sample",
  experimentId:"older-case", context:{scene_id:"sample", frame_id:"grid", frame:grid},
  inputs:{...form, ...version}, poses:[a,b], diversityLevel:1, generation:1}));
createRoot(document.getElementById("root")!).render(<MapWorkspace health="ok" />);
const wait = (ms = 80) => new Promise(resolve => setTimeout(resolve, ms));
function check(condition: unknown, message: string) { if (!condition) throw new Error(message); }
function button(label: string) { return [...document.querySelectorAll<HTMLButtonElement>("button")].find(el => el.textContent!.trim().startsWith(label)); }
async function run() {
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
  document.querySelector<HTMLButtonElement>('[aria-label="关闭方案重评"]')!.click();
  button("编辑")!.click();
  await wait();
  const reviewToggle = [...document.querySelectorAll<HTMLButtonElement>('.ribbon-commands button')]
    .find(item => item.textContent?.trim() === "框选重评方案")!;
  check(reviewToggle?.getAttribute("aria-pressed") === "false", "the toolbar names the inactive review entry");
  reviewToggle.click();
  await wait();
  check(reviewToggle.classList.contains("active") && document.querySelector(".site-review-dialog"), "opening the dialog highlights the entry");
  reviewToggle.click();
  await wait();
  check(!reviewToggle.classList.contains("active") && !document.querySelector(".site-review-dialog"), "clicking again closes the dialog and removes highlight");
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
  check(reviewToggle.getAttribute("aria-pressed") === "true", "automatic opening also highlights the entry");
  check(autoRequests.length === 0, "drawing the zone does not start evaluation");
  document.querySelector<HTMLButtonElement>(".site-results tbody tr td:nth-child(2) button")!.click();
  await wait();
  const longitude = document.querySelector<HTMLInputElement>(".scheme-card form input")!;
  const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
  setValue.call(longitude, String(Number(longitude.value) + 0.00001));
  longitude.dispatchEvent(new Event("input", {bubbles:true}));
  await wait();
  document.querySelector<HTMLButtonElement>(".scheme-card form button[type=submit]")!.click();
  for (let i = 0; i < 30 && !autoRequests.length; i++) await wait();
  check(autoRequests.length === 1 && autoRequests[0].poses.length === 1 && autoRequests[0].poses[0].id === "a"
    && autoRequests[0].source_experiment_id === "source" && autoRequests[0].exclusion_zones.length === 1,
    "moving a pending site evaluates only that site with the new zone and correct source");
  check(button("重评全部待评方案（2）"), "the failed move and the untouched pending site both count");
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
  document.querySelector<HTMLButtonElement>(".site-review-dialog button[aria-pressed]")!.click();
  await wait();
  check(document.querySelector(".map-rect-hint")?.textContent?.includes("框选站址"), "map gives the box hint");
  const canvas = map.getCanvas(), rect = canvas.getBoundingClientRect();
  const point = map.project(frame.localToLngLat(a));
  const mouse = (type: string, offset: number) => new MouseEvent(type, { bubbles:true, button:0, buttons:type === "mouseup" ? 0 : 1,
    clientX:rect.left + point.x + offset, clientY:rect.top + point.y + offset });
  canvas.dispatchEvent(mouse("mousedown", -20));
  window.dispatchEvent(mouse("mousemove", 20));
  await wait();
  check(document.querySelector(".map-rect-select.site-box"), "drag preview uses the selection highlight");
  window.dispatchEvent(mouse("mouseup", 20));
  await wait(450);
  check(document.querySelectorAll(".site-results tr[data-boxed=true]").length === 1,
    `only the boxed candidate is highlighted in the results: ${document.querySelector(".site-review-actions")?.textContent}; ${JSON.stringify(point)}`);
  const source = map.getSource<maplibre.GeoJSONSource>("footprints")!;
  let highlighted = false;
  for (let i = 0; i < 20 && !highlighted; i++) {
    const featureData = await source.getData();
    highlighted = featureData.type === "FeatureCollection"
      && featureData.features.some(feature => feature.properties?.id === "a" && feature.properties.boxed === true);
    if (!highlighted) await wait();
  }
  check(highlighted, "boxed site has the live map highlight property");
  const selected = button("重评所选方案");
  const boxAction = () => document.querySelector(".site-review-dialog button[aria-pressed]")?.textContent?.trim();
  check(boxAction() === "清除框选", "the box action becomes clear after a selection");
  check(selected && !selected.disabled, "submit button identifies the selected range");
  selected!.click();
  await wait(450);
  check(request?.config.source_experiment_id === "source" && request.config.poses.length === 1 && request.config.poses[0].id === "a",
    "boxed review submits only the selected pose and its source experiment");
  check(document.querySelector(".site-review-dialog [role=status]"), "review progress stays visible after submission");
  Object.assign(job!, {status:"failed", message:"失败", error:{message:"Failed to fetch"}});
  for (let i = 0; i < 35 && document.querySelector(".site-review-dialog [role=status]"); i++) await wait();
  const rows = [...document.querySelectorAll<HTMLButtonElement>(".site-results tbody tr td:nth-child(2) button")];
  rows[0].click();
  await wait();
  const error = document.querySelector(".scheme-card .hud-evaluation.error");
  check(error?.textContent?.includes("重新评价失败") && !error?.textContent?.includes("Failed to fetch"), "failed details use Chinese feedback");
  rows[1].click();
  await wait();
  const afterSwitch = await source.getData();
  check(afterSwitch.type === "FeatureCollection" && afterSwitch.features.some(feature =>
    feature.properties?.id === "a" && feature.properties?.review_status === "failed"), "failed pose remains on the map after selection changes");
  button("重评全部待评方案（2）")!.click();
  for (let i = 0; i < 20 && jobNumber < 2; i++) await wait();
  check(request?.config.poses.length === 2, "the all-pending action submits both candidates");
  Object.assign(job!, {status:"failed", message:"失败", error:{message:"Failed to fetch"}});
  for (let i = 0; i < 35 && document.querySelector(".site-review-dialog [role=status]"); i++) await wait();
  rows[0].click();
  await wait(450);
  const retryAll = button("重评所有失败方案（2）");
  check(retryAll?.closest(".scheme-card"), "retry-all belongs in the failed detail card");
  retryAll!.click();
  for (let i = 0; i < 20 && jobNumber < 3; i++) await wait();
  check(jobNumber === 3 && request?.config.poses.length === 2, "retry-all submits the two failed IDs");
  Object.assign(job!, {status:"succeeded", message:"已完成", error:null, result:{data:{
    coordinate_context:{scene_id:"sample",frame_id:"grid",frame:grid}, data_version:version,
    items:[{id:"a",metrics},{id:"b",metrics}],
  }}});
  for (let i = 0; i < 35 && document.querySelector(".site-review-dialog [role=status]"); i++) await wait();
  const finished = await source.getData();
  check(finished.type === "FeatureCollection" && finished.features.length === 2
    && finished.features.every(feature => !feature.properties?.review_status), "successful review clears the status colors");
  button("导出 CSV")!.click();
  await wait();
  check((await csv?.text())?.includes("可行"), "CSV can be created after all candidates are evaluated");
  check(button("重评所选方案")?.disabled, "reviewing the box is disabled once there are no pending candidates");
  check(boxAction() === "清除框选", "the previous selection can still be cleared");
  button("清除框选")!.click();
  await wait();
  check(document.querySelector<HTMLButtonElement>(".site-review-dialog button[aria-pressed]")?.disabled,
    "the dialog cannot start another box when all results are current");
  button("编辑")!.click();
  await wait();
  const finishedToggle = [...document.querySelectorAll<HTMLButtonElement>(".ribbon-commands button")]
    .find(item => item.textContent?.trim() === "框选重评方案");
  check(finishedToggle?.disabled && finishedToggle.getAttribute("aria-pressed") === "false",
    "the toolbar entry is disabled and unhighlighted after the last review");
}
void run().then(() => document.body.dataset.result = "PASS").catch(reason => {
  document.body.dataset.result = "FAIL"; document.body.dataset.error = String(reason);
});
