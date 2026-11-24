# Karma AI Bipolar II implementation plan

Prepared 24 November 2026 from literature retrieval (BRIDGE/Angst; Nierenberg state-of-the-art review; Simpson reliability) and the live hypomania + MDE path. Planning only; not clinically validated.

## Outcome and delivery boundaries

A provisional **Bipolar II** direction requires independently established **hypomanic episode** evidence, independently established **major depressive episode** evidence, **lifetime mania `not_met`**, and an approved exclusion policy. Hypomania must fail mania severity (no marked impairment, hospitalization, or psychosis on the assessed activation). Outputs follow the Bipolar I slice: structured evidence, criteria, exclusions, provisional diagnosis, WHO code or withhold reason, differentials, safety, clinician validation.

Do not treat today’s early `Bipolar II` label as module acceptance. Step 14 of the Bipolar I plan already sequences this module after shared hypomania/MDE rules.

## Literature constraints recorded for clinical decision (Step 2)

| Source | Claim used in planning |
| --- | --- |
| Angst et al. 2012 (BRIDGE, n=5,635 MDE) | Increased activity valid as stem; irritable mood supports higher associated count (4/7); 1–3 day hypomania validated on study validators; authors recommended dropping automatic substance/medical exclusions in that research framing |
| Angst et al. 2011 | Specifier found 47% bipolarity vs 16% DSM-IV-TR bipolar in MDE sample |
| Nierenberg review | DSM-5 hypomania ≥4 days; ICD-11 “several days”; no psychosis/hospitalization/marked impairment or else mania; field-trial concordance cited 0.40 BP-II vs 0.56 BP-I |
| Simpson et al. | Good BP-II reliability achievable with expert interviews (hypomania test-retest κ=0.72; best-estimate κ=0.99) |
| STEP-BD / Fredskild / ECNP | Energy/activity Criterion A reduces identified hypo/mania episodes; lifetime diagnosis less affected |

**Product default until clinical sign-off:** keep live DSM-aligned gates (energy core, ≥4 days, baseline change, associated 3/4, no mania severity). Treat BRIDGE 1–3 day and “drop exclusions” proposals as explicit clinical decisions, not silent engine changes.

## Step 1 — Preserve baseline and make requirements testable

**Owner:** engineering + QA.

- Freeze `hypomanic_gate_criteria`, `mde_gate_criteria`, and decision rows that emit Bipolar II.
- Requirement IDs for: lifetime mania exclusion, hypo duration policy, MDE independence, exclusion timing per period.

**Exit check:** each requirement has evidence field + test hook.

## Step 2 — Approve clinical decision table

**Owner:** clinical lead/PI.

Resolve:

- Hypomania duration: strict ≥4 days vs research 1–3 day optional pathway.
- Whether antidepressant-associated activation is causal hold, bipolar evidence, or clinician adjudication only (BRIDGE vs DSM-5 tension).
- How firmly lifetime mania must be assessed before BP-II (single negative B21/B20/B22 set vs dedicated lifetime mania interview).
- WHO coding: clinical_subtype=bipolar_II with F31.8 vs withhold pending current-episode fields (existing WHO plan).

**Exit check:** signed outcomes for acceptance cases; unresolved items block only affected semantics.

## Step 3 — Five responsibility contracts

Interview / Evidence / Assessment / Safety / Clinician validation — identical envelope to Bipolar I, with assessment fields: `mania_status`, `hypomania_status`, `mde_status`, `bipolar_ii_status`, `code_or_withhold`.

Missing mania assessment ⇒ `unknown_incomplete`, not BP-II.

## Step 4 — Episode-aware storage

Store activation (hypomania) and depression episodes as separate evidence scopes. Do not combine features across periods to meet either gate.

## Step 5 — Deterministic predicates

Question-format contract:

```text
hypomania_met (live):
  B01 open
  (elevated OR irritable) AND increased_energy
  duration_days >= 4
  baseline_change YES
  associated >= 3 (or >= 4 irritable-only)
  NO marked_impairment / hospitalization / psychosis

bipolar_II_met (proposed refinement):
  hypomania_met
  AND MDE_symptom_met
  AND mania status == not_met
  AND exclusions per signed policy
```

If mania becomes `met`, precedence remains **Bipolar I** (live decision table).

**Exit check:** reference positives/negatives; document any intentional divergence from BRIDGE specifier.

## Step 6 — Safety

Hypomania without marked impairment still allows depression-linked suicidality. Safety remains independent.

## Step 7 — Interview extensions

- Keep B-block for activation; ensure lifetime mania discriminators are asked when hypo is near-threshold.
- Confirm MDE block (or historical MDE evidence) before BP-II finalize.
- Clarifiers for 2–3 day activations only if Step 2 authorizes a research pathway labelled non-DSM.

## Step 8 — Diagnosis, codes, differentials

- Primary: Bipolar II or hold.
- WHO: prefer subtype metadata + F31.8 only when allowlisted mapper supports it; else withhold.
- Differentials: Bipolar I incomplete severity, MDD with incomplete bipolar, cyclothymia (later), substance-induced.

## Step 9 — API / reasoning view

Trail must show hypo criteria, MDE criteria, mania negative evidence, and which duration policy version ran.

## Step 10 — Clinician validation

Four actions; correcting BP-II → BP-I or MDD must capture criterion-level rationale.

## Step 11 — Acceptance matrix

1. Classic hypo (≥4d) + MDE, mania not_met, exclusions cleared → Bipolar II.
2. Hypo with psychosis → mania path / BP-I, not BP-II.
3. Hypo with hospitalization → not BP-II.
4. Hypo without MDE → not BP-II (incomplete / other bipolar consideration).
5. MDE + B01 NO → MDD path, not BP-II.
6. 2-day activation: per signed policy (not_met vs research candidate).
7. Irritable-only with 3 associated (need 4) → not_met / incomplete.
8. Antidepressant-associated activation: per signed exclusion policy.
9. Incomplete mania assessment → Complete bipolar assessment / unknown, not BP-II.
10. Clinician defer pending collateral history.

## Steps 12–14

Working review; study endpoint for Bipolar II separate from Bipolar I; then other specified bipolar modules.

## Milestone gates

- **Gate A:** duration + antidepressant-activation policy signed.
- **Gate B:** ten cases + reasoning UI.
- **Gate C:** BP-II study endpoint.
- **Gate D:** module acceptance independent of BP-I demo.

## Codebase match (current)

| Need | Status |
| --- | --- |
| Hypomania gate | Live |
| MDE gate | Live |
| Decision row hypo+MDE → Bipolar II | Live provisional |
| Hard lifetime mania exclusion interview | Partial (severity items on assessed period) |
| BRIDGE duration policy switch | Not present (correct until approved) |
| WHO F31.8 mapper | Not live |
