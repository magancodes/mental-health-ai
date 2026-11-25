# Karma AI Borderline Personality Disorder (BPD) implementation plan

Prepared 24 November 2026. **Naming note:** In this repository “BP-I / BP-II” means bipolar I/II. This module is **borderline personality disorder** (also abbreviated BPD in the literature). Planning only.

Sources: Regier et al. DSM-5 field trials; Zanarini et al. DIB-R reliability (κ>0.75 for BPD diagnosis); Morey et al. Section II vs Alternative Model reliability; WHO ICD-10 F60.3 emotionally unstable personality disorder.

## Outcome and delivery boundaries

Provisional **borderline PD direction** from an enduring pattern (onset adolescence/early adulthood), ≥5 of 9 Section II criteria *or* an approved Alternative Model threshold, pervasiveness, impairment, and explicit differential against bipolar mood episodes. Self-harm/suicidality always enters the existing safety block first. Personality diagnosis must not be emitted from a single mood interview without course evidence.

## Literature anchors

| Source | Planning claim |
| --- | --- |
| Zanarini et al. 2002 | DIB-R BPD diagnosis excellent reliability (κ>0.75) across inter-rater and test-retest substudies |
| Regier et al. 2013 | DSM-5 field trials included BPD among adult diagnoses; site reliability heterogeneous (table excerpt includes Houston site κ=0.34 “questionable”) |
| Morey et al. 2019 | Section II and Alternative Model BPD comparable reliability; dimensional AMPD components more reliable than categorical DSM-IV ratings in vignette study |
| WHO ICD-10 | F60.3 Emotionally unstable personality disorder (borderline type under clinical descriptions) |

## Step 1 — Baseline / requirements

- No live personality module today.
- Draft L01–L10 question IDs; safety questions SR* remain authoritative for acute risk.
- Requirement IDs for each DSM criterion + onset/course + bipolar differential.

## Step 2 — Clinical decision table

Resolve:

- Section II (≥5/9) vs Alternative Model (Criterion A impairment + Criterion B traits) as engine profile.
- Minimum longitudinal evidence (collateral, prior records) before provisional personality label.
- How to separate affective instability (hours, interpersonal triggers) from hypomania/mania (days, decreased need for sleep, increased goal-directed activity).
- Whether BPD can be co-listed with MDD/bipolar or is held until mood stabilized.
- Licensed instruments (e.g., DIB-R, MSI-BPD) optional only after rights review.

## Step 3 — Contracts

`personality_onset_status`, `bpd_criterion_statuses[9]`, `bpd_status`, `bipolar_differential`, `code_or_withhold`. Never store BPD criteria by overwriting mania associated features.

## Step 4 — Storage

Trait/pattern evidence with time scope “enduring”; distinct from episode-scoped mood evidence. Append-only assessment runs.

## Step 5 — Deterministic predicates

```text
borderline_PD_met (proposed Section II profile):
  onset_course_gate YES                         # L10
  count(criteria PRESENT) >= 5 of:
    abandonment_fear, unstable_relationships,
    identity_disturbance, impulsivity,
    recurrent_self_harm_or_suicidality,
    affective_instability, chronic_emptiness,
    intense_anger, stress_paranoia_or_dissociation
  pervasiveness YES
  impairment/distress YES
  not_only_during_mood_episodes per differential policy
```

If safety criteria met, disposition is urgent regardless of BPD count.

## Step 6 — Safety

L05 content feeds SR ladder; scanner remains fail-closed per Bipolar I safety plan. BPD module never clears SR13.

## Step 7 — Interview

Preferred after mood route or in parallel only if clinically approved:

1. Course/onset gate.
2. Criteria one domain per turn with examples and “is this only during high/low mood?” clarifiers.
3. Pervasiveness across work/family/self.
4. Collateral/clinician observation prompts for identity, dissociation, impulsivity where self-report is insufficient.
5. Optional scale continuation.

## Step 8 — Codes / differentials

WHO F60.3 when supported; withhold unspecified personality codes from missingness. Differentials: bipolar I/II, MDD with interpersonal sensitivity, PTSD complex features, substance use, ADHD impulsivity (later).

## Step 9 — Reasoning view

Show criterion grid + bipolar discrimination answers + safety state.

## Step 10 — Clinician validation

Personality labels should default UI toward **defer** when longitudinal data are thin; still support confirm/correct/reject.

## Step 11 — Acceptance matrix

1. ≥5 criteria + enduring course, mood differential cleared → BPD direction.
2. 4 criteria → not_met / other specified personality consideration.
3. Affective instability only during documented mania → bipolar, not BPD.
4. Impulsivity + decreased need for sleep + increased energy ≥7d → mania path first.
5. Self-harm with plan → safety urgent; BPD incomplete allowed.
6. Onset only after age 40 with no early pattern → not_met / unknown.
7. Criteria present solely under intoxication → causal hold.
8. Alternative Model profile (if approved) met with Section II not_met → per signed policy.
9. Extraction uncertain on identity disturbance → unknown_incomplete.
10. Clinician defer pending longitudinal collateral.

## Steps 12–14 / gates

Working review; personality endpoint separate from mood study metrics; later antisocial/other PD modules. Gates A–D; Gate A must include bipolar differential sign-off.

## Codebase match

| Need | Status |
| --- | --- |
| Live BPD criteria | Section II screen on the mood route (L10, then L01–L12). Provisional only. |
| Safety / self-harm path | Live (reuse) |
| Bipolar activation discriminators | Live (necessary differential) |
| Personality coding | Absent |
