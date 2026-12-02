"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
require("../../apps/web/assets/visual-motion.js");

const visual = globalThis.AIndaDaVisual;

test("keeps a null point as a gap rather than zero", () => assert.deepEqual(visual.split([.2, null, .4, .5]), [[{ index: 0, value: .2 }], [{ index: 2, value: .4 }, { index: 3, value: .5 }]]));
test("keeps true zero as an observed point", () => assert.deepEqual(visual.split([0, null]), [[{ index: 0, value: 0 }]]));
test("does not connect across nonfinite values", () => assert.equal(visual.split([.2, NaN, .8]).length, 2));
test("handles all missing data", () => assert.deepEqual(visual.split([null, undefined]), []));
test("rejects probabilities above one", () => assert.equal(visual.probability(1.01), false));
test("rejects string probabilities", () => assert.equal(visual.probability("0.2"), false));
test("formats unavailable probability explicitly", () => assert.equal(visual.formatProbability(null), "–"));
test("formats decimal probabilities precisely", () => assert.equal(visual.formatProbability(.224), "22,4%"));
test("does not round a tiny positive probability to zero", () => assert.equal(visual.formatProbability(.0002), "<0,1%"));
test("does not round a near-certain probability to certainty", () => assert.equal(visual.formatProbability(.9998), ">99,9%"));
test("computes adjacent compatible changes in percentage points", () => assert.ok(Math.abs(visual.comparableDelta(.32, .27, "model-a", "model-a", 37, 36) - 5) < 1e-10));
test("does not compare different model versions", () => assert.equal(visual.comparableDelta(.32, .27, "model-a", "model-b", 37, 36), null));
test("does not compare unknown model versions", () => assert.equal(visual.comparableDelta(.32, .27, null, null, 37, 36), null));
test("does not compare missing observations", () => assert.equal(visual.comparableDelta(.32, null, "model-a", "model-a", 37, 36), null));
test("does not compare nonconsecutive rounds as previous round", () => assert.equal(visual.comparableDelta(.32, .27, "model-a", "model-a", 37, 35), null));
test("easing begins at the source", () => assert.equal(visual.interpolate(0.2, 0.8, 0), .2));
test("easing ends at the true target", () => assert.ok(Math.abs(visual.interpolate(.2, .8, 1) - .8) < 1e-12));
test("clamps negative animation progress", () => assert.equal(visual.ease(-1), 0));
test("clamps animation progress above one", () => assert.equal(visual.ease(2), 1));
test("interpolation is monotone for decreasing values", () => assert.ok(visual.interpolate(.8, .2, .25) > visual.interpolate(.8, .2, .75)));
const element = () => {
  const visible = { textContent: "" }, accessible = { textContent: "" };
  return { visible, accessible, querySelector: (selector) => selector === "[data-metric-visible]" ? visible : accessible };
};
test("sets the true accessible value without animation when disabled", () => {
  const node = element();
  visual.animate(node, .224, visual.formatProbability, { from: .1, enabled: false });
  assert.equal(node.accessible.textContent, "22,4%");
});
test("does not animate absent data through zero", () => {
  const node = element();
  visual.animate(node, null, visual.formatProbability, { from: .1 });
  assert.equal(node.visible.textContent, "–");
});
