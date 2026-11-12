import assert from "node:assert/strict";
import test from "node:test";
import { evidencePresentation } from "./clinicalEvidence.mjs";

test("uncertain evidence stays visibly uncertain even with a false legacy flag", () => {
  const shown = evidencePresentation("uncertain", false);
  assert.equal(shown.label, "Uncertain");
  assert.equal(shown.symbol, "?");
  assert.notEqual(shown.symbol, evidencePresentation("absent").symbol);
});

test("missing, unasked and unrecognized evidence never display as absent", () => {
  for (const state of [undefined, null, "not_asked", "not_assessed", "unknown", "unexpected", "__proto__", "toString"]) {
    const shown = evidencePresentation(state);
    assert.equal(shown.label, "Not assessed");
    assert.equal(shown.symbol, "—");
  }
  assert.equal(evidencePresentation("not_assessed", false).label, "Not assessed");
});

test("confirmed positive and negative findings keep distinct labels and symbols", () => {
  assert.equal(evidencePresentation("present").label, "Present");
  assert.equal(evidencePresentation("present").symbol, "✓");
  assert.equal(evidencePresentation("absent").label, "Absent");
  assert.equal(evidencePresentation("absent").symbol, "✗");
});

test("existing checklists without evidence states retain their boolean presentation", () => {
  assert.equal(evidencePresentation(undefined, true).symbol, "✓");
  assert.equal(evidencePresentation(undefined, false).symbol, "✗");
  assert.equal(evidencePresentation("uncertain", true).symbol, "?");
});
