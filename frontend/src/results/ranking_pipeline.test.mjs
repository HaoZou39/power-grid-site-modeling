import assert from "node:assert/strict";
import { commitSliderEdge, hasRankingFilter, rankThroughThresholds, rankingMapIds, sliderStepCount, sliderTickToBound, valueExtent } from "../../.tmp-ranking/results/ranking_pipeline.js";

const valueOf = (item, key) => item[key];
const values = [1, 2, 3, 4, 5];
const items = values.map((value) => ({ value, other: value * 10 }));
const extent = valueExtent(items, "value", valueOf);
const steps = sliderStepCount(extent, false);

function count(stages) {
  return rankThroughThresholds(items, stages, valueOf).active.length;
}
function slide(stage, edge, tick, inputExtent = extent, inputSteps = steps, integer = false) {
  return { ...stage, ...commitSliderEdge(stage, edge, tick, inputExtent, inputSteps, integer) };
}
function openStage(key = "value") {
  return { key, direction: "ascending", lower: extent.min, upper: extent.max, lowerOpen: true, upperOpen: true };
}

const lowered = slide(openStage(), "lower", 1);
assert.equal(count([lowered]), 4, "moving the lower thumb inward should drop the minimum");
assert.equal(count([slide(lowered, "lower", 0)]), 5, "returning the lower thumb should restore every candidate");

const raised = slide(openStage(), "upper", steps - 1);
assert.equal(count([raised]), 4, "moving the upper thumb inward should drop the maximum");
const restoredUpper = slide(raised, "upper", steps);
assert.equal(restoredUpper.upper, extent.max);
assert.equal(count([restoredUpper]), 5, "returning the upper thumb should restore every candidate");

const empty = { key: "value", direction: "ascending", lower: 2.4, upper: 2.5 };
assert.equal(count([empty]), 0, "a gap between values should retain nothing");
assert.equal(count([slide(slide(empty, "lower", 0), "upper", steps)]), 5, "widening an empty range should restore every candidate");

let traveling = openStage();
for (let i = 0; i < 20; i += 1) {
  traveling = slide(traveling, "lower", 1);
  assert.equal(count([traveling]), 4);
  traveling = slide(traveling, "lower", 0);
  assert.equal(count([traveling]), 5, "repeated slider travel should not permanently drop a candidate");
}

const floats = [0.1, 0.2, 0.1 + 1 / 3];
const floatItems = floats.map((value) => ({ value }));
const floatExtent = valueExtent(floatItems, "value", valueOf);
const floatSteps = sliderStepCount(floatExtent, false);
const almost = sliderTickToBound(floatSteps - 1, floatExtent, floatSteps, "upper", false);
const end = sliderTickToBound(floatSteps, floatExtent, floatSteps, "upper", false);
assert.ok(almost.value < floatExtent.max && end.open && end.value === floatExtent.max);
assert.equal(rankThroughThresholds(floatItems, [{ key: "value", direction: "ascending", lower: floatExtent.min, upper: almost.value }], valueOf).active.length, 2);
assert.equal(rankThroughThresholds(floatItems, [{ key: "value", direction: "ascending", lower: floatExtent.min, upper: end.value, lowerOpen: true, upperOpen: true }], valueOf).active.length, 3);

const duplicates = [1, 1, 2, 3, 5].map((value) => ({ value }));
const duplicateExtent = valueExtent(duplicates, "value", valueOf);
const duplicateSteps = sliderStepCount(duplicateExtent, false);
const duplicateOpen = { key: "value", direction: "ascending", lower: duplicateExtent.min, upper: duplicateExtent.max, lowerOpen: true, upperOpen: true };
const aboveBothMins = slide(duplicateOpen, "lower", 1, duplicateExtent, duplicateSteps);
assert.equal(rankThroughThresholds(duplicates, [aboveBothMins], valueOf).active.length, 3);
assert.equal(rankThroughThresholds(duplicates, [slide(aboveBothMins, "lower", 0, duplicateExtent, duplicateSteps)], valueOf).active.length, 5);

const narrowed = { key: "value", direction: "ascending", lower: 2, upper: extent.max, upperOpen: true };
const sortOnly = { key: "other", direction: "descending", lower: 20, upper: 50, lowerOpen: true, upperOpen: true };
assert.equal(hasRankingFilter(items, [sortOnly], valueOf), false);
assert.equal(count([narrowed, sortOnly]), 4);
assert.equal(count([{ ...narrowed, lowerOpen: true }, sortOnly]), 5, "a later sort-only round must not block widening an earlier round");
const explicitLater = { key: "other", direction: "descending", lower: 10, upper: 30 };
assert.equal(count([{ ...narrowed, lowerOpen: true }, explicitLater]), 3, "a later explicit numeric filter must stay in force");
assert.equal(count([{ key: "value", direction: "ascending", lower: 2, upper: 5 }, sortOnly]), 4, "a historical stage without open flags stays closed");

const counts = [0, 1, 1, 2].map((value) => ({ value }));
const countExtent = valueExtent(counts, "value", valueOf);
const countSteps = sliderStepCount(countExtent, true);
const countOpen = { key: "value", direction: "ascending", lower: countExtent.min, upper: countExtent.max, lowerOpen: true, upperOpen: true };
assert.equal(rankThroughThresholds(counts, [slide(countOpen, "lower", 1, countExtent, countSteps, true)], valueOf).active.length, 3);
assert.equal(rankThroughThresholds(counts, [slide(countOpen, "upper", countSteps, countExtent, countSteps, true)], valueOf).active.length, 4);

const left = [{ value: 1 }, { value: 2 }, { value: 3 }];
const right = [{ value: 10 }, { value: 20 }];
assert.equal(rankThroughThresholds(left, [{ key: "value", direction: "ascending", lower: 2, upper: 3 }], valueOf).active.length, 2);
assert.equal(rankThroughThresholds(right, [openStage()], valueOf).active.length, 2, "one corridor's stages must not change another corridor's candidates");

const saved = JSON.parse(JSON.stringify([lowered]));
assert.equal(count(saved), count([lowered]));
assert.equal(count(JSON.parse(JSON.stringify([restoredUpper]))), 5, "restoring a released end should keep every candidate");

const ranked = rankThroughThresholds(
  Array.from({ length: 12 }, (_, index) => ({ id: `r${index}`, value: index + 1 })),
  [{ key: "value", direction: "ascending", lower: 3, upper: 12 }],
  valueOf,
);
const idOf = (item) => item.id;
assert.equal(rankingMapIds(ranked.rows, idOf, "retained").join(), "r2,r3,r4,r5,r6,r7,r8,r9,r10,r11");
assert.equal(rankingMapIds(ranked.rows, idOf, "top-ten").join(), "r2,r3,r4,r5,r6,r7,r8,r9,r10,r11");
assert.equal(rankingMapIds(ranked.rows, idOf, "all").length, 12);
const many = rankThroughThresholds(Array.from({ length: 12 }, (_, index) => ({ id: `r${index}`, value: index + 1 })), [], valueOf);
assert.equal(rankingMapIds(many.rows, idOf, "top-ten").join(), "r0,r1,r2,r3,r4,r5,r6,r7,r8,r9");
assert.equal(rankingMapIds(many.rows, idOf, "retained").length, 12);
assert.equal(rankingMapIds([], idOf, "top-ten").length, 0);
const few = rankThroughThresholds(many.rows.map((row) => row.item), [{ key: "value", direction: "ascending", lower: 8, upper: 12 }], valueOf);
assert.equal(rankingMapIds(few.rows, idOf, "top-ten").join(), rankingMapIds(few.rows, idOf, "retained").join());
assert.equal(rankingMapIds(few.rows, idOf, "top-ten").length, 5);
