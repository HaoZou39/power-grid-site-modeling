import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  SITE_VIEW_CLEARANCE_PX,
  measureMapPadding,
  containShift,
  finiteLngLatBounds,
  minInnerPx,
  paddedView,
  paddingFitsMap,
  screenBounds,
  siteLngLatBounds,
  viewportPadding,
} from "../../.tmp-problem-snapshot/map/site_viewport.js";

const map = { left: 0, top: 0, right: 1920, bottom: 1080 };
const gap = SITE_VIEW_CLEARANCE_PX;

const panels = [
  { selector: ".hud-top", style: { position: "absolute" }, getBoundingClientRect: () => ({ left: 0, top: 0, right: 1920, bottom: 150, width: 1920, height: 150 }) },
  { selector: ".routing-results", style: { position: "absolute" }, getBoundingClientRect: () => ({ left: 1360, top: 462, right: 1920, bottom: 1062, width: 560, height: 600 }) },
  { selector: ".compare-panel", style: { position: "absolute", display: "none" }, getBoundingClientRect: () => ({ left: 0, top: 200, right: 400, bottom: 1000, width: 400, height: 800 }) },
  { selector: ".layer-panel", style: { position: "absolute" }, getBoundingClientRect: () => ({ left: 1455, top: 448, right: 1765, bottom: 1008, width: 310, height: 560 }) },
  { selector: ".agent-drawer", style: { position: "absolute" }, getBoundingClientRect: () => ({ left: 980, top: 220, right: 1340, bottom: 820, width: 360, height: 600 }) },
];
const previousGetStyle = globalThis.getComputedStyle;
globalThis.getComputedStyle = (element) => element.style;
try {
  const container = { getBoundingClientRect: () => map,
    closest: () => ({ querySelectorAll: (selectors) => panels.filter((panel) => selectors.split(", ").includes(panel.selector)) }) };
  assert.equal(measureMapPadding(container).right, gap, "ordinary site framing retains its existing padding");
  assert.equal(measureMapPadding(container, true).right, 560 + gap, "corridor focus leaves space for the docked results panel");
  assert.equal(measureMapPadding(container, true).left, gap, "hidden comparison panel reserves no map space");
  assert.equal(measureMapPadding(container, true).bottom, gap, "GIS and AI windows do not become bottom padding");
  panels[1].getBoundingClientRect = () => ({ left: 900, top: 240, right: 1460, bottom: 840, width: 560, height: 600 });
  assert.equal(measureMapPadding(container, true).right, gap, "a results window dragged off the edge is not edge padding");
} finally {
  if (previousGetStyle) globalThis.getComputedStyle = previousGetStyle;
  else delete globalThis.getComputedStyle;
}

const fitted = viewportPadding(map, [
  { box: { left: 0, top: 0, right: 1920, bottom: 236 }, overlays: true },
  { box: { left: 18, top: 248, right: 358, bottom: 1062 }, overlays: true },
  { box: { left: 1788, top: 260, right: 1902, bottom: 420 }, overlays: true },
  { box: { left: 0, top: 0, right: 1920, bottom: 366 }, overlays: false },
]);

assert.equal(fitted.top, 236 + gap);
assert.equal(fitted.left, 358 + gap);
assert.equal(fitted.right, 1920 - 1788 + gap);
assert.equal(fitted.bottom, gap);

const zoomControl = viewportPadding(map, [
  { box: { left: 1870, top: 960, right: 1910, bottom: 1060 }, overlays: true },
]);
assert.equal(zoomControl.right, 1920 - 1870 + gap);
assert.equal(zoomControl.bottom, gap);

const tight = viewportPadding(
  { left: 0, top: 0, right: 320, bottom: 200 },
  [
    { box: { left: 0, top: 0, right: 320, bottom: 180 }, overlays: true },
    { box: { left: 0, top: 160, right: 320, bottom: 200 }, overlays: true },
  ],
);
assert.ok(paddingFitsMap({ left: 0, top: 0, right: 320, bottom: 200 }, tight));
assert.ok(tight.top + tight.bottom <= 200 - minInnerPx(200));
assert.ok(tight.top >= tight.bottom);
assert.ok(200 - tight.top - tight.bottom >= minInnerPx(200));

const inside = containShift(
  { left: 80, top: 40, right: 180, bottom: 140 },
  { left: 20, top: 30, right: 300, bottom: 200 },
);
assert.deepEqual(inside, { x: 0, y: 0 });

const pastRight = containShift(
  { left: 50, top: 40, right: 150, bottom: 80 },
  { left: 0, top: 0, right: 100, bottom: 100 },
);
assert.deepEqual(pastRight, { x: -50, y: 0 });

const above = containShift(
  { left: 10, top: -80, right: 40, bottom: -20 },
  { left: 0, top: 0, right: 100, bottom: 100 },
);
assert.deepEqual(above, { x: 0, y: 80 });

const zoomedIn = containShift(
  { left: 0, top: 20, right: 400, bottom: 300 },
  { left: 0, top: 0, right: 100, bottom: 100 },
);
assert.deepEqual(zoomedIn, { x: 0, y: -20 });

const corners = screenBounds([
  { x: 12, y: 40 },
  { x: 80, y: 10 },
  { x: 4, y: 90 },
]);
assert.deepEqual(corners, { left: 4, top: 10, right: 80, bottom: 90 });

const view = paddedView(1000, 800, { top: 200, right: 40, bottom: 30, left: 360 });
assert.deepEqual(view, { left: 360, top: 200, right: 960, bottom: 770 });

assert.deepEqual(siteLngLatBounds([[120.4, 27.5], [120.5, 27.4], [120.4, 27.5]]), [
  [120.4, 27.4],
  [120.5, 27.5],
]);

const gisInterior = viewportPadding(map, [
  { box: { left: 0, top: 0, right: 1920, bottom: 150 }, overlays: true },
  { box: { left: 18, top: 248, right: 358, bottom: 1062 }, overlays: true },
  { box: { left: 800, top: 250, right: 1110, bottom: 810 }, overlays: true },
]);
assert.equal(gisInterior.top, 150 + gap, "a tall GIS window in the map interior must not become top padding");
assert.equal(gisInterior.bottom, gap, "a tall GIS window in the map interior must not become bottom padding");
assert.ok(1080 - gisInterior.top - gisInterior.bottom >= minInnerPx(1080));

for (const box of [
  { left: 1455, top: 448, right: 1765, bottom: 1008 },
  { left: 40, top: 200, right: 350, bottom: 760 },
  { left: 780, top: 180, right: 1090, bottom: 740 },
  { left: 1500, top: 40, right: 1810, bottom: 600 },
  { left: 820, top: 500, right: 1130, bottom: 980 },
]) {
  const moved = viewportPadding(map, [{ box, overlays: true }]);
  assert.equal(moved.top, gap);
  assert.equal(moved.bottom, gap);
  assert.equal(moved.left, gap);
  assert.equal(moved.right, gap);
}

const gisAndAi = viewportPadding(map, [
  { box: { left: 0, top: 0, right: 1920, bottom: 150 }, overlays: true },
  { box: { left: 1455, top: 448, right: 1765, bottom: 1008 }, overlays: true },
  { box: { left: 980, top: 220, right: 1340, bottom: 820 }, overlays: true },
]);
assert.equal(gisAndAi.top, 150 + gap);
assert.equal(gisAndAi.bottom, gap);
assert.equal(gisAndAi.right, gap);

const crowded = viewportPadding(map, [
  { box: { left: 0, top: 0, right: 1920, bottom: 150 }, overlays: true },
  { box: { left: 18, top: 248, right: 358, bottom: 1062 }, overlays: true },
  { box: { left: 1360, top: 462, right: 1920, bottom: 1062 }, overlays: true },
  { box: { left: 1455, top: 448, right: 1765, bottom: 1008 }, overlays: true },
  { box: { left: 420, top: 620, right: 1100, bottom: 1020 }, overlays: true },
  { box: { left: 500, top: 200, right: 860, bottom: 740 }, overlays: true },
  { box: { left: 700, top: 180, right: 1260, bottom: 580 }, overlays: true },
]);
assert.equal(crowded.left, 358 + gap);
assert.equal(crowded.right, 560 + gap);
assert.equal(crowded.bottom, gap);
assert.ok(paddingFitsMap(map, crowded));

const collapsed = viewportPadding(map, [
  { box: { left: 1600, top: 980, right: 1760, bottom: 1030 }, overlays: true },
]);
assert.deepEqual(collapsed, { top: gap, right: gap, bottom: gap, left: gap });

const resizedGis = viewportPadding(map, [
  { box: { left: 1200, top: 160, right: 1680, bottom: 980 }, overlays: true },
]);
assert.equal(resizedGis.bottom, gap);
assert.equal(resizedGis.right, gap);

const squeezed = viewportPadding(map, [
  { box: { left: 0, top: 0, right: 1920, bottom: 420 }, overlays: true },
  { box: { left: 0, top: 160, right: 520, bottom: 1080 }, overlays: true },
  { box: { left: 1280, top: 160, right: 1920, bottom: 1080 }, overlays: true },
  { box: { left: 0, top: 860, right: 1920, bottom: 1080 }, overlays: true },
]);
assert.ok(paddingFitsMap(map, squeezed), "edge panels that consume the map fall back to a usable inner frame");
assert.ok(1920 - squeezed.left - squeezed.right >= minInnerPx(1920));
assert.ok(1080 - squeezed.top - squeezed.bottom >= minInnerPx(1080));

for (const size of [[1280, 720], [1440, 900], [1920, 1080], [2560, 1440], [800, 600]]) {
  const box = { left: 0, top: 0, right: size[0], bottom: size[1] };
  const padding = viewportPadding(box, [
    { box: { left: 0, top: 0, right: size[0], bottom: 140 }, overlays: true },
    { box: { left: Math.max(48, size[0] - 465), top: Math.max(160, size[1] - 632), right: size[0] - 155, bottom: size[1] - 72 }, overlays: true },
  ]);
  assert.equal(padding.bottom, gap, `${size[0]}x${size[1]} GIS default must not inflate bottom padding`);
  assert.ok(paddingFitsMap(box, padding));
}

const liveChrome = viewportPadding({ left: 0, top: 0, right: 1500, bottom: 807 }, [
  { box: { left: 0, top: 0, right: 1500, bottom: 78 }, overlays: true, chrome: true },
  { box: { left: 0, top: 78, right: 1500, bottom: 183 }, overlays: true, chrome: true },
  { box: { left: 18, top: 245, right: 358, bottom: 789 }, overlays: true, chrome: true },
  { box: { left: 1380, top: 195, right: 1482, bottom: 321 }, overlays: true, chrome: true },
  { box: { left: 963, top: 695, right: 1500, bottom: 807 }, overlays: true, chrome: true },
  { box: { left: 1100, top: 333, right: 1500, bottom: 789 }, overlays: true },
  { box: { left: 800, top: 250, right: 1110, bottom: 740 }, overlays: true },
]);
assert.equal(liveChrome.top, 183 + gap, "stacked title and toolbar reserve the top band");
assert.equal(liveChrome.left, 358 + gap, "the left work panel stays a left inset");
assert.equal(liveChrome.right, 400 + gap, "a docked results window stays a right inset");
assert.ok(liveChrome.left < 500, "a full-width toolbar must not become left padding");
assert.ok(paddingFitsMap({ left: 0, top: 0, right: 1500, bottom: 807 }, liveChrome));
assert.ok(1500 - liveChrome.left - liveChrome.right >= minInnerPx(1500));

const stackedToolbar = viewportPadding(map, [
  { box: { left: 0, top: 0, right: 1920, bottom: 78 }, overlays: true, chrome: true },
  { box: { left: 0, top: 78, right: 1920, bottom: 183 }, overlays: true, chrome: true },
]);
assert.equal(stackedToolbar.top, 183 + gap);
assert.equal(stackedToolbar.left, gap);
assert.equal(stackedToolbar.right, gap);

assert.equal(finiteLngLatBounds([[120.4, 27.4], [120.5, 27.5]]), true);
assert.equal(finiteLngLatBounds([[Number.NaN, 27.4], [120.5, 27.5]]), false);
assert.equal(finiteLngLatBounds([[120.5, 27.4], [120.4, 27.5]]), false);

const worldMap = readFileSync(new URL("./world_map.tsx", import.meta.url), "utf8");
assert.match(worldMap, /measureMapPadding/);
assert.doesNotMatch(worldMap, /top:\s*160/);
console.log("site viewport padding, docked edges and safe inner frame passed");
