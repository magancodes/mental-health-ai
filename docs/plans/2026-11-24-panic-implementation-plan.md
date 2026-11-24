# Karma AI Panic Disorder implementation plan

Prepared 24 November 2026 from Shear PDSS replication, Boisvert et al. PDSS-SR ADIS-5 validation (BMC Psychiatry 2022), AAFP panic criteria summary, and WHO ICD-10 F41.0. Planning only.

## Outcome and delivery boundaries

Provisional **panic disorder** direction from recurrent unexpected panic attacks, symptom cluster, crescendo, and ≥1 month of persistent concern or behavioural change, with exclusions and agoraphobia as a related but separate assessment. PDSS/PDSS-SR are severity/screening aids (literature cutoffs ~8–9), not diagnostic engines. Architecture matches Bipolar I responsibilities.

## Literature anchors

| Source | Planning claim |
| --- | --- |
| Shear et al. | PDSS cutoff 8: sens 83.3%, spec 64% for current DSM-IV panic |
| Boisvert et al. 2022 | PDSS-SR vs ADIS-5 DSM-5 panic: AUC 0.82; threshold 9 sens 78.8% / spec 70.4%; α=0.91 |
| WHO ICD-10 F41.0 | Recurrent unpredictable severe anxiety attacks; exclude as main diagnosis if depressive disorder present at onset in WHO guidance text |
| AAFP 2022 | Adult panic criteria summary for primary care |

## Step 1 — Baseline / requirements

Register K01–K08 draft IDs; note interviewer keyword list already mentions “panic”/“anxiety” for safety/context only—not diagnosis.

## Step 2 — Clinical decisions

- Unexpected vs expected attacks; agoraphobia comorbidity coding (F40.0 vs F41.0).
- WHO note on depression-onset panic: hold primary panic vs allow comorbid ranking.
- PDSS-SR licensing and cutoff choice.
- Whether medical rule-outs (cardiac, etc.) are patient screen or clinician observation.

## Step 3 — Contracts

Assessment: `panic_attack_status`, `panic_disorder_status`, `agoraphobia_status`, `code_or_withhold`.

## Step 4 — Storage

Attack series as syndrome evidence with timing; do not store as mood episodes.

## Step 5 — Deterministic predicates

```text
panic_disorder_met (proposed):
  recurrent_unexpected_panic PRESENT          # K01
  symptom_count >= signed threshold           # K02–K05
  rapid_peak YES                              # K06
  month_worry_or_behaviour_change YES         # K07
  exclusions cleared
  agoraphobia assessed separately             # K08
```

## Step 6 — Safety

Fear of dying during attacks is not automatic SR13 urgent stop; assess intent/plan separately. Chest-pain medical red flags follow clinical safety policy.

## Step 7 — Interview

Gate on unexpected attacks → symptom checklist one-at-a-time → crescendo → month of concern → avoidance → medical/substance → mood relationship.

## Step 8 — Codes / differentials

F41.0 when met; F40.0±panic if agoraphobia primary per policy; differentials include GAD, PTSD cued panic, substance-induced, cardiac non-psych.

## Step 9–10 — API + clinician validation

Standard inspectable trail; four-action review.

## Step 11 — Acceptance matrix

1. Classic unexpected panic + month concern → panic disorder.
2. Only situational cued attacks → phobic pathway consideration.
3. PDSS-SR ≥9 without interview criteria → screen only.
4. Onset only during MDE → WHO-informed hold/ranking per Step 2.
5. Substance intoxication timing → causal hold.
6. Agoraphobia with panic → dual evidence, coded per policy.
7. Incomplete symptom count → unknown_incomplete.
8. Safety intent positive mid-module → interrupt.
9. Clinician correct to GAD.
10. Provider extraction failure preserves unknown, not ABSENT.

## Steps 12–14 / gates

Working review; panic study endpoint; then agoraphobia/social anxiety modules. Gates A–D as in GAD plan.

## Codebase match

No live panic criteria. Safety keywords exist. Reuse evidence/safety/review stack.
