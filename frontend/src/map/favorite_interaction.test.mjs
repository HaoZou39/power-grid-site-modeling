import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import ts from "typescript";

// Run the registered gesture handlers without WebGL; React selection commits later.
const source = ts.createSourceFile("world_map.tsx", fs.readFileSync(new URL("./world_map.tsx", import.meta.url), "utf8"), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const handlers = new Map();
function find(node) {
  if (ts.isVariableDeclaration(node) && ["onMouseDown", "onMouseMove", "onMouseUp", "onClick", "eraseTargetAt", "finishAdjustment"].includes(node.name.getText(source))) {
    handlers.set(node.name.getText(source), ts.transpileModule(`(${node.initializer.getText(source)})`, {
      compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext },
    }).outputText);
  }
  if (ts.isCallExpression(node) && node.expression.getText(source) === "useEffect"
      && node.arguments[1]?.elements?.some((dep) => dep.getText(source) === "corridorCommand")) {
    handlers.set("corridorCamera", ts.transpileModule(`(${node.arguments[0].getText(source)})`, {
      compilerOptions: { target: ts.ScriptTarget.ES2022 },
    }).outputText);
  }
  ts.forEachChild(node, find);
}
find(source);
const mapSource = fs.readFileSync(new URL("./world_map.tsx", import.meta.url), "utf8");
assert.equal(mapSource.includes("favorite-add"), false);
assert.equal(mapSource.includes("favorite-adjust"), false);
assert.equal(mapSource.includes("onCreateFavorite"), false);
assert.equal(mapSource.includes("onPreviewFavoriteMove"), false);
const selected = [], created = [];
const context = {
  tool: "pan",
  interaction: { kind: "map", tool: "pan" },
  routingTool: null,
  towerEdit: null,
  routingPointAt: (map, point) => map.getLayer("routing-points")
    ? map.queryRenderedFeatures(point, { layers: ["routing-points"] })[0] : undefined,
  powerFeatureAt: () => null,
  powerPopup: { current: null },
  routingRef: { current: null },
  rectSelectingRef: { current: false },
  towerDragLock: new WeakMap(),
  handlers: { current: {
    onSelectFavorite: (id) => selected.push(id),
    onCreatePose: (point) => created.push(point),
    onDrawOutside: () => { throw new Error("inside point"); },
  } },
  map: {
    getLayer: (name) => name === "favorite-fill",
    queryRenderedFeatures: () => [{ properties: { id: "saved-favorite" } }],
  },
  gesture: { current: { dragging: false, drawing: false, moved: false, skipClick: false, last: null, stroke: [], routingEndpoint: null, routingTowerIndex: null } },
  frame: { lngLatToLocal: (point) => ({ x: point.lng, y: point.lat }), inside: () => true },
  isLoopTool: () => false,
  isBoxTool: () => false,
  landuseEditClass: () => null,
  isLanduseSketchTool: () => false,
  routingLoop: (mode) => mode === "no_tower" || mode === "no_cross",
  routingBox: (mode) => mode === "no_tower-box" || mode === "no_cross-box",
  routingCursor: { current: null },
};
const mouse = (x, y) => ({ originalEvent: { button: 0 }, point: { x, y }, lngLat: { lng: x, lat: y } });
const run = (name, event) => vm.runInNewContext(handlers.get(name), context)(event);
context.finishAdjustment = () => run("finishAdjustment");
run("onMouseDown", mouse(100, 120));
assert.equal(context.gesture.current.dragging, false);
context.rectSelectingRef.current = true;
run("onClick", mouse(100, 120));
assert.deepEqual(selected, [], "rectangle selection does not open a feature underneath");
context.rectSelectingRef.current = false;
run("onClick", mouse(100, 120));
assert.deepEqual(selected, ["saved-favorite"]);
assert.equal(context.gesture.current.dragging, false);
context.tool = "pose-add";
context.map.getLayer = () => false;
run("onClick", mouse(300, 400));
assert.equal(created[0].x, 300);
assert.equal(created[0].y, 400);
let moveFinished = 0;
context.handlers.current.onFinishMove = () => moveFinished++;
context.gesture.current.dragging = true;
context.gesture.current.moved = true;
run("finishAdjustment");
assert.equal(moveFinished, 1);
assert.equal(context.gesture.current.dragging, false);
run("finishAdjustment");
assert.equal(moveFinished, 1, "cleanup and mouseup finalize a gesture once");
console.log("favorite gestures: click selects a saved favorite and does not drag or create one");

// Overlapping solutions must be hit before underlying landuse/regions, but after favorites.
const erased = [];
let hitLayers = new Set(["footprint-fill", "forbidden-fill"]);
context.map = {
  getLayer: () => true,
  queryRenderedFeatures: (_point, { layers }) => hitLayers.has(layers[0]) ? [{ properties: { id: layers[0] } }] : [],
};
context.landuseEditsRef = { current: [{ id: "patch", points: [] }] };
context.pointInLanduseRing = () => true;
context.tool = "erase";
context.isBoxTool = () => false;
context.setEraseHover = () => {};
context.eraseTargetAt = (event) => run("eraseTargetAt", event);
context.handlers.current.onErasePose = (id) => erased.push(id);
context.handlers.current.onEraseFavorite = (id) => erased.push(id);
run("onClick", mouse(300, 400));
assert.deepEqual(erased, ["footprint-fill"]);
assert.equal(context.tool, "erase");
hitLayers.add("favorite-fill");
run("onClick", mouse(300, 400));
assert.deepEqual(erased, ["footprint-fill", "favorite-fill"]);
hitLayers.clear();
assert.equal(run("eraseTargetAt", mouse(300, 400)).kind, "landuse");
console.log("eraser gestures: solution deletion and overlapping-target priority passed");

const routingPicks = [];
context.routingTool = "start";
context.routingRef.current = { active: true, onPick: (point) => routingPicks.push(point) };
run("onMouseDown", mouse(120, 140));
run("onClick", mouse(120, 140));
assert.equal(routingPicks.length, 1);
assert.equal(routingPicks[0].x, 120);
assert.deepEqual(erased, ["footprint-fill", "favorite-fill"], "routing picks must not erase site objects");
context.routingTool = null;
context.routingRef.current = { active: true };
context.handlers.current.onDeleteLanduseEdit = (id) => erased.push(id);
run("onClick", mouse(120, 140));
assert.deepEqual(erased, ["footprint-fill", "favorite-fill", "patch"], "routing eraser edits shared landuse without touching site objects");
console.log("routing gestures: site editing is isolated while picking routing connections");

const strokes = [];
context.routingTool = "no_tower";
context.routingRef.current = { active: true,
  onPreviewStroke() {}, onFinishStroke: (points) => strokes.push(points) };
run("onMouseDown", mouse(10, 10));
run("onMouseMove", mouse(30, 10));
run("onMouseMove", mouse(30, 30));
run("onMouseUp", { button: 0 });
assert.equal(strokes.length, 1);
assert.equal(strokes[0].length, 3, "freehand points are passed to the routing region, not to site editing");
run("onClick", mouse(30, 30));

const corners = [];
context.routingTool = "no_cross-box";
context.routingRef.current = { active: true,
  onBoxClick: (point) => corners.push(point), onBoxMove() {} };
run("onClick", mouse(5, 7));
run("onClick", mouse(20, 30));
assert.equal(corners.length, 2);

const movedEndpoints = [];
context.routingTool = "adjust-endpoints";
context.routingRef.current = { active: true,
  onMoveEndpoint: (which, point) => movedEndpoints.push({ which, point }) };
context.map.queryRenderedFeatures = () => [{ properties: { kind: "endpoint", endpoint: "end" } }];
run("onMouseDown", mouse(20, 30));
run("onMouseMove", mouse(25, 35));
run("onMouseUp", { button: 0 });
assert.equal(movedEndpoints[0].which, "end");
assert.equal(movedEndpoints[0].point.x, 25);
assert.equal(context.gesture.current.routingEndpoint, null);
run("onClick", mouse(25, 35));

let cursorText = "";
let popupCount = 0;
context.maplibregl = { Popup: class {
  constructor() { popupCount++; }
  setLngLat() { return this; }
  setText(text) { cursorText = text; return this; }
  addTo() { return this; }
  remove() {}
} };
context.routingTool = "start";
context.routingRef.current = { active: true };
run("onMouseMove", mouse(120.12345678, 27.12345678));
assert.match(cursorText, /起点：经度 120\.1234568°，纬度 27\.1234568°/);
run("onMouseMove", mouse(120.2, 27.5));
assert.match(cursorText, /经度 120\.2000000°，纬度 27\.5000000°/);
assert.equal(popupCount, 1, "cursor tooltip updates in place while the mouse moves");

const erasedRegions = [];
context.routingTool = null;
context.routingRef.current = { active: true, onEraseRegion: (id, kind) => erasedRegions.push([id, kind]) };
context.pointInLanduseRing = () => false;
for (const properties of [
  { kind: "zone", region_index: 2, region_id: "same-id", region_kind: "no_cross" },
  { kind: "building-cluster", cluster_id: "same-id", region_id: "same-id", region_kind: "building_cluster" },
  { kind: "building-cluster", cluster_id: "unconfirmed", selectable: true },
]) {
  context.map.queryRenderedFeatures = () => [{ properties }];
  run("onClick", mouse(10, 10));
}
assert.deepEqual(erasedRegions, [["same-id", "no_cross"], ["same-id", "building_cluster"]],
  "eraser targets the exact source and skips unconfirmed candidates");

const hoverQueries = [], hoverRemoved = [];
let hits = { "routing-points": [{ properties: { kind: "tower", route_id: "r", point_index: 1 } }],
  "routing-lines": [{ properties: { kind: "route", route_id: "r" } }] };
const canvas = { style: {} };
context.tool = "pan";
context.routingHover = { current: null };
context.routingRef.current = { active: true, routes: [{ id: "r" }], onSelect: (id) => selected.push(id) };
context.map = { getLayer: () => true, getCanvas: () => canvas,
  queryRenderedFeatures: (_box, { layers }) => { hoverQueries.push(layers[0]); return hits[layers[0]] ?? []; } };
context.maplibregl.Popup = class {
  setLngLat() { return this; }
  setText(text) { cursorText = text; return this; }
  addTo() { return this; }
  remove() { hoverRemoved.push(true); }
};
context.nearestRoutingSpan = () => 1;
context.routingHoverText = (properties, _state, _frame, span) => `${properties.kind}:${span}`;
context.syncWorkspaceInteraction = () => { canvas.style.cursor = ""; };
run("onMouseMove", mouse(10, 10));
assert.equal(cursorText, "tower:null", "a point takes priority over an overlapping line");
assert.deepEqual(hoverQueries, ["routing-points"]);
assert.equal(canvas.style.cursor, "pointer");
hits = { "routing-lines": [{ properties: { kind: "route", route_id: "r" } }] };
run("onMouseMove", mouse(20, 20));
assert.equal(cursorText, "route:1");
run("onClick", mouse(20, 20));
assert.equal(selected.at(-1), "r", "hovering must not prevent selecting a route");
run("onMouseMove", { ...mouse(20, 20), originalEvent: { button: 0, buttons: 1 } });
assert.equal(context.routingHover.current, null, "dragging removes the hover popup");
assert.equal(canvas.style.cursor, "");
assert.equal(hoverRemoved.length, 1);
const inspections = [];
context.routingRef.current.onSelect = (id, target) => inspections.push({ id, target });
context.routingRef.current.selectedId = "r";
hits = { "routing-points": [{ properties: { kind: "tower", route_id: "r", point_index: 2 } }] };
run("onClick", mouse(15, 25));
assert.equal(inspections.at(-1).id, "r");
assert.equal(inspections.at(-1).target.kind, "tower");
assert.equal(inspections.at(-1).target.pointIndex, 2);
hits = { "routing-points": [{ properties: { kind: "endpoint", endpoint: "start" } }] };
run("onClick", mouse(15, 25));
assert.equal(inspections.at(-1).target.kind, "endpoint");
assert.equal(inspections.at(-1).target.endpoint, "start");
hits = { "routing-lines": [{ properties: { kind: "route", route_id: "r" } }] };
run("onClick", mouse(15, 25));
assert.equal(inspections.at(-1).target.kind, "route");
assert.equal(inspections.at(-1).target.spanIndex, 1);
const hitSource = [];
context.showPowerDetails = (_map, _at, props) => { hitSource.push(props); return { remove() {} }; };
hits = { "routing-points": [{ properties: { kind: "existing-crossing", dataset_id: "province", record_id: 17 } }] };
run("onClick", mouse(15, 25));
assert.equal(hitSource[0].record_id, 17);
assert.equal(inspections.at(-1).target.kind, "route");
console.log("routing hover: points, lines, source crossings, selection and dragging passed");

const fittedBounds = [];
const camera = {
  ready: true, editingTower: true,
  mapRef: { current: { stop() {}, fitBounds: (bounds) => fittedBounds.push(bounds) } },
  containerRef: { current: {} }, lastCorridorCommand: { current: undefined },
  corridorCommand: { kind: "focus", points: [{ x: 1, y: 2 }, { x: 3, y: 4 }] },
  frame: { localToLngLat: ({ x, y }) => ({ lng: x, lat: y }) },
  siteLngLatBounds: (points) => points, measureMapPadding: () => ({}),
  finiteLngLatBounds: (bounds) => bounds.every((pair) => pair.every(Number.isFinite)),
};
const applyCamera = () => vm.runInNewContext(handlers.get("corridorCamera"), camera)();
applyCamera();
camera.corridorCommand = { kind: "focus", points: [{ x: 5, y: 6 }, { x: 7, y: 8 }] };
applyCamera();
assert.equal(fittedBounds.length, 0, "route geometry updates during tower editing must keep the map fixed");
assert.equal(camera.lastCorridorCommand.current, undefined);
camera.editingTower = false;
applyCamera();
applyCamera();
assert.deepEqual(structuredClone(fittedBounds), [[[5, 6], [7, 8]]]);
console.log("routing camera: refit the final corridor once after tower editing ends");
