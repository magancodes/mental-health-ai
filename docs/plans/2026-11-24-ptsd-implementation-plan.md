# Karma AI PTSD implementation plan

Prepared 24 November 2026 from Forkus et al. PCL-5 systematic review, German PCL-5 diagnostic utility (AUC 0.85), Cardiff PCL-5 multi-threshold meta-analysis, and WHO ICD-10 F43.1. Planning only.

## Outcome and delivery boundaries

Provisional **PTSD direction** requires a qualifying traumatic event plus re-experiencing, avoidance, numbing/negative alterations (per chosen DSM-5 vs ICD-10 profile), arousal, duration, and impairment. PCL-5 is screening/severity only; published cutoffs vary (Forkus: most common 31–33; Cardiff pooled optimum ≈36; veteran/outpatient subgroups higher). CAPS-5 / clinician interview remains the reference standard in literature—Karma must not claim CAPS equivalence.

## Literature anchors

| Source | Planning claim |
| --- | --- |
| Forkus et al. | PCL-5 psychometrics broadly acceptable; diagnostic cutoffs frequently 31–33 but range 22–49 |
| Krüger-Gottschalk et al. | German PCL-5 AUC 0.85 (95% CI 0.81–0.90) |
| Cardiff meta-analysis (17 studies, n=3,349) | Pooled optimal cutoff ≈36 (sens 82% / spec 76%); AUC ≈0.85 |
| WHO ICD-10 F43.1 | Exceptionally threatening event; intrusions; numbness/avoidance; hyperarousal; latency weeks–months |

## Step 1 — Requirements

Draft T01–T08 IDs; separate trauma index event from mood episodes; inventory trauma wording is differential-only today.

## Step 2 — Clinical decisions

- Criteria profile: DSM-5 four-cluster vs ICD-10 CDDG three-feature emphasis.
- Qualifying event definition and cultural/clinical judgment fields (clinician observation).
- PCL-5 cutoff for *screen open* vs none.
- Complex PTSD / enduring personality change (F62.0) out of scope vs later module.
- Differential vs bipolar trauma-triggered irritability and vs GAD.

## Step 3 — Contracts

`trauma_exposure_status`, `ptsd_cluster_statuses`, `ptsd_status`, `pcl5_score?`, `code_or_withhold`.

## Step 4 — Storage

Index event ID + symptom observations scoped to post-event period; do not merge into depression feature map.

## Step 5 — Predicates

```text
PTSD_syndrome_met (proposed):
  qualifying_trauma PRESENT                     # T01
  reexperiencing cluster met                    # T02–T03
  avoidance met                                 # T04
  numbing_or_negative_alterations met           # T05 (profile-dependent)
  arousal met                                   # T06
  duration_gate YES                             # T07
  impairment present                            # T08
  exclusions / differentials per policy
```

PCL-5 never flips `met` alone.

## Step 6 — Safety

PTSD raises suicide risk in WHO text; keep SR path independent. Dissociation/flashbacks are not automatic psychosis.

## Step 7 — Interview

Trauma gate (with decline/safe-word) → clusters one domain per turn → duration → impairment → substance → mood overlap timing → optional PCL-5 continuation.

## Step 8 — Codes / differentials

F43.1 when met; withhold F43.9 from missingness; differentials: acute stress, adjustment, MDD, panic, psychosis, grief.

## Step 9–10 — API + validation

Cluster checklist visible; clinician can defer for CAPS-5.

## Step 11 — Acceptance matrix

1. Full clusters + event → PTSD.
2. Event without avoidance → not_met / incomplete.
3. PCL-5 36+ without clusters → screen only.
4. Cued panic only → panic/phobic differential.
5. Mood episode with trauma history but criteria in mood only → mood primary.
6. Substance intoxication trauma narrative unresolved → hold.
7. Patient declines trauma detail → unknown + clinician follow-up, not ABSENT.
8. Safety interrupt.
9. Duration too short per policy → acute stress consideration.
10. Clinician defer to structured CAPS.

## Steps 12–14 / gates

Working review; PTSD endpoint; later complex PTSD. Gates A–D standard.

## Codebase match

No live PTSD module. Mood–psychosis plan mentions trauma/dissociation as considerations only.
