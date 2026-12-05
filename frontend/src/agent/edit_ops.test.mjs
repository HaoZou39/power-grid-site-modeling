import assert from "node:assert/strict";
import { SiteEdit } from "../../.tmp-problem-snapshot/map/site_edit.js";
import { activateSiteFrame, siteFrame } from "../../.tmp-problem-snapshot/map/site_frame.js";
import { EDIT_OP_KINDS, applyOps, describeOps, proposalPreview } from "../../.tmp-problem-snapshot/agent/edit_ops.js";
import { preferenceChoice, snapshotStamp, toSnapshot } from "../../.tmp-problem-snapshot/agent/workspace_snapshot.js";

const ring = [{ x: 1, y: 1 }, { x: 4, y: 1 }, { x: 4, y: 4 }, { x: 1, y: 4 }];
const before = new SiteEdit("cangnan", 77, 51.5).putOrigin({ x: 10, y: 20 }).withPoses([
  { id: "a", x: 1, y: 1, theta: 0, demSoft: "1.5", roadDistance: "", demandDistance: "4" },
  { id: "b", x: 2, y: 2, theta: 0 },
  { id: "c", x: 120, y: 100, theta: 0 },
]);
const routingSnapshot = toSnapshot(before, { problemType: "routing" });
assert.equal(routingSnapshot.problem_type, "routing");
assert.deepEqual(routingSnapshot.poses, []);
assert.equal(routingSnapshot.origin, null);
assert.equal(routingSnapshot.selected_pose_id, null);
assert.equal(toSnapshot(before, { problemType: "routing", experimentId: "routing-test" }).experiment_id, "routing-test");
const layers = {
  panel_open: false,
  scene_ready: true,
  dem: { visible: false, opacity: 0.6, available: true },
  landuse: {
    field: { visible: true, available: true },
    building: { visible: true, available: true },
    road: { visible: true, available: true },
    water: { visible: true, available: true },
  },
  osm_roads: { visible: false, available: true },
  admin_boundaries: { visible: true, available: true },
  regions: { exclusion: true, feasible: true },
};

const applied = applyOps(before, [
  { kind: "set_building", width_m: 80, height_m: 50 },
  { kind: "set_policies", mountain_policy: "blocked", field_policy: "blocked" },
  { kind: "add_region", region_kind: "exclusion", ring },
  { kind: "update_pose", pose_id: "c", x: 135 },
  { kind: "select_pose", pose_id: "c" },
  { kind: "run_search", plugin_id: "site.guided_search" },
]);

assert.equal(applied.runSearch, true);
assert.equal(applied.edit.widthM, 77);
assert.equal(applied.edit.heightM, 51.5);
assert.deepEqual(applied.pendingBuilding, { widthM: 80, heightM: 50 });
assert.equal(applied.edit.mountainPolicy, "blocked");
assert.equal(applied.edit.fieldPolicy, "blocked");
assert.equal(applied.edit.fieldCost, 0.5);
assert.throws(() => applyOps(before, [{ kind: "set_policies", field_cost: 0.25 }]), /农田成本策略已停用/);
assert.throws(() => applyOps(before, [{ kind: "set_policies", field_policy: "costly" }]), /农田成本策略已停用/);
assert.throws(() => applyOps(before, [{ kind: "set_policies", mountain_policy: "allowed", field_cost: 0.2 }]), /农田成本策略已停用/);
assert.equal(before.mountainPolicy, "allowed");
assert.deepEqual(applied.edit.origin, { x: 10, y: 20 });
assert.equal(applied.edit.regions.length, 1);
assert.equal(applied.edit.regions[0].kind, "exclusion");
assert.equal(applied.edit.poses[2].x, 135);
assert.equal(applied.edit.selectedPoseId, "c");
assert.equal(applied.edit.poses.length, 3);

const layerApplied = applyOps(before, [
  { kind: "set_layer_visibility", layer: "dem", visible: true },
  { kind: "set_dem_opacity", opacity: 0.4 },
  { kind: "set_layer_visibility", layer: "field", visible: false },
  { kind: "set_layer_visibility", layer: "building", visible: false },
  { kind: "set_layer_visibility", layer: "exclusion", visible: false },
], layers);
assert.equal(layerApplied.edit, before);
assert.equal(layerApplied.runSearch, false);
assert.equal(layerApplied.refine, null);
assert.equal(layerApplied.layerChanges.length, 5);
assert.equal(layerApplied.layers.dem.visible, true);
assert.equal(layerApplied.layers.dem.opacity, 0.4);
assert.equal(layerApplied.layers.landuse.field.visible, false);
assert.equal(layerApplied.layers.landuse.building.visible, false);
assert.equal(layerApplied.layers.regions.exclusion, false);
assert.equal(layers.dem.visible, false);
assert.equal(layers.dem.opacity, 0.6);
assert.equal(before.regions.length, 0);
assert.deepEqual(describeOps(before, layerApplied.edit, layerApplied.layerChanges, layers), [
  "显示 DEM 高程",
  "DEM 透明度 60% → 40%",
  "隐藏农田",
  "隐藏建筑用地",
  "隐藏禁区",
]);

const panelOpened = applyOps(before, [{ kind: "set_layer_panel_open", open: true }], layers);
assert.equal(panelOpened.edit, before);
assert.equal(panelOpened.layers.panel_open, true);
assert.equal(layers.panel_open, false);
assert.deepEqual(panelOpened.layers.dem, layers.dem);
assert.deepEqual(panelOpened.layers.landuse, layers.landuse);
assert.deepEqual(panelOpened.layers.osm_roads, layers.osm_roads);
assert.deepEqual(panelOpened.layers.regions, layers.regions);
assert.deepEqual(describeOps(before, panelOpened.edit, panelOpened.layerChanges, layers), ["打开 GIS 图层面板"]);

const openLayers = { ...layers, panel_open: true };
const panelClosed = applyOps(before, [{ kind: "set_layer_panel_open", open: false }], openLayers);
assert.equal(panelClosed.layers.panel_open, false);
assert.equal(openLayers.panel_open, true);
assert.deepEqual(panelClosed.layers.dem, openLayers.dem);
assert.deepEqual(describeOps(before, panelClosed.edit, panelClosed.layerChanges, openLayers), ["关闭 GIS 图层面板"]);

const mixed = applyOps(before, [
  { kind: "set_building", width_m: 80, height_m: 51.5 },
  { kind: "set_layer_panel_open", open: true },
  { kind: "set_layer_visibility", layer: "dem", visible: true },
], layers);
assert.equal(mixed.edit.widthM, 77);
assert.equal(mixed.edit.heightM, 51.5);
assert.deepEqual(mixed.pendingBuilding, { widthM: 80, heightM: 51.5 });
assert.equal(mixed.layers.panel_open, true);
assert.equal(mixed.layers.dem.visible, true);
assert.throws(() => applyOps(before, [
  { kind: "set_layer_visibility", layer: "dem", visible: true },
], { ...layers, dem: { ...layers.dem, available: false } }), /没有可用的 DEM/);

const lines = describeOps(before, applied.edit, [
  { kind: "set_building", width_m: 80, height_m: 50 },
  { kind: "run_search", plugin_id: "site.guided_search" },
]);
assert.ok(lines.includes("下一次优化使用建筑 80×50 m，当前方案仍为 77×51.5 m"));
assert.ok(lines.includes("新增禁区 4 点"));
assert.ok(lines.includes("方案 #3 x 120→135"));
assert.ok(lines.includes("开始一次引导式多目标搜索"));

assert.throws(() => applyOps(applied.edit, [{ kind: "clear_origin" }]), /当前方案已绑定进货原点/);
assert.throws(() => applyOps(applied.edit, [{ kind: "set_origin", x: 30, y: 40 }]), /当前方案已绑定进货原点/);
const withoutPoses = applied.edit.clearPoses();
const cleared = applyOps(withoutPoses, [{ kind: "clear_origin" }, { kind: "remove_region", region_id: applied.edit.regions[0].id }]);
assert.equal(cleared.edit.origin, null);
assert.equal(cleared.edit.regions.length, 0);
assert.equal(cleared.runSearch, false);
assert.deepEqual(describeOps(withoutPoses, cleared.edit), ["清除进货原点", "删除禁区 1"]);

const clearedPoses = applyOps(applied.edit, [{ kind: "clear_poses" }]);
assert.equal(clearedPoses.clearPoses, true);
assert.equal(clearedPoses.edit.poses.length, 0);
assert.equal(clearedPoses.edit.selectedPoseId, null);
assert.deepEqual(clearedPoses.edit.origin, applied.edit.origin);
assert.deepEqual(clearedPoses.edit.regions, applied.edit.regions);
assert.equal(applied.edit.poses.length, 3);
assert.deepEqual(describeOps(applied.edit, clearedPoses.edit, [{ kind: "clear_poses" }]), [
  "清空当前地图上的 3 个方案。GIS 数据和手绘约束仍保留。",
]);
assert.deepEqual(proposalPreview(applied.edit, clearedPoses.edit), { regions: [], poses: [], origin: null });
assert.notEqual(snapshotStamp(toSnapshot(applied.edit)), snapshotStamp(toSnapshot(clearedPoses.edit)));
assert.throws(() => applyOps(applied.edit, [
  { kind: "clear_poses" },
  { kind: "select_pose", pose_id: "a" },
]), /唯一/);
assert.throws(() => applyOps(clearedPoses.edit, [{ kind: "clear_poses" }]), /没有方案/);

const swapped = applyOps(applied.edit, [
  { kind: "remove_region", region_id: "zone-1" },
  { kind: "add_region", region_kind: "feasible", ring },
]);
assert.equal(swapped.edit.regions[0].id, "zone-1");
assert.deepEqual(proposalPreview(applied.edit, swapped.edit).regions.map(r => r.kind), ["exclusion", "feasible"]);
assert.deepEqual(describeOps(applied.edit, swapped.edit), ["删除禁区 1", "新增可行域 4 点"]);

const preview = proposalPreview(before, applied.edit);
assert.equal(preview.regions.length, 1);
assert.equal(preview.poses.length, 1);
assert.equal(preview.poses[0].id, "c");
assert.equal(preview.origin, null);
const empty = new SiteEdit("cangnan", 77, 51.5);
const withOrigin = applyOps(empty, [{ kind: "set_origin", x: 10, y: 20 }]);
assert.deepEqual(proposalPreview(empty, withOrigin.edit).origin, { x: 10, y: 20 });

assert.throws(() => applyOps(before, [{ kind: "nope" }]), /不认识的操作/);
assert.throws(() => applyOps(before, [{ kind: "remove_region", region_id: "missing" }]), /没有这个范围/);
assert.throws(() => applyOps(before, [{ kind: "set_building", width_m: 0, height_m: 10 }]), /大于 0/);
const emptySized = applyOps(new SiteEdit("cangnan", 77, 51.5), [{ kind: "set_building", width_m: 80, height_m: 50 }]);
assert.equal(emptySized.edit.poses.length, 0);
assert.equal(emptySized.edit.widthM, 80);
assert.equal(emptySized.edit.heightM, 50);
assert.deepEqual(emptySized.pendingBuilding, { widthM: 80, heightM: 50 });
assert.throws(
  () => applyOps(before, [{ kind: "update_pose", pose_id: "c", x: 10, y: 10, theta: Math.PI / 4 }]),
  /完整建筑会超出/,
);

const snapshot = toSnapshot(applied.edit, { experimentId: "case-1" });
assert.equal(snapshot.scene_name, "cangnan");
assert.equal(snapshot.site.width_m, 1800);
assert.equal(snapshot.building.width_m, 77);
assert.equal(snapshot.experiment_id, "case-1");
assert.equal(snapshot.layers.scene_ready, false);
const layerSnapshot = toSnapshot(before, { layers });
assert.equal(layerSnapshot.layers.admin_boundaries.available, true);
const hiddenAdmin = applyOps(before, [{ kind: "set_layer_visibility", layer: "admin_boundaries", visible: false }], layers);
assert.equal(hiddenAdmin.layers.admin_boundaries.visible, false);
assert.equal(layers.admin_boundaries.visible, true);
assert.throws(() => applyOps(before, [{ kind: "set_layer_visibility", layer: "admin_boundaries", visible: true }], {
  ...layers, admin_boundaries: { visible: false, available: false },
}), /没有可用/);
assert.equal(layerSnapshot.layers.dem.opacity, 0.6);
assert.notEqual(snapshotStamp(layerSnapshot), snapshotStamp(toSnapshot(before)));
assert.equal(snapshot.poses[0].objectives.dem_soft, 1.5);
assert.equal("demand_distance" in snapshot.poses[0].objectives, false);
assert.equal(toSnapshot(applied.edit.withIncludeDemand(true)).poses[0].objectives.demand_distance, 4);
assert.equal("road_distance" in snapshot.poses[0].objectives, false);
assert.equal(snapshot.regions[0].ring.length, 4);
assert.notEqual(snapshotStamp(snapshot), snapshotStamp(toSnapshot(before)));
const menu = { ...snapshot, poses: [...snapshot.poses, { id: "d", x: 0, y: 0, theta: 0, objectives: { dem_soft: 2 } }, { id: "e", x: 0, y: 0, theta: 0 }] };
assert.deepEqual(preferenceChoice(menu, "d").candidates.map((candidate) => candidate.id), [snapshot.poses[0].id, "d"]);
assert.equal(preferenceChoice(menu, "d").experiment_id, "case-1");
assert.throws(() => preferenceChoice(menu, "e"), /还没有目标值/);
assert.throws(() => preferenceChoice(snapshot, snapshot.poses[0].id), /两个/);
assert.equal(EDIT_OP_KINDS.length, 15);
assert.throws(() => applyOps(before, [{ kind: "run_routing" }]), /切换到选线/);
console.log("edit op assertions passed");

{
  const refined = applyOps(before, [{ kind: "refine_pose", pose_id: "c" }]);
  assert.deepEqual(refined.refine, { poseId: "c", halfWidthM: 150 });
  assert.equal(refined.runSearch, false);
  assert.equal(refined.edit, before);
  assert.deepEqual(describeOps(before, refined.edit, [{ kind: "refine_pose", pose_id: "c", half_width_m: 100 }]), [
    "在方案 #3 周围 200×200 m 内局部优化，新方案加到地图上，原方案保留",
  ]);
  assert.throws(() => applyOps(before, [{ kind: "refine_pose", pose_id: "zz" }]), /没有这个方案/);
  assert.throws(() => applyOps(before, [{ kind: "refine_pose", pose_id: "c", half_width_m: 10 }]), /30 到 400/);
  activateSiteFrame({
    crs: "EPSG:32651",
    transform: [1.0, 0.0, 221947.3654621762, 0.0, -1.0, 3046035.718347911],
    width: 1800,
    height: 1800,
    study_domain: {
      window: [40, 40, 1755, 1765],
      ring: [[40.107654739695136, 0.06334050977602601], [1798.9792025620118, 39.87385689467192],
        [1759.2874242660473, 1799.5565799176693], [0.1625196267850697, 1759.7615143251605]],
      side_m: 1759.3220282124885,
    },
  });
  const gridBox = [{ x: 400, y: 500 }, { x: 900, y: 500 }, { x: 900, y: 1100 }, { x: 400, y: 1100 }];
  const fromAssistant = applyOps(new SiteEdit("cangnan", 77, 51.5), [
    { kind: "add_region", region_kind: "exclusion", ring: gridBox },
  ]);
  const { u, v } = siteFrame.studyBox();
  for (const axis of [u, v]) {
    const project = (p) => p.x * axis.x + p.y * axis.y;
    const output = fromAssistant.edit.regions[0].ring.map(project);
    assert.ok(gridBox.every((p) => project(p) >= Math.min(...output) - 1e-6 && project(p) <= Math.max(...output) + 1e-6));
  }
  assert.ok(Math.hypot(fromAssistant.edit.regions[0].ring[1].y - gridBox[1].y, fromAssistant.edit.regions[0].ring[1].x - gridBox[1].x) > 1);
  assert.throws(() => applyOps(before, [
    { kind: "refine_pose", pose_id: "c" },
    { kind: "run_search", plugin_id: "site.guided_search" },
  ]), /同一个提案/);

  const snap = toSnapshot(before.withPoses([{ id: "r/1", x: 5, y: 5, theta: 0, demSoft: "1", feasible: "不可行", derivedFrom: "c" }]));
  assert.deepEqual(snap.poses[0], { id: "r/1", x: 5, y: 5, theta: 0, objectives: { dem_soft: 1 }, feasible: false, derived_from: "c" });
  const pending = toSnapshot(before.withPoses([{ id: "p", x: 5, y: 5, theta: 0, demSoft: "重算中", feasible: "重算中" }]));
  assert.deepEqual(pending.poses[0], { id: "p", x: 5, y: 5, theta: 0 });
}
