import assert from "node:assert/strict";
import { terrainOverlayRequest, visibleOverlayUrl, LatestOverlayRequest, feasibilityCacheKey, feasibilityRequest, replaceOverlayObjectUrl } from "../../.tmp-problem-snapshot/map/feasibility_overlay.js";
import { SiteEdit } from "../../.tmp-problem-snapshot/map/site_edit.js";

const edit = new SiteEdit()
  .withPolicies("blocked", "costly", 0.7)
  .addExclusion([{ x: 1, y: 1 }, { x: 4, y: 1 }, { x: 1, y: 4 }]);
const body = feasibilityRequest(edit.searchConfig());
assert.deepEqual(Object.keys(body), [
  "mountain_policy",
  "field_policy",
  "field_cost",
  "exclusion_zones",
  "feasible_zones",
  "road_setback_m",
  "water_setback_m",
  "max_elevation_m",
]);
assert.equal(body.road_setback_m, 5);
assert.equal(body.water_setback_m, 5);
assert.equal(body.mountain_policy, "blocked");
assert.equal(body.field_policy, "allowed");
assert.equal(body.field_cost, 0.5);
assert.equal(body.exclusion_zones.length, 1);
assert.equal(body.max_elevation_m, null);
const limited = feasibilityRequest(edit.withElevation(true, "200").searchConfig());
const tighter = feasibilityRequest(edit.withElevation(true, "150").searchConfig());
assert.equal(limited.max_elevation_m, 200);
assert.equal(tighter.max_elevation_m, 150);
assert.equal(feasibilityRequest(edit.withElevation(true, "200").withElevation(false).searchConfig()).max_elevation_m, null);
assert.notEqual(
  feasibilityCacheKey("scene", 1, 1, JSON.stringify(limited)),
  feasibilityCacheKey("scene", 1, 1, JSON.stringify(tighter)),
);

const gate = new LatestOverlayRequest();
const oldRequest = gate.begin();
const currentRequest = gate.begin();
assert.equal(gate.isCurrent(oldRequest), false);
assert.equal(gate.isCurrent(currentRequest), true);

const revoked = [];
let url = replaceOverlayObjectUrl(null, "blob:first", (value) => revoked.push(value));
url = replaceOverlayObjectUrl(url, "blob:second", (value) => revoked.push(value));
assert.equal(url, "blob:second");
assert.deepEqual(revoked, ["blob:first"]);
url = replaceOverlayObjectUrl(url, null, (value) => revoked.push(value));
assert.equal(url, null);
assert.deepEqual(revoked, ["blob:first", "blob:second"]);


const preview = terrainOverlayRequest("demo", 1, "r1", "15");
const rendered = {key: preview.key, url: "blob:15"};
assert.equal(visibleOverlayUrl(rendered, preview.key), "blob:15");
assert.deepEqual(terrainOverlayRequest("demo", 1, "r1", " 15.0 "), preview);
assert.equal(terrainOverlayRequest("demo", 1, "r1", "").slope, null);
for (const slope of ["-1", "100", "NaN"]) {
  assert.equal(terrainOverlayRequest("demo", 1, "r1", slope), null);
}
const valleyPreview = terrainOverlayRequest("demo", 1, "r1", "15", 1, "standard");
assert.notEqual(valleyPreview.key, terrainOverlayRequest("demo", 1, "r1", "15", 2, "standard").key);
assert.notEqual(valleyPreview.key, terrainOverlayRequest("demo", 1, "r1", "15", 1, "off").key);
assert.notEqual(terrainOverlayRequest("demo", 1, "r1", "15", 1, "standard", "legacy").key,
  terrainOverlayRequest("demo", 1, "r1", "15", 1, "standard", "slope_support").key);
for (const key of [null, terrainOverlayRequest("demo", 1, "r2", "15").key,
  terrainOverlayRequest("demo", 1, "r1", "30").key, terrainOverlayRequest("demo", 2, "r1", "15").key,
  terrainOverlayRequest("other", 1, "r1", "15").key]) {
  assert.equal(visibleOverlayUrl(rendered, key), null);
}
assert.equal(visibleOverlayUrl(null, preview.key), null);
