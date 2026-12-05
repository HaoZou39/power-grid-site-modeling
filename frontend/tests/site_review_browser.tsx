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
let job: Record<string, unknown> | null = null;
let request: {config: {poses: {id: string}[]; source_experiment_id: string}} | null = null;
let map: maplibre.Map;
const listen = maplibre.Map.prototype.on;
maplibre.Map.prototype.on = function(...args: Parameters<typeof listen>) {
  if (args[0] === "load") map = this;
  return Reflect.apply(listen, this, args);
} as typeof listen;
const fetchReal = window.fetch;
window.fetch = async (input, init) => {
  const url = new URL(typeof input === "string" ? input : input instanceof Request ? input.url : input.toString(), location.href);
  const path = url.pathname;
  let data: unknown;
  if (url.hostname.includes("arcgisonline.com")) return new Response("", {status:404});
  if (path === "/api/v1/scenes") data = [scene];
  else if (path === "/api/v1/experiments") data = [{id:"source", name:"source", algorithm:"workspace_snapshot", summary:{scene_name:"sample"}, artifacts}];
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
  else if (path === "/api/v1/jobs" && init?.method === "POST") {
    request = JSON.parse(String(init.body));
    job = {job_id:"job", plugin_id:"site.reevaluate_poses", status:"queued", config:request!.config,
      progress:0, stage:"queued", message:"已排队", error:null, result:null};
    data = job;
  } else if (path === "/api/v1/jobs/job") data = job;
  else if (path.endsWith("/favorites") || path.endsWith("/route-favorites")) data = [];
  else if (path.startsWith("/api/")) return Response.json({}, {status:404});
  else return fetchReal(input, init);
  return Response.json(data);
};
sessionStorage.setItem("site-open-result", JSON.stringify({sceneId:"sample", experimentId:"source"}));
createRoot(document.getElementById("root")!).render(<MapWorkspace health="ok" />);
const wait = (ms = 80) => new Promise(resolve => setTimeout(resolve, ms));
function check(condition: unknown, message: string) { if (!condition) throw new Error(message); }
function button(label: string) { return [...document.querySelectorAll<HTMLButtonElement>("button")].find(el => el.textContent!.trim().startsWith(label)); }
async function run() {
  for (let i = 0; i < 70 && (!button("框选方案") || !map?.getSource("footprints")); i++) await wait();
  check(button("框选方案"), "restored results have box selection");
  check(document.querySelector(".map-app.panel-minimized"), "restored results open with the left panel collapsed");
  check(button("重评全部待评方案（1）"), "one unreviewed candidate retains its old version");
  map.stop();
  map.jumpTo({center:frame.localToLngLat({x:900,y:900}),zoom:16});
  await wait(450);
  button("框选方案")!.click();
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
  const selected = button("重评所选方案（1）");
  check(selected && !selected.disabled, "submit button identifies the selected range");
  selected!.click();
  await wait(450);
  check(request?.config.source_experiment_id === "source" && request.config.poses.length === 1 && request.config.poses[0].id === "a",
    "boxed review submits only the selected pose and its source experiment");
  check(document.querySelector(".site-review-actions [role=status]"), "review progress stays visible after submission");
}
void run().then(() => document.body.dataset.result = "PASS").catch(reason => {
  document.body.dataset.result = "FAIL"; document.body.dataset.error = String(reason);
});
