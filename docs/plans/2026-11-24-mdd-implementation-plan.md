# Karma AI Major Depressive Disorder (MDD) implementation plan

Prepared 24 November 2026 from the research pass in [`2026-11-24-research-plan-diagnosis-modules.md`](./2026-11-24-research-plan-diagnosis-modules.md) and the live MDE path in `mood_rules.mde_gate_criteria`. This is an implementation plan; the proposed work has not been implemented or clinically validated.

## Outcome and delivery boundaries

Deliver a provisional **MDD direction** only when a qualifying major depressive episode is established, lifetime mania and hypomania are `not_met`, causal exclusions are cleared, and competing primary-psychosis holds are resolved per approved policy. The result must remain inspectable: evidence → MDE criteria → bipolar exclusions → disorder status → WHO code or withholding reason → ranked alternatives → separate safety → clinician validation.

Reuse the Bipolar I architecture (evidence contract, immutable assessment runs, safety separation, four-action clinician review). Do not treat today’s screening label `MDD` in `determine_diagnosis` as a validated module until this plan’s acceptance matrix passes.

Literature anchors (screening ≠ diagnosis): Kroenke et al. PHQ-9 (sens/spec 88%/88% at ≥10 vs MHP interview); Negeri et al. BMJ IPD meta-analysis (pooled sens/spec 0.85/0.85 at ≥10 vs semistructured interviews); AAFP DSM-5 MDD criteria table; BRIDGE papers on bipolar under-detection in MDE samples.

## Step 1 — Preserve the baseline and make requirements testable

**Owner:** engineering lead + QA. **Dependency:** none.

- Freeze current MDE gate behaviour and the decision-table rows that emit MDD / Complete bipolar assessment / Causality hold.
- Register requirement IDs for DSM-aligned MDE predicates already live (D01–D20, F07) and for missing recurrence/course fields.
- Keep PHQ-9 (if introduced) behind an optional severity continuation; never as the diagnostic predicate.

**Exit check:** every MDD requirement maps to evidence field, rule, API field, UI surface, test, and owner.

## Step 2 — Approve the clinical decision table before changing semantics

**Owner:** clinical lead/PI; backend implements the signed table. **Dependency:** step 1.

Resolve:

- Whether MDD requires explicitly assessed lifetime mania *and* hypomania negatives, or whether B01=NO alone may close bipolar for MDD finalization (current engine behaviour).
- Recurrence: when F32 (single episode) vs F33 (recurrent) is allowed under WHO ICD-10 profile.
- Bereavement/loss judgment: clinician observation vs patient self-report.
- PHQ-9 role: severity only vs optional screen; licensed wording.

**Exit check:** signed expected outcomes for the acceptance cases below. No engineer silently chooses bipolar-exclusion policy.

## Step 3 — Define contracts for the five responsibilities

**Owner:** backend; frontend/QA review. **Dependency:** step 1; rule fields depend on step 2.

Same five contracts as Bipolar I (Interview, Evidence, Assessment, Safety, Clinician validation), with MDD-specific assessment fields: `mde_status`, `bipolar_exclusion_status`, `course` (single/recurrent/unknown), `provisional_diagnosis`, `code_or_withhold_reason`.

**Exit check:** schemas reject inventing “absent” from “not asked”; incomplete MDE cannot become MDD.

## Step 4 — Episode-aware storage

**Owner:** backend/platform. **Dependency:** step 3.

- Depressive episode IDs must remain distinct from activation episode IDs.
- Recurrence evidence cannot overwrite the assessed current/selected depressive period.

**Exit check:** reload preserves original MDE evidence and bipolar-exclusion evidence separately.

## Step 5 — Deterministic MDE + MDD disorder predicates

**Owner:** clinical-engine engineer; clinical lead approves fixtures. **Dependency:** steps 2–3.

Question-format contract (matches live export):

```text
MDE_symptom_met (live):
  ≥5 domains; mood OR anhedonia; same-period YES; ≥14 days; impairment;
  domains D01,D02,D03,D04,D10/D11,D12,D14,D16/D17,D18

MDD_disorder_met (proposed):
  MDE_symptom_met
  AND mania not_met AND hypomania not_met
  AND exclusions cleared
  AND psychosis-bridge policy satisfied
```

Preserve `unknown_incomplete` when bipolar assessment is unfinished → direction remains **Complete bipolar assessment**, not MDD (already partially live).

**Exit check:** fixtures cover MDE+/bipolar cleared → MDD; MDE+/hypomania → not MDD; MDE+/exclusions possible_causal → Causality hold.

## Step 6 — Safety independence

**Owner:** safety lead + engineering. **Dependency:** shared safety policy.

Death thoughts (D18) and SR ladder remain safety-first. MDD completion never suppresses urgent disposition.

**Exit check:** synthetic suicidal case pauses, preserves MDD/incomplete diagnostic status separately.

## Step 7 — Interview extensions

**Owner:** backend + frontend; clinical wording approval. **Dependency:** steps 2–3.

- Keep live depression block order.
- Add only missing recurrence/course clarifiers after bipolar clearance when they change F32 vs F33 or MDD vs other specified.
- Optional PHQ-9 continuation after consent; store as scale evidence, not criterion ticks.

**Exit check:** interview → normalized evidence → MDE gate demonstrated without prefilled fixtures alone.

## Step 8 — Provisional diagnosis, codes, differentials

**Owner:** clinical-engine + frontend. **Dependency:** steps 2, 3, 5, 7.

- Primary: MDD direction or hold/insufficient evidence.
- WHO allowlist: F32.x / F33.x only with established course; withhold rather than emit F32.9/F33.9 from missingness alone (per WHO plan).
- Differentials: Bipolar II incomplete, mixed anxiety-depression consideration, substance/medical hold, adjustment disorder (later module).

**Exit check:** every case returns diagnosis/status, code or withhold reason, alternatives, linked evidence.

## Step 9 — Assessment API and reasoning view

**Owner:** backend + frontend. **Dependency:** step 3 contract.

Show: quotes → MDE domains → bipolar exclusion trail → exclusions → MDD/hold → next discriminator.

**Exit check:** UI and JSON agree on uncertainty.

## Step 10 — Clinician validation

**Owner:** backend + frontend. **Dependency:** steps 3–4, 9.

confirm / correct / reject / defer; corrections create amendments; original AI run immutable.

**Exit check:** four actions survive reload.

## Step 11 — Acceptance matrix

**Owner:** QA; clinical lead signs expectations. **Dependency:** steps 5–10.

Required synthetic cases:

1. Classic MDE, B01 NO, exclusions cleared → MDD.
2. MDE with incomplete bipolar block → Complete bipolar assessment (not MDD).
3. MDE + hypomania → Bipolar II path (not MDD).
4. MDE + mania → Bipolar I (not MDD).
5. MDE + substance/medical YES → Causality hold.
6. Subthreshold symptom count → Criteria not established.
7. Uncertain duration/same-period → unknown_incomplete, no MDD.
8. Safety interrupt mid-depression → diagnostic status preserved.
9. Optional PHQ-9 high score with MDE not_met → screen positive consideration only, not MDD.
10. Clinician correct from MDD to Bipolar II with rationale.

**Exit check:** all pathways pass with traces; no code without allowlisted mapper support.

## Step 12 — Working review handoff

**Owner:** engineering + clinical lead.

Demonstrate fixture and interview modes; return architecture, gaps, owners, remaining decisions.

## Step 13 — Study endpoint (shared programme)

MDD is a distinct study endpoint from Bipolar I/II (per Bipolar I plan Step 13). Prespecify denominators for indeterminate and bipolar-rule-out cases.

## Step 14 — Downstream modules

After MDD acceptance: substance/medical positive pathways; other specified depressive; adjustment disorder; full specifier catalog.

## Milestone gates

- **Gate A:** clinical table signed (bipolar exclusion + recurrence coding).
- **Gate B:** acceptance matrix + reasoning UI.
- **Gate C:** study endpoint ready.
- **Gate D:** module validation distinct from Bipolar I approval.

## Codebase match (current)

| Need | Status |
| --- | --- |
| MDE 5/9 + core + 2 weeks + impairment | Live |
| Exclusion screens | Live |
| Bipolar gate before MDD finalize | Live (incomplete bipolar blocks MDD) |
| Recurrence / F32 vs F33 evidence | Incomplete |
| PHQ-9 severity continuation | Not live |
| Immutable assessment + WHO mapper | Not complete (shared platform gap) |
