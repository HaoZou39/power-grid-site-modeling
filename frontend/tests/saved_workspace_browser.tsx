import { createRoot } from "react-dom/client";
import { flushSync } from "react-dom";
import { useState, type ComponentProps } from "react";
import { RoutingResults } from "../src/routing/routing_results";
import { captureRoutingWorkspace, reviewedRoutingSnapshot } from "../src/routing/routing_filter_snapshot";
import { routingExportCorridors } from "../src/routing/routing_export";
import { corridorColor } from "../src/routing/corridor_colors";
import { selectExportPoses } from "../src/map/scene_export";
import { SceneExportDialog } from "../src/map/scene_export_dialog";
import { exportFilterResult, retainedFilterData } from "../src/results/filter_export";
import { parseCsv } from "../src/solution_record";
import type { FilterCaseSource } from "../src/results/use_filter_case_source";
import type { FilterSnapshot } from "../src/results/filter_snapshot";
import type { RoutingSolution } from "../src/routing/routing_result";
import defaults from "../../config/default_config.json";
import "../src/styles.css";
import "../src/routing/routing.css";

const noop = () => {};
const frame: NonNullable<ComponentProps<typeof RoutingResults>["frame"]> = { crs: "EPSG:32651", transform: [1, 0, 221000, 0, -1, 3046000], width: 1000, height: 1000 };
const routes: RoutingSolution[] = Array.from({ length: 4 }, (_, i) => ({
  id: `r${i}`, is_feasible: true, is_pareto: true, violations: {},
  objectives: { tower_investment_wan: i + 1, tower_count: i + 1, length_3d_m: 100 + i, bend_sum_rad: 0, crossing_3d_m: i },
  points: [{ x: 0, y: 0, z: 0, role: "start" }, { x: 500, y: i < 2 ? 100 : 700, z: 0, role: "tower" }, { x: 1000, y: 0, z: 0, role: "end" }],
  spans: [], turns_deg: [], tower_slopes_deg: [], tortuosity_k: 1 + i / 10, tortuosity_status: "ok",
}));
const groups = [0, 2].map(i => ({ id: `r${i}`, member_route_ids: [`r${i}`, `r${i + 1}`], representative_route_id: `r${i}`, max_member_distance_m: 0 }));
const initial = captureRoutingWorkspace({ problem_type: "routing", scene_name: "test", source_experiment_id: "source", scene_version: {},
  scope: { save_all_candidates: true, corridor_id: "r0" }, context: { frame, task: { scene_name: "test" },
    corridor_grouping: { version: 2, config: defaults.routing_result, groups } } }, routes, { r0: 1, r1: 2, r2: 3, r3: 4 }, [
  { id: "r0", routes: routes.slice(0, 2), stages: [{ key: "tower_count", direction: "ascending", lower: 1, upper: 1 }], sort: null },
  { id: "r2", routes: routes.slice(2), stages: [], sort: null },
]);
let source: FilterCaseSource | null = null;
let restore = (_snapshot: FilterSnapshot) => {};
const onSource = (value: FilterCaseSource | null) => { source = value; };
function Fixture() {
  const [snapshot, setSnapshot] = useState(initial);
  const [version, setVersion] = useState(1);
  restore = value => { setSnapshot(value); setVersion(x => x + 1); };
  const state = { filterSnapshot: snapshot, resultTask: snapshot.context.task, bundle: { schema_version: 1, problem_type: "routing", frame, scene_name: "test", routes }, front: routes, catalog: routes,
    routeNumbers: { r0: 1, r1: 2, r2: 3, r3: 4 }, loadedExperimentId: "case", resultLoad: version, resultSummary: null, resultStale: false,
    constraintsPending: false, selected: null, selectedId: null, towerEditRouteId: null, compared: [], toggleCompared: noop,
    selectRoute: noop, deselectRoute: noop, closeInspection: noop, portfolio: null, displayMode: "filtered", setDisplayMode: noop,
    paretoPage: 0, setParetoPage: noop, routeQuery: "", setRouteQuery: noop } as ComponentProps<typeof RoutingResults>["state"];
  return <RoutingResults key={version} state={state} sceneName="test" frame={frame as ComponentProps<typeof RoutingResults>["frame"]}
    onDisplayedRoutesChange={noop} onCorridorViewChange={noop} onFilterSourceChange={onSource} />;
}
flushSync(() => createRoot(document.getElementById("root")!).render(<Fixture />));
const wait = () => new Promise(resolve => setTimeout(resolve, 180));
function check(value: unknown, message: string) { if (!value) throw new Error(message); }
async function click(selector: string) {
  const element = document.querySelector<HTMLButtonElement>(selector);
  check(element, `missing ${selector}`); flushSync(() => element!.click()); await wait();
}
async function openCorridor(number: number) {
  await click(`.corridor-group-card:has([aria-label="显示走廊 ${number}"]) .corridor-group-button`);
  check(document.querySelector(".routing-results-head h2")?.textContent?.includes(`走廊 ${number} ·`), `open corridor ${number}`);
}
async function run() {
  await wait();
  check(document.querySelectorAll("tbody tr").length === 2, "restore focused corridor");
  check(source?.total === 4 && source.retained === 3, "workspace counts include the other corridor");
  check(!document.querySelector(".routing-mode-switch"), "no Pareto tabs");
  const resultPanel = document.querySelector<HTMLElement>(".routing-results")!;
  const resize = resultPanel.querySelector<HTMLElement>(".panel-resize")!;
  resize.setPointerCapture = () => {};
  const before = resultPanel.getBoundingClientRect();
  for (const [type, delta] of [["pointerdown", 0], ["pointermove", -32], ["pointerup", -32]] as const) {
    flushSync(() => resize.dispatchEvent(new PointerEvent(type, { bubbles: true, pointerId: 2, isPrimary: true, button: 0,
      clientX: before.left + delta, clientY: before.bottom + delta })));
  }
  await wait();
  const resized = resultPanel.getBoundingClientRect();
  check(Math.abs(resized.top - before.top) < 2 && Math.abs(resized.right - before.right) < 2
    && resized.width > before.width + 25 && resized.height < before.height - 25, "resizing a docked panel starts at its visible corner");
  const dragHead = document.querySelector<HTMLElement>(".routing-results-head")!;
  // Synthetic pointer events do not create a native active pointer for capture.
  dragHead.setPointerCapture = () => {};
  for (const [type, x] of [["pointerdown", 700], ["pointermove", 580], ["pointerup", 580]] as const) {
    flushSync(() => dragHead.dispatchEvent(new PointerEvent(type, { bubbles: true, pointerId: 1, isPrimary: true, button: 0, clientX: x, clientY: 200 })));
  }
  await wait();
  check(document.querySelector(".routing-results")!.getBoundingClientRect().right < window.innerWidth - 50, "manual drag can leave right edge before switching");
  await click('[aria-label="返回走廊列表"]');
  check(document.querySelectorAll(".corridor-group-button").length === 2, "return to full overview");
  const cards = Array.from(document.querySelectorAll(".corridor-group-button"));
  for (const [i, card] of cards.entries()) {
    const rep = routes[2 * i];
    check(card.textContent!.includes(`代表线路 ${2 * i + 1}`) &&
      card.textContent!.includes(`代表线路曲折系数 K ${rep.tortuosity_k!.toFixed(3)}`), "display designated representative K");
  }
  check(document.querySelector(".routing-results-head h2")!.textContent?.includes("筛选后 3 条"), "overview title sums independent corridor filters");
  check(!document.querySelector(".corridor-count-toggle") && !document.querySelector(".routing-results-head h2 button"), "overview title count is plain text");
  const overviewRect = document.querySelector(".routing-results")!.getBoundingClientRect();
  const cardsRect = document.querySelector(".corridor-groups")!.getBoundingClientRect();
  check(overviewRect.right - cardsRect.right < 48 && cardsRect.width > overviewRect.width - 48, "overview cards fill the panel width");
  check(Math.abs(overviewRect.width - Math.min(560, window.innerWidth)) < 2 && Math.abs(overviewRect.right - window.innerWidth) < 2, `imported case overview stays 560px and right aligned: ${JSON.stringify(overviewRect.toJSON())} viewport=${window.innerWidth}`);
  check(overviewRect.bottom <= window.innerHeight && overviewRect.bottom > window.innerHeight - 24, "switching views docks the full overview above the bottom edge");
  await openCorridor(2);
  await click('thead th:nth-child(4) button');
  const upper = document.querySelector<HTMLInputElement>('.ranking-range-header input[aria-label$="区间上界"]')!;
  check(upper, "tower range");
  flushSync(() => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(upper, "3");
    upper.dispatchEvent(new Event("input", { bubbles: true }));
  });
  await wait();
  const saved = source!.capture();
  check(saved.candidates.length === 4, "save full candidate catalog from inside corridor");
  check(saved.scope.corridor_id === "r2", "remember last corridor");
  check(saved.retained_ids.join() === "r0,r2", "independent corridor filters");
  const current = { ...structuredClone(initial), source_experiment_id: saved.source_experiment_id };
  current.candidates[0].data.tower_ranges_m = [3.25];
  const reviewed = reviewedRoutingSnapshot(saved, current);
  check(reviewed.scope.corridor_id === "r2" && reviewed.retained_ids.join() === "r0,r2", "review keeps clicked corridor and ranking rules");
  check((reviewed.candidates[0].data.tower_ranges_m as number[])[0] === 3.25, "save uses reviewed terrain");
  for (const changed of [{ ...current, source_experiment_id: "other" }, { ...current, candidates: current.candidates.slice(1) }, undefined]) {
    let rejected = false;
    try { reviewedRoutingSnapshot(saved, changed); } catch { rejected = true; }
    check(rejected, "a missing or different workspace cannot replace the clicked snapshot");
  }
  const csv = parseCsv(exportFilterResult(saved, "csv"));
  check(csv.length === 5, "CSV contains excluded candidates");
  const status = csv[0].indexOf("筛选状态");
  check(csv.slice(1).map(row => row[status]).join() === "保留,筛除,保留,筛除", "CSV selection labels");
  check(retainedFilterData(saved).map(item => item.id).join() === "r0,r2", "PNG input contains all retained corridors");
  const colors = routingExportCorridors(saved.context.corridor_grouping, routes, [routes[2]])!;
  check(colors.bands[0].routes.length === 0 && colors.bands[1].color === corridorColor(1), "empty corridor does not shift PNG colors");
  check(colors.bands[1].routes[0].id === "r2" && colors.focusedGroupId !== null, "PNG colors retained lines without density shading");
  flushSync(() => restore(saved)); await wait();
  check(document.querySelectorAll("tbody tr").length === 2, "reopen last corridor table");
  check(document.querySelectorAll("tbody tr.ranking-filtered").length === 1, "reopen last filter");
  await click('[aria-label="返回走廊列表"]');
  check(Math.abs(document.querySelector(".routing-results")!.getBoundingClientRect().width - overviewRect.width) < 2, "reopening does not inflate overview width");
  await openCorridor(1);
  check(document.querySelectorAll("tbody tr.ranking-filtered").length === 1, "other corridor filter survived reopen");
  const legacy = structuredClone(initial);
  delete legacy.ranking_scopes;
  legacy.stages = [{ key: "tower_count", direction: "ascending", lower: 1, upper: 3, retained_count: 3 }];
  legacy.display_sort = { key: "tower_count", direction: "descending" };
  legacy.retained_ids = ["r2", "r1", "r0"];
  flushSync(() => restore(legacy)); await wait();
  const migrated = source!.capture();
  check(migrated.retained_ids.join() === "r1,r0,r2", "legacy rules and sort survive saving unvisited corridor");
  legacy.display_sort.direction = "ascending";
  check(migrated.ranking_scopes?.r2.display_sort?.direction === "descending", "saved sort does not alias the live rule");
  const exportRoot = document.createElement("div"); document.body.append(exportRoot);
  flushSync(() => createRoot(exportRoot).render(<SceneExportDialog open sceneTitle="test" layers={[]} paretoCounts={{ 1: 1, 2: 1, 3: 0 }}
    filteredCount={3} busy={false} error="" onClose={noop} onExport={noop} />));
  await wait();
  check(exportRoot.textContent?.includes("第 2 层") && exportRoot.textContent?.includes("显示推荐方案排名编号"), "filtered site PNG offers layers and rank marks");
  const sitePool = [{ id: "a", paretoLayer: 1 }, { id: "b", paretoLayer: 2 }, { id: "manual", manual: true }];
  check(selectExportPoses(sitePool, { 1: true, 2: false, 3: false }).map(p => p.id).join() === "a,manual", "PNG layer selection preserves retained manual sites");
  document.body.dataset.result = "PASS";
}
run().catch(error => { document.body.dataset.result = "FAIL"; document.body.dataset.error = String(error.stack ?? error); });
