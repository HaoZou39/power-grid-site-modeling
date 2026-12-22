import assert from "node:assert/strict";
import maplibre from "maplibre-gl";
import { validateStyleMin } from "@maplibre/maplibre-gl-style-spec";
import { existsSync, readFileSync } from "node:fs";
import { RoutingEdit, commitExistingLine, workerAlgorithmDefaults, defaultCpuThreads, deviceChoices, nextExistingLineId, routingRunCheck } from "../../.tmp-routing/routing/routing_edit.js";
import { investmentText, buildingClearanceText, lineCrossingText, showLineCrossings, routeRankingValue, dropRouteReview, finiteEntries, formatFinite, horizontalTortuosity, nextRoutingSort, parseRoutingResult, protectDisplayedRoutes, rememberRouteReviews, retainedRoutingChoices, routingCandidateRecord, routingEndpointNotice, routingFilterCaseBlocked, routingFlowMatchingNotice, routingGeometryPending, routingMetricValue, routingOrdinarySaveStatus, routingRouteNumbers, routingSaveNeedsReevaluation, routingViewScope, routingViolationLines, routingViolationSummary, violationHighlight, ROUTING_REEVALUATE_STATUS, ROUTING_SAVE_STATUS, routeTortuosity, sortRoutingSolutions, visibleSpanColumns } from "../../.tmp-routing/routing/routing_result.js";
import { addTower, deleteTower, moveTower, setTowerType, restoreInitialGeometry, towerIdentities } from "../../.tmp-routing/routing/routing_manual_edit.js";
import { ROUTING_CORRIDOR_COLOR, routingFeatures, syncRoutingLayer } from "../../.tmp-routing/routing/routing_layer.js";
import { activateSiteFrame, siteFrame, siteFrameFromInfo } from "../../.tmp-routing/map/site_frame.js";
import { SolutionGeneration } from "../../.tmp-routing/map/solution_generation.js";
import { overlayEditedRoutes, readRoutingExperiment } from "../../.tmp-routing/routing/routing_experiment.js";
import { routingCsv, routingJson } from "../../.tmp-routing/routing/routing_export.js";
import { markConstraintReview, refreshConstraintStatus, reportGeometryId, routeGeometryKey, withPareto } from "../../.tmp-routing/routing/routing_review.js";
import { routingEvaluation } from "../../.tmp-routing/routing/routing_evaluation.js";
import { exportFilterResult } from "../../.tmp-routing/results/filter_export.js";
import { routingToolbarCommands } from "../../.tmp-routing/routing/routing_toolbar.js";
import { routingEscapeAction, routingRectangle, routingRegionKind, routingSketchPending, routingStroke } from "../../.tmp-routing/routing/routing_interaction.js";
import { validateRoutingPolygon } from "../../.tmp-routing/routing/routing_polygon.js";
import { routingCompareAxes, routingCompareColor, routingComparison } from "../../.tmp-routing/routing/routing_compare.js";
import { nearestRoutingSpan, routingHoverText, routingPointAt, towerEngineeringDetails, towerReadings, worstTowerRelief } from "../../.tmp-routing/routing/routing_hover.js";
import { proposedRoutingEdit, routingJobFeedback, routingSearchState } from "../../.tmp-routing/agent/routing_search.js";
import { routingAttachment, routingContext, routingMessages } from "../../.tmp-routing/agent/routing_context.js";
import { defaultRoutingPreference, readRoutingPreference, writeRoutingPreference } from "../../.tmp-routing/agent/routing_preference.js";
import { toolbarCommands } from "../../.tmp-routing/map/toolbar_commands.js";
import { DEFAULT_ROUTING_MODE, FILTERED_EMPTY_MESSAGE, HISTORICAL_FILTER_MESSAGE, LEGACY_PORTFOLIO_MESSAGE, ROUTING_MODES, parseRoutingPortfolio, readRoutingPortfolio, routingModeContent, routingFileRoutes, routingBatchReviewRoutes } from "../../.tmp-routing/routing/routing_portfolio.js";
import { corridorMapRouteIds, groupRoutingCorridors, readCorridorSnapshot } from "../../.tmp-routing/routing/corridor_groups.js";
import { ROUTING_JOB_INTERRUPTED, clearRoutingRecovery, missingRoutingJob, rememberCompletedRouting, rememberRoutingJob, rememberRoutingWorkspace, routingExperimentKey, routingExperimentMatches, routingJobKey, routingWorkspaceToResume } from "../../.tmp-routing/routing/routing_recovery.js";

const defaults = JSON.parse(readFileSync(new URL("../../../config/default_config.json", import.meta.url), "utf8"));
const reviewed = (id, tower, length, feasible = true) => ({ id, number: 1, is_feasible: feasible, is_pareto: true,
  objectives: { tower_investment_wan: tower, tower_count: tower, length_3d_m: length, bend_sum_rad: 0, crossing_3d_m: 0 },
  points: [{ x: 0, y: 0, z: 0, role: "start" }, { x: 1, y: 0, z: 0, role: "end" }],
  violations: {}, spans: [], turns_deg: [], tower_slopes_deg: [] });
assert.deepEqual(withPareto([reviewed("a", 1, 10), reviewed("b", 2, 10), reviewed("c", 1, 11, false)]).map((route) => route.is_pareto), [true, false, false]);
assert.equal(withPareto([{ ...reviewed("a", 1, 10), manual_edit_pending_evaluation: true }, reviewed("b", 0, 1)]).every((route) => !route.is_pareto), true);
assert.equal(routeGeometryKey(reviewed("a", 1, 10)).includes("start"), true);
const corridorRoute = (id, y, towerX) => ({ id, points: [{ x: 0, y: 0 }, { x: towerX, y }, { x: 100, y: 0 }] });
const corridorRoutes = [corridorRoute("a", 4, 45), corridorRoute("b", 5, 60), corridorRoute("c", 120, 50)];
const corridors = groupRoutingCorridors(corridorRoutes, { ...defaults.routing_result, corridor_similarity_m: 20 });
assert.deepEqual(corridors.groups.map((group) => group.member_route_ids), [["a", "b"], ["c"]]);
assert.equal(readCorridorSnapshot({ version: 1, groups: [] }, corridorRoutes), null);
assert.deepEqual(groupRoutingCorridors(corridorRoutes, defaults.routing_result).groups.flatMap((group) => group.member_route_ids).sort(), ["a", "b", "c"]);
assert.equal(corridors.groups.length, 2);
assert.deepEqual(corridorMapRouteIds(corridors.groups, ["a", "b", "c"], "b", []), ["b", "c"]);
assert.deepEqual(corridorMapRouteIds(corridors.groups, ["a", "c"], "b", ["a"]), ["a", "c"]);
assert.deepEqual(corridorMapRouteIds(corridors.groups, ["a", "b", "c"], "b", ["c"], corridors.groups[0].id), ["a", "b"]);
assert.deepEqual(corridorMapRouteIds(corridors.groups, ["c"], "b", ["a"]), ["c"]);
assert.deepEqual(readCorridorSnapshot(corridors, corridorRoutes)?.groups, corridors.groups);
assert.equal(readCorridorSnapshot(corridors, corridorRoutes.slice(1)), null);
assert.equal(readCorridorSnapshot({ ...corridors, version: 1 }, corridorRoutes), null);
const cappedCorridors = groupRoutingCorridors(corridorRoutes, { ...defaults.routing_result, corridor_max_groups: 1, corridor_similarity_m: 1 });
assert.equal(cappedCorridors.groups.length, 1);
assert.ok(cappedCorridors.groups[0].max_member_distance_m > 1);
const manyCorridors = Array.from({ length: 12 }, (_, index) => corridorRoute(`route-${index}`, index * 40, 50));
assert.equal(groupRoutingCorridors(manyCorridors, { ...defaults.routing_result, corridor_similarity_m: 1 }).groups.length, 6);
const robustRoutes = [
  { id: "base", points: [{ x: 0, y: 0 }, { x: 6000, y: 0 }, { x: 12000, y: 0 }] },
  { id: "local-detour", points: [{ x: 0, y: 0 }, { x: 5600, y: 0 }, { x: 6000, y: 140 }, { x: 6400, y: 0 }, { x: 12000, y: 0 }] },
  { id: "different", points: [{ x: 0, y: 0 }, { x: 6000, y: 500 }, { x: 12000, y: 0 }] },
];
assert.deepEqual(groupRoutingCorridors(robustRoutes, defaults.routing_result).groups.map((group) => group.member_route_ids),
  [["base", "local-detour"], ["different"]], "a short local detour does not split the same overall corridor");
const largeCorridorSet = Array.from({ length: 1200 }, (_, index) => corridorRoute(`large-${index}`, index % 3, 50));
assert.equal(groupRoutingCorridors(largeCorridorSet, defaults.routing_result).groups.length, 1,
  "large equivalent inputs do not build a quadratic member-pair array");
const largeCorridor = Array.from({ length: 400 }, (_, index) => ({ ...corridorRoutes[0], id: `long-${index}` }));
const largeGroup = groupRoutingCorridors(largeCorridor, defaults.routing_result).groups;
assert.equal(largeGroup.length, 1);
assert.equal(largeGroup[0].member_route_ids.length, largeCorridor.length);
assert.equal(largeGroup[0].max_member_distance_m, 0);
const defaultMechanisms = defaults.routing.pilot.enabled_mechanisms;
assert.equal(routingEndpointNotice({ stop_reason: "generation_limit" }), "");
const checkpointMiss = "前段在本次搜索预算内未找到合规线路。";
assert.equal(routingEndpointNotice({execution_details: {checkpoint: {no_route_message: checkpointMiss}}}), checkpointMiss);
assert.match(routingEndpointNotice({ stop_reason: "endpoint_unreachable", unreachable_endpoints: ["end"] }), /^终点/);
assert.match(routingEndpointNotice({ stop_reason: "endpoint_unreachable", unreachable_endpoints: ["end", "start"] }), /^起点和终点/);
assert.equal(routingFlowMatchingNotice({}), "");
assert.match(routingFlowMatchingNotice({ execution_details: { flow_matching: { mode: "auto", reason: "cluster_conflict", stats: { fm_zone_candidates: 3, fm_zone_qualified: 0 } } } }), /生成 3 条，0 条通过整线复核/);
for (const [reason, text] of [["cluster_conflict", "局部绕开楼群"], ["no_cluster_conflict", "未遇到"], ["no_supported_cluster_window", "未找到"]]) {
  assert.ok(routingFlowMatchingNotice({ execution_details: { flow_matching: { mode: "auto", reason } } }).includes(text));
}
for (const [reason, text] of [
  ["manual", "手动开启"], ["length_threshold_met", "达到长度阈值"], ["below_length_threshold", "端点距离低于 FM 阈值"],
  ["cuda_required_for_auto", "自动模式需要 CUDA"], ["imagery_unavailable", "场景影像不可用"],
]) {
  assert.ok(routingFlowMatchingNotice({ execution_details: { flow_matching: { mode: "auto", reason } } }).includes(text));
}
assert.equal(routingFlowMatchingNotice({ execution_details: { flow_matching: { mode: "auto", reason: "endpoint_unreachable" } } }), "");
const info = { crs: "EPSG:32651", transform: [1, 0, 221000, 0, -1, 3046000], width: 32, height: 32 };
const frame = siteFrameFromInfo(info);
const { checkpoint_min_line_distance_m: checkpointDistance, ...constraintFields } = defaults.routing_constraints;
const schema = { "x-checkpoint-min-line-distance-m": checkpointDistance,
  properties: { ...Object.fromEntries(Object.entries({ ...constraintFields, ...defaults.routing_tower_pricing }).map(([key, value]) => [key, { default: value }])),
  algorithm: { default: defaults.routing, "x-quick-generations": defaults.routing_quick_generations } } };
let edit = new RoutingEdit().defaults(schema);
const {applyProfile, profileUpdate, currentTerrain, terrainMethodChanged, sceneIcingPeriod, sceneVoltage, DEFAULT_ROUTING_VOLTAGE, DEFAULT_ICING_PERIOD} = await import("../../.tmp-routing/routing/routing_engineering.js");
assert.equal(DEFAULT_ROUTING_VOLTAGE, 110);
assert.equal(DEFAULT_ICING_PERIOD, 30);
assert.equal(sceneIcingPeriod(50), 50);
assert.equal(sceneIcingPeriod(null), 30);
assert.equal(sceneIcingPeriod(undefined), 30);
assert.equal(sceneIcingPeriod(20), 30);
assert.equal(sceneVoltage(220), 220);
assert.equal(sceneVoltage(110), 110);
assert.equal(sceneVoltage(null), 110);
assert.equal(sceneVoltage(undefined), 110);
assert.equal(sceneVoltage(330), 110);
const sceneProfile = {flat_straight_wan:65, flat_turn_wan:110, mountain_straight_wan:45, mountain_turn_wan:65, steel_pipe_wan:90, parallel_line_clearance_m:10, highrise_clearance_m:10};
const voltageEdit = applyProfile(edit, 110, 50, sceneProfile);
assert.deepEqual(profileUpdate(voltageEdit), {voltage_kv:110, icing_return_period_years:50, profile:sceneProfile});
assert.throws(() => profileUpdate(edit), /电压/);
assert.throws(() => profileUpdate(voltageEdit.copy({icingPeriod:null})), /覆冰重现期/);
assert.throws(() => profileUpdate(voltageEdit.copy({highriseClearance:""})), /非负有限/);
assert.equal(edit.voltage, null);
assert.equal(edit.contextualQLearningEnabled, true);
const withoutContextual = edit.toggleMechanism("ctx_ql", false);
assert.equal(withoutContextual.contextualQLearningEnabled, false);
assert.equal(withoutContextual.resetAlgorithm().contextualQLearningEnabled, true);
const quick = edit.useGenerationPreset("quick");
assert.deepEqual(quick.algorithm, { ...edit.algorithm, max_generations: defaults.routing_quick_generations });
assert.equal(quick.generationLimit, defaults.routing_quick_generations);
assert.deepEqual(quick.useGenerationPreset("refinement").algorithm, edit.algorithm);
const oldBudget = edit.copy({ algorithm: { ...edit.algorithm, max_generations: 19 } }).defaults(schema);
assert.equal(oldBudget.generationLimit, 19);
assert.equal(oldBudget.useGenerationPreset("refinement").generationLimit, defaults.routing.max_generations);
for (const [key, value] of Object.entries(constraintFields)) assert.equal(edit.values[key], String(value));
assert.equal(edit.checkpointMinLineDistanceM, checkpointDistance);
assert.equal(edit.defaults({...schema, "x-checkpoint-min-line-distance-m": checkpointDistance + 1}).checkpointMinLineDistanceM, checkpointDistance + 1);
assert.equal(edit.copy({ values: { ...edit.values, max_span_m: "325" } }).defaults(schema).values.max_span_m, "325");
assert.throws(() => edit.task("test", "run", frame));
edit = edit.picked("start", { x: 4, y: 8 }, frame).picked("end", { x: 28, y: 8 }, frame);
assert.ok(Math.abs(edit.localPoint("start", frame).x - 4) < .001);
edit = edit.copy({ values: { ...edit.values, max_span_m: "30", tower_radius_m: ".4", max_turn_deg: "90" }, regions: [
  { kind: "no_tower", points: [{ x: 10, y: 10 }, { x: 15, y: 10 }, { x: 15, y: 15 }] },
  { kind: "no_cross", points: [{ x: 20, y: 20 }, { x: 25, y: 20 }, { x: 25, y: 25 }] },
] });
const routeOp = { kind: "run_routing" };
const searchState = routingSearchState(edit, frame, false, null);
assert.equal(proposedRoutingEdit([routeOp], edit, searchState, frame), edit);
const changedPoint = frame.localToLngLat({x: 8, y: 11});
const nextEdit = proposedRoutingEdit([{...routeOp, start: changedPoint}], edit, searchState, frame);
const originalTask = edit.searchTask("test", "same", frame);
assert.deepEqual(nextEdit.searchTask("test", "same", frame), { ...originalTask, start: changedPoint });
assert.deepEqual(routingSearchState(edit, frame, false, null), searchState);
assert.throws(() => proposedRoutingEdit([{...routeOp, start: changedPoint}], edit, {...searchState, endpoints_locked: true}, frame), /绑定/);
assert.throws(() => proposedRoutingEdit([{...routeOp, start: {lng: 2, lat: 2}}], edit, searchState, frame), /场景内/);
assert.throws(() => proposedRoutingEdit([{...routeOp, start: searchState.end}], edit, searchState, frame), /重合/);
assert.throws(() => proposedRoutingEdit([routeOp], edit, {...searchState, blocked_reason: "楼群待确认"}, frame), /楼群待确认/);
assert.throws(() => proposedRoutingEdit([routeOp, routeOp], edit, searchState, frame), /单独/);
const finishedJob = { job_id: "mine", status: "succeeded", result: {data: {experiment_id: "new"}} };
const feedback = {jobId: "mine", job: finishedJob, resultRead: "ready", loadedExperimentId: "new", resultSummary: {n_feasible: 3}, candidateCount: 2, error: ""};
assert.match(routingJobFeedback(feedback).text, /已加载 2 条/);
assert.equal(routingJobFeedback({...feedback, loadedExperimentId: "old"}).terminal, false);
assert.equal(routingJobFeedback({...feedback, job: {...finishedJob, job_id: "old"}}).terminal, false);
assert.match(routingJobFeedback({...feedback,candidateCount: 0}).text, /没有可展示/);
assert.match(routingJobFeedback({...feedback,resultSummary:{n_feasible:0},candidateCount: 0}).text, /没有找到可行线路/);
assert.match(routingJobFeedback({...feedback, candidateCount: 0, resultSummary: {stop_reason:"engineering_disconnected"}}).text, /全场景.*提前结束/);
for (const [reason, notice] of [["tower_cut", "两侧可立塔区域"], ["start_span", "第一档"],
    ["end_span", "最后一档"], ["span_barrier", "禁跨区"]]) {
  const resultSummary = {stop_reason:"engineering_disconnected",
    execution_details:{initialization_recovery:{feasibility_check:{reason}}}};
  const response = routingJobFeedback({...feedback, candidateCount:0, resultSummary});
  assert.ok(response.text.includes(notice));
  assert.match(response.text, /全场景.*提前结束/);
  for (const [segment, label] of [["prefix", "起点到卡口入口塔"], ["suffix", "卡口出口塔到终点"]]) {
    const data = {...resultSummary, execution_details: {...resultSummary.execution_details, checkpoint: {disconnected_segment:segment}}};
    const blocked = routingJobFeedback({...feedback, candidateCount:0, resultSummary:data}).text;
    assert.ok(blocked.includes(label) && blocked.includes(notice));
    assert.doesNotMatch(blocked, /尚不能判断/);
  }
  const observed = {...resultSummary, stop_reason:"generation_limit", three_mode_status:"complete", n_feasible:0};
  assert.doesNotMatch(routingJobFeedback({...feedback,candidateCount:0,resultSummary:observed}).text, /已确认无法连通/);
}
assert.match(routingJobFeedback({...feedback, resultSummary: {three_mode_status:"complete", min_display_k:1.85, search_preferred_k:1.5}}).text, /1.850/);
assert.match(routingJobFeedback({...feedback, candidateCount: 0, resultSummary: {three_mode_status:"complete", three_mode_counts:{qualified:0}, n_feasible:1, building_clearance_filter_m:10}}).text, /建筑净距/);
assert.match(routingJobFeedback({...feedback,portfolioError:"文件异常"}).text, /文件异常/);
assert.match(routingJobFeedback({...feedback,resultRead:"failed",error:"产物丢失"}).text, /产物丢失/);
assert.match(routingJobFeedback({...feedback,job:{...finishedJob,status:"cancelled"}}).text, /已取消/);
assert.match(routingJobFeedback({...feedback,job:{...finishedJob,status:"failed",error:{message:"设备异常"}}}).text, /设备异常/);
const task = edit.task("test", "run", frame);
assert.equal(task.no_tower_zones.length, 1);
assert.equal(task.no_cross_zones.length, 1);
assert.deepEqual(task.no_tower_zones[0], [[10, 10], [15, 10], [15, 15]]);
assert.deepEqual(task.no_cross_zones[0], [[20, 20], [25, 20], [25, 25]]);
assert.deepEqual(task.algorithm, defaults.routing);
const savedCpuTask = { ...task, algorithm: { ...task.algorithm, devices: ["cpu"] } };
const savedCpuEdit = RoutingEdit.fromTask(savedCpuTask).defaults(schema);
assert.deepEqual(savedCpuEdit.task("test", "cpu-replay", frame).algorithm, savedCpuTask.algorithm);
assert.deepEqual(savedCpuEdit.resetAlgorithm().algorithm.devices, defaults.routing.devices);
const typed = edit.copy({ algorithm: { ...edit.algorithm, mutation_scale: "0.25", seed: "42" } });
assert.equal(typed.task("test", "run", frame).algorithm.mutation_scale, .25);
assert.equal(typed.task("test", "run", frame).algorithm.seed, 42);
const execution = edit.copy({ algorithm: { ...edit.algorithm, evolution_backend: "tensor", devices: "cuda:0, cuda:1" } }).task("test", "run", frame);
assert.equal(execution.algorithm.evolution_backend, "tensor");
assert.deepEqual(execution.algorithm.devices, ["cuda:0", "cuda:1"]);
const referenceEdit = edit.algorithmParameter("search_strategy", "pilot_reference");
assert.equal(referenceEdit.algorithm.evolution_backend, "numpy");
assert.equal(referenceEdit.algorithm.evaluation_backend, "compiled_cpu");
assert.deepEqual(referenceEdit.algorithm.devices, ["cpu"]);
assert.deepEqual(referenceEdit.values, edit.values);
assert.deepEqual(referenceEdit.regions, edit.regions);
assert.equal(referenceEdit.task("test", "cpu", frame).algorithm.search_strategy, "pilot_reference");
const tensorPilot = referenceEdit.algorithmParameter("evolution_backend", "tensor").algorithmParameter("devices", "cuda:0, cuda:1");
assert.equal(tensorPilot.algorithm.evaluation_backend, "tensor");
const flowDefaults = defaults.routing.flow_matching;
assert.equal(tensorPilot.flowMatchingParameters.mode, "off");
assert.equal(tensorPilot.tensorPilot, true);
const retired = tensorPilot.toggleMechanism("cd_rl", true);
const activeSearch = retired.searchTask("test", "new-search", frame);
assert.equal(activeSearch.algorithm.flow_matching.mode, "auto");
assert.equal(retired.algorithmParameter("seed", 999).searchTask("test", "default-seed", frame).algorithm.seed, retired.algorithmDefaults.seed);
assert.equal(retired.algorithmParameter("seed", 999).task("test", "saved-seed", frame).algorithm.seed, 999);
assert.equal(activeSearch.algorithm.pilot.enabled_mechanisms.includes("cd_rl"), false);
assert.equal(retired.task("test", "history", frame).algorithm.pilot.enabled_mechanisms.includes("cd_rl"), true);
assert.equal(retired.toggleMechanism("cd_ql", true).searchTask("test", "new-search", frame).algorithm.pilot.enabled_mechanisms.includes("cd_ql"), false);
assert.equal(referenceEdit.searchTask("test", "cpu-reference", frame).algorithm.flow_matching.mode, "off");
const threshold = flowDefaults.min_length_m + 1;
const automaticFlow = tensorPilot.flowMatchingParameter("mode", "auto").flowMatchingParameter("min_length_m", String(threshold));
const automaticTask = automaticFlow.task("test", "auto-fm", frame);
assert.deepEqual(automaticTask.algorithm.flow_matching, { ...flowDefaults, mode: "auto", min_length_m: threshold });
assert.deepEqual(RoutingEdit.fromTask(automaticTask).defaults(schema).task("test", "auto-fm", frame), automaticTask);
assert.equal(automaticFlow.algorithmParameter("devices", "cpu").flowMatchingParameters.mode, "auto");
for (const [key, value] of [["search_strategy", "standard"], ["evolution_backend", "numpy"], ["evaluation_backend", "compiled_cpu"]]) {
  const incompatible = automaticFlow.algorithmParameter(key, value);
  assert.equal(incompatible.tensorPilot, false);
  assert.deepEqual(incompatible.task("test", "fm-off", frame).algorithm.flow_matching, {
    ...flowDefaults, mode: "off", min_length_m: threshold,
  });
}
assert.deepEqual(automaticFlow.resetAlgorithm().flowMatchingParameters, flowDefaults);
const incompleteFlow = automaticFlow.flowMatchingParameter("min_length_m", "");
assert.throws(() => incompleteFlow.task("test", "fm-invalid", frame), /阈值.*正数/);
assert.deepEqual(incompleteFlow.flowMatchingParameter("mode", "on").task("test", "fm-on", frame).algorithm.flow_matching, {
  ...flowDefaults, mode: "on",
});
const tensorTask = tensorPilot.task("test", "gpu", frame);
assert.deepEqual(tensorTask.algorithm.devices, ["cuda:0", "cuda:1"]);
assert.equal(RoutingEdit.fromTask(tensorTask).algorithm.evolution_backend, "tensor");
const backToCpu = tensorPilot.algorithmParameter("evaluation_backend", "compiled_cpu");
assert.equal(backToCpu.algorithm.evolution_backend, "numpy");
assert.deepEqual(backToCpu.algorithm.devices, ["cpu"]);
assert.equal(task.algorithm.cpu_threads, defaults.routing.cpu_threads);
const savedThreads = edit.copy({ algorithm: { ...edit.algorithm, cpu_threads: 8, devices: ["cuda:0", "cuda:1"] } });
assert.equal(savedThreads.task("test", "threads", frame).algorithm.cpu_threads, 8);
assert.deepEqual(savedThreads.task("test", "threads", frame).algorithm.devices, ["cuda:0", "cuda:1"]);
assert.throws(() => edit.copy({ algorithm: { ...edit.algorithm, cpu_threads: "0" } }).task("test", "threads", frame), /CPU计算线程数/);
const savedCase = RoutingEdit.fromTask({ ...task, algorithm: { ...task.algorithm } });
const terrainPrefs = {relief_factor: 1.5, valley_strength: "enhanced"};
const valleyRun = {...task, terrain_classification_mode:"dem_semantic_fusion", terrain_options:terrainPrefs};
const valleyEdit = RoutingEdit.fromTask(valleyRun).defaults(schema);
assert.deepEqual(valleyEdit.terrainOptions, terrainPrefs);
const sceneTerrain = {mountain_slope_deg:15, terrain_options:{relief_factor:1, valley_strength:"standard", method:"slope_support"}};
const upgradedEdit = currentTerrain(valleyEdit, sceneTerrain);
assert.deepEqual(upgradedEdit.terrainOptions, {...terrainPrefs,method:"slope_support"});
assert.equal(upgradedEdit.values.mountain_slope_deg,valleyEdit.values.mountain_slope_deg);
assert.equal(terrainMethodChanged(terrainPrefs,upgradedEdit.terrainOptions),true);
assert.equal(terrainMethodChanged(terrainPrefs,valleyEdit.terrainOptions),false);
assert.equal(currentTerrain(upgradedEdit,sceneTerrain),upgradedEdit);
assert.throws(()=>RoutingEdit.fromTask({...valleyRun,terrain_options:{...terrainPrefs,method:"unknown"}}), /地形/);
assert.deepEqual(valleyEdit.searchTask("test","rerun",frame).terrain_options,terrainPrefs);
assert.throws(()=>RoutingEdit.fromTask({...valleyRun, terrain_options:{...terrainPrefs,valley_strength:"invalid"}}), /地形/);
assert.equal(savedCase.terrainOptions, null);
assert.equal(task.water_setback_m, defaults.routing_constraints.water_setback_m);
const {parallel_line_clearance_m, parallel_line_angle_deg, ...legacyLineTask} = task;
const restoredLines = RoutingEdit.fromTask(legacyLineTask).defaults(schema);
assert.equal(restoredLines.values.parallel_line_angle_deg, String(defaults.routing_constraints.parallel_line_angle_deg));
assert.equal(restoredLines.values.parallel_line_clearance_m, String(defaults.routing_constraints.parallel_line_clearance_m));
for (const [key, bad] of [["parallel_line_clearance_m", "-1"], ["parallel_line_angle_deg", "91"]]) {
  assert.throws(() => edit.copy({ values: { ...edit.values, [key]: bad } }).task("test", "invalid", frame), /并行/);
}
const parallelTask = edit.copy({ values: { ...edit.values, parallel_line_clearance_m: "0", parallel_line_angle_deg: "45" } }).task("test", "parallel", frame);
assert.equal(parallelTask.parallel_line_clearance_m, 0);
assert.equal(parallelTask.parallel_line_angle_deg, 45);
const {water_setback_m: _previousSetback, ...legacyWaterTask} = task;
assert.equal(RoutingEdit.fromTask(legacyWaterTask).defaults(schema).values.water_setback_m, String(defaults.routing_constraints.water_setback_m));
assert.equal(RoutingEdit.fromTask({...task, water_setback_m: 0}).defaults(schema).task("test", "no-buffer", frame).water_setback_m, 0);
assert.throws(() => edit.copy({values: {...edit.values, water_setback_m: "-1"}}).task("test", "invalid", frame), /水体/);
delete savedCase.algorithm.cpu_threads;
savedCase.algorithm.devices = ["cuda:3"];
const reopened = savedCase.defaults(schema);
assert.equal(reopened.algorithm.cpu_threads, defaults.routing.cpu_threads);
assert.deepEqual(reopened.algorithm.devices, ["cuda:3"]);
const inventory = { logical_cpus: 160, available_cpus: 8, cpu_quota: 8, cuda: true, gpus: [
  { index: 0, name: "NVIDIA RTX 4090", total_memory_mib: 24564 },
  { index: 1, name: "NVIDIA RTX 4090", total_memory_mib: 24564 }] };
assert.equal(defaultCpuThreads(16, 8), 8);
assert.equal(defaultCpuThreads(16, 160), 16);
const choices = deviceChoices(inventory, true, ["cpu"]);
assert.equal(choices[0].label, "CPU（160逻辑核心）");
assert.deepEqual(choices.map((choice) => choice.value), ["cpu", "cuda:0", "cuda:1", "cuda:0,cuda:1"]);
assert.equal(choices[1].label, "GPU 0 — NVIDIA RTX 4090");
assert.deepEqual(deviceChoices(inventory, false, ["cuda:3"]).map((choice) => choice.value), ["cpu", "cuda:3"]);
assert.equal(deviceChoices({ ...inventory, cuda: false, gpus: [] }, true, ["cpu"]).length, 1);
assert.equal(routingRunCheck({ ...edit.algorithm, cpu_threads: 16, devices: ["cpu"] }, inventory), "CPU计算线程数须为 1 到 8 的整数。");
assert.match(routingRunCheck({ ...edit.algorithm, cpu_threads: 4, devices: ["cuda:3"], evolution_backend: "tensor", evaluation_backend: "tensor" }, inventory), /cuda:3/);
assert.equal(routingRunCheck({ ...edit.algorithm, cpu_threads: 4, devices: ["cuda:0", "cuda:1"], evolution_backend: "tensor", evaluation_backend: "tensor" }, inventory), null);
assert.match(routingRunCheck({ ...edit.algorithm, cpu_threads: 4, devices: ["cuda:0"], evolution_backend: "numpy", evaluation_backend: "compiled_cpu" }, inventory), /只能使用 CPU/);
const lookahead = tensorPilot.toggleMechanism("cd_rl", true);
assert.equal(RoutingEdit.fromTask(lookahead.task("test", "lookahead", frame)).lookaheadEnabled, true);
assert.equal(lookahead.algorithmParameter("evolution_backend", "numpy").lookaheadEnabled, false);
assert.equal(lookahead.toggleMechanism("cd_rl", false).lookaheadEnabled, false);
assert.equal(tensorPilot.lookaheadEnabled, false);
const qLearning = lookahead.toggleMechanism("cd_ql", true);
assert.equal(qLearning.lookaheadEnabled, false);
assert.equal(RoutingEdit.fromTask(qLearning.task("test", "ql", frame)).qLearningEnabled, true);
assert.equal(qLearning.toggleMechanism("cd_rl", true).qLearningEnabled, false);
assert.equal(edit.searchTask("test", "default-contextual", frame).algorithm.pilot.enabled_mechanisms.includes("ctx_ql"), true);
assert.equal(tensorPilot.contextualQLearningEnabled, false);
const contextual = qLearning.toggleMechanism("ctx_ql", true);
assert.equal(contextual.qLearningEnabled, false);
assert.equal(contextual.contextualQLearningEnabled, true);
assert.equal(contextual.toggleMechanism("cd_rl", true).contextualQLearningEnabled, false);
assert.equal(contextual.algorithmParameter("evolution_backend", "numpy").contextualQLearningEnabled, false);
assert.equal(contextual.algorithmParameter("evaluation_backend", "compiled_cpu").contextualQLearningEnabled, false);
assert.equal(contextual.algorithmParameter("search_strategy", "standard").contextualQLearningEnabled, false);
assert.equal(contextual.resetAlgorithm().contextualQLearningEnabled, true);
const contextualTask = contextual.task("test", "contextual", frame);
const disabledContextualTask = contextual.toggleMechanism("ctx_ql", false).searchTask("test", "disabled-contextual", frame);
assert.equal(disabledContextualTask.algorithm.pilot.enabled_mechanisms.includes("ctx_ql"), false);
assert.equal(RoutingEdit.fromTask(disabledContextualTask).defaults(schema).contextualQLearningEnabled, false);
assert.deepEqual(RoutingEdit.fromTask(contextualTask).task("test", "contextual", frame), contextualTask);
assert.equal(qLearning.algorithmParameter("evolution_backend", "numpy").qLearningEnabled, false);
assert.equal(qLearning.resetAlgorithm().qLearningEnabled, false);
const rrtEdit = referenceEdit.toggleRrt(true);
assert.equal(rrtEdit.rrtEnabled, true);
const cpuMechanisms = defaultMechanisms.filter((item) => item !== "ctx_ql");
assert.deepEqual(rrtEdit.task("test", "rrt", frame).algorithm.pilot.enabled_mechanisms, cpuMechanisms);
assert.equal(RoutingEdit.fromTask(rrtEdit.task("test", "rrt", frame)).rrtEnabled, true);
const standardEdit = rrtEdit.algorithmParameter("search_strategy", "standard");
assert.equal(standardEdit.rrtEnabled, false);
assert.equal(referenceEdit.rrtEnabled, true);
const boundedEdit = rrtEdit.pilotParameter("initialization_mode", "bounded");
assert.equal(boundedEdit.task("test", "bounded", frame).algorithm.pilot.initialization_mode, "bounded");
assert.equal(RoutingEdit.fromTask(boundedEdit.task("test", "bounded", frame)).pilotParameters.initialization_mode, "bounded");
assert.equal(boundedEdit.algorithmParameter("search_strategy", "standard").pilotParameters.initialization_mode, "legacy");
assert.equal(referenceEdit.pilotParameters.initialization_mode, defaults.routing.pilot.initialization_mode);
assert.equal(boundedEdit.pilotParameter("rrt_goal_bias", .95).task("test", "calibration", frame).algorithm.pilot.rrt_goal_bias, .95);
const legacy = { ...task, algorithm: { algorithm_name: "routing_nsga2", seed: 42 } };
assert.equal(RoutingEdit.fromTask(legacy).defaults(schema).task("test", "again", frame).algorithm.seed, 42);
assert.equal(RoutingEdit.fromTask(legacy).defaults(schema).algorithm.evolution_backend, defaults.routing.evolution_backend);
assert.equal(RoutingEdit.fromTask(legacy).defaults(schema).task("test", "again", frame).algorithm.flow_matching.mode, flowDefaults.mode);
assert.throws(() => edit.copy({ algorithm: { ...edit.algorithm, seed: "" } }).task("test", "run", frame), /随机种子/);
assert.deepEqual(RoutingEdit.fromTask(task).task("test", "run", frame), task);
assert.equal(task.existing_line_crossing_buffer_m, defaults.routing.existing_line_crossing_buffer_m);
assert.deepEqual(task.existing_power_lines, []);
const openLine = commitExistingLine([{ x: 1, y: 1 }, { x: 1, y: 1 }, { x: 8, y: 4 }], frame);
assert.deepEqual(openLine, [{ x: 1, y: 1 }, { x: 8, y: 4 }]);
assert.throws(() => commitExistingLine([{ x: 1, y: 1 }], frame), /两个不同/);
assert.throws(() => commitExistingLine([{ x: 1, y: 1 }, { x: -1, y: 1 }], frame), /场景范围/);
const drawn = edit.copy({ existingLineBuffer: "0", existingLines: [
  { id: nextExistingLineId([]), points: openLine },
  { id: "existing-line-002", points: [{ x: 10, y: 2 }, { x: 12, y: 6 }, { x: 18, y: 6 }] },
] });
const savedLines = drawn.task("test", "lines", frame);
assert.equal(savedLines.existing_power_lines.length, 2);
assert.equal(savedLines.existing_line_crossing_buffer_m, 0);
assert.deepEqual(RoutingEdit.fromTask(savedLines).existingLines.map((line) => line.id), ["existing-line-001", "existing-line-002"]);
assert.deepEqual(RoutingEdit.fromTask({ ...savedLines, existing_power_lines: [
  ...savedLines.existing_power_lines, { id: "favorite-route:historic", points: [[1, 1], [2, 2]] }, { id: "favorite-route:missing" },
] }).existingLines.map((line) => line.id), ["existing-line-001", "existing-line-002"], "historical favorites load from the persistent store, not manual edit state");
const previousTask = { ...task };
delete previousTask.existing_power_lines;
delete previousTask.existing_line_crossing_buffer_m;
assert.deepEqual(RoutingEdit.fromTask(previousTask).existingLines, []);
assert.equal(RoutingEdit.fromTask(previousTask).defaults(schema).existingLineBuffer, String(defaults.routing.existing_line_crossing_buffer_m));
assert.throws(() => edit.copy({ existingLineBuffer: "-1" }).task("test", "run", frame), /不能小于零/);
const smallBudget = edit.copy({ algorithm: { ...edit.algorithm, popsize: "48", max_generations: "16" } });
assert.equal(smallBudget.generationLimit, 16);
assert.equal(smallBudget.copy({ algorithm: { ...smallBudget.algorithm, max_generations: "17" } }).generationLimit, 17);
assert.equal(smallBudget.copy({ algorithm: { ...smallBudget.algorithm, max_generations: "" } }).generationLimit, null);
const restored = smallBudget.resetAlgorithm();
assert.deepEqual(restored.algorithm, defaults.routing);
assert.deepEqual(restored.start, smallBudget.start);
assert.deepEqual(restored.end, smallBudget.end);
assert.deepEqual(restored.values, smallBudget.values);
assert.deepEqual(restored.regions, smallBudget.regions);
assert.equal(smallBudget.algorithm.max_generations, "16");
assert.throws(() => edit.connection("end", edit.start).task("test", "run", frame), /重合/);
assert.throws(() => edit.picked("start", { x: -1, y: 8 }, frame));
const crossingRing = [{ x: 0, y: 0 }, { x: 20, y: 20 }, { x: 0, y: 20 }, { x: 20, y: 0 }];
const lineRing = [{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 20, y: 0 }];
const validConcave = [{ x: 0, y: 0 }, { x: 20, y: 0 }, { x: 20, y: 20 }, { x: 10, y: 10 }, { x: 0, y: 20 }];
assert.doesNotThrow(() => validateRoutingPolygon([...validConcave, validConcave[0]]));
assert.throws(() => validateRoutingPolygon(crossingRing), /边界不能重叠或交叉/);
assert.throws(() => validateRoutingPolygon(lineRing), /面积|重叠/);
assert.throws(() => routingStroke(crossingRing), /边界不能重叠或交叉/);
assert.throws(() => edit.copy({ regions: [...edit.regions, { kind: "no_cross", points: crossingRing }] }).task("test", "run", frame), /禁跨越区域 3 无效/);
assert.throws(() => edit.copy({ regions: [{ kind: "no_tower", points: lineRing }] }).task("test", "run", frame), /禁落塔区域 1 无效/);

const solution = { id: "route-1", is_feasible: true, is_pareto: true, violations: {},
  objectives: { tower_investment_wan: 1, tower_count: 1, length_3d_m: 30, bend_sum_rad: .4, crossing_3d_m: 2 },
  points: [{ x: 4, y: 8, z: 0, role: "start" }, { x: 16, y: 12, z: 1, role: "tower" }, { x: 28, y: 8, z: 0, role: "end" }],
  spans: [], turns_deg: [], tower_slopes_deg: [] };
const bundle = { schema_version: 1, problem_type: "routing", scene_name: "test", frame: info, routes: [solution] };
const unsortedRoutes = [solution,
  { ...solution, id: "route-2", objectives: { tower_investment_wan: 2, tower_count: 2, length_3d_m: 20, bend_sum_rad: .8, crossing_3d_m: 1 } },
  { ...solution, id: "route-3", objectives: { tower_investment_wan: 1, tower_count: 1, length_3d_m: 40, bend_sum_rad: .2, crossing_3d_m: 3 } }];
const orderedIds = (sort) => sortRoutingSolutions(unsortedRoutes, sort).map(({ route }) => route.id);
const { bend_sum_rad: _, ...engineeringObjectives } = solution.objectives;
const engineeringRoute = { ...solution, objectives: engineeringObjectives, max_turn_deg: 30, max_turn_tower: 1 };
const withCrossing = { ...engineeringRoute, existing_line_crossing_count: 0,
  objectives: { ...engineeringObjectives, existing_line_crossing_count: 0 } };
const legacyCrossing = { ...engineeringRoute, existing_line_crossing_count: 2 };
const currentCrossings = { ...bundle, objective_names: Object.keys(withCrossing.objectives), routes: [withCrossing] };
assert.equal(parseRoutingResult(currentCrossings, "test", info).routes[0].objectives.existing_line_crossing_count, 0);
assert.equal(routeRankingValue(legacyCrossing, "existing_line_crossing_count"), 2);
assert.equal(lineCrossingText(engineeringRoute), "未评价");
assert.equal(lineCrossingText(withCrossing), "0");
assert.equal(lineCrossingText({ ...withCrossing, manual_edit_pending_evaluation: true }), "待评价");
assert.equal(showLineCrossings([engineeringRoute], []), false);
assert.throws(() => parseRoutingResult({ ...currentCrossings, routes: [legacyCrossing] }, "test", info), /交叉次数/);
assert.throws(() => parseRoutingResult({ ...currentCrossings, routes: [{ ...withCrossing, existing_line_crossing_count: 1 }] }, "test", info), /交叉次数/);
assert.equal(routingComparison([withCrossing, { ...legacyCrossing, id: "legacy" }], ["legacy"])[0].values.at(-1), 1);
assert.equal(routingCsv(currentCrossings).split("既有线路交叉次数").length, 2);
const withClearance = { ...engineeringRoute, min_building_clearance_m: 20.24999 };
assert.equal(buildingClearanceText(withClearance), "20.25");
assert.equal(routeRankingValue(withClearance, "min_building_clearance_m"), 20.24999);
assert.equal(buildingClearanceText({ ...withClearance, min_building_clearance_m: 0 }), "0.00");
assert.equal(buildingClearanceText({ ...withClearance, manual_edit_pending_evaluation: true }), "待评价");
assert.equal(routeRankingValue({ ...withClearance, manual_edit_pending_evaluation: true }, "min_building_clearance_m"), null);
assert.equal(buildingClearanceText({ ...engineeringRoute, min_building_clearance_m: null }), "无已识别建筑");
assert.equal(buildingClearanceText({ ...engineeringRoute, points: [solution.points[0], solution.points.at(-1)] }), "无新增塔");
assert.equal(buildingClearanceText(engineeringRoute), "未评价");
assert.ok(routingCsv({ ...bundle, routes: [withClearance] }).includes('"20.25"'));
assert.equal(routingCsv({ ...bundle, routes: [withClearance] }).includes("20.24999"), false);
const setbackRoute = { ...engineeringRoute, objectives: { ...engineeringObjectives, building_clearance_deficit_m: 9 },
  building_clearance: { target_m: 50, status: "below_target", nearest_tower: 1, capped_tower_gaps_m: [41] } };
const setbackBundle = { ...bundle, routes: [setbackRoute] };
assert.equal(parseRoutingResult(JSON.stringify(setbackBundle), "test", info).routes[0].building_clearance.nearest_tower, 1);
assert.equal(routingComparison([setbackRoute], [setbackRoute.id])[0].values.length, 5);
assert.match(routingCsv(setbackBundle), /建筑退距缺口\(m\)/);
assert.match(routingCsv(setbackBundle), /"9.00"/);
assert.doesNotMatch(routingCsv(setbackBundle), /最近塔号|退距状态|筛选建筑净距|below_target/);
assert.equal(edit.copy({ buildingClearance: "50" }).task("test", "run", frame).building_clearance_target_m, 50);
assert.equal(RoutingEdit.fromTask(task).buildingClearance, "");
assert.throws(() => edit.copy({ buildingClearance: "0" }).task("test", "run", frame), /建筑期望退距/);
const currentBundle = { ...bundle, routes: [engineeringRoute] };
assert.deepEqual(parseRoutingResult(JSON.stringify(currentBundle), "test", info).routes[0].objectives, engineeringObjectives);
assert.equal(routingComparison([engineeringRoute], [engineeringRoute.id])[0].values.length, 4);
assert.match(routingCsv(currentBundle), /最大水平转角\(°\)/);
assert.doesNotMatch(routingCsv(currentBundle), /最大转角塔号|转角总和|水平曲折/);
assert.deepEqual(orderedIds(null), ["route-1", "route-2", "route-3"]);
assert.deepEqual(orderedIds({ objective: "tower_count", direction: "ascending" }), ["route-1", "route-3", "route-2"]);
assert.deepEqual(orderedIds({ objective: "tower_count", direction: "descending" }), ["route-2", "route-1", "route-3"]);
assert.deepEqual(orderedIds({ objective: "length_3d_m", direction: "ascending" }), ["route-2", "route-1", "route-3"]);
assert.deepEqual(orderedIds({ objective: "bend_sum_rad", direction: "ascending" }), ["route-3", "route-1", "route-2"]);
assert.deepEqual(orderedIds({ objective: "crossing_3d_m", direction: "descending" }), ["route-3", "route-1", "route-2"]);
assert.deepEqual(sortRoutingSolutions(unsortedRoutes, { objective: "length_3d_m", direction: "ascending" }).map((row) => row.index), [1, 0, 2]);
const pendingRoute = { ...solution, id: "pending", manual_edit_pending_evaluation: true, tortuosity_k: 99, tortuosity_status: "ok",
  objectives: { ...solution.objectives, length_3d_m: 1, tower_count: 7, bend_sum_rad: 0.1, crossing_3d_m: 0 } };
assert.equal(routingMetricValue(pendingRoute, "length_3d_m"), null);
assert.equal(routingMetricValue(pendingRoute, "bend_sum_rad"), null);
assert.equal(routingMetricValue(pendingRoute, "crossing_3d_m"), null);
assert.equal(routingMetricValue({ ...pendingRoute, constraint_review_pending: true, manual_edit_pending_evaluation: false }, "length_3d_m"), null);
assert.equal(routingMetricValue({ ...pendingRoute, evaluation_error: "失败", manual_edit_pending_evaluation: false }, "length_3d_m"), null);
assert.equal(routingMetricValue(pendingRoute, "tower_count"), 7);
const pendingRecord = routingCandidateRecord(pendingRoute, 43);
assert.equal(pendingRecord.data.number, 43);
assert.deepEqual(pendingRecord.geometry.points, pendingRoute.points);
assert.equal(pendingRecord.metrics.length_3d_m, null);
assert.equal(pendingRecord.metrics.bend_sum_rad, null);
assert.equal(pendingRecord.metrics.crossing_3d_m, null);
assert.equal(pendingRecord.metrics.tower_count, 7);
const reviewedRoute = { ...solution, points: [{ x: 1, y: 2, z: 3, role: "start" }, { x: 4, y: 5, z: 6, role: "end" }] };
const reviewedRecord = routingCandidateRecord(reviewedRoute, 43);
assert.deepEqual(reviewedRecord.geometry.points, reviewedRoute.points);
assert.equal(reviewedRecord.metrics.length_3d_m, reviewedRoute.objectives.length_3d_m);
assert.equal(reviewedRecord.data.objectives.length_3d_m, reviewedRecord.metrics.length_3d_m);
assert.equal(routingMetricValue(pendingRoute, "tortuosity_k"), horizontalTortuosity(pendingRoute.points));
assert.notEqual(routingMetricValue(pendingRoute, "tortuosity_k"), 99);
assert.equal(routingMetricValue({ ...solution, tortuosity_k: 1.2, tortuosity_status: "ok" }, "tortuosity_k"), 1.2);
assert.equal(sortRoutingSolutions([solution, pendingRoute], { objective: "length_3d_m", direction: "ascending" }).at(-1).route.id, "pending");
assert.equal(routingFilterCaseBlocked([pendingRoute]), true);
assert.equal(routingFilterCaseBlocked([solution]), false);
const remembered = rememberRouteReviews(rememberRouteReviews([], "job-a", ["43"]), "job-b", ["51"]);
assert.deepEqual(rememberRouteReviews(remembered, "job-c", ["62"]), [
  { jobId: "job-a", routeIds: ["43"] }, { jobId: "job-b", routeIds: ["51"] }, { jobId: "job-c", routeIds: ["62"] }]);
assert.deepEqual(dropRouteReview(remembered, "43"), [{ jobId: "job-b", routeIds: ["51"] }]);
assert.deepEqual(rememberRouteReviews(remembered, "job-d", ["43"]), [
  { jobId: "job-b", routeIds: ["51"] }, { jobId: "job-d", routeIds: ["43"] }]);
assert.deepEqual(unsortedRoutes.map((route) => route.id), ["route-1", "route-2", "route-3"]);
assert.deepEqual(nextRoutingSort(null, "tower_count"), { objective: "tower_count", direction: "ascending" });
assert.deepEqual(nextRoutingSort({ objective: "tower_count", direction: "ascending" }, "tower_count"), { objective: "tower_count", direction: "descending" });
assert.deepEqual(nextRoutingSort({ objective: "tower_count", direction: "descending" }, "length_3d_m"), { objective: "length_3d_m", direction: "ascending" });
const chartOne = routingComparison(unsortedRoutes, ["route-1"]);
const chartTwo = routingComparison(unsortedRoutes, ["route-1", "route-2"]);
assert.deepEqual(chartOne[0].values, chartTwo[0].values, "adding a route must not change the chart scale");
assert.deepEqual(chartTwo[0].values, [0, 0, .5, .5]);
assert.deepEqual(chartTwo[1].values, [0, 1, 0, 0]);
assert.equal(chartTwo[0].color, routingCompareColor(0));
assert.deepEqual(routingComparison([solution], [solution.id])[0].values, [0, 0, 0, 0], "equal values must not divide by zero");
assert.deepEqual(routingComparison(unsortedRoutes, ["missing"]), []);
const distinctTortuosity = unsortedRoutes.map((route, index) => ({
  ...route, tortuosity_status: "ok", tortuosity_k: [1.1, 1.5, 1.3][index],
  objectives: { ...route.objectives, bend_sum_rad: 0 },
}));
assert.deepEqual(routingComparison(distinctTortuosity, distinctTortuosity.map(({ id }) => id)).map(({ values }) => values[0]),
  [0, 1, .5], "the first comparison axis uses tortuosity, independently of turn angles");
const assistantContext = routingContext({ sceneName: "test", edit, selected: { ...solution, tower_ranges_m: [0.25] }, resultStale: true,
  jobStatus: "succeeded", regionVisibility: { no_tower: false, no_cross: true } });
assert.equal(assistantContext.no_tower_count, 1);
assert.equal(assistantContext.no_cross_count, 1);
assert.equal(assistantContext.region_visibility.no_tower, false);
assert.equal(assistantContext.regions_local_m[0].kind, "no_tower");
assert.deepEqual(assistantContext.regions_local_m[0].points, edit.regions[0].points);
assert.equal(assistantContext.selected_route.result_stale, true);
const withGroup = routingContext({ sceneName: "test", edit, selected: null, resultStale: false, jobStatus: null,
  regionVisibility: { no_tower: true, no_cross: true }, regions: [
    { ...edit.regions[0], id: "drawn" },
    { id: "group", kind: "building_cluster", points: edit.regions[1].points, holes: [lineRing], revision: "current" },
  ], clusterReview: { active: 1, candidates: 10, selected_for_review: 4, needs_review: false } });
assert.equal(withGroup.no_tower_count, 2);
assert.equal(withGroup.no_cross_count, 1);
assert.equal(withGroup.regions_local_m[0].source, "hand_drawn");
assert.deepEqual(withGroup.regions_local_m[1], { id: "group", kind: "building_cluster", source: "building_cluster",
  points: edit.regions[1].points, holes: [lineRing], rules: ["no_tower", "no_cross"] });
const pendingContext = routingContext({ sceneName: "test", edit, selected: { ...solution, manual_edit_pending_evaluation: true }, resultStale: false,
  jobStatus: null, regionVisibility: { no_tower: true, no_cross: true } });
assert.equal(pendingContext.selected_route.metrics_pending, true);
assert.deepEqual(pendingContext.selected_route.tower_ranges_m, []);
assert.deepEqual(assistantContext.selected_route.tower_ranges_m, [0.25]);
assert.equal(pendingContext.selected_route.is_feasible, null);
assert.equal(pendingContext.selected_route.objectives.length_3d_m, null);
assert.equal(pendingContext.selected_route.objectives.tower_count, solution.objectives.tower_count);
assert.equal(assistantContext.selected_route.points_local_m.length, 3);
assert.equal(assistantContext.objective_units.bend_sum_rad, "弧度");
const attachedRoute = routingAttachment(assistantContext, { kind: "tower", pointIndex: 1 });
assistantContext.selected_route.points_local_m[1].x = 999;
assert.equal(attachedRoute.selected_route.points_local_m[1].x, 16, "attachment keeps the route as it was when clicked");
assert.deepEqual(attachedRoute.inspected_target, { kind: "tower", point_index: 1 });
assistantContext.selected_route.points_local_m[1].x = 16;
const chatTurns = [{ role: "user", content: "这个线路的指标是什么？", pose_id: "site-only" }];
const routedTurns = routingMessages(chatTurns, assistantContext);
assert.match(routingMessages(chatTurns, attachedRoute)[0].content, /"inspected_target":\{"kind":"tower","point_index":1\}/);
assert.equal(chatTurns[0].content, "这个线路的指标是什么？");
assert.equal(routedTurns[0].pose_id, undefined);
assert.match(routedTurns[0].content, /"tower_count":1/);
assert.match(routedTurns[0].content, /站址字段|站址策略/);
assert.match(routedTurns[0].content, /result_stale/);
assert.match(routedTurns[0].content, /已有线路时必须先清空线路才能调整起终点/);
assert.match(routedTurns[0].content, /保存前完成待评价线路的重评/);
assert.match(routedTurns[0].content, /各轴按全部可行线路分别归一化/);
assert.match(routedTurns[0].content, /各走廊分别保留轮次/);
const savedPreferences = new Map();
const preferenceStorage = { getItem: (key) => savedPreferences.get(key) ?? null, setItem: (key, value) => savedPreferences.set(key, value) };
assert.equal(readRoutingPreference(preferenceStorage), null);
const routePreference = { ...defaultRoutingPreference(), tower_investment_wan: 5, crossing_3d_m: 0 };
writeRoutingPreference(preferenceStorage, routePreference);
assert.deepEqual(readRoutingPreference(preferenceStorage), routePreference);
const preferenceTurns = routingMessages(chatTurns, assistantContext, readRoutingPreference(preferenceStorage));
assert.match(preferenceTurns[0].content, /用户设置的选线目标重要程度/);
assert.match(preferenceTurns[0].content, /"tower_investment_wan":5/);
assert.match(preferenceTurns[0].content, /不会改变搜索或自动排序/);
assert.doesNotMatch(routedTurns[0].content, /用户设置的选线目标重要程度/);
assert.throws(() => readRoutingPreference({ getItem: () => '{"tower_count":6}' }), /格式无效/);
assert.equal(parseRoutingResult(JSON.stringify(bundle), "test", info).routes.length, 1);
assert.throws(() => parseRoutingResult(JSON.stringify(bundle), "other", info), /当前场景/);
assert.throws(() => parseRoutingResult(JSON.stringify(bundle), "test", { ...info, width: 40 }), /网格/);
assert.equal(parseRoutingResult(JSON.stringify({ ...bundle, routes: [{ ...solution, spans: null }] }), "test", info).routes[0].spans.length, 0);
assert.throws(() => parseRoutingResult(JSON.stringify({ ...bundle, routes: [{ ...solution, spans: { horizontal_m: 1 } }] }), "test", info), /报告无效/);
assert.throws(() => parseRoutingResult(JSON.stringify({ ...bundle, routes: [solution, solution] }), "test", info), /接点数据无效/);
const record = { name: "历史线路", summary: {}, artifacts: [
  { name: "routes.json", url: "/routes" }, { name: "resolved_config.json", url: "/config" },
] };
const scene = { id: "test", frame: info };
const texts = { "/routes": JSON.stringify(bundle), "/config": JSON.stringify(task) };
const loaded = await readRoutingExperiment(record, scene, async (url) => texts[url]);
assert.deepEqual(loaded.edit.defaults(schema).task("test", "run", frame), task);
assert.deepEqual(loaded.bundle, { ...bundle, edited: false, routes: bundle.routes.map((route, index) => ({ ...route, number: index + 1, baseline_points: route.points.map((point) => ({ ...point })) })) });
const filterSnapshot = {
  schema_version: 1, problem_type: "routing", scene_name: "test", source_experiment_id: "removed-source",
  scene_version: { scene_revision: "old-revision" }, captured_at: "2026-11-19T00:00:00Z", scope: { display_mode: "all" },
  context: { frame: info, task }, candidates: [{ id: solution.id, original_number: 1, data: solution,
    geometry: { points: solution.points }, metrics: solution.objectives }], retained_ids: [solution.id],
  stages: [], display_sort: null,
};
const restoredFilter = await readRoutingExperiment({ artifacts: [{ name: "filter_snapshot.json", url: "/filter" }] }, scene,
  async (url) => { assert.equal(url, "/filter"); return JSON.stringify(filterSnapshot); });
assert.deepEqual(restoredFilter.bundle.routes, bundle.routes.map((route, index) => ({ ...route, number: index + 1, baseline_points: route.points.map((point) => ({ ...point })) })));
assert.deepEqual(restoredFilter.filterSnapshot, { ...filterSnapshot, candidates: filterSnapshot.candidates.map((item) => ({ ...item, data: { ...item.data, number: item.original_number, baseline_points: item.data.points.map((point) => ({ ...point })) } })) });
assert.deepEqual(restoredFilter.edit.defaults(schema).task("test", "run", frame), task);
await assert.rejects(readRoutingExperiment({ artifacts: [{ name: "filter_snapshot.json", url: "/filter" }] },
  { ...scene, frame: { ...info, width: 40 } }, async () => JSON.stringify(filterSnapshot)), /网格/);
const multiFilter = {
  ...filterSnapshot,
  candidates: [
    { id: "route-keep", original_number: 1, data: { ...solution, id: "route-keep", objectives: { ...solution.objectives, tower_count: 10 } },
      geometry: { points: solution.points }, metrics: { ...solution.objectives, tower_count: 10 } },
    { id: "route-drop", original_number: 2, data: { ...solution, id: "route-drop", objectives: { ...solution.objectives, tower_count: 40 } },
      geometry: { points: solution.points }, metrics: { ...solution.objectives, tower_count: 40 } },
  ],
  retained_ids: ["route-keep"],
  stages: [{ key: "tower_count", direction: "ascending", lower: 10, upper: 20, retained_count: 1 }],
  scope: { display_mode: "filtered", query: "" },
};
const multiRestored = await readRoutingExperiment({ artifacts: [{ name: "filter_snapshot.json", url: "/filter-multi" }] }, scene,
  async () => JSON.stringify(multiFilter));
assert.equal(multiRestored.bundle.routes.length, 2);
assert.deepEqual(multiRestored.filterSnapshot.retained_ids, ["route-keep"]);
assert.equal(multiRestored.filterSnapshot.scope.display_mode, "filtered");
assert.deepEqual(JSON.parse(routingJson(bundle, task)).task, task);
assert.match(routingCsv(bundle), /^\ufeff"线路编号"/);
assert.doesNotMatch(routingCsv(bundle), /route-1/);
assert.equal(JSON.parse(routingJson(bundle, task)).routes[0].number, 1);
assert.deepEqual(JSON.parse(routingJson(bundle, task)).routes[0].points, expectedGeographic(info, solution.points));
assert.equal(JSON.parse(routingJson(bundle, task)).routes[0].points[0].x, undefined);
assert.match(routingCsv(bundle), /""类型"":""塔位""/);
assert.doesNotMatch(routingCsv(bundle), /longitude_deg|"role"/);
function csvRows(csv) {
  const text = csv.replace(/^\ufeff/, "").trim();
  const rows = [];
  let row = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < text.length; i += 1) {
    const char = text[i];
    if (quoted) {
      if (char === '"' && text[i + 1] === '"') { cell += '"'; i += 1; }
      else if (char === '"') quoted = false;
      else cell += char;
    } else if (char === '"') quoted = true;
    else if (char === ",") { row.push(cell); cell = ""; }
    else if (char === "\n") { row.push(cell); rows.push(row); row = []; cell = ""; }
    else if (char !== "\r") cell += char;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  return rows;
}
function csvGeographicPoints(csv, rowIndex = 1) {
  return JSON.parse(csvRows(csv)[rowIndex].at(-1));
}
function expectedGeographic(frameInfo, points) {
  const frame = siteFrameFromInfo(frameInfo);
  return points.map((point) => {
    const { lng, lat } = frame.localToLngLat(point);
    return { longitude_deg: Number(lng.toFixed(6)), latitude_deg: Number(lat.toFixed(6)), z: point.z, role: point.role };
  });
}
function expectedCsvPoints(frameInfo, points) {
  const roles = { start: "起点", tower: "塔位", end: "终点" };
  return expectedGeographic(frameInfo, points).map((point) => ({
    经度: point.longitude_deg, 纬度: point.latitude_deg,
    高程: point.z == null || !Number.isFinite(point.z) ? null : Number(Number(point.z).toFixed(2)),
    类型: roles[point.role] ?? point.role,
  }));
}
const geometryBefore = JSON.stringify(solution.points);
const exportedCsv = routingCsv(bundle);
assert.match(exportedCsv, /线路点\(CGCS2000经纬度JSON\)/);
assert.equal(exportedCsv.includes("局部米坐标"), false);
assert.deepEqual(csvGeographicPoints(exportedCsv), expectedCsvPoints(info, solution.points));
assert.equal(JSON.stringify(solution.points), geometryBefore);
assert.equal(solution.points[1].role, "tower");
const zone50 = { ...info, crs: "EPSG:32650" };
const shifted = { ...info, transform: [1, 0, info.transform[2] + 8000, 0, -1, info.transform[5] - 3000] };
const direct = { ...solution, id: "direct", objectives: { ...solution.objectives, tower_count: 0 },
  points: [{ x: 4, y: 8, z: 12.5, role: "start" }, { x: 28, y: 8, z: null, role: "end" }] };
for (const [label, frameInfo, route] of [["utm-50", zone50, solution], ["shifted-origin", shifted, solution], ["no-tower", info, direct]]) {
  const sample = { ...bundle, scene_name: label, frame: frameInfo, routes: [route] };
  const before = JSON.stringify(route.points);
  assert.deepEqual(csvGeographicPoints(routingCsv(sample)), expectedCsvPoints(frameInfo, route.points), label);
  assert.equal(JSON.stringify(route.points), before, label);
}
assert.notEqual(csvGeographicPoints(routingCsv({ ...bundle, frame: zone50 }))[0].经度, csvGeographicPoints(exportedCsv)[0].经度);
assert.notEqual(csvGeographicPoints(routingCsv({ ...bundle, frame: shifted }))[0].经度, csvGeographicPoints(exportedCsv)[0].经度);
const globalFrame = { crs: siteFrame.crs, transform: [siteFrame.xScale, 0, siteFrame.originX, 0, siteFrame.yScale, siteFrame.originY], width: siteFrame.widthM, height: siteFrame.heightM };
activateSiteFrame(shifted);
try {
  assert.deepEqual(csvGeographicPoints(routingCsv(bundle)), expectedCsvPoints(info, solution.points));
} finally { activateSiteFrame(globalFrame); }
const exportedCase = { ...bundle, scene_name: "saved-case", frame: zone50 };
assert.deepEqual(csvGeographicPoints(routingCsv(exportedCase)), expectedCsvPoints(zone50, solution.points));
assert.notDeepEqual(csvGeographicPoints(routingCsv(exportedCase)), expectedCsvPoints(info, solution.points));
const filteredCsv = exportFilterResult(multiFilter, "csv");
assert.equal(filteredCsv.replace(/^\ufeff/, "").trim().split("\r\n").length, 2);
assert.match(filteredCsv.split("\r\n")[1], /^"1",/);
assert.deepEqual(csvGeographicPoints(filteredCsv), expectedCsvPoints(info, solution.points));
const filteredJson = JSON.parse(exportFilterResult(multiFilter, "json"));
assert.equal(filteredJson.routes.length, 1);
assert.deepEqual(filteredJson.routes[0].points, expectedGeographic(info, solution.points));
assert.equal(filteredJson.filter_snapshot.candidates[0].data.points[0].x, solution.points[0].x);
assert.equal(filteredJson.filter_snapshot.retained_ids[0], "route-keep");
const catalog = {
  ...multiFilter,
  scope: { save_all_candidates: true },
  context: { frame: info, task, corridor_grouping: { groups: [
    { id: "a", member_route_ids: ["route-drop"] },
    { id: "b", member_route_ids: ["route-keep"] },
  ] } },
};
const catalogRows = csvRows(exportFilterResult(catalog, "csv"));
assert.deepEqual(catalogRows[0].slice(0, 4), ["线路编号", "所属走廊", "筛选状态", "可行性"]);
assert.deepEqual([catalogRows[1][0], catalogRows[1][1], catalogRows[1][2]], ["1", "走廊2", "保留"]);
assert.deepEqual([catalogRows[2][0], catalogRows[2][1], catalogRows[2][2]], ["2", "走廊1", "筛除"]);
assert.equal(catalogRows[0].includes("保留顺序") || catalogRows[0].includes("筛选记录") || catalogRows[0].includes("最大转角塔号"), false);
assert.equal(catalogRows[0].at(-1), "线路点(CGCS2000经纬度JSON)");
assert.equal(catalogRows.length, 3);
const pendingRow = csvRows(routingCsv({ ...bundle, routes: [pendingRoute] }));
const pendingAt = (label) => pendingRow[1][pendingRow[0].indexOf(label)];
assert.equal(pendingAt("可行性"), "待评价");
assert.equal(pendingAt("线路三维长度(m)"), "待评价");
const towerCostHeader = pendingRow[0].find(label => label.startsWith("杆塔造价估算（万元"));
assert.match(towerCostHeader, /仅新增杆塔，不含导线、终端塔、跨越、征地及其他费用/);
assert.equal(pendingAt(towerCostHeader), "待评价");
assert.equal(pendingRow[0].some(label => label.includes("投资预算")), false);
assert.equal(pendingAt("不可行原因"), "");
assert.equal(pendingRow[1].includes("99"), false);
const siteChoice = { id: "s1", x: 12.5, y: 23.25, theta: 0, demSoft: "0.20", roadDistance: "18", demandDistance: "4",
  roadHaul: "6.5", offroadHaul: "3.5", haulRise: "1.2", obstacleHardCount: "8", feasible: "可行",
  rawMetrics: { roadHaul: 6.5, haulRise: 1.234 } };
const siteSnapshot = { schema_version: 1, problem_type: "site", scene_name: "test", source_experiment_id: null, scene_version: {},
  captured_at: "2026-12-05T00:00:00.000Z", scope: { save_all_candidates: true },
  context: { frame: info, widthM: 10, heightM: 8, form: { origin_x: 1, origin_y: 2 } },
  candidates: [
    { id: "s1", original_number: 8, data: siteChoice, geometry: {}, metrics: {} },
    { id: "s2", original_number: 2, data: { ...siteChoice, id: "s2", feasible: "不可行" }, geometry: {}, metrics: {} },
  ], retained_ids: ["s1"], stages: [], display_sort: null };
const siteRows = csvRows(exportFilterResult(siteSnapshot, "csv"));
assert.deepEqual(siteRows[0], ["方案编号", "经度（CGCS2000，度）", "纬度（CGCS2000，度）", "方位角（宽边，度）", "地形平整度", "道路距离（米）", "进站长度（米）", "进站累计高差（米）", "沿路运输长度（米）", "可行性", "筛选状态"]);
assert.deepEqual(siteRows.slice(1).map(row => row[0]), ["8", "2"]);
const retainedSites = { ...siteSnapshot, scope: {}, retained_ids: ["s2", "s1"] };
assert.deepEqual(csvRows(exportFilterResult(retainedSites, "csv")).slice(1).map(row => row[0]), ["2", "8"]);
assert.equal(siteRows[1].at(-1), "保留");
assert.equal(siteRows[2].at(-1), "筛除");
assert.equal(siteRows[1][7], "1.23");
assert.equal(siteRows[1][8], "6.50");
assert.equal(siteRows[0].includes("需求点距离") || siteRows[0].includes("禁建覆盖格数") || siteRows[0].includes("保留顺序"), false);
const siteWithoutOrigin = csvRows(exportFilterResult({ ...siteSnapshot, context: { ...siteSnapshot.context, form: {} } }, "csv"));
assert.equal(siteWithoutOrigin[0].includes("沿路运输长度（米）"), false);
assert.equal(siteWithoutOrigin[0].length, 10);
assert.equal(JSON.parse(exportFilterResult(siteSnapshot, "json")).solutions[0].demand_distance_m, 4);
for (const broken of [null, { crs: "EPSG:4326", transform: info.transform, width: 32, height: 32 },
  { ...info, transform: [0, 1, 0, 1, 0, 0] }, { ...info, crs: "" }]) {
  assert.throws(() => routingCsv({ ...bundle, frame: broken }), /无法导出地理坐标/, JSON.stringify(broken?.crs ?? broken));
  assert.throws(() => routingJson({ ...bundle, frame: broken }, task), /无法导出地理坐标/, JSON.stringify(broken?.crs ?? broken));
  assert.throws(() => routingCsv({ ...bundle, frame: broken }), (error) => !String(error.message).includes("局部米"), JSON.stringify(broken?.crs ?? broken));
}
const juxiRoot = new URL("../../../outputs/莒溪镇_起点120.076372,27.551803_终点120.199933,27.490414_1796284618103/", import.meta.url);
if (existsSync(juxiRoot)) {
  const pareto = JSON.parse(readFileSync(new URL("routes_all_pareto.json", juxiRoot), "utf8"));
  const manifest = JSON.parse(readFileSync(new URL("routing_portfolio_manifest.json", juxiRoot), "utf8"));
  const selected = new Set(manifest.filtered_route_ids);
  const routes = pareto.routes.filter((route) => selected.has(route.id));
  assert.equal(routes.length, 290);
  const frozen = routes.map((route) => route.points.map((point) => ({ ...point })));
  const juxiRows = csvRows(routingCsv({ ...pareto, routes }));
  assert.equal(juxiRows.length, 291);
  routes.forEach((route, index) => {
    assert.deepEqual(route.points, frozen[index]);
    const points = JSON.parse(juxiRows[index + 1].at(-1));
    assert.deepEqual(points, expectedCsvPoints(pareto.frame, route.points));
    assert.deepEqual([points[0].经度, points[0].纬度], [120.076372, 27.551803]);
    assert.deepEqual([points.at(-1).经度, points.at(-1).纬度], [120.199933, 27.490414]);
    assert.equal(points[0].类型, "起点");
    assert.equal(points.at(-1).类型, "终点");
  });
  const juxiJson = JSON.parse(routingJson({ ...pareto, routes }, {}));
  routes.forEach((route, index) => {
    assert.deepEqual(route.points, frozen[index]);
    const points = juxiJson.routes[index].points;
    assert.deepEqual(points, expectedGeographic(pareto.frame, route.points));
    assert.equal(points[0].x, undefined);
  });
}
let picked = "";
let saved = false;
const commands = toolbarCommands({ tool: "pan", notify() {}, focusSite() {}, setTool() {},
  filteredResults: { total: 4, retained: 2, disabled: false, onSave() { saved = true; }, onExport() {} } });
const routingCommands = routingToolbarCommands(commands, { busy: false, editDisabled: false, picking: null, beginPick: (kind) => { picked = kind; } });
assert.ok(routingCommands.some((item) => item.id === "new-scene"));
assert.ok(routingCommands.some((item) => item.id === "landuse-water"));
assert.ok(!routingCommands.some((item) => item.id === "pose-add"));
routingCommands.find((item) => item.id === "routing-no_cross").run();
assert.equal(picked, "no_cross");
const drawingCommands = routingToolbarCommands(commands, { busy: false, editDisabled: false, picking: "no_cross-box", beginPick() {} });
assert.equal(drawingCommands.find((item) => item.id === "pan").active, false);
assert.equal(drawingCommands.find((item) => item.id === "routing-no_cross-box").active, true);
assert.equal(routingCommands.find((item) => item.id === "pan").active, true);
assert.equal(routingRegionKind("no_cross-box"), "no_cross");
assert.deepEqual(routingRectangle({ x: 20, y: 12 }, { x: 10, y: 4 }),
  [{ x: 10, y: 4 }, { x: 20, y: 4 }, { x: 20, y: 12 }, { x: 10, y: 12 }]);
assert.throws(() => routingRectangle({ x: 3, y: 2 }, { x: 3, y: 5 }), /宽度和高度/);
assert.ok(routingStroke([{ x: 0, y: 0 }, { x: 20, y: 0 }, { x: 20, y: 20 }, { x: 0, y: 0 }]).length >= 3);
assert.throws(() => routingStroke([{ x: 0, y: 0 }, { x: 1, y: 1 }]), /画一圈/);
routingCommands.find((item) => item.id === "filter-save").run();
assert.equal(saved, true);
const fixedEndpoints = routingToolbarCommands(commands, { busy: false, editDisabled: false, endpointsLocked: true, picking: null, beginPick() {} });
for (const id of ["routing-start", "routing-end", "routing-adjust-endpoints"]) assert.equal(fixedEndpoints.find((item) => item.id === id).disabled, true);
assert.equal(fixedEndpoints.find((item) => item.id === "routing-no_cross").disabled, false);
const controlsSource = readFileSync(new URL("./routing_controls.tsx", import.meta.url), "utf8");
assert.match(controlsSource, /\{\(constraintsPending \|\| [^\n]+按新规则重评并另存[^\n]+重新评价旧方案/);
assert.match(controlsSource, /reviewRoutes\(state\.forkEngineering \? catalog : batchReviewRoutes\)/);
assert.match(controlsSource, /className="routing-pair"/, "保留新版双列布局");
for (const field of ["value={edit[which].lng}", "value={edit[which].lat}", "地图点选{which", "调整起终点", "清空卡口"]) {
  const control = controlsSource.split("\n").find((line) => line.includes(field));
  assert.ok(control?.includes("disabled={endpointsLocked}"), field + " 应随起终点锁定");
}
const startButton = controlsSource.indexOf('className="primary" onClick={() => void start()}');
const clearButton = controlsSource.indexOf('<button type="button" onClick={clearRoutes} disabled={clearRoutesDisabled}>清空方案</button>');
assert.ok(startButton >= 0 && clearButton > startButton, "清空方案紧挨开始选线，并复用 clearRoutes");
assert.equal(controlsSource.includes('className="primary" onClick={clearRoutes}'), false);
assert.doesNotMatch(controlsSource, /读取选线历史/, "案例从文件菜单导入");
const controllerSource = readFileSync(new URL("./use_routing_controller.ts", import.meta.url), "utf8").replaceAll("\r\n", "\n");
const clearBody = controllerSource.slice(controllerSource.indexOf("function clearRoutes()"), controllerSource.indexOf("function toggleCompared"));
assert.equal(controllerSource.includes("const clearRoutesDisabled = routingBusy || (!endpointsLocked && !bundle?.references?.length)"), true);
assert.equal(clearBody.includes("setBundle(null)"), true);
assert.equal(clearBody.includes("setSelectedId(null)"), true);
assert.equal(clearBody.includes("setCompared([])"), true);
assert.equal(clearBody.includes("setJobId(null)"), true);
assert.equal(clearBody.includes("clearRoutingRecovery"), true);
assert.equal(clearBody.includes("importedJob.current = null"), true);
assert.equal(clearBody.includes("readingJob.current = null"), true);
assert.equal(clearBody.includes("setEdit("), false);
assert.equal(clearBody.includes("deleteExperiment"), false);
assert.equal(controlsSource.includes("暂不能另存"), false);
assert.equal(controlsSource.includes("正在读取选线结果。"), true);
const importBody = controllerSource.slice(controllerSource.indexOf('if (job.status === "succeeded")'), controllerSource.indexOf('} else if (job.status === "failed")'));
assert.ok(importBody.indexOf("await loadExperiment(record)") < importBody.lastIndexOf("importedJob.current = job.job_id"), "成功读取后才标记任务已导入");
assert.ok(importBody.lastIndexOf("importedJob.current = job.job_id") < importBody.indexOf("rememberCompletedRouting"), "成功读取后记下这次实验，不再只留任务 id");
assert.equal(controllerSource.includes("任务记录已失效"), false);
assert.equal(controllerSource.includes("missingRoutingJob"), true);
assert.equal(controllerSource.includes("rememberRoutingJob"), true);
assert.equal(controllerSource.includes("reviewJobId && !reviewMissing ? reviewPollError"), true);
const missingBody = controllerSource.slice(controllerSource.indexOf("if (!missing || !scene || !jobId) return;"), controllerSource.indexOf("useEffect(() => {\n    let stopped = false;"));
assert.equal(missingBody.includes("setBundle"), false, "任务失效不清空已加载线路");
assert.equal(missingBody.includes("导入案例"), false);
function memoryStorage(seed = {}) {
  const data = { ...seed };
  return { getItem: (key) => data[key] ?? null, setItem: (key, value) => { data[key] = String(value); }, removeItem: (key) => { delete data[key]; }, data };
}
const sceneId = "scene-a";
const tab = memoryStorage();
rememberRoutingWorkspace(tab, sceneId);
assert.equal(routingWorkspaceToResume(tab), null, "an unsubmitted draft is not a resumable run");
rememberRoutingJob(tab, sceneId, "job-1");
assert.equal(routingWorkspaceToResume(tab), sceneId);
rememberRoutingWorkspace(tab, "scene-b");
assert.equal(routingWorkspaceToResume(tab), null, "a job in a different scene must not take over the tab");
rememberRoutingWorkspace(tab, sceneId);
rememberCompletedRouting(tab, sceneId, "run-1");
assert.equal(routingWorkspaceToResume(tab), sceneId, "a completed run reopens by its saved experiment");
rememberRoutingWorkspace(tab, null);
assert.equal(routingWorkspaceToResume(tab), null, "returning to siting restores the siting workspace");
assert.equal(tab.getItem(routingExperimentKey(sceneId)), "run-1");
const finished = memoryStorage({ [routingJobKey(sceneId)]: "job-old" });
rememberCompletedRouting(finished, sceneId, "exp-finished");
assert.equal(finished.getItem(routingExperimentKey(sceneId)), "exp-finished");
assert.equal(finished.getItem(routingJobKey(sceneId)), null);
const submitted = memoryStorage({ [routingExperimentKey(sceneId)]: "exp-finished" });
rememberRoutingJob(submitted, sceneId, "job-live");
assert.equal(submitted.getItem(routingJobKey(sceneId)), "job-live");
assert.equal(submitted.getItem(routingExperimentKey(sceneId)), null);
const cleared = memoryStorage({ [routingJobKey(sceneId)]: "job-live", [routingExperimentKey(sceneId)]: "exp-finished" });
clearRoutingRecovery(cleared, sceneId);
assert.deepEqual(cleared.data, {});
assert.equal(missingRoutingJob(false).message, null, "历史任务失效不提示");
assert.equal(missingRoutingJob(true).message, ROUTING_JOB_INTERRUPTED);
assert.equal(ROUTING_JOB_INTERRUPTED.includes("导入案例"), false);
assert.equal(routingExperimentMatches({ id: "exp-finished", summary: { problem_type: "routing", scene_name: sceneId } }, sceneId, "exp-finished"), true);
assert.equal(routingExperimentMatches({ id: "exp-other", summary: { problem_type: "routing", scene_name: sceneId } }, sceneId, "exp-finished"), false);
assert.equal(routingExperimentMatches({ id: "exp-finished", summary: { problem_type: "routing", scene_name: "scene-b" } }, sceneId, "exp-finished"), false);
assert.equal(routingExperimentMatches({ id: "exp-finished", summary: { problem_type: "site", scene_name: sceneId } }, sceneId, "exp-finished"), false);
assert.equal(routingExperimentMatches({ id: "exp-finished", summary: {} }, sceneId, "exp-finished"), false);
assert.equal(importBody.includes("setResultRead(\"failed\")"), true);
const workspaceSource = readFileSync(new URL("../map/map_workspace.tsx", import.meta.url), "utf8");
assert.equal(workspaceSource.includes("!activeFilterSource?.total"), true);
assert.equal(workspaceSource.includes("saveFilterCase({ name, snapshot })"), true);
assert.equal(workspaceSource.includes("ensureReviewed(snapshot.candidates.map((item) => item.data as RoutingSolution))"), true);
assert.equal(workspaceSource.includes("正在重新评价并保存"), true);
const dialogSource = readFileSync(new URL("../map/save_experiment_dialog.tsx", import.meta.url), "utf8");
assert.equal(dialogSource.includes("statusText ?? (filtered"), true);
assert.equal(dialogSource.includes("正在评价并保存方案，请稍候…"), true);
const saveTask = { scene_name: "s", start: { lng: 1, lat: 2 }, end: { lng: 3, lat: 4 }, max_span_m: 400, tower_radius_m: 10, max_turn_deg: 90, road_setback_m: 10, highway_setback_m: 50, no_tower_zones: [], no_cross_zones: [], existing_power_lines: [], existing_line_crossing_buffer_m: 0, algorithm: { popsize: 1536, cpu_threads: 16, devices: ["cpu"] } };
const saveVersion = { frame_id: "frame", scene_revision: "revision" };
const projectedFavorite = (id, x) => ({ ...saveTask, existing_power_lines: [{ id, points: [[x, 10], [30, 15]] }] });
assert.equal(routingSaveNeedsReevaluation(projectedFavorite("favorite-route:one", 753),
  projectedFavorite("favorite-route:one", 853), saveVersion, saveVersion), true);
assert.equal(routingSaveNeedsReevaluation(projectedFavorite("favorite-route:one", 853.000000499),
  projectedFavorite("favorite-route:one", 853.000000501), saveVersion, saveVersion), false);
assert.equal(routingSaveNeedsReevaluation(projectedFavorite("favorite-route:one", 853.3424949328764),
  projectedFavorite("favorite-route:one", 853.3424949354376), saveVersion, saveVersion), false);
assert.equal(routingSaveNeedsReevaluation(projectedFavorite("favorite-route:new", 853.34),
  projectedFavorite("favorite-route:old", 853.34), saveVersion, saveVersion), true);
assert.equal(routingSaveNeedsReevaluation(projectedFavorite("manual", 854), projectedFavorite("manual", 853), saveVersion, saveVersion), true);
assert.equal(routingSaveNeedsReevaluation(projectedFavorite("manual", 853.0000003), projectedFavorite("manual", 853), saveVersion, saveVersion), true);
assert.equal(routingEvaluation({ ...saveTask, existing_power_lines: [{ id: "favorite-route:missing" }] }, saveVersion), null);
assert.equal(routingSaveNeedsReevaluation({ ...saveTask, building_cluster_zones: { digest: "review-a" } }, saveTask, saveVersion, saveVersion), true);
assert.equal(routingSaveNeedsReevaluation({ ...saveTask, building_cluster_zones: null }, saveTask, saveVersion, saveVersion), false);
assert.equal(routingSaveNeedsReevaluation({ ...saveTask, algorithm: { popsize: 8, cpu_threads: 1, devices: ["cuda"], max_generations: 3 } }, saveTask, saveVersion, saveVersion), false);
for (const key of ["parallel_line_clearance_m", "parallel_line_angle_deg"]) {
  assert.equal(routingSaveNeedsReevaluation({ ...saveTask, [key]: 15 }, { ...saveTask, [key]: 14 }, saveVersion, saveVersion), true);
}
assert.equal(routingSaveNeedsReevaluation({ ...saveTask, no_cross_zones: [[[0, 0], [1, 0], [1, 1]]] }, saveTask, saveVersion, saveVersion), true);
assert.equal(routingSaveNeedsReevaluation(saveTask, saveTask, saveVersion, { frame_id: "frame", scene_revision: "edited-landuse" }), true);
assert.equal(routingSaveNeedsReevaluation(saveTask, saveTask, {}, saveVersion), true);
assert.equal(routingOrdinarySaveStatus(saveTask, saveTask, saveVersion, saveVersion), ROUTING_SAVE_STATUS);
assert.equal(routingOrdinarySaveStatus(null, saveTask, saveVersion, saveVersion), ROUTING_REEVALUATE_STATUS);
assert.equal(ROUTING_SAVE_STATUS, "正在保存方案，请稍候…");
assert.equal(routingGeometryPending([{ manual_edit_pending_evaluation: true }]), true);
assert.equal(routingGeometryPending([{}]), false);
assert.equal(workspaceSource.includes("暂不能另存"), false);
const deselectBody = controllerSource.slice(controllerSource.indexOf("const deselectRoute = useCallback"), controllerSource.indexOf("const layer = useMemo"));
assert.equal(deselectBody.includes("setSelectedId(null)"), true);
assert.equal(deselectBody.includes("setInspection(null)"), true);
assert.equal(deselectBody.includes("setCompared"), false);
assert.equal(deselectBody.includes("setBundle"), false);
assert.match(controllerSource, /setSelectedId\(null\);\s+setEdit\(restored\)/);
assert.equal(controllerSource.includes("setSelectedId(opening"), false);
assert.equal(controllerSource.includes("closeInspection: () => { if (towerEditRouteId) return; setInspection(null); }"), true);
assert.equal(controllerSource.includes("routing.reevaluate_routes"), true);
assert.equal(controllerSource.includes("routingBatchReviewRoutes(portfolio, bundle?.routes ?? [], catalog)"), true);
assert.equal(controllerSource.includes("constraintsPending: catalog.some"), false);
assert.equal(controllerSource.includes("请重新选线"), false);
const resultsSource = readFileSync(new URL("./routing_results.tsx", import.meta.url), "utf8").replaceAll("\r\n", "\n");
assert.match(resultsSource, /const resultKey = routingViewScope\(state\.resultLoad\)/);
assert.doesNotMatch(resultsSource, /const resultKey = useMemo\(\(\) => \(\{\}\)/);
const replaceBody = controllerSource.slice(controllerSource.indexOf("const replaceRoute = useCallback"), controllerSource.indexOf("const onMoveTower"));
const writeBody = controllerSource.slice(controllerSource.indexOf("function writeRoutes("), controllerSource.indexOf("async function reviewRoutes"));
const eraseBody = controllerSource.slice(controllerSource.indexOf("const eraseRoute = useCallback"), controllerSource.indexOf("const deselectRoute"));
const constraintBody = controllerSource.slice(controllerSource.indexOf("const update = useCallback"), controllerSource.indexOf("const onPick = useCallback"));
for (const body of [replaceBody, writeBody, eraseBody, constraintBody]) assert.equal(body.includes("setResultLoad"), false);
const variants = [reviewed("same", 1, 10), { ...reviewed("same", 1, 12), points: [{ x: 4, y: 8, role: "tower" }] }];
variants[0].points = [{ x: 3, y: 8, role: "tower" }];
const originalConditions = routingEvaluation(saveTask, saveVersion);
const reviewedConditions = routingEvaluation({ ...saveTask, max_span_m: 500 }, saveVersion);
const contexts = new Map([[reportGeometryId(variants[0]), reviewedConditions]]);
const changedVariants = refreshConstraintStatus(variants, reviewedConditions, originalConditions, contexts, new Map());
assert.deepEqual(changedVariants.map(r => !!r.constraint_review_pending), [false, true]);
assert.deepEqual(refreshConstraintStatus(changedVariants, originalConditions, originalConditions, contexts, new Map()).map(r => !!r.constraint_review_pending), [true, false]);
const favoriteId = "favorite-route:source";
const beforeMove = routingEvaluation(projectedFavorite(favoriteId, 100), saveVersion);
const afterMove = routingEvaluation(projectedFavorite(favoriteId, 200), saveVersion);
const ownReport = { ...variants[0], id: "owner", excluded_favorite_line_id: favoriteId };
const otherReport = { ...variants[1], id: "other" };
const boundFavorites = new Map([["owner", favoriteId]]);
assert.deepEqual(refreshConstraintStatus([ownReport, otherReport], afterMove, beforeMove, new Map(), boundFavorites)
  .map(r => !!r.constraint_review_pending), [false, true]);
assert.equal(refreshConstraintStatus([ownReport], beforeMove, beforeMove, new Map(), new Map())[0].constraint_review_pending, true);
assert.equal(refreshConstraintStatus([otherReport], beforeMove, beforeMove, new Map([[reportGeometryId(otherReport), null]]), boundFavorites)[0].constraint_review_pending, true);
const crossings = [{...reviewed("a", 1, 10), objectives:{tower_count:1, length_3d_m:10, crossing_3d_m:1, building_clearance_deficit_m:0, existing_line_crossing_count:2}},
  {...reviewed("b", 1, 10), objectives:{tower_count:1, length_3d_m:10, crossing_3d_m:1, building_clearance_deficit_m:0, existing_line_crossing_count:1}}];
assert.deepEqual(withPareto(crossings).map(r => r.is_pareto), [false, true]);
const legacyCount = { ...solution, objectives: { tower_count: 2, length_3d_m: 45, crossing_3d_m: 3 } };
assert.equal(investmentText(legacyCount), "未按塔型计价");
assert.deepEqual(routingCompareAxes([legacyCount]).map(axis => axis.key),
  routingCompareAxes([solution]).map(axis => axis.key === "tower_investment_wan" ? "tower_count" : axis.key));
assert.ok(routingCompareAxes([solution]).some(axis => axis.key === "tower_investment_wan"));
assert.ok(withPareto([legacyCount, solution]).every(route => !route.is_pareto));
const dominated = { ...solution, id: "worse", objectives: { tower_investment_wan: 2, tower_count: 2, length_3d_m: 40, bend_sum_rad: 0.8, crossing_3d_m: 4 } };
const pendingFront = markConstraintReview([solution, dominated], true);
assert.equal(pendingFront.every((route) => route.constraint_review_pending && route.is_pareto === false), true);
const restoredFront = withPareto(markConstraintReview(pendingFront, false));
assert.equal(restoredFront.find((route) => route.id === solution.id).is_pareto, true);
assert.equal(restoredFront.find((route) => route.id === "worse").is_pareto, false);
assert.equal(restoredFront.every((route) => route.constraint_review_pending !== true), true);
const editedFront = withPareto(markConstraintReview([{ ...solution, manual_edit_pending_evaluation: true }, dominated], false));
assert.equal(editedFront.every((route) => route.is_pareto === false), true);
assert.equal(editedFront[0].manual_edit_pending_evaluation, true);
assert.equal(replaceBody.includes("corridor_grouping"), false);
assert.equal(replaceBody.includes("routingCandidateRecord(route, item.original_number)"), true);
assert.equal(writeBody.includes("routingCandidateRecord(route, item.original_number)"), true);
assert.equal(writeBody.includes("scene_version: version"), true);
assert.equal(controllerSource.includes("writeRoutes(merged, data.data_version, displayTask, data.objective_names)"), true);
const reviewLost = controllerSource.slice(controllerSource.indexOf("if (!reviewMissing || !reviewJobId) return;"), controllerSource.indexOf("}, [reviewMissing, reviewJobId"));
assert.equal(reviewLost.includes("setReviewJobId(null)"), true);
assert.equal(reviewLost.includes("reviewRequest.current = null"), true);
assert.equal(reviewLost.includes("setReviewing(false)"), true);
assert.equal(reviewLost.includes("评价任务已中断，可重试。"), true);
assert.equal(reviewLost.includes("setBundle(null)"), false);
const pollingSource = readFileSync(new URL("../use_job_polling.ts", import.meta.url), "utf8");
assert.equal(pollingSource.includes("reason.status === 404"), true);
assert.match(resultsSource, /scene_version: \{ \.\.\.\(state\.filterSnapshot\?\.scene_version \?\? \{\}\), \.\.\.\(state\.bundle!\.data_version \?\? \{\}\) \}/);
const retarget = resultsSource.slice(resultsSource.indexOf("keep the current view"), resultsSource.indexOf("const tableRows"));
assert.equal(retarget.includes("cameraCommand"), false);
assert.equal(resultsSource.includes("cameraGeometry.current.routes === sourceRoutes"), false);
assert.match(resultsSource, /cameraCommand: \{ kind: "focus", points, token: cameraToken.current \}/);
assert.match(resultsSource, /cameraCommand: \{ kind: "overview", token: cameraToken.current \}/);
const detailSource = readFileSync(new URL("./routing_detail_card.tsx", import.meta.url), "utf8");
const routingCss = readFileSync(new URL("./routing.css", import.meta.url), "utf8");
assert.equal(detailSource.includes("routing-detail-card"), true);
assert.ok(detailSource.includes('aria-label="塔基地形"') && detailSource.includes("<summary>更多指标</summary>"));
assert.match(routingCss, /\.routing-detail-card details \{ margin-top: 14px;/);
const globalCss = readFileSync(new URL("../styles.css", import.meta.url), "utf8");
assert.match(globalCss, /\.hud-actions \{ display: flex; flex-wrap: wrap; gap: 8px; \}/);
assert.equal(eraseBody.includes("pruneCorridorMembers"), true);
assert.equal(eraseBody.includes("delete context.corridor_grouping"), false);
const frozenVisible = ["r1", "r2", "r3"];
assert.deepEqual(protectDisplayedRoutes([], { holding: true, selectedId: "r2", retainedIds: [], frozenVisibleIds: frozenVisible }).ids, frozenVisible);
assert.deepEqual(protectDisplayedRoutes(["r1", "r2", "r3", "r4"], { holding: true, selectedId: "r2", retainedIds: ["r1"], frozenVisibleIds: frozenVisible }).ids, frozenVisible);
const outside = protectDisplayedRoutes(["r1", "r3"], { holding: false, selectedId: "r2", retainedIds: ["r1", "r3"], frozenVisibleIds: null });
assert.deepEqual(outside.ids, ["r1", "r3", "r2"]);
assert.equal(outside.outsideFilter, true);
const inside = protectDisplayedRoutes(["r1", "r2"], { holding: false, selectedId: "r2", retainedIds: ["r1", "r2"], frozenVisibleIds: null });
assert.deepEqual(inside.ids, ["r1", "r2"]);
assert.equal(inside.outsideFilter, false);
assert.equal(protectDisplayedRoutes(["r1"], { holding: false, selectedId: null, retainedIds: ["r1"], frozenVisibleIds: frozenVisible }).outsideFilter, false);
assert.match(resultsSource, /protectDisplayedRoutes\(/);
assert.match(resultsSource, /已超出当前筛选条件/);
assert.equal(controllerSource.includes("setResultLoad((value) => value + 1)"), true);
const loadBody = controllerSource.slice(controllerSource.indexOf("const loadExperiment = useCallback"), controllerSource.indexOf("useEffect(() => {\n    if (!scene?.frame || jobId"));
const loadedAt = loadBody.indexOf("await readRoutingExperiment");
assert.ok(loadedAt > 0);
const beforeLoad = loadBody.slice(0, loadedAt);
const installed = loadBody.slice(loadedAt);
for (const piece of ["setPick(null)", "setDraft([])", "setCursor(null)", "boxAnchor.current = null", "setTowerEditRouteId(null)", "setAddingTowerRouteId(null)", "towerBaseline.current = null", "reviewGeneration.current.advance()", "reviewRequest.current = null", "setReviewJobId(null)", "setSavedReviewJobId(null)", "setReviewing(false)"]) {
  assert.equal(beforeLoad.includes(piece), false, piece);
  assert.equal(installed.includes(piece), true, piece);
}
assert.equal(installed.includes("setEdit(restored)"), true);
assert.equal(installed.includes("setFilterSnapshot(snapshot)"), true);
const sceneReset = controllerSource.slice(controllerSource.indexOf("useEffect(() => {\n    generation.current.advance()"), controllerSource.indexOf("}, [scene?.id]);"));
assert.equal(sceneReset.includes("reviewGeneration.current.advance()"), true);
function keepWorkspaceView(stored, resultLoad, initial) {
  const source = routingViewScope(resultLoad);
  return stored.source === source ? stored : { source, view: initial };
}
const keptFilter = { source: routingViewScope(4), view: { stages: ["tortuosity_k", "tower_count"], sort: "ascending", focus: "corridor-a", mode: "filtered" } };
const afterTowerEdit = keepWorkspaceView(keptFilter, 4, { stages: [], sort: null, focus: null, mode: "all" });
assert.deepEqual(afterTowerEdit.view, keptFilter.view);
assert.deepEqual(keepWorkspaceView(afterTowerEdit, 5, { stages: [], sort: null, focus: null, mode: "all" }).view.stages, []);
assert.equal(resultsSource.includes("routeRankingValue"), true);
assert.equal((workspaceSource.match(/await reviewFileSnapshot\(snapshot\)/g) ?? []).length, 2);
assert.match(workspaceSource, /ensureReviewed\(snapshot\.candidates/);
assert.equal(resultsSource.includes("if (selectedId && !members.has(selectedId)) state.deselectRoute()"), true);
assert.doesNotMatch(resultsSource, /if \(selectedId && !members\.has\(selectedId\)\) state\.closeInspection\(\)/);
const worldMapSource = readFileSync(new URL("../map/world_map.tsx", import.meta.url), "utf8");
assert.equal(worldMapSource.includes("currentRouting.onDeselect?.()"), true);
assert.equal(routingEscapeAction(true, true), "cancel-tool");
assert.equal(routingEscapeAction(false, false), "cancel-tool");
assert.equal(routingEscapeAction(false, true), "deselect-route");
assert.equal(routingSketchPending("no_tower", 0, false), false);
assert.equal(routingSketchPending("no_cross", 3, false), true);
assert.equal(routingSketchPending("no_tower-box", 0, false), false);
assert.equal(routingSketchPending("no_cross-box", 0, true), true);
assert.equal(routingSketchPending("no_tower-box", 1, false), true);
assert.equal(routingSketchPending("existing_line", 0, false), false);
assert.equal(routingSketchPending("existing_line", 2, false), true);
assert.equal(routingSketchPending("start", 0, false), false);
assert.equal(controlsSource.includes("disabled={busy || sketchPending || Boolean(towerEditRouteId)"), true);
assert.equal(controlsSource.includes("Boolean(pick)"), false);
assert.equal(controlsSource.includes("请先完成或取消当前绘制"), true);
assert.equal(controllerSource.includes("routingSketchPending(pick, draft.length, boxAnchor.current != null)"), true);
assert.equal(controllerSource.includes('if (pick) { setError("请先完成当前绘制，再重新评价。"); return; }'), false);
assert.match(controllerSource, /if \(pick\) beginPick\(null\)/);
const unavailable = toolbarCommands({ tool: "pan", notify() {}, focusSite() {}, setTool() {} }).find((item) => item.id === "filter-save");
assert.equal(unavailable.disabled, true);
const infeasible = { ...solution, id: "infeasible", is_feasible: false, is_pareto: false };
const retained = { ...bundle, routes: [solution, infeasible] };
assert.equal(retainedRoutingChoices(retained, { algorithm: "routing_nsga2" }).length, 1);
assert.equal(retainedRoutingChoices(retained, { algorithm: "routing_workspace_v2", is_case: true }).length, 2);
assert.equal(retainedRoutingChoices(retained, { algorithm: "routing_workspace" }).length, 2);
const lockedCommands = routingToolbarCommands(commands, { busy: true, editDisabled: false, picking: null, beginPick() {} });
for (const lock of [{editBlockedReason: "请先结束塔位编辑。"}, {editDisabled: true}]) {
  const locked = routingToolbarCommands(commands, {busy: false, editDisabled: false, picking: null, beginPick() {}, ...lock});
  for (const id of ["landuse-field", "landuse-building", "landuse-road", "landuse-water", "landuse-clear-class"]) {
    assert.equal(locked.find(item => item.id === id).disabled, true, id);
    assert.equal(routingCommands.find(item => item.id === id).disabled, false, id);
  }
}
for (const id of ["import-data", "prepare-scene", "routing-start", "landuse-water"]) {
  assert.equal(lockedCommands.find((item) => item.id === id).disabled, true);
}
const preparingCommands = routingToolbarCommands(commands, { busy: true, allowStopPrepare: true, editDisabled: false, picking: null, beginPick() {} });
assert.equal(preparingCommands.find((item) => item.id === "prepare-scene").disabled, false);
assert.equal(preparingCommands.find((item) => item.id === "new-scene").disabled, true);
await assert.rejects(readRoutingExperiment(record, scene, async (url) =>
  url === "/config" ? JSON.stringify({ ...task, start: null }) : texts[url]), /接入点无效/);
await assert.rejects(readRoutingExperiment(record, scene, async (url) =>
  url === "/config" ? JSON.stringify({ ...task, scene_name: "other" }) : texts[url]), /当前场景不一致/);
await assert.rejects(readRoutingExperiment({ ...record, artifacts: record.artifacts.slice(0, 1) }, scene, async () => ""), /产物不完整/);
const state = { active: true, picking: false, start: { x: 4, y: 8 }, end: { x: 28, y: 8 }, regions: [], draft: [],
  routes: [solution], selectedId: solution.id, towerRadius: .4, onPick() {}, onSelect() {} };
const features = routingFeatures(frame, state).features;
const existingFeatures = routingFeatures(frame, { ...state, mode: "existing_line", existingLines: [{ id: "existing-line-001", points: openLine }],
  draft: [{ x: 2, y: 2 }], cursor: { x: 6, y: 3 } }).features;
assert.equal(existingFeatures.filter((item) => item.properties.kind === "existing-line").length, 2);
assert.equal(existingFeatures.find((item) => item.properties.line_id === "existing-line-001").properties.color, "#e6a817");
const favoriteFeatures = routingFeatures(frame, { ...state, existingLines: [{ id: "favorite-route:on", points: openLine }],
  referenceFavorites: [{ id: "favorite-route:off", points: openLine }] }).features.filter((item) => item.properties.kind === "existing-line");
assert.deepEqual(favoriteFeatures.map((item) => [item.properties.line_id, item.properties.color, item.properties.dashed ?? false]),
  [["favorite-route:on", "#e6a817", false], ["favorite-route:off", "#e6a817", true]], "switched-off favorites stay pickable but dashed");
assert.equal(features.filter((item) => item.geometry.type === "LineString").length, 1);
assert.equal(features.filter((item) => item.properties.kind === "footprint").length, 1);
const towerFeature = features.find((item) => item.properties.kind === "tower");
assert.equal(towerFeature.properties.route_id, solution.id);
assert.equal(towerFeature.properties.point_index, 1);
const allFeatures = routingFeatures(frame, { ...state, routes: unsortedRoutes, selectedId: "route-1", compared: ["route-2", "route-3"] }).features;
const allLines = allFeatures.filter((item) => item.properties.kind === "route");
assert.equal(allLines.length, unsortedRoutes.length, "every feasible route is drawn without being selected");
const selectedWithCrossing = { ...solution, existing_line_crossings: [{ x: 12, y: 8 }] };
const selectedPaint = routingFeatures(frame, { ...state, routes: [selectedWithCrossing], selectedId: solution.id,
  towerRouteIds: [] }).features;
assert.equal(selectedPaint.filter((item) => item.properties.kind === "tower").length, 1);
assert.equal(selectedPaint.filter((item) => item.properties.kind === "existing-crossing").length, 1);
const clearedPaint = routingFeatures(frame, { ...state, routes: [selectedWithCrossing], selectedId: null,
  towerRouteIds: [] }).features;
assert.equal(clearedPaint.filter((item) => item.properties.kind === "tower").length, 0);
assert.equal(clearedPaint.filter((item) => item.properties.kind === "existing-crossing").length, 0);
assert.equal(routingFeatures(frame, { ...state, routes: [selectedWithCrossing], selectedId: null,
  towerRouteIds: [solution.id] }).features.filter((item) => item.properties.kind === "tower").length, 1);
const corridorFeatures = routingFeatures(frame, { ...state, routes: unsortedRoutes, selectedId: null, compared: [],
  corridorView: { bands: [{ id: "a", color: "#3277c8", routes: [{ id: solution.id, points: solution.points }] }],
    paddingM: 12, focusedGroupId: null, showTowerDensity: true } }).features;
assert.equal(corridorFeatures.filter((feature) => feature.properties.kind === "corridor-density").length, 1);
assert.equal(ROUTING_CORRIDOR_COLOR, "#7dfff1");
assert.equal(corridorFeatures.find((feature) => feature.properties.kind === "corridor-density").properties.color, "#3277c8");
assert.equal(corridorFeatures.filter((feature) => feature.properties.kind === "corridor-tower-density").length, 1);
const focusedFeatures = routingFeatures(frame, { ...state, routes: unsortedRoutes.slice(0, 2), selectedId: null,
  towerRouteIds: ["route-1", "route-2"], corridorView: {
    bands: [{ id: "a", color: "#3277c8", routes: unsortedRoutes.slice(0, 2).map((route) => ({ id: route.id, points: route.points })) }],
    paddingM: 12, focusedGroupId: "a", showTowerDensity: false,
  } }).features;
assert.equal(focusedFeatures.filter((feature) => feature.properties.kind === "corridor-density").length, 0,
  "focused corridor shows routes without the overview density band");
const focusedTowers = focusedFeatures.filter((feature) => feature.properties.kind === "tower");
assert.deepEqual(focusedTowers.map((feature) => feature.properties.route_id), ["route-1", "route-2"]);
const hoverRoute = { ...solution, spans: [
  { horizontal_m: 12, length_3d_m: 12.5, crossing_3d_m: 1 },
  { horizontal_m: 12, length_3d_m: 13, crossing_3d_m: 2 },
], turns_deg: [8], tower_slopes_deg: [3], tower_ranges_m: [0.25] };
const hoverState = { ...state, routes: [hoverRoute, { ...solution, id: "other", constraint_review_pending: true }], routeNumbers: { [solution.id]: 4 } };
const project = (point) => point;
assert.equal(nearestRoutingSpan(hoverRoute, { x: 7, y: 9 }, project), 0);
assert.equal(nearestRoutingSpan(hoverRoute, { x: 25, y: 9 }, project), 1);
assert.equal(nearestRoutingSpan(solution, { x: 7, y: 9 }, project), null);
const hoverText = routingHoverText({ kind: "route", route_id: solution.id }, hoverState, frame, 1);
assert.match(hoverText, /线路 4[\s\S]*第 2 档/);
assert.doesNotMatch(hoverText, /修改前/, "an evaluated route is current even while another route waits for review");
assert.match(hoverText, /线路曲折系数 K [^\n]+ · 杆塔造价估算（万元） [^\n]+\n线路长度 [^\n]+ · 跨越长度/);
assert.doesNotMatch(hoverText, /转角总和/);
assert.equal(hoverText.includes("净空未校核"), false);
assert.doesNotMatch(hoverText, /既有线路/);
const crossingHover = routingHoverText({ kind: "route", route_id: solution.id }, {
  ...hoverState, routes: [{ ...hoverRoute, existing_line_crossing_length_m: 4.5, existing_line_crossing_count: 1 }],
}, frame, 1);
assert.match(crossingHover, /既有线路影响带 4\.5 m · 既有线路平面交叉 1 次/);
const towerHover = routingHoverText(towerFeature.properties, hoverState, frame);
assert.match(towerHover, /塔位 1[\s\S]*地面海拔 1\.00 m[\s\S]*塔基高差 0\.25 m · 最大坡度 3\.0°/);
assert.doesNotMatch(towerHover, /转角|逐档|距建筑/);
assert.deepEqual(towerEngineeringDetails(hoverRoute, 0), ["水平转角 8.0°"]);
const flat = towerReadings({ ...hoverRoute, tower_ranges_m: [0], tower_slopes_deg: [0] }, 1, frame);
assert.deepEqual([flat.relief, flat.slope], ["0.00 m", "0.0°"]);
assert.equal(towerReadings(hoverRoute, 0, frame), null);
const rangeLine = { ...hoverRoute, tower_ranges_m: [0, 1.75, 1.75] };
assert.deepEqual(worstTowerRelief(rangeLine), { number: 2, rangeM: 1.75, partial: false });
assert.deepEqual(worstTowerRelief({ ...rangeLine, tower_ranges_m: [null, 0] }), { number: 2, rangeM: 0, partial: true });
for (const ranges of [[], [null], undefined]) assert.equal(worstTowerRelief({ ...rangeLine, tower_ranges_m: ranges }), null);
assert.equal(worstTowerRelief({ ...rangeLine, constraint_review_pending: true }), null);
const generated = { ...hoverRoute, terrain_refinement: { tower_ranges_before_m: [2.4], tower_ranges_after_m: [.25],
  tower_displacements_m: [30], moved_towers: 1 } };
assert.deepEqual(towerReadings(generated, 1, frame).generation, { before: 2.4, after: .25, displacement: 30 });
assert.equal(towerReadings({ ...generated, constraint_review_pending: true }, 1, frame).generation, null);
assert.equal(towerReadings({ ...generated, terrain_refinement: { ...generated.terrain_refinement, tower_displacements_m: undefined } }, 1, frame).generation.displacement, null);
const locatedRoute = { ...hoverRoute, points: hoverRoute.points.map((p, i) => ({ ...p, longitude_deg: 120 + i / 100,
  latitude_deg: 27 + i / 10, z: i === 0 ? 0 : -3.25 })) };
const towerText = route => routingHoverText(towerFeature.properties, { ...hoverState, routes: [route] }, frame);
assert.match(towerText(locatedRoute), /经度 120\.0100000° · 纬度 27\.1000000°\n地面海拔 -3\.25 m/);
assert.match(towerText({ ...locatedRoute, constraint_review_pending: true }), /地面海拔 -3\.25 m[\s\S]*待重新评价/);
const steelRoute = setTowerType(locatedRoute, 1, "steel_pipe");
assert.notEqual(routeGeometryKey(steelRoute), routeGeometryKey(locatedRoute));
assert.equal(steelRoute.objectives.tower_investment_wan, null);
assert.equal(moveTower(steelRoute, 1, {x: 10, y: 12}).points[1].tower_type_override, "steel_pipe");
const insertedType = addTower(steelRoute, {x: locatedRoute.points[0].x, y: locatedRoute.points[0].y});
assert.equal(insertedType.points[2].tower_type_override, "steel_pipe");
assert.equal(deleteTower(insertedType, 1).points[1].tower_type_override, "steel_pipe");
assert.equal(routeGeometryKey(setTowerType(steelRoute, 1, null)), routeGeometryKey(locatedRoute));
const movedTowerRoute = moveTower(locatedRoute, 1, { x: 10, y: 12 });
assert.equal(movedTowerRoute.points[1].longitude_deg, undefined);
assert.equal(movedTowerRoute.points[1].latitude_deg, undefined);
assert.equal(movedTowerRoute.points[0], locatedRoute.points[0]);
assert.match(towerText(movedTowerRoute), /地面海拔 待重新评价/);
assert.deepEqual([towerReadings(movedTowerRoute, 1, frame).relief, towerReadings(movedTowerRoute, 1, frame).slope], [null, null]);
assert.deepEqual(towerEngineeringDetails(movedTowerRoute, 0), []);
assert.ok(towerText(movedTowerRoute).includes(frame.localToLngLat({ x: 10, y: 12 }).lng.toFixed(7)));
assert.equal(addTower(movedTowerRoute, { x: 15, y: 12 }).points.filter(p => p.z === null).length, 2);
const originalTowers = towerIdentities(movedTowerRoute);
const insertedRoute = addTower(movedTowerRoute, { x: 15, y: 12 });
const insertedIndex = insertedRoute.adjustment_point_ids.findIndex(id => !originalTowers.includes(id));
assert.ok(insertedIndex > 0);
assert.deepEqual(towerIdentities(moveTower(insertedRoute, insertedIndex, { x: 16, y: 15 })), insertedRoute.adjustment_point_ids);
assert.deepEqual(towerIdentities(deleteTower(insertedRoute, insertedIndex)), originalTowers);
assert.match(towerText({ ...locatedRoute, points: locatedRoute.points.map(p => ({ ...p, z: null })) }), /地面海拔 无高程数据/);
const endpointText = routingHoverText({ kind: "endpoint", endpoint: "start", route_id: locatedRoute.id },
  { ...hoverState, start: locatedRoute.points[0], routes: [locatedRoute] }, frame);
assert.match(endpointText, /经度 120\.0000000°[\s\S]*地面海拔 0\.00 m/);
const storedCsv = routingCsv({ ...bundle, routes: [locatedRoute] });
assert.deepEqual(csvGeographicPoints(storedCsv)[1], { 经度: 120.01, 纬度: 27.1, 高程: -3.25, 类型: "塔位" });
const {snapshotRoute} = await import("../../.tmp-routing/routing/route_favorites.js");
const engineeringSettings = {engineering_rules_version:1,voltage_kv:220,highrise_clearance_m:15,
  parallel_line_clearance_m:15,icing_return_period_years:50,icing_map_version:defaults.routing_engineering.icing_map_version,
  icing_thresholds_m:defaults.routing_engineering.icing_thresholds_m};
const iceCost = {tower_number:1,tower_type:"straight",terrain:"flat",iced:null,icing_region:"south",icing_region_status:"inferred",
  icing_thickness_mm:[5,10],icing_return_period_years:50,icing_map_version:engineeringSettings.icing_map_version};
const iceRoute = {...locatedRoute, tower_costs:[iceCost], spans:[{horizontal_m: 1, highrise_clearance:{gap_m:12,limit_m:15,cluster_id:"南部A"}}]};
const savedEngineering = snapshotRoute(iceRoute, engineeringSettings);
assert.deepEqual(savedEngineering.parameters,engineeringSettings);
assert.deepEqual(savedEngineering.report.tower_costs[0],iceCost);
assert.deepEqual(savedEngineering.report.spans[0].highrise_clearance,iceRoute.spans[0].highrise_clearance);
assert.match(towerEngineeringDetails(iceRoute,0).join(" "), /南部.*5–10 mm.*50 年/);
assert.match(towerEngineeringDetails({...iceRoute,tower_costs:[{...iceCost,icing_region:null,icing_region_status:"needs_review",icing_thickness_mm:null}]},0).join(" "),/冰区待核.*冰厚待核/);
const engineeringCsv=routingCsv({...bundle,routes:[iceRoute]},engineeringSettings);
assert.match(engineeringCsv,/边导线净距/); assert.match(engineeringCsv,/南部A/);
assert.deepEqual(csvGeographicPoints(engineeringCsv)[1]["冰厚档(mm)"],[5,10]);

const { editedMultipliers, isIcingMultipliers, towerColumns } = await import("../../.tmp-routing/routing/icing_pricing.js");
const initialTable = Object.fromEntries(towerColumns.map(([kind]) => [kind, [1,1.5,1.5,1.5,1.5,1.5,1.5,1.5]]));
const basePrices = Object.fromEntries(towerColumns.map(([kind]) => [kind, sceneProfile[kind + "_wan"]]));
const customized = editedMultipliers(initialTable, basePrices, { "mountain_straight-1": {unit:"amount",text:"61.7"},
  "steel_pipe-7": {unit:"multiplier",text:"0"} });
assert.equal(customized.mountain_straight[1], 61.7 / 45);
assert.equal(customized.steel_pipe[7], 0);
assert.equal(initialTable.mountain_straight[1], 1.5);
assert.ok(isIcingMultipliers(customized));
for (const text of ["", "-1", "Infinity"]) {
  assert.equal(editedMultipliers(initialTable, basePrices, {"steel_pipe-2":{unit:"multiplier",text}}), null);
}
assert.equal(isIcingMultipliers({...customized, steel_pipe:[1,1]}), false);
const archived = RoutingEdit.fromTask({...task, ...engineeringSettings, icing_cost_multipliers:customized}).defaults(schema);
assert.deepEqual(archived.task("test","review",frame).icing_cost_multipliers, customized);
assert.equal(archived.searchTask("test","search",frame).icing_cost_multipliers, undefined);
assert.equal(RoutingEdit.fromTask({...task, ...engineeringSettings}).task("test","old",frame).icing_cost_multipliers, undefined);
const pricedTask = {...engineeringSettings, icing_cost_multipliers:customized};
const provisionalRoute = {...iceRoute, tower_costs:[{...iceCost, icing_region_status:"needs_review", icing_thickness_mm:null,
  icing_cost_provisional:true, icing_cost_multiplier:1.25, base_wan:100, investment_wan:125}]};
assert.deepEqual(snapshotRoute(provisionalRoute, pricedTask).parameters.icing_cost_multipliers, customized);
assert.match(towerEngineeringDetails(provisionalRoute,0).join(" "), /计价系数 ×1.25（暂估）/);
const provisionalCsvPoint = csvGeographicPoints(routingCsv({...bundle,routes:[provisionalRoute]},pricedTask))[1];
assert.equal(provisionalCsvPoint.覆冰计价系数,1.25);
assert.equal(provisionalCsvPoint.冰厚待核暂估,true);
const {provisionalBudgetNote} = await import("../../.tmp-routing/routing/routing_result.js");
assert.equal(provisionalBudgetNote(provisionalRoute),"（含 1 基覆冰暂估）");
assert.equal(provisionalBudgetNote(iceRoute),"");

const [storedHeader, storedRow] = csvRows(storedCsv);
assert.equal(storedRow[storedHeader.indexOf("线路曲折系数 K")], routeTortuosity(locatedRoute).k.toFixed(3));
assert.equal(JSON.parse(routingJson({ ...bundle, routes: [locatedRoute] }, {})).routes[0].points[1].longitude_deg, 120.01);
const overlapping = focusedTowers.map(feature => ({ ...feature, geometry: { type: "Point", coordinates: [10, 10] } }));
const hitMap = { getLayer: () => true, queryRenderedFeatures: () => overlapping, project: ([x, y]) => ({ x, y }) };
assert.equal(routingPointAt(hitMap, { x: 10, y: 10 }, "route-2").properties.route_id, "route-2");
overlapping[1].geometry.coordinates = [16, 10];
assert.equal(routingPointAt(hitMap, { x: 10, y: 10 }, "route-2").properties.route_id, "route-1");
assert.match(routingHoverText({ kind: "endpoint", endpoint: "start" }, hoverState, frame), /起点（当前接入点）[\s\S]*经度[\s\S]*纬度/);
assert.equal(routingHoverText({ kind: "tower", route_id: "missing", point_index: 1 }, hoverState, frame), null);
assert.equal(routingFeatures(frame, { ...state, active: false }).features.length, 0);
const regionFeatures = routingFeatures(frame, { ...state, regions: [{ kind: "no_cross", index: 3,
  points: [{ x: 2, y: 2 }, { x: 8, y: 2 }, { x: 8, y: 8 }] }] }).features;
assert.equal(regionFeatures.find((feature) => feature.properties.kind === "zone").properties.region_index, 3);
const reviewedZone = { id: "cluster-1", rings: [[[1, 1], [10, 1], [10, 10], [1, 10], [1, 1]],
  [[2, 2], [2, 3], [3, 3], [3, 2], [2, 2]]] };
for (const stage of ["candidate", "selected", "active"]) {
  const cluster = routingFeatures(frame, { ...state, clusters: [{ zone: reviewedZone, stage, pendingRemoval: false, selectable: true }] })
    .features.find(f => f.properties.kind === "building-cluster");
  assert.equal(cluster.geometry.coordinates.length, 2);
  assert.equal(cluster.properties.cluster_id, reviewedZone.id);
  assert.equal(cluster.properties.region_index, undefined);
  assert.equal(cluster.properties.region_id, stage === "active" ? reviewedZone.id : undefined);
  assert.equal(cluster.properties.region_kind, stage === "active" ? "building_cluster" : undefined);
  assert.equal(cluster.properties.color, { candidate: "#f6b83e", selected: "#2dbaea", active: "#e76887" }[stage]);
}
assert.equal(regionFeatures.find((feature) => feature.properties.kind === "zone").properties.color, "#ff5a6a");
for (const kind of ["no_tower", "no_cross"]) {
  const zone = routingFeatures(frame, { ...state, mode: kind, draft: [{ x: 1, y: 1 }, { x: 2, y: 2 }],
    regions: [{ kind, index: 0, points: [{ x: 2, y: 2 }, { x: 8, y: 2 }, { x: 8, y: 8 }] }] }).features;
  const color = kind === "no_tower" ? "#a96432" : "#ff5a6a";
  assert.ok(zone.filter((feature) => feature.properties.kind === "zone").every((feature) => feature.properties.color === color));
}
assert.deepEqual(regionFeatures.filter((feature) => feature.properties.kind === "endpoint").map((feature) => feature.properties.endpoint), ["start", "end"]);
let painted, uploads = 0, projections = 0;
const source = { setData(data) { painted = data; uploads++; } };
const mapLayers = new Map([
  ["routing-lines", {}],
  ["routing-boundaries", { filter: ["!=", ["get", "kind"], "route"] }],
  ["routing-points", { filter: ["==", ["geometry-type"], "Point"] }],
]);
const fakeMap = {
  getSource() { return source; },
  getLayer(id) { return mapLayers.get(id); },
  addLayer(layer, before) {
    const anchor = ["routing-violation-lines", "routing-iced-towers", "routing-turn-towers", "routing-steel-towers"].includes(layer.id) ? "routing-points"
      : layer.id === "routing-existing-highlight" ? "routing-lines" : "routing-boundaries";
    assert.equal(before, anchor);
    mapLayers.set(layer.id, layer);
  },
  getFilter(id) { return mapLayers.get(id).filter; },
  setFilter(id, filter) { mapLayers.get(id).filter = filter; },
  getPaintProperty(id, key) { return mapLayers.get(id).paint?.[key]; },
  setLayoutProperty(id, key, value) { (mapLayers.get(id).layout ??= {})[key] = value; },
  setPaintProperty(id, key, value) { (mapLayers.get(id).paint ??= {})[key] = value; },
};
const measuredFrame = { localToLngLat(point) { projections++; return frame.localToLngLat(point); } };
const visible = { ...state, routes: unsortedRoutes, selectedId: "route-1", towerRouteIds: unsortedRoutes.map(({ id }) => id) };
syncRoutingLayer(fakeMap, measuredFrame, visible);
assert.equal(painted.features.filter((item) => item.properties.kind === "route").length, unsortedRoutes.length);
assert.deepEqual(fakeMap.getFilter("routing-steel-towers"), ["==", ["get", "tower_type"], "steel_pipe"]);
const firstProjection = projections;
const firstUpload = uploads;
const firstFootprint = painted.features.find(({ properties }) => properties.kind === "footprint").geometry;
syncRoutingLayer(fakeMap, measuredFrame, { ...visible, start: { ...visible.start }, routes: [...unsortedRoutes],
  selectedId: "route-3", compared: ["route-2", "route-3"] });
assert.equal(uploads, firstUpload, "selection and comparison leave unchanged geometry in the source");
assert.equal(projections, firstProjection);
const selectedRule = ["==", ["get", "route_id"], "route-3"];
const comparisonRule = ["in", ["get", "route_id"], ["literal", ["route-2", "route-3"]]];
assert.deepEqual(mapLayers.get("routing-lines").layout["line-sort-key"], ["case", selectedRule, 2, comparisonRule, 1, 0]);
assert.deepEqual(fakeMap.getPaintProperty("routing-lines", "line-color"), ["case", selectedRule, "#49e4cf",
  ["match", ["get", "route_id"], "route-2", routingCompareColor(0), "route-3", routingCompareColor(1), "#ba9cfa"]]);
syncRoutingLayer(fakeMap, measuredFrame, { ...visible, routes: [unsortedRoutes[0]] });
assert.equal(projections - firstProjection, 2, "changing the visible list only projects the two editable endpoints");
assert.equal(painted.features.find(({ properties }) => properties.kind === "footprint").geometry, firstFootprint);
syncRoutingLayer(fakeMap, measuredFrame, { ...visible, towerRadius: 1 });
assert.notEqual(painted.features.find(({ properties }) => properties.kind === "footprint").geometry, firstFootprint);
const otherFrame = { localToLngLat: (point) => ({ lng: point.x, lat: point.y }) };
syncRoutingLayer(fakeMap, otherFrame, visible);
assert.deepEqual(painted.features.find(({ properties }) => properties.kind === "route").geometry.coordinates[0],
  [visible.routes[0].points[0].x, visible.routes[0].points[0].y]);
syncRoutingLayer(fakeMap, frame, { ...state, corridorView: { bands: [], paddingM: 12, focusedGroupId: null, showTowerDensity: false } });
syncRoutingLayer(fakeMap, frame, { ...state, highriseClearance:12, corridorView:{ bands:[],paddingM:12,focusedGroupId:null,showTowerDensity:false } });
const setbackWidth=fakeMap.getPaintProperty("routing-highrise-setback","line-width");
assert.deepEqual(fakeMap.getFilter("routing-highrise-setback"),["==",["get","region_kind"],"building_cluster"]);
const densityWidth = fakeMap.getPaintProperty("routing-corridor-density", "line-width");
const leftWorld = maplibre.MercatorCoordinate.fromLngLat(frame.localToLngLat({ x: 0, y: 0 }));
const rightWorld = maplibre.MercatorCoordinate.fromLngLat(frame.localToLngLat({ x: 24, y: 0 }));
const projectedDiameter = Math.hypot(rightWorld.x - leftWorld.x, rightWorld.y - leftWorld.y) * 512 * 2 ** 8;
assert.ok(Math.abs(setbackWidth[4] * 2 ** 8 / projectedDiameter - 1) < .005, "setback band outside the polygon has the requested local radius");
assert.ok(Math.abs(densityWidth[4] / projectedDiameter - 1) < .005, "corridor diameter agrees with 24 local metres in MapLibre pixels");
assert.ok(JSON.stringify(fakeMap.getFilter("routing-boundaries")).includes("corridor-density"), "hot reload excludes density bands from outlines");
assert.ok(JSON.stringify(fakeMap.getFilter("routing-points")).includes("corridor-tower-density"), "hot reload keeps heatmap samples out of tower markers");
assert.deepEqual(validateStyleMin({ version: 8,
  sources: { routing: { type: "geojson", data: { type: "FeatureCollection", features: [] } } },
  layers: [mapLayers.get("routing-tower-density"), mapLayers.get("routing-corridor-density")],
}), [], "corridor density layers pass MapLibre style validation");
assert.equal(painted.features.filter((item) => item.properties.kind === "route").length, 1);

assert.equal(fakeMap.getPaintProperty("routing-lines", "line-opacity").at(-1), 1);
const corridorState = { ...visible, corridorView: { bands: [{ id: "a", routes: [selectedWithCrossing] }],
  paddingM: 12, focusedGroupId: null, showTowerDensity: false } };
measuredFrame.ring = () => frame.ring();
syncRoutingLayer(fakeMap, measuredFrame, corridorState);
const corridorGeometry = painted.features.find(({ properties }) => properties.kind === "corridor-density").geometry;
const corridorUploads = uploads;
const corridorProjections = projections;
syncRoutingLayer(fakeMap, measuredFrame, { ...corridorState, compared: ["route-2"] });
assert.equal(uploads, corridorUploads, "comparison does not reupload the corridor geometry");
assert.equal(projections, corridorProjections, "comparison does not reproject corridor routes");
syncRoutingLayer(fakeMap, measuredFrame, { ...corridorState, corridorView: { ...corridorState.corridorView, focusedGroupId: "a" } });
assert.equal(painted.features.some(({ properties }) => properties.kind === "corridor-density"), false,
  "focusing the same routes removes the overview band");
syncRoutingLayer(fakeMap, measuredFrame, corridorState);
assert.equal(painted.features.find(({ properties }) => properties.kind === "corridor-density").geometry, corridorGeometry);
syncRoutingLayer(fakeMap, measuredFrame, { ...corridorState, corridorView: { ...corridorState.corridorView, showTowerDensity: true } });
assert.equal(painted.features.find(({ properties }) => properties.kind === "corridor-density").geometry, corridorGeometry);
assert.equal(painted.features.filter(({ properties }) => properties.kind === "corridor-tower-density").length, 1);
syncRoutingLayer(fakeMap, frame, { ...state, routes: [selectedWithCrossing], towerRouteIds: [solution.id], selectedId: solution.id });
assert.equal(painted.features.filter(({ properties }) => properties.kind === "existing-crossing").length, 1);
syncRoutingLayer(fakeMap, frame, { ...state, routes: [selectedWithCrossing], towerRouteIds: [solution.id], selectedId: null });
assert.equal(painted.features.filter(({ properties }) => properties.kind === "existing-crossing").length, 0);
syncRoutingLayer(fakeMap, measuredFrame, null);
assert.equal(painted.features.length, 0, "clearing a routing layer must not leave a line on the shared map");
assert.equal(solution.objectives.length_3d_m, 30);
const generation = new SolutionGeneration(); const previous = generation.capture(); generation.advance();
assert.equal(generation.isCurrent(previous), false);
const violationRoute = { ...solution, is_feasible: false, violations: {
  blocked_tower_count: 2, forbidden_crossing_count: 2, span_excess_m: 50, turn_excess_rad: 0.1,
  tower_overlap_m: 0.4, outside_tower_count: 1, invalid_dem_count: 2, invalid_geometry: 2,
}, violation_details: [
  { kind: "blocked", tower: 8 }, { kind: "blocked", tower: 5 },
  { kind: "forbidden_crossing", span: 7 }, { kind: "forbidden_crossing", span: 3 },
  { kind: "span_excess", span: 3, length_m: 450, limit_m: 400 },
  { kind: "turn_excess", tower: 5, angle_deg: 95.6, limit_deg: 90 },
  { kind: "tower_overlap", towers: [6, 8], overlap_m: 0.2 }, { kind: "tower_overlap", towers: [4, 5], overlap_m: 0.2 },
  { kind: "outside", tower: 6 },
  { kind: "invalid_dem", tower: 2 }, { kind: "invalid_dem", endpoint: "start" },
  { kind: "invalid_geometry", span: 4 }, { kind: "invalid_geometry", span: 3 },
] };
assert.deepEqual(routingViolationLines(violationRoute), [
  "禁止落塔：第5、8基塔的塔基与不可建区域冲突。",
  "第3、7档线路触及禁跨区。",
  "档距超限：第3档档距450 m，超过上限400 m。",
  "转角超限：第5基塔转角95.6°，超过上限90°。",
  "塔基重叠：第4基塔与第5基塔、第6基塔与第8基塔的塔基重叠。",
  "场景越界：第6基塔的塔基超出场景边界。",
  "高程无效：起点、第2基塔高程数据缺失或无效。",
  "无效几何：第3、4档长度为0。",
]);
assert.match(routingViolationLines({...violationRoute, violation_details: [{kind: "self_intersection"}]})[0], /卡口顺序/);
const threeSpans = ["start", "tower", "tower", "end"].map((role, x) => ({ x, y: 0, role }));
for (const [span, endpoints] of [[1, "起点到1号塔"], [2, "1号塔到2号塔"], [3, "2号塔到终点"]]) {
  const single = { ...violationRoute, points: threeSpans, violation_details: [{ kind: "forbidden_crossing", span }] };
  assert.deepEqual(routingViolationLines(single), [`第${span}档（${endpoints}）的线路触及禁跨区。`]);
}
const highriseReport = {...violationRoute, points: threeSpans, violation_details: [{kind:"highrise_clearance", span:2, gap_m:9.8, limit_m:10, cluster_id:"小区A"}]};
assert.match(routingViolationLines(highriseReport)[0], /第2档.*小区A.*9.8.*10 m/);
assert.deepEqual(violationHighlight(highriseReport).spans, [2]);
const parallelDetail = {kind: "parallel_clearance", span: 2, gap_m: 4.99, limit_m: 5, angle_deg: 10, limit_deg: 30};
const parallelReport = {...violationRoute, points: threeSpans, violation_details: [parallelDetail]};
assert.match(routingViolationLines(parallelReport)[0], /第2档.*夹角.*10.*4.99.*5 m/);
assert.match(routingViolationLines({...parallelReport, violation_details: [{...parallelDetail, gap_m: 4.99999}]})[0], /略低于/);
const directCrossing = { ...violationRoute, points: [threeSpans[0], threeSpans[3]], violation_details: [{ kind: "forbidden_crossing", span: 1 }] };
assert.deepEqual(routingViolationLines(directCrossing), ["第1档（起点到终点）的线路触及禁跨区。"]);
assert.equal(routingViolationLines(violationRoute).some((line) => line.includes("累计") || line.includes("存在")), false);
assert.equal(routingViolationSummary(violationRoute).startsWith("禁止落塔："), true);
assert.deepEqual(routingViolationLines({ ...violationRoute, manual_edit_pending_evaluation: true }), []);
assert.deepEqual(routingViolationLines({ ...violationRoute, constraint_review_pending: true }), []);
assert.deepEqual(routingViolationLines({ ...violationRoute, evaluation_error: "失败" }), []);
assert.deepEqual(routingViolationLines({ ...solution, is_feasible: true, violation_details: [] }), []);
for (const [water_gap_m, text] of [[4.999, "4.999 m，低于要求的 5 m"], [4.9999, "略低于 5 m"]]) {
  const detail = {kind: "blocked", tower: 1, water_gap_m, limit_m: 5};
  assert.deepEqual(routingViolationLines({...violationRoute, violation_details: [detail]}), [`第1基塔的外缘距水体 ${text}。`]);
}
const legacyRoute = { ...solution, is_feasible: false, violations: { blocked_tower_count: 2, span_excess_m: 12.5 },
  spans: [{ horizontal_m: 450, length_3d_m: 450, crossing_3d_m: 0 }], turns_deg: [95.6] };
const legacyLimits = { max_span_m: 400, max_turn_deg: 90 };
const legacyLines = routingViolationLines(legacyRoute, legacyLimits);
assert.deepEqual(routingViolationLines({ ...legacyRoute, violation_details: [{ kind: "blocked" }] }, legacyLimits), legacyLines);
assert.equal(legacyLines.some((line) => line.includes("第1档水平档距")), true);
assert.equal(legacyLines.some((line) => line.includes("累计超出")), false);
assert.equal(legacyLines.some((line) => line.includes("存在 2 处违反禁止落塔")), true);
assert.equal(routingViolationSummary(legacyRoute, { max_span_m: 400, max_turn_deg: 90 }), legacyLines.join("；"));
assert.equal(csvRows(routingCsv({ ...bundle, routes: [violationRoute] }))[1].at(-2), routingViolationLines(violationRoute).join("；"));
assert.equal(csvRows(routingCsv({ ...bundle, routes: [legacyRoute] }, { max_span_m: 400, max_turn_deg: 90 }))[1].at(-2).includes("blocked_tower_count"), false);
assert.equal(routingViolationSummary(legacyRoute).includes("blocked_tower_count"), false);
assert.equal(routingViolationSummary({ ...legacyRoute, is_feasible: true }), "");
assert.equal(routingViolationSummary({ ...legacyRoute, manual_edit_pending_evaluation: true }), "");
assert.deepEqual(violationHighlight(violationRoute), { towers: [2, 4, 5, 6, 8], spans: [3, 4, 7], endpoints: ["start"] });
assert.deepEqual(violationHighlight({ ...violationRoute, is_feasible: true }), { towers: [], spans: [], endpoints: [] });
const editedAway = moveTower(violationRoute, 1, { x: 12, y: 8 });
assert.equal(editedAway.violation_details, undefined);
assert.equal(editedAway.manual_edit_pending_evaluation, true);
assert.deepEqual(violationHighlight(editedAway), { towers: [], spans: [], endpoints: [] });
const restoredGeometry = restoreInitialGeometry({ ...violationRoute, baseline_points: solution.points });
assert.equal(restoredGeometry.manual_edit_pending_evaluation, true);
assert.deepEqual(violationHighlight(restoredGeometry), { towers: [], spans: [], endpoints: [] });
const mapRoute = { ...solution, is_feasible: false, violation_details: [
  { kind: "blocked", tower: 1 },
  { kind: "span_excess", span: 1, length_m: 20, limit_m: 10 },
  { kind: "forbidden_crossing", span: 2 },
  { kind: "invalid_dem", endpoint: "start" },
] };
const reference = { kind: "near", severe_count: 1, locations: 2, route: {
  ...mapRoute, id: "near-01", is_pareto: false, violation_details: [
    {kind: "blocked", tower: 1, severe: true, blocked_by: ["road"]},
    {kind: "span_excess", span: 1, length_m: 20, limit_m: 10, shortfall_m: 10, severe: false},
  ],
} };
const noResult = { ...bundle, routes: [], references: [reference] };
assert.equal(parseRoutingResult(JSON.stringify(noResult), "test", info).routes.length, 0);
for (const change of [{ is_feasible: true }, { is_pareto: true }, {violation_details: []}]) {
  assert.throws(() => parseRoutingResult(JSON.stringify({ ...noResult,
    references: [{ ...reference, route: { ...reference.route, ...change } }] }), "test", info), /参考/);
}
const trialReference = {
  kind: "relocated", endpoint: "end", distance_m: 3, locations: 0, severe_count: 0,
  original: { x: 31, y: 8, longitude_deg: 120.2, latitude_deg: 27.5 },
  route: { ...solution, id: "trial-01", is_pareto: false, number: 2, violation_details: [],
    points: solution.points.map(p => ({ ...p, longitude_deg: 120.1, latitude_deg: 27.5 })) },
};
const trialBundle = { ...noResult, references: [reference, trialReference] };
assert.equal(parseRoutingResult(JSON.stringify(trialBundle), "test", info).references.length, 2);
for (const change of [{endpoint: "both"}, { distance_m: 0 }, { distance_m: 4 }, {route: reference.route}]) {
  assert.throws(() => parseRoutingResult(JSON.stringify({ ...noResult,
    references: [{ ...trialReference, ...change }] }), "test", info), /参考|试移/);
}
assert.throws(() => parseRoutingResult({ ...trialBundle, routes: [solution] }, "test", info), /混合/);
const relaxation = { original_highrise_clearance_m: 10, original_road_setback_m: 10, step_m: 0.5, cap_m: 0, highrise_clearance_m: 0,
  road_setback_m: 0, stricter: { cap_m: 0.5, highrise_clearance_m: 0.5, road_setback_m: 0.5, outcome: "not_found" }, levels: [] };
assert.equal(parseRoutingResult({ ...bundle, relaxation }, "test", info).relaxation.cap_m, 0);
assert.equal(parseRoutingResult({ ...bundle, routes: [], relaxation: { ...relaxation, cap_m: null, stricter: null } }, "test", info).routes.length, 0);
const judged = { ...violationRoute, original_issues: { feasible: false, locations: 1, severe_count: 1, details: [] } };
assert.equal(moveTower(judged, 1, { x: 12, y: 8 }).original_issues, undefined);
for (const change of [{ cap_m: null }, { levels: undefined }, { step_m: Number.NaN }, { highrise_clearance_m: undefined }])
  assert.throws(() => parseRoutingResult({ ...bundle, relaxation: { ...relaxation, ...change } }, "test", info), /放宽/);
const trialFeatures = routingFeatures(frame, { ...state, routes: [], reference: trialReference }).features;
assert.ok(trialFeatures.some(f => f.properties.kind === "trial-displacement"));
assert.ok(trialFeatures.some(f => f.properties.kind === "trial-endpoint"));
assert.ok(!trialFeatures.some(f => f.properties.kind === "route" || f.properties.violation));
const ghost = routingFeatures(frame, { ...state, routes: [], reference }).features;
assert.equal(ghost.filter(f => f.properties.kind === "reference-line").length, 1);
assert.equal(ghost.filter(f => f.properties.kind === "violation-span").length, 1);
assert.ok(ghost.some(f => f.properties.kind === "reference-tower" && f.properties.violation));
assert.ok(!ghost.some(f => f.properties.kind === "route" || f.properties.kind === "tower"));
const marked = routingFeatures(frame, { ...state, routes: [mapRoute], selectedId: mapRoute.id, towerRouteIds: [mapRoute.id] }).features;
assert.equal(marked.find((feature) => feature.properties.kind === "tower").properties.violation, true);
assert.equal(marked.find((feature) => feature.properties.kind === "tower").properties.color, "#ff3b30");
assert.equal(marked.find((feature) => feature.properties.kind === "footprint").properties.color, "#ff3b30");
assert.deepEqual(marked.filter((feature) => feature.properties.kind === "violation-span").map((feature) => feature.geometry.coordinates.length), [2, 2]);
assert.equal(marked.find((feature) => feature.properties.endpoint === "start").properties.violation, true);
assert.equal(marked.find((feature) => feature.properties.endpoint === "end").properties.violation, undefined);
const clearedMarks = routingFeatures(frame, { ...state, routes: [editedAway], selectedId: editedAway.id, towerRouteIds: [editedAway.id] }).features;
assert.equal(clearedMarks.some((feature) => feature.properties.kind === "violation-span" || feature.properties.violation), false);
const otherRoute = { ...solution, id: "route-2" };
const switched = routingFeatures(frame, { ...state, routes: [mapRoute, otherRoute], selectedId: "route-2",
  towerRouteIds: [mapRoute.id, otherRoute.id] }).features;
assert.equal(switched.some((feature) => feature.properties.kind === "violation-span"), false);
assert.equal(switched.find((feature) => feature.properties.kind === "tower" && feature.properties.route_id === mapRoute.id).properties.violation, undefined);
const reviewedAgain = { ...mapRoute, is_feasible: true, violation_details: [] };
assert.equal(routingFeatures(frame, { ...state, routes: [reviewedAgain], selectedId: reviewedAgain.id }).features
  .some((feature) => feature.properties.kind === "violation-span" || feature.properties.violation), false);
assert.equal(parseRoutingResult({ ...bundle, routes: [mapRoute] }, "test", info).routes[0].violation_details.length, 4);
assert.throws(() => parseRoutingResult({ ...bundle, routes: [{ ...mapRoute, violation_details: [{ kind: "blocked", tower: 9 }] }] }, "test", info), /约束违反明细/);
assert.equal(parseRoutingResult(bundle, "test", info).routes[0].violation_details, undefined);
console.log("routing: coordinate inputs, separate zones, task roundtrip, result identity and map features passed");

const hybrid = new RoutingEdit().defaults(schema).algorithmParameter("search_strategy", "pilot_reference")
  .pilotParameter("initialization_mode", "hybrid").toggleRrt(true).toggleRrt(false);
assert.deepEqual(hybrid.pilotParameters.enabled_mechanisms, cpuMechanisms.filter((item) => item !== "rrt"));
assert.deepEqual(hybrid.pilotParameter("initialization_mode", "legacy").pilotParameters.enabled_mechanisms,
  cpuMechanisms.filter((item) => item !== "rrt" && item !== "astar"));

const fullEdit = RoutingEdit.fromTask({ ...task, algorithm: { ...referenceEdit.algorithm, pilot: {
  ...referenceEdit.pilotParameters, initialization_mode: "hybrid", enabled_mechanisms: ["astar", "rrt", "elite_local_search", "global_injection"] } } });
assert.match(fullEdit.mechanismSummary, /多尺度 A\*、RRT、精英 VNS、全局注入/);
assert.deepEqual(fullEdit.toggleRrt(false).pilotParameters.enabled_mechanisms, ["astar", "elite_local_search", "global_injection"]);
assert.equal(fullEdit.algorithmParameter("search_strategy", "standard").mechanismSummary, "未启用迁移组件");

function previewRoute(id, x, tower) {
  return { id, objectives: { tower_investment_wan: tower, tower_count: tower, length_3d_m: 1000 + x, bend_sum_rad: 0.1, crossing_3d_m: 10 + x },
    is_feasible: true, is_pareto: true, violations: {}, points: [{ x, y: 0, z: null, role: "start" }, { x, y: 8, z: null, role: "tower" }, { x, y: 16, z: null, role: "end" }],
    spans: [{ horizontal_m: 8, length_3d_m: null, crossing_3d_m: null }, { horizontal_m: 8, length_3d_m: null, crossing_3d_m: null }],
    turns_deg: [1], tower_slopes_deg: [null] };
}
const previewRoutes = [previewRoute("E1-151929", 0, 9), previewRoute("E1-145323", 90, 9), previewRoute("E1-119812", 200, 5)];
const previewText = JSON.stringify({ schema_version: 1, problem_type: "routing", scene_name: "scene", frame: info, routes: previewRoutes });
const groupsText = JSON.stringify({ groups: [
  { group_id: "group-E1-151929", representative_route_id: "E1-151929", member_route_ids: ["E1-151929", "E1-145323"], member_count: 2, group_risk_flags: ["TOWER_OFFSET", "CROSSING_OBJECTS_DATA_MISSING"], engineering_review_status: "NOT_REVIEWED", max_tower_offset_m: 93.4 },
  { group_id: "group-E1-119812", representative_route_id: "E1-119812", member_route_ids: ["E1-119812"], member_count: 1, group_risk_flags: ["CROSSING_OBJECTS_DATA_MISSING"], engineering_review_status: "NOT_REVIEWED", max_tower_offset_m: 0 },
] });
const manifestText = JSON.stringify({
  schema_version: 1, status: "complete", all_pareto_count: 3, a5_group_count: 2,
  filtered_count: 2, filtered_route_ids: ["E1-151929", "E1-119812"], max_tortuosity: 1.5,
});
const portfolio = parseRoutingPortfolio(manifestText, previewText, groupsText, null, "scene", info);
assert.equal(portfolio.counts.filtered, 2);
assert.equal(routingFileRoutes(portfolio, bundle.routes).length, 2);
assert.equal(routingFileRoutes({ ...portfolio, filteredRouteIds: [] }, bundle.routes).length, 0);
assert.equal(routingFileRoutes({ ...portfolio, filteredRouteIds: null }, bundle.routes).length, 0);
assert.equal(routingFileRoutes({ ...portfolio, status: "failed" }, bundle.routes).length, 0);
assert.equal(routingFileRoutes(null, bundle.routes).length, bundle.routes.length);
assert.deepEqual(routingBatchReviewRoutes(portfolio, bundle.routes, bundle.routes).map((route) => route.id), portfolio.filteredRouteIds);
assert.equal(routingBatchReviewRoutes({ ...portfolio, filteredRouteIds: null }, bundle.routes, bundle.routes).length, bundle.routes.length);
assert.equal(routingBatchReviewRoutes(null, bundle.routes, bundle.routes).length, bundle.routes.length);
assert.equal(routingBatchReviewRoutes({ ...portfolio, filteredRouteIds: [] }, bundle.routes, bundle.routes).length, 0);
const terrainInput = JSON.parse(previewText);
const terrainManifest = { ...JSON.parse(manifestText), terrain_refinement: { seconds: 1 } };
for (const raw of terrainInput.routes.filter(r => terrainManifest.filtered_route_ids.includes(r.id))) {
  raw.terrain_variant = { ...structuredClone(raw), objectives: { ...raw.objectives, length_3d_m: raw.objectives.length_3d_m + 2 },
    terrain_refinement: { moved_towers: 0, length_3d_m_delta: 2, crossing_3d_m_delta: 0,
      tower_ranges_before_m: raw.points.slice(1, -1).map(() => 2), tower_ranges_after_m: raw.points.slice(1, -1).map(() => 1),
      max_slope_before_deg: null, max_slope_after_deg: null, mean_range_before_m: null, mean_range_after_m: null } };
}
const terrainPortfolio = parseRoutingPortfolio(JSON.stringify(terrainManifest), JSON.stringify(terrainInput), groupsText, null, "scene", info);
const terrainOptions = { query: "", page: 0, sort: null, pinnedIds: [] };
const terrainRow = routingModeContent(terrainPortfolio, "filtered", terrainOptions).allRoutes[0];
const originalRow = routingModeContent(terrainPortfolio, "all", terrainOptions).allRoutes.find(row => row.id === terrainRow.id);
assert.equal(terrainRow.objectives.length_3d_m - originalRow.objectives.length_3d_m, 2);
assert.equal(originalRow.terrain_variant, undefined);
for (const invalid of [[], [-1], [null], [true], [1, 2], [12]]) {
  const malformed = { ...terrainRow, terrain_refinement: { ...terrainRow.terrain_refinement, tower_displacements_m: invalid } };
  assert.throws(() => parseRoutingResult({ ...terrainInput, routes: [malformed] }, "scene", info), /微调报告/);
}
const unnumberedInput = JSON.parse(previewText);
const unnumbered = unnumberedInput.routes.map(({ number, ...row }) => row);
const legacyRows = parseRoutingResult({ ...unnumberedInput, routes: unnumbered }, "scene", info).routes;
const afterDeletion = overlayEditedRoutes(legacyRows, { deleted_route_ids: [legacyRows[0].id], routes: {} });
assert.equal(routingRouteNumbers(afterDeletion)[legacyRows[1].id], 2, "重新打开删过线路的旧实验时保留原编号");
const editedTerrain = { ...terrainRow, points: [terrainRow.points[0], terrainRow.points.at(-1)] };
delete editedTerrain.terrain_refinement;
const reopenedEdit = (report) => overlayEditedRoutes([terrainRow], { deleted_route_ids: [], routes: { [terrainRow.id]: { report } } })[0];
assert.equal(reopenedEdit(editedTerrain).terrain_refinement, undefined, "人工删塔后不能把原塔位的微调报告套到新几何");
assert.deepEqual(reopenedEdit({ ...terrainRow, terrain_refinement: undefined }).terrain_refinement, terrainRow.terrain_refinement,
  "只重评工程约束时，保留同一几何的生成微调信息");
assert.equal(routingFileRoutes(terrainPortfolio, []).find(row => row.id === terrainRow.id).objectives.length_3d_m, terrainRow.objectives.length_3d_m);
assert.throws(() => parseRoutingPortfolio(JSON.stringify(terrainManifest), previewText, groupsText, null, "scene", info), /微调产物不完整/);
const numbers = routingRouteNumbers(portfolio.routes);
assert.deepEqual(Object.values(numbers), [1, 2, 3]);
const fileRoutes = routingFileRoutes(portfolio, bundle.routes);
assert.deepEqual(fileRoutes.map((route) => route.id), portfolio.filteredRouteIds);
const imageFeatures = routingFeatures(frame, { ...state, active: true, routes: fileRoutes, start: null, end: null, regions: [], draft: [], towerRouteIds: fileRoutes.map((route) => route.id) });
assert.deepEqual(new Set(imageFeatures.features.filter((feature) => feature.properties.kind === "route").map((feature) => feature.properties.route_id)), new Set(portfolio.filteredRouteIds));
const fileBundle = { ...bundle, routes: fileRoutes };
const fileJson = JSON.parse(routingJson(fileBundle, task));
assert.deepEqual(fileJson.routes.map((route) => route.number), fileRoutes.map((route) => numbers[route.id]));
assert.deepEqual(routingCsv(fileBundle).trim().split("\r\n").slice(1).map((row) => Number(row.split(",")[0].replaceAll('"', ''))), fileRoutes.map((route) => numbers[route.id]));
assert.deepEqual(routingRouteNumbers(fileJson.routes), Object.fromEntries(fileRoutes.map((route) => [route.id, route.number])));
const numberedBundle = { ...bundle, routes: [{ ...bundle.routes[0], number: 38 }] };
const numberedJson = JSON.parse(routingJson(numberedBundle, task));
assert.equal(numberedJson.routes[0].number, 38);
assert.deepEqual(numberedJson.routes[0].points, expectedGeographic(info, numberedBundle.routes[0].points));
assert.equal(JSON.stringify(numberedBundle.routes[0].points), JSON.stringify(bundle.routes[0].points));
assert.match(routingCsv(numberedBundle).split("\r\n")[1], /^"38",/);
assert.deepEqual(routingRouteNumbers([portfolio.routes[2]], [{ id: portfolio.routes[2].id, original_number: 42 }]), { [portfolio.routes[2].id]: 42 });
assert.deepEqual(routingModeContent(portfolio, "all", { query: "线路 2", page: 0, sort: null, pinnedIds: [] }).allRoutes.map((route) => route.id), [portfolio.routes[1].id]);
assert.equal(portfolio.counts.all, 3);
const filtered = routingModeContent(portfolio, "filtered", { query: "", page: 0, sort: null, pinnedIds: ["E1-119812"] });
assert.deepEqual(filtered.rows.map((route) => route.id), ["E1-151929", "E1-119812"]);
assert.equal(filtered.rows.some((route) => route.id === "E1-145323"), false);
assert.equal(filtered.mapRoutes.find((route) => route.id === "E1-151929").points[1].x, 0);
const many = Array.from({ length: 1000 }, (_, index) => previewRoute(`route-${index}`, index, index));
const filteredIds = many.slice(0, 60).map((route) => route.id);
const manyPortfolio = parseRoutingPortfolio(
  JSON.stringify({ schema_version: 1, status: "complete", all_pareto_count: 1000, a5_group_count: 60, filtered_count: 60, filtered_route_ids: filteredIds, max_tortuosity: 1.5 }),
  JSON.stringify({ schema_version: 1, problem_type: "routing", scene_name: "scene", frame: info, routes: many }),
  JSON.stringify({ groups: filteredIds.map((id) => ({ group_id: `group-${id}`, representative_route_id: id, member_route_ids: [id], member_count: 1, group_risk_flags: [], engineering_review_status: "NOT_REVIEWED", max_tower_offset_m: 0 })) }),
  null,
  "scene", info,
);
const started = performance.now();
const page = routingModeContent(manyPortfolio, "all", { query: "route-999", page: 0, sort: null, pinnedIds: ["route-0"] });
assert.ok(performance.now() - started < 200);
assert.equal(page.matchedCount, 1);
assert.equal(page.mapRoutes.length, 2);
const filteredStarted = performance.now();
const filteredPage = routingModeContent(manyPortfolio, "filtered", { query: "", page: 0, sort: null, pinnedIds: ["route-999"] });
assert.ok(performance.now() - filteredStarted < 200);
assert.equal(filteredPage.matchedCount, 60);
assert.equal(filteredPage.pageCount, 2);
assert.equal(filteredPage.mapRoutes.length, 51);
assert.equal(filteredPage.rows.some((route) => route.id === "route-60"), false);
const legacyPortfolio = parseRoutingPortfolio(JSON.stringify({ schema_version: 1, status: "legacy_published_only", message: "旧文案" }), null, null, null, "scene", info);
assert.equal(legacyPortfolio.routes.length, 0);
assert.equal(legacyPortfolio.message, LEGACY_PORTFOLIO_MESSAGE);
assert.equal(legacyPortfolio.counts.all, null);
assert.equal(legacyPortfolio.counts.filtered, null);
const historical = parseRoutingPortfolio(
  JSON.stringify({ schema_version: 1, status: "complete", all_pareto_count: 3, a5_group_count: 2, recommended_count: 1 }),
  previewText, groupsText, null, "scene", info,
);
assert.equal(historical.counts.all, 3);
assert.equal(historical.counts.filtered, null);
assert.equal(historical.filteredRouteIds, null);
assert.equal(routingModeContent(historical, "all", { query: "", page: 0, sort: null, pinnedIds: [] }).matchedCount, 3);
assert.equal(HISTORICAL_FILTER_MESSAGE.includes("不能把当时的相似线路组当作筛选方案"), true);
assert.equal(FILTERED_EMPTY_MESSAGE, "当前条件下无符合要求的线路");
const missingManifest = await readRoutingPortfolio({ artifacts: [] }, { id: "scene", frame: info }, async () => { throw new Error("不应读取"); });
assert.equal(missingManifest.status, "legacy_published_only");
assert.equal(missingManifest.message, LEGACY_PORTFOLIO_MESSAGE);
assert.deepEqual(ROUTING_MODES.map((mode) => mode.label), ["筛选方案", "帕累托解"]);
assert.equal(DEFAULT_ROUTING_MODE, "filtered");
assert.equal(ROUTING_MODES[0].id, DEFAULT_ROUTING_MODE);
const resultsUi = readFileSync(new URL("./routing_results.tsx", import.meta.url), "utf8");
assert.equal(resultsUi.includes("推荐方案"), false);
assert.equal(resultsUi.includes("查看组内"), false);
assert.equal(resultsUi.includes("组成员"), false);
assert.equal(resultsUi.includes("仅展示曲折系数"), false);
assert.ok(resultsUi.includes("代表线路曲折系数 K"));
const idsBefore = portfolio.routes.map((route) => route.id);
const pointsBefore = JSON.stringify(portfolio.routes.map((route) => route.points));
for (const mode of ROUTING_MODES) {
  const view = routingModeContent(portfolio, mode.id, { query: "", page: 0, sort: null, pinnedIds: [] });
  assert.ok(view.rows.every((route) => idsBefore.includes(route.id)));
  assert.deepEqual(portfolio.routes.map((route) => route.id), idsBefore);
  assert.equal(JSON.stringify(portfolio.routes.map((route) => route.points)), pointsBefore);
}
const pareto = routingModeContent(portfolio, "all", { query: "", page: 0, sort: null, pinnedIds: [] });
assert.equal(pareto.matchedCount, 3);
assert.deepEqual(pareto.rows.map((route) => route.id), idsBefore);
const limitHeight = 25 * Math.sqrt(5);
assert.equal(horizontalTortuosity([{ x: 0, y: 0 }, { x: 100, y: 0 }]), 1);
assert.ok(Math.abs(horizontalTortuosity([{ x: 0, y: 0 }, { x: 50, y: limitHeight }, { x: 100, y: 0 }]) - 1.5) < 1e-12);
assert.ok(horizontalTortuosity([{ x: 0, y: 0 }, { x: 0, y: 80 }, { x: 100, y: 0 }]) > 1.5);
assert.equal(horizontalTortuosity([{ x: 0, y: 0 }, { x: 0, y: 0 }]), null);
assert.deepEqual(routeTortuosity({ ...previewRoutes[0], tortuosity_status: "invalid", tortuosity_k: null }), { status: "invalid", k: null });
assert.equal(routeTortuosity(previewRoutes[0]).k, 1);
const straight = previewRoute("straight", 0, 4);
straight.points = [{ x: 0, y: 0, z: null, role: "start" }, { x: 100, y: 0, z: null, role: "end" }];
const bent = previewRoute("bent", 1, 8);
bent.points = [{ x: 0, y: 0, z: null, role: "start" }, { x: 0, y: 80, z: null, role: "tower" }, { x: 100, y: 0, z: null, role: "end" }];
const invalid = { ...previewRoute("invalid", 2, 3), tortuosity_status: "invalid", tortuosity_k: null };
assert.deepEqual(sortRoutingSolutions([bent, invalid, straight], { objective: "tortuosity_k", direction: "ascending" }).map((row) => row.route.id), ["straight", "bent", "invalid"]);
assert.deepEqual(sortRoutingSolutions([straight, bent], { objective: "tortuosity_k", direction: "descending" }).map((row) => row.route.id), ["bent", "straight"]);
assert.deepEqual(nextRoutingSort({ objective: "tortuosity_k", direction: "ascending" }, "tortuosity_k"), { objective: "tortuosity_k", direction: "descending" });
const partialSpans = [
  { horizontal_m: 165.4, length_3d_m: null, crossing_3d_m: null },
  { horizontal_m: 0, length_3d_m: null, crossing_3d_m: 12 },
];
assert.deepEqual(visibleSpanColumns(partialSpans).map((column) => column.key), ["horizontal_m", "crossing_3d_m"]);
assert.deepEqual(visibleSpanColumns([{ horizontal_m: 1, length_3d_m: null, crossing_3d_m: undefined }]).map((column) => column.label), ["水平长度 m"]);
assert.equal(formatFinite(0), "0.0");
assert.equal(formatFinite(null), "");
assert.equal(formatFinite(undefined), "");
assert.equal(formatFinite(Number.NaN), "");
assert.deepEqual(finiteEntries([null, 0, undefined, Number.NaN, 12.5]), [{ index: 2, text: "0.0" }, { index: 5, text: "12.5" }]);
assert.equal(finiteEntries([null, undefined, Number.NaN]).length, 0);
const sparse = JSON.parse(previewText);
sparse.routes[0].spans = partialSpans;
sparse.routes[0].turns_deg = [0, null];
sparse.routes[0].tower_slopes_deg = [null, null];
delete sparse.routes[1].spans;
delete sparse.routes[1].turns_deg;
delete sparse.routes[1].tower_slopes_deg;
const parsedSparse = parseRoutingResult(JSON.stringify(sparse), "scene", info);
assert.equal(parsedSparse.routes[0].spans[1].horizontal_m, 0);
assert.equal(parsedSparse.routes[0].spans[0].length_3d_m, null);
assert.deepEqual(parsedSparse.routes[1].spans, []);
assert.deepEqual(parsedSparse.routes[0].turns_deg, [0, null]);
const badRanges = structuredClone(sparse);
badRanges.routes[0].tower_ranges_m = [];
assert.throws(() => parseRoutingResult(badRanges, "scene", info), /逐档或塔基/);
sparse.routes[0].spans[0].length_3d_m = "缺失";
assert.throws(() => parseRoutingResult(JSON.stringify(sparse), "scene", info), /逐档或塔基/);
const bareHover = { ...hoverRoute, spans: [{ horizontal_m: 165.4, length_3d_m: null, crossing_3d_m: null }], turns_deg: [0], tower_slopes_deg: [null], tower_ranges_m: undefined };
const bareText = routingHoverText({ kind: "route", route_id: solution.id }, { ...hoverState, routes: [bareHover] }, frame, 0);
assert.equal(bareText.split("\n").find((line) => line.startsWith("第 1 档")), "第 1 档：水平长度 165.4 m");
assert.doesNotMatch(bareText, /无数据|缺失/);
const bareTower = routingHoverText(towerFeature.properties, { ...hoverState, routes: [bareHover] }, frame);
assert.match(bareTower, /塔基高差 — · 最大坡度 —/);
assert.deepEqual(towerEngineeringDetails(bareHover, 0), ["水平转角 0.0°"]);

const screenEdit = edit.copy({ buildingClearanceMode: "filter", buildingClearance: "10" });
const screenTask = screenEdit.task("test", "screen", frame);
assert.equal(screenTask.building_clearance_target_m, null);
assert.equal(screenTask.building_clearance_filter_m, 10);
assert.equal(RoutingEdit.fromTask(screenTask).clearanceMode, "filter");
const workerDefaults = { cpu_threads: 16, evolution_backend: "tensor", evaluation_backend: "tensor" };
assert.deepEqual(workerAlgorithmDefaults(workerDefaults, { cuda: false, gpus: [], available_cpus: 2 }).devices, ["cpu"]);
assert.deepEqual(workerAlgorithmDefaults(workerDefaults, { cuda: true, gpus: [{ index: 3 }], available_cpus: 8 }).devices, ["cuda:3"]);
assert.equal(routingSaveNeedsReevaluation(screenTask, { ...screenTask, building_clearance_filter_m: 5 }, saveVersion, saveVersion), true);

// Long-line checkpoint gating, serialization, map rendering, manual-edit locks, CSV export, and reevaluation diff.
const longFrame = siteFrameFromInfo({ crs: "EPSG:32651", transform: [1, 0, 240000, 0, -1, 3050000], width: 6000, height: 1000 });
let cpEdit = edit.defaults(schema).picked("start", { x: 100, y: 500 }, longFrame).picked("end", { x: 4000, y: 500 }, longFrame);
assert.equal(cpEdit.checkpointEligible(longFrame), false);
cpEdit = cpEdit.pickedCheckpoint("entry", { x: 1500, y: 500 }, longFrame).pickedCheckpoint("exit", { x: 2300, y: 500 }, longFrame);
assert.throws(() => cpEdit.task("long_scene", "short_cp", longFrame), new RegExp(String(checkpointDistance)));

cpEdit = cpEdit.picked("end", { x: 5600, y: 500 }, longFrame);
assert.equal(cpEdit.checkpointEligible(longFrame), true);
const cpRadius = Number(cpEdit.values.tower_radius_m);
const exitAt = distance => cpEdit.pickedCheckpoint("exit", { x: 1500 + distance, y: 500 }, longFrame);
assert.throws(() => exitAt(cpRadius).task("long_scene", "close", longFrame), /卡口.*至少/);
assert.ok(exitAt(2 * cpRadius).task("long_scene", "tangent", longFrame).checkpoint);
assert.throws(() => cpEdit.pickedCheckpoint("entry", { x: cpRadius / 2, y: 500 }, longFrame)
  .task("long_scene", "outside", longFrame), /入口塔.*边界/);
const cpTask = cpEdit.task("long_scene", "long_cp", longFrame);
assert.ok(cpTask.checkpoint && typeof cpTask.checkpoint === "object");
const cpRestored = RoutingEdit.fromTask(cpTask);
assert.equal(cpRestored.checkpointEligible(longFrame), false);
assert.throws(() => cpRestored.task("long_scene", "missing_threshold", longFrame), /卡口.*门槛/);
assert.deepEqual(cpRestored.defaults(schema).task("long_scene", "restored", longFrame).checkpoint, cpTask.checkpoint);
assert.ok(cpRestored.checkpoint && cpRestored.checkpointLocalPoint("entry", longFrame) && cpRestored.checkpointLocalPoint("exit", longFrame));
assert.equal(routingSaveNeedsReevaluation(cpTask, { ...cpTask, checkpoint: undefined }, saveVersion, saveVersion), true);
assert.equal("checkpoint" in edit.task("test", "no_cp", frame), false);

const cpRoute = {
  id: "route-cp",
  number: 1,
  objectives: { tower_investment_wan: 100, length_3d_m: 5500, crossing_3d_m: 120 },
  is_feasible: true,
  is_pareto: true,
  violations: {},
  points: [
    { x: 100, y: 500, z: 10, role: "start" },
    { x: 1500, y: 500, z: 12, role: "tower", fixed_checkpoint: true },
    { x: 2300, y: 500, z: 15, role: "tower", fixed_checkpoint: true },
    { x: 4000, y: 500, z: 11, role: "tower" },
    { x: 5600, y: 500, z: 10, role: "end" },
  ],
  spans: [
    { horizontal_m: 1400, length_3d_m: 1400, crossing_3d_m: 0 },
    { horizontal_m: 800, length_3d_m: 800, crossing_3d_m: 120, checkpoint_exempt: true },
    { horizontal_m: 1700, length_3d_m: 1700, crossing_3d_m: 0 },
    { horizontal_m: 1600, length_3d_m: 1600, crossing_3d_m: 0 },
  ],
  turns_deg: [0, 0, 0],
  tower_slopes_deg: [1, 1, 1],
  tower_ranges_m: [0.5, 0.5, 0.5],
};
const cpSaved = snapshotRoute(cpRoute, {...cpTask, terrain_classification_mode: "dem_semantic_fusion", terrain_options: terrainPrefs});
assert.deepEqual(cpSaved.parameters.terrain_options, terrainPrefs);
assert.notEqual(routingEvaluation(valleyRun, saveVersion).settings,
  routingEvaluation({...valleyRun, terrain_options: {...terrainPrefs, valley_strength: "off"}}, saveVersion).settings);
assert.deepEqual(cpSaved.parameters.checkpoint, cpTask.checkpoint);
assert.equal(cpSaved.parameters.terrain_classification_mode, "dem_semantic_fusion");
assert.equal(moveTower(cpRoute, 1, { x: 1600, y: 510 }), cpRoute, "卡口固定塔不可拖动");
assert.equal(deleteTower(cpRoute, 2), cpRoute, "卡口固定塔不可删除");
for (const x of [1500, 1900, 1910, 2300]) {
  assert.equal(addTower(cpRoute, { x, y: 500 }), cpRoute, "点中卡口档不得改动任何档段");
}
const onFreeSpan = addTower(cpRoute, { x: 3100, y: 500 });
assert.deepEqual(onFreeSpan.points.map(p => p.x), [100, 1500, 2300, 3100, 4000, 5600]);
assert.equal(onFreeSpan.spans[1].checkpoint_exempt, true);
const typedCp = setTowerType(cpRoute, 1, "steel_pipe");
assert.equal(typedCp.points[1].tower_type_override, "steel_pipe", "卡口固定塔允许改计价塔型");

const cpLayerState = {
  ...hoverState,
  start: { x: 100, y: 500 },
  end: { x: 5600, y: 500 },
  checkpoint: { entry: { x: 1500, y: 500 }, exit: { x: 2300, y: 500 } },
  routes: [cpRoute],
  selectedId: cpRoute.id,
};
const cpGeo = routingFeatures(longFrame, cpLayerState);
assert.ok(cpGeo.features.some((f) => f.properties?.kind === "checkpoint-span"));
assert.equal(cpGeo.features.filter((f) => f.properties?.kind === "checkpoint").length, 2);
assert.match(routingHoverText({ kind: "checkpoint", checkpoint_role: "entry" }, cpLayerState, longFrame), /卡口入口塔/);
assert.match(routingHoverText({ kind: "tower", route_id: cpRoute.id, point_index: 1 }, cpLayerState, longFrame), /卡口固定塔/);
const cpCsv = routingCsv({ schema_version: 1, problem_type: "routing", scene_name: "long_scene", frame: { crs: "EPSG:32651", transform: [1, 0, 240000, 0, -1, 3050000], width: 6000, height: 1000 }, routes: [cpRoute] }, cpTask);
assert.match(cpCsv, /卡口固定塔/);
assert.match(routingEndpointNotice({ stop_reason: "endpoint_unreachable", unreachable_endpoints: ["checkpoint_entry"] }), /^卡口入口塔/);
