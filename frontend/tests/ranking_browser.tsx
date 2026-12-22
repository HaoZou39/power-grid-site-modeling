import { createRoot } from "react-dom/client";
import { useState, type ComponentProps } from "react";
import { RoutingResults } from "../src/routing/routing_results.js";
import { RoutingComparePanel } from "../src/routing/routing_compare_panel.js";
import { SiteResults } from "../src/map/site_results.js";
import { manualChoice } from "../src/map/decision_run.js";
import { BuildingFootprint } from "../src/map/building_footprint.js";
import { routingFeatures } from "../src/routing/routing_layer.js";
import type { RoutingCorridorView, RoutingMapState } from "../src/routing/routing_layer.js";
import type { RoutingSolution } from "../src/routing/routing_result.js";
import { routingCandidateRecord, routingRouteNumbers } from "../src/routing/routing_result.js";
import type { RoutingPortfolio, RoutingDisplayMode } from "../src/routing/routing_portfolio.js";
import type { SceneFrameInfo, SiteFrame } from "../src/map/site_frame.js";
import { solutionContext } from "../src/map/solution_context.js";
import { exportSolutionsJson } from "../src/map/solution_export.js";
import "../src/styles.css";
import "../src/routing/routing.css";

import { parseCsv } from "../src/solution_record.js";
import { type FilterSnapshot } from "../src/results/filter_snapshot.js";
import { exportFilterResult, retainedFilterData } from "../src/results/filter_export.js";
import { SceneExportDialog } from "../src/map/scene_export_dialog.js";
import { defaultExportFilename } from "../src/map/scene_export.js";
import type { FilterCaseSource } from "../src/results/use_filter_case_source.js";
import { SaveExperimentDialog } from "../src/map/save_experiment_dialog.js";
import { HistoryPanel } from "../src/map/history_panel.js";
import { floatingPanelZIndex } from "../src/map/floating_panel_order.js";
import type { ExperimentRecord } from "../src/api.js";
import { MapToolbar } from "../src/map/map_toolbar.js";
import { siteExperimentName, routingExperimentName } from "../src/experiment_name.js";
import { saveFilterCase } from "../src/api.js";
const caseFrame = { crs: "EPSG:32651", transform: [1, 0, 221000, 0, -1, 3046000] as [number, number, number, number, number, number], width: 100, height: 100 };
const crossingFixture = new URLSearchParams(location.search).has("crossings");
const layoutFixture = new URLSearchParams(location.search).has("layout");
const groupedFixture = layoutFixture || new URLSearchParams(location.search).has("grouped");
const compareFixture = new URLSearchParams(location.search).has("compare-freeze");
const routes: RoutingSolution[] = Array.from({ length: 60 }, (_, index) => ({
  id: `route-${index + 1}`, is_feasible: true, is_pareto: true, violations: {},
  objectives: { ...(crossingFixture ? { existing_line_crossing_count: (index + 2) % 3, building_clearance_deficit_m: index % 5 } : { bend_sum_rad: index / 10 }), length_3d_m: index + 1, tower_investment_wan: index + 1, crossing_3d_m: index + 1 },
  ...(crossingFixture ? { existing_line_crossing_count: (index + 2) % 3 } : {}),
  points: [{ x: 0, y: 0, z: 0, role: "start" }, { x: 7, y: groupedFixture ? Math.floor(index / 10) * 140 + 1 : 1, z: 0, role: "tower" }, { x: 14, y: 0, z: 0, role: "end" }],
  min_building_clearance_m: index === 59 ? null : index === 0 ? 20.24999 : index + .25,
  spans: [], turns_deg: [], tower_slopes_deg: [], tortuosity_k: (layoutFixture ? 1.2 : 1) + index / 10, tortuosity_status: "ok",
}));
const siteGrid: SceneFrameInfo = { crs: "EPSG:32651", transform: [1, 0, 253000, 0, -1, 3100000], width: 8000, height: 8000, frame_id: "captured-grid" };
const noop = () => {};
const site = new URLSearchParams(location.search).has("site");
const metric = site ? "地形平整度" : "线路长度 m";
const secondMetric = site ? "进站长度 m" : "杆塔造价估算（万元）";
const poses = routes.map((route, index) => ({ ...manualChoice(route.id, { x: index, y: index }, 0),
  feasible: index === 57 ? "不可行" : "可行",
  rawMetrics: { demSoft: index + 1, offroadHaul: index + 1, haulRise: index + 1 }, demSoft: String(index + 1), offroadHaul: String(index + 1), haulRise: String(index + 1) }));
const state: ComponentProps<typeof RoutingResults>["state"] = {
  resultLoad: 1, filterSnapshot: null, resultTask: { scene_name: "fixture", building_clearance_filter_m: 20 }, bundle: { schema_version: 1, problem_type: "routing", scene_name: "fixture", frame: caseFrame, routes },
  front: routes, catalog: routes, routeNumbers: routingRouteNumbers(routes), loadedExperimentId: null, resultSummary: null, resultStale: false,
  constraintsPending: false, towerEditRouteId: null, selected: null, selectedId: null, compared: [], toggleCompared: noop, selectRoute: noop, deselectRoute: noop, closeInspection: noop,
  portfolio: null, displayMode: "filtered", setDisplayMode: noop, paretoPage: 0, setParetoPage: noop,
  routeQuery: "", setRouteQuery: noop,
};
let displayed = { ids: [] as string[] };
const publish = (ids: string[]) => { displayed = { ids }; };
let corridorView: RoutingCorridorView | null = null;
const publishCorridor = (view: RoutingCorridorView | null) => { corridorView = view; };
const root = document.getElementById("root")!;
root.className = "map-app";
root.dataset.theme = "dark";
let saved: FilterSnapshot | null = null;
window.fetch = async (_url, init) => {
  saved = JSON.parse(String(init?.body)).snapshot;
  return new Response(JSON.stringify({ id: "saved-fixture", name: "测试筛选", solution_count: saved!.candidates.length }), { status: 201 });
};
let restore = (_snapshot: FilterSnapshot) => {};
let loadFilteredPortfolio: (count?: number) => void = () => {};
let replaceResult = () => {};
let setPanelActive = (_active: boolean) => {};
let setCompareFrozen = (_frozen: boolean) => {};
function Fixture() {
  const [active, setActive] = useState(true);
  const [resultsOpen, setResultsOpen] = useState(true);
  const [compareFrozen, setFreeze] = useState(false);
  const [comparisonRevised, setComparisonRevised] = useState(false);
  setCompareFrozen = value => { if (value) setComparisonRevised(true); setFreeze(value); };
  setPanelActive = setActive;
  const [page, setPage] = useState(0);
  const [snapshot, setSnapshot] = useState<FilterSnapshot | null>(null);
  const [portfolio, setPortfolio] = useState<RoutingPortfolio | null>(null);
  const [displayMode, setDisplayMode] = useState<RoutingDisplayMode>("filtered");
  const [resultLoad, setResultLoad] = useState(1);
  loadFilteredPortfolio = (count = 30) => { setSnapshot(null); setDisplayMode("filtered"); setResultLoad(value => value + 1); setPortfolio({ status: "complete", message: null, routes, groups: [],
    refinedCatalog: routes.map((route, i) => ({ ...route, points: route.points.map(p => p.role === "tower" ? { ...p, y: 1 + 140 * Math.floor(i / 10) } : p) })),
    filteredRouteIds: routes.slice(0, count).map((route) => route.id), maxTortuosity: null, counts: { all: routes.length, filtered: count } }); };
  replaceResult = () => setResultLoad(value => value + 1);
  restore = value => { setSnapshot(value); setPortfolio(null); setResultLoad(n => n + 1); };
  const [source, setSource] = useState<FilterCaseSource | null>(null);
  const [pending, setPending] = useState<FilterSnapshot | null>(null);
  const [png, setPng] = useState<FilterSnapshot | null>(null);
  const baseName = site ? siteExperimentName("测试", 10, 20) : routingExperimentName("测试", { lng: 120, lat: 27 }, { lng: 121, lat: 28 });
  const toolbar: ComponentProps<typeof MapToolbar> = {
    tool: "pan", scenes: [], sceneId: null, sceneLabel: "测试", notify: noop, focusSite: noop, setTool: noop,
    hasSelection: false, onSceneChange: noop, onRenameScene: async () => {}, onDeleteScene: noop, sceneSwitchDisabled: false,
    sceneDisabled: false, onPrepare: noop, onNewScene: noop, onImportData: noop, importDataDisabled: false,
    optimizeLabel: "优化", optimizeDisabled: false, onOptimize: noop, clearSolutionsDisabled: false, onClearSolutions: noop,
    historyOpen: false, onImportCase: noop, originDisabled: false, onSoftwareUpdate: noop, onAgentSettings: noop,
    updateDisabled: false, themeLight: false, onToggleTheme: noop, agentOpen: false, onToggleAgent: noop,
    layersOpen: false, onToggleLayers: noop, controlsOpen: false, onToggleControls: noop,
    landuseOperation: "paint", landuseTargetClass: "field", landuseEditDisabled: {}, landuseEditing: false,
    onLanduseOperation: noop, onLanduseClass: noop,
  };
  if (compareFixture) {
    const comparisonRoutes = routes.slice(0, 3).map((route, index) => index === 0 && (compareFrozen || comparisonRevised)
      ? {...route, constraint_review_pending:compareFrozen, objectives:{...route.objectives,length_3d_m:200}} : route);
    return <RoutingComparePanel routes={comparisonRoutes} routeNumbers={{"route-1":1,"route-2":2,"route-3":3}}
      compared={["route-1","route-2"]} frozen={compareFrozen} onClear={noop} onSelect={noop} zIndex={1} onBringToFront={noop} />;
  }
  return <><MapToolbar {...toolbar} filteredResults={{ total: source?.total ?? 0, retained: source?.retained ?? 0,
    disabled: !source?.total, onSave: () => setPending(source!.capture()),
    onExport: (format) => { if (format === "png") setPng(source!.capture()); } }} />
    <SceneExportDialog open={png !== null} filteredCount={png?.retained_ids.length} mode={site ? "site" : "routing"}
      sceneTitle="测试" layers={[]} paretoCounts={{ 1: 0, 2: 0, 3: 0 }} busy={false} error="" onClose={() => setPng(null)} onExport={noop} />
    {pending && <SaveExperimentDialog count={pending.candidates.length} busy={false} error="" filtered routing={!site}
      defaultName={baseName} onClose={() => setPending(null)}
      onSave={async (name) => { await saveFilterCase({ name, snapshot: pending }); setPending(null); }} />}
    {site ? <SiteResults active={active} key={snapshot ? "restored" : "original"} poses={poses} sourceKey="fixture" selectedId="route-60" hasOrigin={false} includeDemand={false}
    freshness={() => "current"} comparisonFrozen={compareFrozen} comparedIds={["route-59"]} onToggleCompare={noop} onSelect={noop} onRetainedChange={publish} onFilterSourceChange={setSource}
    restoredSnapshot={snapshot} caseContext={{ problem_type: "site", scene_name: "fixture", source_experiment_id: "source", scene_version: {}, scope: {}, context: { frame: siteGrid, widthM: 10, heightM: 20 } }} />
    : <RoutingResults active={active} open={resultsOpen} onClose={() => setResultsOpen(false)} key={resultLoad} sceneName="测试" frame={caseFrame} state={{ ...state, resultLoad, portfolio, displayMode, setDisplayMode, filterSnapshot: snapshot, paretoPage: page, setParetoPage: setPage }}
      onDisplayedRoutesChange={publish} onCorridorViewChange={publishCorridor} onFilterSourceChange={setSource} />}
    {layoutFixture && !resultsOpen && <button type="button" aria-label="重新打开选线结果" onClick={() => setResultsOpen(true)}>打开结果</button>}</>;
}
createRoot(root).render(<Fixture />);
const style = document.createElement("style");
const panelWidth = new URLSearchParams(location.search).has("narrow") ? 610 : 1100;
style.textContent = layoutFixture
  ? `#root { position:relative; width:100vw; height:100vh; }`
  : `.routing-results,.site-results { width:${panelWidth}px!important; height:850px!important; left:30px!important; top:200px!important; }`;
document.head.append(style);

function check(value: boolean, message: string): void;
function check<T>(value: T, message: string): asserts value;
function check(value: unknown, message: string) { if (!value) throw new Error(message); }
const settle = () => new Promise((resolve) => setTimeout(resolve, 60));
function button(text: string, parent: ParentNode = document): HTMLButtonElement {
  const found = [...parent.querySelectorAll<HTMLButtonElement>("button")].find((item) => item.textContent?.trim() === text);
  check(found, `Missing button: ${text}`); return found;
}
function header(label: string) {
  const found = [...document.querySelectorAll<HTMLButtonElement>(".ranking-sort-button")].find((item) => item.textContent?.startsWith(label));
  check(found, `Missing header: ${label}`); return found;
}
function mapCheckbox(label: string) {
  const option = [...document.querySelectorAll<HTMLLabelElement>(".ranking-map-options label, .routing-number-header label")].find((item) => item.textContent === label);
  check(option, "Missing map option: " + label); return option.querySelector<HTMLInputElement>("input")!;
}

function rowNumbers() {
  return [...document.querySelectorAll<HTMLButtonElement>("tbody tr td:nth-child(2) button")].map((item) => Number(item.textContent));
}
function slider(edge: string) {
  const found = document.querySelector<HTMLInputElement>(`input[aria-label="${metric} 区间${edge}"]`);
  check(found, `Missing slider: ${edge}`); return found;
}
async function change(input: HTMLInputElement, value: number) {
  let next = value;
  if (input.type === "range" && input.dataset.extentMin != null && input.dataset.extentMax != null) {
    const min = Number(input.dataset.extentMin), max = Number(input.dataset.extentMax), steps = Number(input.max);
    next = max === min ? 0 : Math.round((value - min) / (max - min) * steps);
  }
  input.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(input, String(next));
  input.dispatchEvent(new Event("input", { bubbles: true }));
  input.dispatchEvent(new PointerEvent("pointerup", { bubbles: true }));
  await settle();
}

async function verifyRouting() {
  const groups = () => [...document.querySelectorAll<HTMLButtonElement>(".corridor-group-button")];
  const back = () => document.querySelector<HTMLButtonElement>('button[aria-label="返回走廊列表"]')!;
  if (!groupedFixture) {
    check(groups().length === 1, "Expected one corridor for the paging and filtering fixture");
    groups()[0].click(); await settle();
  }
  if (crossingFixture) {
    check(rowNumbers()[0] === 2, "New routing table did not sort by crossing count");
    button("输入次数").click(); await settle();
    const upper = document.querySelector<HTMLInputElement>('.ranking-numeric-range label:nth-child(2) input')!;
    check(upper.step === "1", "Crossing count needs an integer input");
    await change(upper, 1); button("应用区间").click(); await settle();
    check(displayed.ids.length === 40, "One-crossing upper bound was not inclusive");
    await change(document.querySelector<HTMLInputElement>('.ranking-numeric-range label:nth-child(2) input')!, 0);
    button("应用区间").click(); await settle();
    check(displayed.ids.length === 20 && displayed.ids.every(id => routes.find(r => r.id === id)?.existing_line_crossing_count === 0), "Zero-crossing filter retained crossings");
    button("关闭", document.querySelector(".ranking-range-detail")!).click();
    button("文件").click(); await settle(); button("另存当前实验…").click(); await settle();
    button("保存实验").click(); await settle();
    check(saved, "Crossing filter was not saved");
    check(saved.retained_ids.length === 20 && Object.values(saved.ranking_scopes ?? {})[0]?.display_sort?.key === "existing_line_crossing_count", "Crossing filter snapshot lost its order");
    const csv = exportFilterResult(saved, "csv");
    check(csv.includes("既有线路交叉次数") && csv.trim().split("\r\n").length === 61, "Crossing CSV was incomplete");
    restore(saved); await settle(); await settle();
    check(displayed.ids.join() === saved.retained_ids.join(), "Reloading changed the zero-crossing filter");
    return;
  }
  if (groupedFixture) {
    check(corridorView, "Corridor overview was not published");
    check(groups().length >= 2 && corridorView.bands.length === groups().length, "Saved routes lost their corridor overview");
    check(displayed.ids.length === routes.length && document.querySelector<HTMLInputElement>('input[aria-label="全选线路"]')!.checked, "Overview starts with every route selected");
    const kInput = document.querySelector<HTMLInputElement>('input[aria-label="全局曲折系数上限"]')!;
    await change(kInput, 1.5);
    check(displayed.ids.length === 6 && displayed.ids.includes("route-6"), "Global K did not use a closed upper bound");
    await change(document.querySelector<HTMLInputElement>('input[aria-label="全局曲折系数滑条"]')!, 2000);
    check(displayed.ids.length === 11, "Global slider did not restore hidden routes");
    const checkAll = document.querySelector<HTMLInputElement>('input[aria-label="全选线路"]')!;
    check(checkAll.checked && !checkAll.indeterminate, "All eligible routes should count as selected");
    checkAll.click(); await settle();
    check(displayed.ids.length === 0, "Select all could not hide the routes below the K limit");
    checkAll.click(); await settle();
    check(displayed.ids.length === 11, "Select all bypassed the global K limit");
    button("文件").click(); await settle(); button("另存当前实验…").click(); await settle();
    button("保存实验").click(); await settle();
    check(saved && saved.scope.max_tortuosity === 2 && saved.candidates.length === 60 && saved.retained_ids.length === 11,
      "Global K snapshot lost hidden candidates or the upper bound");
    restore(saved); await settle(); await settle();
    check(displayed.ids.length === 11, "Restoring a global K filter lost the retained routes");
    button("重置", document.querySelector(".routing-k-limit")!).click(); await settle();
    check(displayed.ids.length === routes.length, "Reset lost routes");
    const index = 1, band = corridorView.bands[index];
    const showGroup = document.querySelector<HTMLInputElement>('input[aria-label="显示走廊 2"]')!;
    check(showGroup && !showGroup.closest("button"), "A corridor checkbox must be a separate interactive control");
    showGroup.click(); await settle();
    check(!corridorView?.focusedGroupId && displayed.ids.length === routes.length - band.routes.length, "A corridor checkbox must change visibility without entering its group");
    showGroup.click(); await settle();
    check(displayed.ids.length === routes.length, "A corridor checkbox must restore all group members");
    groups()[index].click(); await settle();
    check(corridorView?.focusedGroupId === band.id && corridorView.bands.length === 1, "Wrong corridor selected");
    check(rowNumbers().length === band.routes.length && !!back(), "Corridor rows do not match its mapped members");
    check(displayed.ids.length === band.routes.length && band.routes.every(route => displayed.ids.includes(route.id)), "A focused corridor must hide checked routes outside it");
    check(!document.querySelector(".corridor-count-toggle"), "Corridor title count must stay plain text");
    const title = document.querySelector(".routing-results-head h2")!;
    const selectAll = document.querySelector<HTMLInputElement>('input[aria-label="全选线路"]')!;
    const topTen = mapCheckbox("只看前十");
    check(selectAll.checked && !topTen.checked, "Focused corridor starts in select-all");
    topTen.click(); await settle();
    check(topTen.checked && !selectAll.checked && displayed.ids.length === band.routes.length, "Top ten stays exclusive when a corridor has at most ten routes");
    const beforeTitle = displayed.ids.join();
    title.click(); await settle();
    check(displayed.ids.join() === beforeTitle && topTen.checked && !selectAll.checked, "Clicking the title count must not change map display");
    selectAll.click(); await settle();
    check(selectAll.checked && !topTen.checked && displayed.ids.length === band.routes.length, "Select-all restores the retained corridor routes");
    document.querySelector<HTMLInputElement>('input[aria-label="全选线路"]')!.click(); await settle();
    check(displayed.ids.length === 0, "The focused list must hide all of its routes");
    back().click(); await settle();
    check(groups().length >= 2 && !corridorView?.focusedGroupId, "Back did not restore the overview");
    check(displayed.ids.length === routes.length - band.routes.length, "A focused change must preserve checked routes in the other corridors");
    return;
  }
  check(displayed.ids.length === 60 && rowNumbers().length === 50, "Paging truncated the map");
  check(!document.querySelector(".corridor-count-toggle"), "Corridor title count must stay plain text");
  const title = document.querySelector(".routing-results-head h2")!;
  const selectAllMode = document.querySelector<HTMLInputElement>('input[aria-label="全选线路"]')!;
  const topTen = mapCheckbox("只看前十");
  check(selectAllMode.checked && !topTen.checked, "A large corridor starts in select-all");
  topTen.click(); await settle();
  check(topTen.checked && !selectAllMode.checked && displayed.ids.length === 10, "Top ten limits a corridor independently of paging");
  title.click(); await settle();
  check(topTen.checked && !selectAllMode.checked && displayed.ids.length === 10, "Clicking the title count must not cancel top ten");
  header(metric).click(); await settle();
  check(displayed.ids.length === 10 && displayed.ids[0] === "route-1", "Top ten follows the current sort");
  header(metric).click(); await settle();
  check(displayed.ids.includes("route-60") && !displayed.ids.includes("route-1"), "Descending sort refreshes the visible top ten");
  button("清空筛选").click(); await settle();
  selectAllMode.click(); await settle();
  check(selectAllMode.checked && !topTen.checked && displayed.ids.length === 60, "Select-all restores every retained corridor route");
  header("最小建筑净距（m）").click(); await settle();
  button("输入米数").click(); await settle();
  await change(document.querySelectorAll<HTMLInputElement>(".ranking-numeric-range input")[0], 80);
  button("应用区间").click(); await settle();
  check(displayed.ids.length === 0 && !selectAllMode.checked, "Zero retained routes leave select-all unchecked");
  topTen.click(); await settle();
  check(topTen.checked && !selectAllMode.checked && displayed.ids.length === 0, "Top ten stays exclusive with zero retained routes");
  if (document.querySelector(".ranking-range-detail")) button("关闭", document.querySelector(".ranking-range-detail")!).click();
  button("清空筛选").click(); await settle();
  selectAllMode.click(); await settle();
  header("最小建筑净距（m）").click(); await settle();
  button("输入米数").click(); await settle();
  await change(document.querySelectorAll<HTMLInputElement>(".ranking-numeric-range input")[1], 5.25);
  button("应用区间").click(); await settle();
  const few = displayed.ids.length;
  check(few > 0 && few < 10, "Need fewer than ten retained routes for the exclusive-mode check");
  topTen.click(); await settle();
  check(topTen.checked && !selectAllMode.checked && displayed.ids.length === few, "Top ten stays exclusive when fewer than ten routes remain");
  selectAllMode.click(); await settle();
  check(!topTen.checked && displayed.ids.length === few, "Select-all stays exclusive when fewer than ten routes remain");
  if (document.querySelector(".ranking-range-detail")) button("关闭", document.querySelector(".ranking-range-detail")!).click();
  button("清空筛选").click(); await settle();
  check(displayed.ids.length === 60, "Clearing corridor display checks restored the full retained set");
  header("最小建筑净距（m）").click(); await settle();
  button("输入米数").click(); await settle();
  const bounds = () => [...document.querySelectorAll<HTMLInputElement>(".ranking-numeric-range input")];
  await change(bounds()[0], 20.25);
  button("应用区间").click(); await settle();
  check(displayed.ids.length === 39 && displayed.ids[0] === "route-21", "Decimal lower bound or missing clearance changed the retained set");
  await change(bounds()[1], 20.25);
  button("应用区间").click(); await settle();
  check(displayed.ids.join() === "route-21", "Inclusive clearance bounds must compare full precision");
  button("关闭", document.querySelector(".ranking-range-detail")!).click();
  button("清空筛选").click(); await settle();
  header(metric).click(); await settle(); header(metric).click(); await settle();
  check(rowNumbers()[0] === 60, "Descending route sort or stable numbering failed");
  button("清空筛选").click(); await settle();
  button("下一页").click(); await settle();
  check(rowNumbers()[0] === 51 && displayed.ids.length === 60, "Page two changed scope");
  button("上一页").click(); button("文件").click(); await settle();
  check(!button("另存当前实验…").disabled, "Unfiltered workspace must support saving");
  header(metric).click(); await settle(); mapCheckbox("只看前十").click(); await settle();
  await change(slider("上界"), 55.1);
  check(displayed.ids.length === 10 && !button("另存当前实验…").disabled, "Map and file scopes were mixed");
  button("另存当前实验…").click(); await settle();
  await change(slider("上界"), 3.1); button("保存实验").click(); await settle();
  check(saved, "Filtered snapshot was not saved");
  check(saved.candidates.length === 60 && saved.retained_ids.length === 55, "Filtered snapshot changed after capture");
  check(exportFilterResult(saved, "csv").trim().split("\r\n").length === 61 && JSON.parse(exportFilterResult(saved, "json")).routes.length === 55, "Export lost retained routes");
  restore(saved); await settle(); await settle();
  check(displayed.ids.length === 55, "Reopened snapshot lost the retained routes");
  await change(slider("上界"), 60);
  check(displayed.ids.length === 60, "Reopened upper bound could not be released at the end");
  button("清空筛选").click(); await settle();
  check(displayed.ids.length === 60, "Clearing restored filters lost the full archive");
  const selectAll = document.querySelector<HTMLInputElement>('input[aria-label="全选线路"]')!;
  check(selectAll.checked, "Route list starts fully selected");
  selectAll.click(); await settle();
  check(!selectAll.checked && displayed.ids.length === 0, "Clearing select-all hides every route");
  document.querySelector<HTMLInputElement>('input[aria-label="显示线路 1"]')!.click(); await settle();
  check(displayed.ids.join() === "route-1", "A checked route is the only one displayed");
  selectAll.click(); await settle();
  check(selectAll.checked && displayed.ids.length === 60, "Select-all shows every route again");

  loadFilteredPortfolio(); await settle();
  check(groups().length >= 2 && !rowNumbers().length, "The overview must show corridor cards");
  const first = corridorView!.bands[0], inGroup = first.routes.length;
  groups()[0].click(); await settle();
  check(corridorView?.focusedGroupId === first.id && rowNumbers().length === inGroup, "Focused table has unrelated routes");
  header(metric).click(); await settle();
  const bound = slider("上界");
  const low = Number(bound.dataset.extentMin), high = Number(bound.dataset.extentMax);
  await change(bound, (low + high) / 2);
  const kept = displayed.ids.length;
  check(kept > 0 && kept < inGroup, "Corridor range did not narrow its own rows");
  check(document.querySelector<HTMLInputElement>("tr.ranking-filtered td:first-child input")?.disabled,
    "The comparison checkbox for a filtered corridor route must be disabled");
  button("另存当前实验…").click(); await settle(); button("保存实验").click(); await settle();
  check(saved?.scope.corridor_id === first.id && saved.candidates.length === 30 && saved.retained_ids.length === 30 - inGroup + kept,
    "Saving from a corridor lost candidates or applied its rule to the whole archive");
  back().click(); await settle(); groups()[1].click(); await settle();
  check(!document.querySelector(".ranking-column.is-ranked"), "Another corridor inherited the first corridor's filters");
  back().click(); await settle(); groups()[0].click(); await settle();
  check(displayed.ids.length === kept, "Returning to a corridor lost its filter");
  button("撤销上一轮").click(); await settle(); check(displayed.ids.length === inGroup, "Undo did not restore this corridor");
  replaceResult(); await settle(); check(groups().length >= 2 && !button("另存当前实验…").disabled, "New result retained the previous detail view");
  const legacy = { ...saved!, candidates: routes.map((route, i) => ({ ...routingCandidateRecord(route, i + 1), id: route.id, original_number: i + 1 })),
    retained_ids: routes.slice(0, 3).map(route => route.id).reverse(), scope: { display_mode: "filtered" }, context: { frame: caseFrame, task: { scene_name: "fixture" } },
    ranking_scopes: undefined, display_sort: { key: "bend_sum_rad", direction: "descending" as const },
    stages: [{ key: "bend_sum_rad", direction: "ascending" as const, lower: 0, upper: 12, retained_count: 3 }] };
  restore(legacy); await settle();
  groups()[0].click(); await settle();
  check([...displayed.ids].sort().join() === "route-1,route-2,route-3" && rowNumbers().slice(0, 3).join() === "3,2,1",
    "The archived turn bounds must select three map routes and restore descending table order");
  check(![...document.querySelectorAll("th")].some(cell => cell.textContent?.includes("转角总和")), "Archived turn column is visible");
  button("清除旧转角条件").click(); await settle();
  check(displayed.ids.length === 60 && rowNumbers()[0] === 1, "Clearing the archived turn condition did not restore the original order");

  loadFilteredPortfolio(0); await settle();
  const message = document.querySelector(".routing-results")!.textContent!;
  check(!rowNumbers().length && message.includes("20 m"), "Empty results must show the configured building clearance");
  check(!message.includes("查看原始帕累托解") && !message.includes("切换显示"), "Empty results reference an unavailable view");
}

async function run() {
  await settle();
  if (compareFixture) {
    const lines = () => [...document.querySelectorAll(".compare-panel polyline")].map(line => line.getAttribute("points"));
    const before = lines();
    check(before.length === 2, "The original routing comparison is shown");
    setCompareFrozen(true); await settle();
    check(JSON.stringify(lines()) === JSON.stringify(before), "Routing comparison changed while frozen");
    check(document.querySelector(".compare-panel")?.textContent?.includes("暂显示修改前的对比结果"), "Routing freeze message is missing");
    setCompareFrozen(false); await settle();
    check(!document.querySelector(".compare-panel")?.textContent?.includes("暂显示修改前的对比结果"), "Routing comparison remains frozen");
    check(JSON.stringify(lines()) !== JSON.stringify(before), "Routing comparison did not use the new evaluation");
    document.body.dataset.result = "PASS";
    return;
  }
  if (site) {
    setCompareFrozen(true); await settle();
    check([...document.querySelectorAll<HTMLInputElement>('.site-results tbody input[type="checkbox"]')].every(input => input.disabled),
      "A pending workspace freezes every site comparison checkbox");
    setCompareFrozen(false); await settle();
  }
  if (layoutFixture) {
    const panel = document.querySelector<HTMLElement>(".routing-results")!;
    const rect = () => panel.getBoundingClientRect();
    let step = 0;
    const atRight = () => check(Math.abs(rect().right - root.getBoundingClientRect().right) < 2,
      `Result panel lost its right edge at check ${++step}: ${rect().right} vs ${root.getBoundingClientRect().right}`);
    const enter = async () => {
      document.querySelector<HTMLButtonElement>(".corridor-group-button")!.click();
      await settle(); atRight();
    };
    const back = async () => {
      panel.querySelector<HTMLButtonElement>('[aria-label="返回走廊列表"]')!.click();
      await settle(); atRight();
    };
    const resize = async (dx: number) => {
      const handle = panel.querySelector<HTMLButtonElement>(".panel-resize")!;
      // Synthetic pointer events have no native capture; geometry still runs through the real hook.
      handle.setPointerCapture = () => {};
      handle.releasePointerCapture = () => {};
      const start = { clientX: rect().left + 4, clientY: rect().bottom - 4 };
      const event = (type: string, x: number) => handle.dispatchEvent(new PointerEvent(type,
        { bubbles: true, pointerId: 1, isPrimary: true, button: 0, clientX: x, clientY: start.clientY }));
      event("pointerdown", start.clientX); await settle();
      event("pointermove", start.clientX + dx); await settle();
      event("pointerup", start.clientX + dx); await settle(); atRight();
    };
    atRight();
    check(Math.abs(rect().width - 560) < 2 && Math.abs(rect().height - 600) < 2,
      `Overview must open at 560 by 600: ${rect().width}x${rect().height}`);
    const cards = [...panel.querySelectorAll<HTMLElement>(".corridor-group-card")];
    check(cards.length >= 2 && cards.every((card) => Math.abs(card.getBoundingClientRect().width - cards[0].getBoundingClientRect().width) < 2),
      "Corridor cards must share one width");
    const stable = rect();
    const sameBox = (label: string) => {
      const now = rect();
      check(Math.abs(now.width - stable.width) < 2 && Math.abs(now.height - stable.height) < 2
        && Math.abs(now.left - stable.left) < 2 && Math.abs(now.top - stable.top) < 2,
        `${label} changed the result window: ${JSON.stringify(now.toJSON())}`);
    };
    const kInput = panel.querySelector<HTMLInputElement>('input[aria-label="全局曲折系数上限"]')!;
    const setK = async (value: string) => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(kInput, value);
      kInput.dispatchEvent(new Event("input", { bubbles: true }));
      kInput.dispatchEvent(new Event("change", { bubbles: true }));
      await settle();
    };
    await setK("2");
    sameBox("Partial K filter");
    const slider = panel.querySelector<HTMLInputElement>('input[aria-label="全局曲折系数滑条"]')!;
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(slider, "1500");
    slider.dispatchEvent(new Event("input", { bubbles: true }));
    slider.dispatchEvent(new Event("change", { bubbles: true }));
    await settle();
    sameBox("Dragging the K slider");
    await setK("1");
    check(panel.textContent?.includes("没有保留线路") && panel.textContent?.includes("取消曲折系数限制"),
      "Zero retained routes must keep the empty K notice");
    const empty = panel.querySelector<HTMLElement>(".routing-k-empty")!;
    check(empty.getBoundingClientRect().width <= rect().width + 1, "Empty K notice overflowed the result window");
    sameBox("Zero retained K filter");
    panel.querySelector<HTMLButtonElement>(".routing-k-empty button")!.click();
    await settle();
    sameBox("Cancelling the K limit");
    await setK("1.5");
    sameBox("Typed K after restore");
    panel.querySelector<HTMLButtonElement>(".routing-k-limit button")!.click();
    await settle();
    sameBox("Resetting the K limit");
    await resize(-35);
    const resized = rect();
    await setK("2");
    check(Math.abs(rect().width - resized.width) < 2 && Math.abs(rect().height - resized.height) < 2
      && Math.abs(rect().left - resized.left) < 2 && Math.abs(rect().top - resized.top) < 2,
      "Filtering after a manual resize changed the result window");
    panel.querySelector<HTMLButtonElement>(".routing-k-limit button")!.click();
    await settle();
    const overviewWidth = rect().width;
    await enter();
    check(Math.abs(rect().width - 400) < 2, "First corridor detail must open at 400 CSS pixels");
    const title = panel.querySelector("h2")!;
    check(title.scrollWidth <= title.clientWidth + 1, "Detail title is clipped");
    const body = panel.querySelector(".routing-results-body")!;
    check(body.scrollWidth <= body.clientWidth + 1, "Table columns overflow the result body");
    const summary = panel.querySelector(".routing-inspection-text");
    check(!summary, "An unselected result unexpectedly opened a detail card");
    await resize(-55);
    const detailWidth = rect().width;
    check(Math.abs(detailWidth - 455) < 2, "Detail resize did not apply");
    await back();
    check(Math.abs(rect().width - overviewWidth) < 2, "Overview size was replaced by detail size");
    await enter();
    check(Math.abs(rect().width - detailWidth) < 2, "Detail size was not restored");
    await back();
    const beforeClose = rect();
    panel.querySelector<HTMLButtonElement>('[aria-label="关闭选线结果"]')!.click();
    await settle();
    check(getComputedStyle(panel).display === "none", "Closing the result window must hide it");
    document.querySelector<HTMLButtonElement>('[aria-label="重新打开选线结果"]')!.click();
    await settle();
    check(Math.abs(rect().width - beforeClose.width) < 2 && Math.abs(rect().height - beforeClose.height) < 2
      && Math.abs(rect().left - beforeClose.left) < 2 && Math.abs(rect().top - beforeClose.top) < 2,
      "Reopening the result window lost the previous size or position");
    const desired = rect();
    root.style.width = "480px";
    root.style.height = "420px";
    window.dispatchEvent(new Event("resize"));
    await settle();
    check(rect().width <= 480 + 1 && rect().height <= 420 + 1, "A smaller workspace must clamp the displayed result window");
    root.style.width = "100vw";
    root.style.height = "100vh";
    window.dispatchEvent(new Event("resize"));
    await settle();
    check(Math.abs(rect().width - desired.width) < 2 && Math.abs(rect().height - desired.height) < 2,
      "Restoring the workspace must recover the user result-window size");
    window.dispatchEvent(new Event("blur"));
    document.dispatchEvent(new Event("visibilitychange"));
    window.dispatchEvent(new Event("focus"));
    await settle();
    check(Math.abs(rect().width - desired.width) < 2 && Math.abs(rect().height - desired.height) < 2
      && Math.abs(rect().left - desired.left) < 2 && Math.abs(rect().top - desired.top) < 2,
      "Tab blur or focus changed the result window");
    root.style.width = "1200px";
    window.dispatchEvent(new Event("resize"));
    await settle(); atRight();
    await enter(); await back();
    document.body.dataset.result = "PASS";
    return;
  }
  if (!site) {
    await verifyRouting();
    document.body.dataset.result = "PASS";
    return;
  }
  check(displayed.ids.length === 60, "All retained candidates must be displayed, across pages");
  check(!document.querySelector(".ranking-opacity-control"), "Opacity control remains");
  button("文件").click(); await settle();
  const fileGroup = document.querySelector(".filter-file-group")!;
  check(fileGroup.children.length === 3 && fileGroup.firstElementChild === button("另存当前实验…"), "File actions must share one save and export group");
  check(!button("另存当前实验…").disabled && !button("导出 CSV").disabled && !button("导出 PNG").disabled, "Loaded results should enable save and export before filtering");
  check(!document.querySelector(".filter-case-actions"), "Save panel still occupies the result area");
  header(metric).click(); await settle();
  check(!button("另存当前实验…").disabled, "Sorting alone disabled workspace saving");
  check(document.querySelector(".ranking-stage")?.textContent?.includes("不限–不限"), "Sorting froze the current minimum and maximum");
  await change(slider("下界"), 1.5);
  check(displayed.ids.length === 59, "Raising the lower thumb did not drop the minimum candidate");
  await change(slider("下界"), 1);
  check(displayed.ids.length === 60, "Returning the lower thumb to the end did not restore every candidate");
  await change(slider("上界"), 59.5);
  check(displayed.ids.length === 59, "Lowering the upper thumb did not drop the maximum candidate");
  await change(slider("上界"), 60);
  check(displayed.ids.length === 60, "Returning the upper thumb to the end did not restore every candidate");
  mapCheckbox("只看前十").click(); await settle();
  check(displayed.ids.length === 10, "Top-ten map mode does not limit retained items");
  await change(slider("上界"), 55.1);
  const beforeSwitch = slider("上界").value;
  setPanelActive(false); await settle();
  check(!document.querySelector(".ranking-range-detail"), "Inactive workspace left a histogram portal on screen");
  check(getComputedStyle(document.querySelector(".site-results,.routing-results")!).display === "none", "Inactive result panel remained visible");
  setPanelActive(true); await settle();
  check(slider("上界").value === beforeSwitch && displayed.ids.length === 10 && document.querySelectorAll(".ranking-stage").length === 1,
    "Switching problem type lost filtering or map settings");
  button("导出 PNG").click(); await settle();
  const pngDialog = document.querySelector(".scene-export-dialog")!;
  check(pngDialog.textContent?.includes("筛选保留的 55 个站址"), "PNG wrongly limited by top-ten map display");
  check(pngDialog.querySelector<HTMLInputElement>('input:not([type])')?.value === defaultExportFilename("测试", site ? "site" : "routing"), "PNG naming differs from full export");
  check(pngDialog.textContent?.includes("第 1 层"), "Site PNG must offer Pareto layer selection");
  button("取消", pngDialog).click(); await settle();
  check(!button("另存当前实验…").disabled, "Range filtering did not enable save");
  button("另存当前实验…").click(); await settle();
  const name = document.querySelector<HTMLInputElement>('.scene-build-dialog input')!.value;
  const baseName = site ? siteExperimentName("测试", 10, 20) : routingExperimentName("测试", { lng: 120, lat: 27 }, { lng: 121, lat: 28 });
  check(name === baseName, "Default name differs from full save naming");
  await change(slider("上界"), 3.1);
  button("保存实验").click(); await settle();
  check(saved !== null && saved.retained_ids.length === 55, "Save must include all pages, ignoring top ten and later edits");
  check(exportFilterResult(saved!, "csv").trim().split("\r\n").length === 61, "CSV lost retained rows");
  const doc = JSON.parse(exportFilterResult(saved!, "json"));
  check((site ? doc.solutions : doc.routes).length === 55 && doc.filter_snapshot.candidates.length === 60, "JSON must keep domain format and complete filter trace");
  if (site) {
    check(doc.coordinate_context.scene_id === "fixture" && doc.coordinate_context.frame.crs === siteGrid.crs,
      "Filtered export must use the snapshot's solution coordinate context");
    const context = solutionContext("fixture", siteGrid);
    const kept = saved!.retained_ids.map((id) => poses.find((pose) => pose.id === id)!);
    const full = JSON.parse(exportSolutionsJson(context, 10, 20, kept, saved!.captured_at));
    const csv = parseCsv(exportFilterResult(saved!, "csv"));
    const status = csv[0].indexOf("筛选状态");
    check(status >= 0 && csv.slice(1).filter(row => row[status] === "保留").length === 55 && csv.slice(1).filter(row => row[status] === "筛除").length === 5,
      "CSV selection labels differ from the captured filter");
    check(JSON.stringify(doc.solutions) === JSON.stringify(full.solutions) && doc.coordinate_context.frame_id === siteGrid.frame_id, "Filtered JSON lost the captured coordinate frame");
  }
  check(retainedFilterData(saved!).map((item) => item.id).join() === saved!.retained_ids.join(), "PNG geometry selection must use all retained IDs in order");
  mapCheckbox("全部方案").click(); await settle();
  check(displayed.ids.length === 60 && !mapCheckbox("只看前十").checked, "All mode failed or map options are not exclusive");
  mapCheckbox("全部方案").click(); await settle();
  check(displayed.ids.length === 3, "Unchecked options must return to retained items");
  button("清空").click(); await settle();
  if (document.querySelector(".ranking-range-detail")) button("关闭", document.querySelector(".ranking-range-detail")!).click();
  await settle();
  header(metric).click(); await settle();
  const metricCells = [...document.querySelectorAll(".ranking-results-table thead tr:last-child th")].slice(2);
  check(metricCells.every((cell) => cell.getBoundingClientRect().width >= 70), "Metric columns collapsed under the opacity header");
  const recordStyle = getComputedStyle(button("修改", document.querySelector(".ranking-stage")!));
  check((recordStyle.backgroundColor.match(/\d+/g) ?? []).slice(0, 3).every((value) => Number(value) < 100), "Record button still has a white background in dark mode");
  check(!document.querySelector(".ranking-range-detail"), "Detail should wait for slider interaction");
  const before = slider("上界").getBoundingClientRect();
  await change(slider("上界"), 3.1);
  check(displayed.ids.join() === "route-1,route-2,route-3", "Filtered rows filled the retained top ten");

  const after = slider("上界").getBoundingClientRect();
  check(Math.abs(before.top - after.top) < 1 && Math.abs(before.left - after.left) < 1, `Opening detail moved the slider: ${before.left},${before.top} to ${after.left},${after.top}`);
  check(document.querySelectorAll(".ranking-bin").length === 16, "Full histogram is missing");
  check(getComputedStyle(document.querySelector(".ranking-range-detail")!).visibility === "visible", "Expanded histogram is mounted but invisible");
  check(document.querySelector(".ranking-range-detail")?.textContent?.includes("本轮保留 3 个"), "Expanded count is stale");
  header(metric).click(); await settle();
  header(metric).click(); await settle();
  check(document.querySelector(".ranking-stage")?.textContent?.includes("载入顺序"), "Load-order label is missing");
  check(displayed.ids.join() === "route-1,route-2,route-3", "Load order cleared the filter or kept descending order");
  await change(slider("上界"), 2.1);
  check(document.querySelectorAll("tbody tr.ranking-filtered").length > 0, "Excluded rows must stay gray in the table");
  const siteCompareBox = (number: number) => document.querySelector<HTMLInputElement>(`[aria-label="对比方案 ${number}"]`)!;
  if (site) {
    check(siteCompareBox(60).disabled && !siteCompareBox(1).disabled, "Only a retained site can be added to comparison");
    check(siteCompareBox(59).checked && !siteCompareBox(59).disabled, "An existing comparison can still be removed");
  }
  check(displayed.ids.join() === "route-1,route-2", "Map did not refresh when only retained membership changed");
  await change(slider("上界"), 2.5);
  await change(slider("下界"), 2.4);
  check(displayed.ids.length === 0, "Zero retained routes must not fall back to ten");
  await change(slider("下界"), 1);
  await change(slider("上界"), 60);
  check(displayed.ids.length === 60, "Widening an empty range did not restore every candidate");
  await change(slider("上界"), 2.5);
  await change(slider("下界"), 2.4);
  check(displayed.ids.length === 0, "The empty range did not return after tightening again");
  const frame = { localToLngLat: ({ x, y }: { x: number; y: number }) => ({ lng: x, lat: y }) } as SiteFrame;
  const mapState = { active: true, start: null, end: null, regions: [], draft: [], routes: routes.filter((route) => displayed.ids.includes(route.id)),
    selectedId: "route-60", compared: ["route-59"], towerRadius: 1, towerRouteIds: displayed.ids } as unknown as RoutingMapState;
  check(routingFeatures(frame, mapState).features.length === 0, "Excluded routes or towers were reinserted by selection");
  if (site) {
    const footprints = BuildingFootprint.layer(poses, { widthM: 10, heightM: 20 }, 59, ["route-59"], new Set(displayed.ids));
    check(footprints.length === 0, "Excluded site footprints were reinserted by selection or recommendations");
  }
  button("清空").click(); await settle();
  header(metric).click(); await settle();
  header(secondMetric).click(); await settle();
  if (site) check(!siteCompareBox(60).disabled, "Clearing the filter restores comparison access outside the top ten");
  if (site) check(siteCompareBox(58).disabled, "An infeasible site cannot enter comparison after clearing filters");
  let records = document.querySelectorAll(".ranking-stage");
  check(records.length === 2, "Sort actions were not recorded");
  button("下移", records[0]).click(); await settle();
  records = document.querySelectorAll(".ranking-stage");
  check(records[0].textContent?.includes(secondMetric) && records[1].textContent?.includes(metric), "Record move did not reorder stages");
  check(!document.querySelector("thead [draggable=true]"), "Column dragging is still enabled");
  button("修改", records[1]).click(); await settle();
  check(document.querySelector(".ranking-range-detail")?.textContent?.includes(metric), "Modify did not open matching range detail");
  button("关闭", document.querySelector(".ranking-range-detail")!).click(); await settle();
  check(!document.querySelector(".ranking-range-detail"), "Close failed");
  button("撤销上一轮").click(); await settle();
  check(document.querySelectorAll(".ranking-stage").length === 1, "Undo round failed");
  button("移除", document.querySelector(".ranking-stage")!).click(); await settle();
  check(document.querySelectorAll(".ranking-stage").length === 0, "Remove failed");
  check(button("撤销上一轮").disabled && button("清空").disabled, "Empty recorder controls should remain visible and disabled");
  header(metric).click(); await settle();
  await change(slider("上界"), 3.1);
  header(secondMetric).click(); await settle();
  records = document.querySelectorAll(".ranking-stage");
  button("修改", records[0]).click(); await settle();
  button("移除", records[1]).click(); await settle();
  check(slider("上界").dataset.extentMax === "60", "Removing another round shrank this round's input range to its retained values");
  button("修改", document.querySelector(".ranking-stage")!).click(); await settle();
  button("另存当前实验…").click(); await settle();
  button("保存实验").click(); await settle();
  const snapshot = saved!;
  check(snapshot.retained_ids.length === 3 && snapshot.candidates.length === 60 && snapshot.stages.length === 1, "Snapshot must preserve excluded candidates and rounds");
  restore(snapshot); await settle(); await settle();
  check(displayed.ids.join() === snapshot.retained_ids.join(), "Reopening did not restore retained order");
  check(document.querySelectorAll(".ranking-stage").length === 1, "Reopening lost records");
  mapCheckbox("只看前十").click(); await settle();
  check(displayed.ids.length === 3, "Top ten must not fill with excluded candidates");
  mapCheckbox("全部方案").click(); await settle();
  check(displayed.ids.length === 60 && document.querySelectorAll("tbody tr.ranking-filtered").length > 0, "All map mode must preserve gray table rows");
  mapCheckbox("全部方案").click(); await settle();
  button("清空").click(); await settle();
  check(displayed.ids.length === 60, "Clearing restored filters lost the candidate snapshot");
  check(!button("另存当前实验…").disabled, "Clearing filters must leave the full result available to save");
  const historyHost = document.createElement("div");
  root.append(historyHost);
  const historyRoot = createRoot(historyHost);
  let imported = "";
  const cases: ExperimentRecord[] = [
    { id: "alpha", artifacts: [], name: "Alpha 筛选版", modified_at: "2026-11-22T10:30:00", algorithm: "workspace_snapshot", summary: { n_feasible: 3 } },
    { id: "beta", artifacts: [], name: "Beta", modified_at: "2026-11-21T10:30:00", algorithm: "workspace_snapshot", summary: { n_feasible: 13 } },
    { id: "zero", artifacts: [], name: "Zero", modified_at: "2026-10-22T10:30:00", algorithm: "workspace_snapshot", summary: { n_feasible: 0 } },
  ];
  historyRoot.render(<HistoryPanel experiments={cases} loading={false} error="" pendingDeleteId={null} onClose={noop}
    onImport={(id) => { imported = id; }} onAskDelete={noop} onConfirmDelete={noop} onCancelDelete={noop} />);
  await settle();
  const drawer = historyHost.querySelector(".history-drawer")!;
  check(Number(getComputedStyle(drawer).zIndex) > floatingPanelZIndex(["agent", "gis", "compare", "favorites", "scheme"], "scheme"),
    "The case drawer must stay above floating scheme details");
  const search = () => historyHost.querySelector<HTMLInputElement>('input[aria-label="搜索案例"]')!;
  const names = () => [...historyHost.querySelectorAll(".history-row strong")].map((item) => item.textContent);
  async function searchFor(value: string) {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(search(), value);
    search().dispatchEvent(new Event("input", { bubbles: true })); await settle();
  }
  async function searchBy(value: string) {
    const field = historyHost.querySelector("select")!;
    field.value = value; field.dispatchEvent(new Event("change", { bubbles: true })); await settle();
    check(search().value === "", "Changing search field should clear the previous query");
  }
  await searchFor("alpha"); check(names().join() === "Alpha 筛选版", "Case name search failed");
  button("导入", historyHost).click(); check(imported === "alpha", "Searching changed the import target");
  await searchBy("date"); await searchFor("2026-11"); check(names().length === 2, "Month search failed");
  await searchFor("2026-11-22"); check(names().join() === "Alpha 筛选版", "Date search failed");
  await searchBy("feasible"); await searchFor("3"); check(names().join() === "Alpha 筛选版", "Feasible count should match exactly, not also 13");
  await searchFor("0"); check(names().join() === "Zero", "Zero feasible count search failed");
  await searchFor("9"); check(names().length === 0 && historyHost.textContent?.includes("没有匹配的案例"), "No-match hint missing");
  button("清空搜索", historyHost).click(); await settle(); check(names().length === 3, "Clearing search lost cases");
  historyRoot.unmount(); historyHost.remove();
  document.body.dataset.result = "PASS";
}
run().catch((error) => { document.body.dataset.result = `FAIL: ${error.message}`; });
