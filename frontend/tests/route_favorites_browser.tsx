import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import { useRoutingController } from "../src/routing/use_routing_controller";
import type { RoutingController, RoutingWorkspaceProps } from "../src/routing/use_routing_controller";
import { SiteFrame } from "../src/map/site_frame";
import type { RouteFavorite } from "../src/routing/route_favorites";
import type { RoutingSolution } from "../src/routing/routing_result";
import type { SceneRecord } from "../src/api";
import defaults from "../../config/default_config.json";
import { RoutingFavoriteAction } from "../src/routing/routing_favorite_action";

const output = document.querySelector("#result")!;
window.addEventListener("error", (event) => { output.textContent += `\nERROR: ${event.message}\n${event.error?.stack}`; });
const frame = new SiteFrame(221000, 3046000, 1, -1, 32, 32, "EPSG:32651");
const database = new Map<string, RouteFavorite[]>();
let failWrite = false, delayWrite: (() => void) | null = null, delayList: (() => void) | null = null;
let delayedScene = "", posts = 0;
window.fetch = async (input, init) => {
  const url = String(input), method = init?.method ?? "GET";
  const match = /scenes\/([^/]+)\/route-favorites(?:\/(.*))?$/.exec(url);
  if (match) {
    const [, scene, id] = match;
    if (method === "GET" && scene === delayedScene) await new Promise<void>((resolve) => { delayList = resolve; });
    if (method !== "GET" && failWrite) return Response.json({ detail: { message: "模拟写入失败" } }, { status: 500 });
    if (method === "POST") {
      posts++;
      const points = JSON.parse(String(init?.body)).points;
      const saved = { id: `favorite-${posts}`, scene_id: scene, points, created_at: "2026-12-03" };
      database.set(scene, [...database.get(scene) ?? [], saved]);
      if (delayWrite) await new Promise<void>((resolve) => { delayWrite = resolve; });
      return Response.json(saved, { status: 201 });
    }
    if (method === "DELETE") { database.set(scene, (database.get(scene) ?? []).filter((item) => item.id !== id)); return new Response(null, { status: 204 }); }
    return Response.json(database.get(scene) ?? []);
  }
  if (url.endsWith("/plugins")) return Response.json({ items: [{ id: "routing.nsga2", config_schema: { properties: { algorithm: { default: defaults.routing } } } }] });
  return Response.json({ cuda: false, logical_cpus: 4, available_cpus: 4, cpu_quota: null, gpus: [] });
};
let controller: RoutingController;
const noop = () => {};
function Harness({ sceneId }: { sceneId: string }) {
  controller = useRoutingController({ active: true, scene: { id: sceneId, ready: true, frame: null } as unknown as SceneRecord,
    scenes: [], frame, onLayer: noop, onBusy: noop, onBeginPick: noop, onRegionErased: noop,
    onSceneChange: noop, onFocus: noop, onDisplayedRoutesChange: noop, onCorridorViewChange: noop,
    externalBusy: false, landuseBlocked: false } satisfies RoutingWorkspaceProps);
  const favorites = controller.routeFavorites;
  const favoriteId = favorites.findFavorite(route)?.id ?? null;
  return <div>{favorites.favorites.length}<RoutingFavoriteAction key={`${route.id}:${favoriteId}`} favoriteId={favoriteId}
    busy={!favorites.ready} saving={favorites.saving} onSave={() => void favorites.save(route)} onRemove={(id) => void favorites.remove(id)} /></div>;
}
const route = { id: "candidate", points: [{ x: 2, y: 8 }, { x: 16, y: 12 }, { x: 28, y: 8 }] } as RoutingSolution;
const root = createRoot(document.querySelector("#root")!);
function check(value: unknown, message: string) { if (!value) throw new Error(message); }
async function until(condition: () => boolean) {
  for (let i = 0; i < 200; i++) { if (condition()) return; await new Promise((resolve) => setTimeout(resolve, 10)); }
  throw new Error("等待界面状态超时");
}
async function run() {
  flushSync(() => root.render(<Harness sceneId="a" />));
  await until(() => !!controller?.routeFavorites.ready);
  await controller.routeFavorites.save(route);
  await until(() => controller.routeFavorites.favorites.length === 1);
  check(controller.routeFavorites.isFavorite(route), "保存后未识别已收藏");
  check(controller.routeFavorites.selectedId === null, "收藏成功不应自动打开收藏详情");
  check(controller.layer?.existingLines?.length === 1, "收藏未进入地图既有线路层");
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
  flushSync(() => root.render(<Harness key="refresh" sceneId="a" />));
  await until(() => controller.routeFavorites.ready && controller.routeFavorites.favorites.length === 1);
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
  await click("删除收藏点");
  check(controller.routeFavorites.favorites.length === 2, "第一次点击不应删除收藏");
  check(Boolean(button("确认删除")), "应原地显示确认删除");
  await click("取消");
  check(Boolean(button("删除收藏点")), "取消应恢复删除收藏点");
  await click("删除收藏点");
  failWrite = true;
  await click("确认删除");
  await until(() => Boolean(controller.routeFavorites.error) && !controller.routeFavorites.saving);
  check(controller.routeFavorites.favorites.length === 2 && Boolean(button("确认删除")), "删除失败应保留收藏及确认状态");
  failWrite = false;
  await click("确认删除");
  await until(() => controller.routeFavorites.favorites.length === 1 && Boolean(button("收藏线路")));
  output.textContent = "PASS: persistence, clear protection, write failure, scene isolation, stale responses";
  output.setAttribute("data-result", "PASS");
}
void run().catch((error) => { output.textContent = output.textContent + String(error.stack ?? error) + JSON.stringify({ ready: controller?.routeFavorites.ready, error: controller?.routeFavorites.error, records: controller?.routeFavorites.favorites, posts }); output.setAttribute("data-result", "FAIL"); });
