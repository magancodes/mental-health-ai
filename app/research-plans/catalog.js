/** Static catalog for the research-plans UI. Full plans live under docs/plans/. */

export const RESEARCH_META = {
  title: "Diagnosis module research plans",
  prepared: "24 November 2026",
  status: "Planning only — no live diagnostic rules changed",
  baseline:
    "Live Mood MVP already detects Bipolar I–oriented mania via B01 → bipolar block → manic_gate_criteria (energy core, ≥7 days or hospitalization/psychosis, associated 3/4, baseline change, impairment). Plans below reuse that question/evidence/criteria format.",
  method: [
    "Searched peer-reviewed journals and WHO ICD-10 sources for each condition",
    "Recorded only claims present in retrieved abstracts/full texts",
    "Mapped findings onto QuestionSpec → feature → gate_criteria → determine_diagnosis style",
    "Separated screening instruments (PHQ-9, GAD-7, PCL-5, PDSS) from diagnostic predicates",
  ],
  docsPath: "docs/plans/",
};

export const MODULES = [
  {
    id: "research",
    name: "Research plan",
    file: "2026-11-24-research-plan-diagnosis-modules.md",
    summary:
      "Method, scope (BP-I/II, MDD, GAD, panic, PTSD, borderline PD), anti-hallucination rules, and deliverable index.",
  },
  {
    id: "sources",
    name: "Verified sources (JSON)",
    file: "2026-11-24-research-sources.json",
    summary:
      "Citation list with URLs and extracted claims from STEP-BD, BRIDGE, PHQ-9 IPD meta-analysis, GAD-7 reviews, PCL-5 reviews, DSM-5 field trials, WHO ICD-10, and more.",
  },
  {
    id: "format",
    name: "Question-format criteria map",
    file: "2026-11-24-module-criteria-question-format.json",
    summary:
      "Same shape as 04_episode_criteria.json: requires[], domains{feature→question_ids}, exclusion statuses, met/not_met/unknown_incomplete.",
  },
  {
    id: "mdd",
    name: "Major depressive disorder",
    file: "2026-11-24-mdd-implementation-plan.md",
    live: "Partial — MDE gate live; MDD finalize needs bipolar cleared",
    literature: [
      "Kroenke PHQ-9: ≥10 sens/spec 88%/88% vs MHP interview",
      "Negeri BMJ IPD: ≥10 pooled sens/spec 0.85/0.85 vs semistructured interviews",
      "AAFP DSM-5 MDD table: ≥5/9 including mood or anhedonia, 2 weeks, impairment, never mania/hypomania",
    ],
    questionFormat: {
      requires: [
        "MDE_symptom_met (live D-block)",
        "mania not_met AND hypomania not_met",
        "exclusions cleared",
      ],
      domains: "D01–D18 (+ recurrence clarifiers proposed)",
    },
  },
  {
    id: "bp2",
    name: "Bipolar II",
    file: "2026-11-24-bipolar-II-implementation-plan.md",
    live: "Partial — hypo+MDE provisional label exists",
    literature: [
      "BRIDGE Angst 2012: activity stem valid; irritable needs 4/7; 1–3 day hypo validated on research validators (clinical policy decision)",
      "Nierenberg review: DSM-5 hypo ≥4 days; no psychosis/hospitalization/marked impairment",
      "Simpson: expert BP-II reliability achievable (hypomania κ=0.72 test-retest)",
    ],
    questionFormat: {
      requires: [
        "hypomania_met (live B-block, ≥4 days)",
        "MDE_symptom_met",
        "lifetime mania not_met",
      ],
      domains: "B01–B22 + depression block",
    },
  },
  {
    id: "bp1",
    name: "Bipolar I (baseline already planned)",
    file: "../reviews/2026-11-03-bipolar-I-implementation-plan.md",
    live: "Core mania gate live; full slice still completing",
    literature: [
      "STEP-BD: DSM-5 energy Criterion A reduces current mania/hypomania prevalence",
      "Fredskild 2019: 34% fewer patients with hypo/manic visits under DSM-5 A",
      "BDRN: ~94% lifetime DSM-IV BP-I still meet lifetime DSM-5 on overactivity marker",
    ],
    questionFormat: {
      requires: [
        "(elevated OR irritable) AND increased_energy",
        "duration ≥7 OR hospitalization OR psychosis",
        "associated ≥3 (or ≥4 irritable-only)",
        "baseline_change YES",
        "marked impairment OR hospitalization OR psychosis",
      ],
      domains: "B02,B05–B13,B16,B20–B22,B04",
    },
  },
  {
    id: "gad",
    name: "Generalized anxiety disorder",
    file: "2026-11-24-gad-implementation-plan.md",
    live: "Not live — legacy inventory differentials only",
    literature: [
      "Spitzer GAD-7: optimized cut point sens 89% / spec 82%",
      "GAD-7 review: ≥10 pooled sens 0.64 / spec 0.91 for GAD",
      "DSM-5: worry ≥6 months, hard to control, ≥3/6 symptoms, impairment",
    ],
    questionFormat: {
      requires: [
        "excessive worry + uncontrollability",
        "duration ≥6 months",
        "associated ≥3",
        "impairment; exclusions cleared",
      ],
      domains: "Proposed A01–A10",
    },
  },
  {
    id: "panic",
    name: "Panic disorder",
    file: "2026-11-24-panic-implementation-plan.md",
    live: "Not live",
    literature: [
      "Shear PDSS cutoff 8: sens 83.3% / spec 64%",
      "Boisvert PDSS-SR vs ADIS-5: AUC 0.82; cutoff 9 sens 78.8% / spec 70.4%",
      "WHO F41.0: recurrent unpredictable panic attacks",
    ],
    questionFormat: {
      requires: [
        "recurrent unexpected attacks",
        "symptom cluster + rapid peak",
        "≥1 month concern/behaviour change",
      ],
      domains: "Proposed K01–K08",
    },
  },
  {
    id: "ptsd",
    name: "PTSD",
    file: "2026-11-24-ptsd-implementation-plan.md",
    live: "Not live",
    literature: [
      "Forkus PCL-5 review: cutoffs often 31–33 (range 22–49)",
      "Cardiff meta-analysis: pooled optimum ≈36 (sens 82% / spec 76%), AUC ≈0.85",
      "WHO F43.1: trauma + intrusions + avoidance/numbing + hyperarousal",
    ],
    questionFormat: {
      requires: [
        "qualifying trauma",
        "re-experiencing + avoidance + numbing + arousal",
        "duration + impairment",
      ],
      domains: "Proposed T01–T08",
    },
  },
  {
    id: "bpd",
    name: "Borderline personality disorder",
    file: "2026-11-24-bpd-implementation-plan.md",
    live: "Live screen — L10 gate, then L01–L12 when it opens. Provisional Section II pattern only.",
    literature: [
      "Zanarini DIB-R: BPD diagnosis κ>0.75",
      "DSM-5 field trials: BPD reliability site-heterogeneous",
      "Morey 2019: AMPD dimensional traits more reliable than categorical ratings",
    ],
    questionFormat: {
      requires: [
        "enduring onset/course",
        "≥5 of 9 Section II criteria (or approved AMPD)",
        "not only during mood episodes",
      ],
      domains: "Proposed L01–L10 (safety first for L05)",
    },
  },
];
