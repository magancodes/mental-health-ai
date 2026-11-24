# Research plan: diagnosis modules beyond Bipolar I

Prepared 24 November 2026. **Planning and literature synthesis only.** No interview questions, diagnostic rules, or coding behaviour were changed in the application for this document. This plan states *what* was researched, *which sources* were used, and *how* findings map onto the existing Bipolar I question / evidence / criteria format before any module implementation.

## 1. Purpose

The live Mood MVP already operationalises a Bipolar I–oriented activation path (gate B01 → bipolar block → mania/hypomania predicates → exclusions → provisional direction). Future modules must reuse that architecture, not invent a parallel diagnostic style.

This research answers three questions for each target condition:

1. What peer-reviewed or authoritative sources define diagnosis, screening accuracy, and reliability?
2. Which clinical predicates (gates, core symptoms, associated features, duration, impairment, exclusions) must be collected?
3. How do those predicates map onto the existing Karma format: `QuestionSpec` → feature → gate criteria → deterministic `determine_diagnosis` precedence → separate safety / clinician review?

## 2. Scope of conditions researched

| Module ID | Condition | Why included |
| --- | --- | --- |
| `bp1` | Bipolar I (mania) | Baseline already in repo; literature used to validate energy gate and duration policy |
| `bp2` | Bipolar II (hypomania + MDE) | Explicit next module in Step 14 of the Bipolar I plan |
| `mdd` | Major depressive disorder / MDE | Already partially live; needs bipolar exclusion and recurrence rules |
| `gad` | Generalized anxiety disorder | Highest-prevalence anxiety target; inventory already has anxiety differential drafts |
| `panic` | Panic disorder | Distinct episodic anxiety pathway; not live |
| `ptsd` | Post-traumatic stress disorder | Stress-related differential vs mood; not live |
| `bpd` | Borderline personality disorder | User-requested “BPD”; kept distinct from bipolar I/II naming |

Substance/medication-induced and medical-condition mood pathways remain causal holds (existing SUB/MED/MEDC), not new primary modules in this research pass.

## 3. Research method (anti-hallucination rules)

1. **Search first.** Queries targeted DSM-5 / ICD-10–11 diagnostic criteria validity, screening-instrument accuracy, and reliability field trials.
2. **Prefer primary literature.** PubMed/PMC, journal publishers (AJP, JAMA Network, BMJ, Eur Neuropsychopharmacol, Eur Arch Psychiatry Clin Neurosci, J Affect Disord), WHO ICD-10 CDDG/DCR, and systematic reviews / IPD meta-analyses.
3. **Cite only retrieved claims.** Every numeric accuracy figure, kappa, or prevalence shift in the module plans is taken from a fetched abstract/full text or WHO page opened during this work. If a detail was not in the retrieved text, it is omitted.
4. **Separate authority layers.** DSM/ICD criteria describe *what to assess*. Screening tools (PHQ-9, GAD-7, PCL-5, PDSS) describe *how to screen*, not how to replace structured diagnosis.
5. **Map to codebase before proposing questions.** Each module plan includes a “Codebase match” section against `mood_mvp_questions.py`, `mood_rules.py`, and `question_flow_diagnosis_export/04_episode_criteria.json`.
6. **No silent clinical policy.** Duration thresholds, irritable-only counts, and exclusion behaviour that conflict across papers are listed as clinical decisions, matching Step 2 of the Bipolar I implementation plan.

## 4. Research questions asked per condition

For every module:

1. **Syndrome definition** — core A criteria, associated features, minimum counts.
2. **Duration / course** — minimum days/months; recurrence; remittance.
3. **Impairment / severity** — functional gate; hospitalization/psychosis exceptions where relevant.
4. **Exclusions** — substance, medication, medical, and competing mental disorders.
5. **Screening vs diagnosis** — validated instruments and published sensitivity/specificity against structured interviews.
6. **Reliability** — field-trial or interrater evidence where available.
7. **Differential vs Mood MVP** — what must not be collapsed into mania, hypomania, or MDE features.
8. **Evidence contract** — which fields need `present|absent|unknown|not_asked`, episode IDs, and quotes.

## 5. Sources retrieved (summary)

Full machine-readable bibliography: [`2026-11-24-research-sources.json`](./2026-11-24-research-sources.json).

| Topic | Key retrieved sources |
| --- | --- |
| Bipolar I energy criterion | Machado-Vieira et al., *Am J Psychiatry* 2017 (STEP-BD); Fredskild et al., *J Clin Psychiatry* 2019; Gordon-Smith et al., *Am J Psychiatry* 2017 (BDRN); ECNP narrative review, *Eur Neuropsychopharmacol* 2021 |
| Bipolar II / hypomania | Angst et al., BRIDGE, *Eur Arch Psychiatry Clin Neurosci* 2012; Angst et al. specifier definitions 2013; Simpson et al., *Arch Gen Psychiatry* reliability; Nierenberg et al. state-of-the-art review (PMC12079553) |
| Depression / MDE | Kroenke et al., PHQ-9 validity (*J Gen Intern Med*); Arroll et al., PHQ-2/9 primary care (*Ann Fam Med*); Negeri et al., PHQ-9 IPD meta-analysis (*BMJ* 2021); AAFP depression review (DSM-5 table) |
| GAD | Spitzer et al., GAD-7 (*Arch Intern Med* 2006); Cochrane-style GAD-7/GAD-2 review (PMC11934853); AAFP GAD/panic criteria summary 2022 |
| Panic | Shear et al., PDSS replication (*Depress Anxiety*); Boisvert et al., PDSS-SR French validation vs ADIS-5 (*BMC Psychiatry* 2022) |
| PTSD | Forkus et al., PCL-5 psychometric systematic review (PMC10292741); German PCL-5 utility (PMC5704375); Cardiff meta-analysis on PCL-5 cutoffs (ORCA thesis/review) |
| Borderline PD | Regier et al., DSM-5 field trials (*Am J Psychiatry* 2013); Zanarini et al., DIB-R reliability; Morey et al., Section II vs III BPD reliability |
| Coding authority | WHO ICD-10 browser 2019; WHO CDDG; WHO DCR (“green book”) |

## 6. Mapping rule: match the Bipolar I plan *and* question format

Each disorder plan below follows the same delivery structure as [`docs/reviews/2026-11-03-bipolar-I-implementation-plan.md`](../reviews/2026-11-03-bipolar-I-implementation-plan.md):

- Outcome and delivery boundaries
- Steps with **Owner / Window / Dependency / Exit check**
- Clinical decision table before semantics change
- Five independent responsibilities (Interview, Evidence, Assessment, Safety, Clinician validation)
- Acceptance matrix of synthetic cases
- Milestone gates A–D
- Explicit statement that screening labels are not validated modules

Each plan also proposes a **question-format contract** parallel to mania/MDE in `04_episode_criteria.json`:

```text
<module>_gate_criteria:
  requires: [core predicates, duration, associated thresholds, impairment]
  domains: { feature → question_ids[] }
  exclusions: { possible_causal | cleared | unsure | unknown }
  status vocabulary: met | not_met | unknown_incomplete | candidate
```

Proposed question IDs use a letter prefix per module (`D` depression already live; `B` bipolar already live; proposed `A` anxiety/GAD, `K` panic, `T` trauma/PTSD, `L` borderline) so they do not collide with the live bank. They are **draft registry IDs for clinical review**, not live route items.

## 7. Deliverables produced in this pass

| File | Role |
| --- | --- |
| This document | Research method and scope |
| `2026-11-24-research-sources.json` | Verified citations with URLs and extracted claims |
| `2026-11-24-module-criteria-question-format.json` | Codebase-matched criteria maps for all modules |
| `2026-11-24-mdd-implementation-plan.md` | MDD / MDE module plan |
| `2026-11-24-bipolar-II-implementation-plan.md` | Bipolar II module plan |
| `2026-11-24-gad-implementation-plan.md` | GAD module plan |
| `2026-11-24-panic-implementation-plan.md` | Panic disorder module plan |
| `2026-11-24-ptsd-implementation-plan.md` | PTSD module plan |
| `2026-11-24-bpd-implementation-plan.md` | Borderline personality disorder module plan |
| `app/research-plans/` | Read-only UI to browse these plans |

## 8. Non-goals

- Changing live `mood_rules.py` or `mood_mvp_questions.py` in this pass
- Claiming diagnostic accuracy for Karma from literature figures
- Licensing or embedding full PHQ-9 / GAD-7 / PCL-5 / PDSS item text without rights review
- Treating BRIDGE “bipolarity specifier” or 1–3 day hypomania as automatically approved product policy

## 9. Immediate next engineering step after clinical review

Approve the decision table in each module plan (especially duration and exclusion conflicts), then implement modules in the order already recorded in the Bipolar I plan Step 14: shared hypomania + MDE → Bipolar II → MDD finalization → anxiety/trauma/personality modules as separate validation endpoints.
