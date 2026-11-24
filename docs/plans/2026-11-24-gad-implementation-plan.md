# Karma AI Generalized Anxiety Disorder (GAD) implementation plan

Prepared 24 November 2026 from Spitzer et al. GAD-7 validation, the GAD-7/GAD-2 systematic review (PMC11934853), AAFP DSM-5 criteria summary, and WHO ICD-10 F41.1. Planning only; no live anxiety module exists today.

## Outcome and delivery boundaries

Deliver a provisional **GAD direction** from deterministic worry-gate criteria (≥6 months excessive/uncontrollable worry, ≥3 associated symptoms, impairment, exclusions), with optional GAD-7 as **screening/severity only**. Reuse Bipolar I architecture. Inventory already drafts anxiety differentials versus bipolar activation; this plan promotes them into a first-class module without collapsing anxiety into B-block features.

## Literature anchors

| Source | Planning claim |
| --- | --- |
| Spitzer et al. 2006 | GAD-7 validated in primary care; optimized cut point sens 89% / spec 82% |
| GAD-7/GAD-2 review | At ≥10, pooled sens 0.64 / spec 0.91 for GAD; lower sens for any anxiety disorder |
| AAFP 2022 | DSM-5: worry ≥6 months, hard to control, ≥3/6 symptoms, impairment, substance/medical and differential exclusions |
| WHO ICD-10 | F41.1 Generalized anxiety disorder |

## Step 1 — Baseline and testable requirements

**Owner:** engineering + QA.

- Confirm anxiety items in legacy `inventory.py` are **not** live MVP questions.
- Register proposed A01–A10 IDs (see criteria JSON); no collision with D/B/P/SR.
- Requirement IDs linking each DSM/ICD predicate to evidence and tests.

**Exit check:** reviewer can see live vs draft anxiety content.

## Step 2 — Clinical decision table

**Owner:** clinical lead.

Resolve:

- Criteria profile: DSM-5 operationalization vs WHO CDDG wording for F41.1.
- Whether GAD module opens always, after mood route, or on anxiety screen trigger.
- Differential rules vs bipolar activation (fatigue after anxiety insomnia ≠ B02 decreased need for sleep).
- GAD-7 licensing and cutoffs (screen at 10 vs population-specific).
- Comorbid MDD: allow dual provisional directions vs primary ranking policy.

**Exit check:** signed case outcomes; bipolar differential rules written explicitly.

## Step 3 — Five responsibility contracts

Assessment adds `gad_status`, `anxiety_differential`, `gad7_score?`, `code_or_withhold`. Evidence states remain four-valued. Safety stays separate (agitation/suicide still interrupt).

## Step 4 — Storage

Anxiety syndrome evidence is not an “episode of mania.” Use syndrome period with onset/duration months precision; do not reuse activation episode IDs.

## Step 5 — Deterministic predicates

```text
GAD_syndrome_met (proposed):
  excessive_worry_multiple_domains PRESENT          # A01
  worry_difficult_to_control PRESENT                # A02
  duration_months >= 6 OR duration_gate YES         # A03
  associated_count >= 3 of {restlessness, fatigue,
    concentration, irritability, muscle_tension,
    sleep_disturbance}                              # A04–A09
  impairment not minimal/uncertain                  # A10
  exclusions cleared / differentials unresolved→hold
```

Statuses: `met | not_met | unknown_incomplete | candidate`.

**Exit check:** fixtures; GAD-7 score alone never sets `met`.

## Step 6 — Safety

Severe agitation, inability to stay safe, or suicidal ideation still use SR/scanner path. GAD completion is not a safety clearance.

## Step 7 — Interview

Recommended order after signed routing policy:

1. Optional GAD-2/GAD-7 screen (if licensed) or A01 gate question.
2. Controllability + 6-month duration.
3. Associated symptoms one variable per turn.
4. Impairment.
5. Substance/medical + differential clarifiers (panic-only, social-only, trauma reminders, OCD content, mood-only).
6. If bipolar block open, ask explicit discriminators for sleep/energy.

## Step 8 — Diagnosis, codes, differentials

- Primary GAD vs indeterminate.
- WHO F41.1 only when criteria met; else withhold.
- Differentials: panic disorder, social anxiety, PTSD, OCD, MDD with anxious distress (specifier later), bipolar mis-tag.

## Step 9 — API / reasoning view

Show associated symptom checklist and bipolar-discrimination notes when both routes ran.

## Step 10 — Clinician validation

Four actions; allow correction to “anxious distress within mood episode” without forcing F41.1.

## Step 11 — Acceptance matrix

1. Full GAD criteria, mood not primary → GAD.
2. Worry <6 months → not_met / other anxiety consideration.
3. Only 2 associated symptoms → not_met.
4. GAD-7 ≥10 but criteria incomplete → screen positive, not diagnosis.
5. Anxiety insomnia with daytime fatigue + no increased energy → not mania; GAD candidate.
6. Decreased need for sleep + elevated energy → bipolar path outranks GAD activation mislabel.
7. Substance/thyroid hold.
8. Panic attacks only without generalized worry → panic module, not GAD.
9. Trauma-triggered hyperarousal → PTSD differential.
10. Clinician reject F41.1 with rationale.

## Steps 12–14

Working review; anxiety study endpoint; then panic/social/specific phobia modules.

## Milestone gates

- **Gate A:** routing + bipolar differential signed.
- **Gate B:** acceptance + UI.
- **Gate C:** study endpoint.
- **Gate D:** independent module validation.

## Codebase match (current)

| Need | Status |
| --- | --- |
| Live GAD questions/rules | Absent |
| Legacy anxiety differential inventory | Present, not MVP-live |
| Mood/bipolar engine | Live (must not absorb GAD) |
| Shared evidence/safety/review architecture | Partially live; reuse |
