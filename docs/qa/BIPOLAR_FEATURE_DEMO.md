# Current Mood pathway feature demo

Open http://localhost:3000/bipolar-feature-demo.html with the local frontend running.

This is a fictional, read-only walkthrough generated from the current Python question registry, patient module map, route and diagnostic rules. It does not create an intake or write to Supabase. It supplies normalized answers directly, so it does not test external AI interpretation of free text. The demo layout is separate from the actual patient UI.

## Presenting the demo

1. Choose **Clear Bipolar II**. Follow the actual question order using Next question or the question list. Each step shows its live category, wording, every button option, the scripted choice, normalized stored value, feature key and backend explanation.
2. Choose **Mixed features + anxious distress**. Open `MX01_DEP` to show the conditional overlap screen, the seven eligible opposite-pole symptoms and observable/distinct-period checks. Open `A01_DEP` through `A05_DEP` to show the five most-days anxiety questions. Inspect the computed combined result and criterion evidence.
3. Choose **Lifetime mania**. Show `B26` immediately after the existing safety sequence, `B27/B28`, and the activation block moving earlier. A positive boundary screen alone is not a mania diagnosis; the rest of the episode evidence is assessed.
4. Compare **Short activated period**, **Missing functional change**, and both **Irritable only** scenarios. Inspect the report's alternatives and missing criteria, rather than interpreting the primary label alone.
5. Compare **Current hypomania**, **Both ended: clear chronology**, and **Both ended: uncertain chronology**. End-date questions appear only when relevant. Uncertain ordering does not remove the otherwise supported lifetime diagnosis.
6. Choose **Cause review and correction**, **Medication timeline**, and **Medical illness timeline**. Compare the ACT and DEP questions, their conditional follow-ups, and the held conclusion. The review example shows the result before and after a fictional clinician decision without changing patient answers.
7. Choose **Outside-mood psychosis review** and **Psychosis during activation**. These show competing psychosis review versus activation-related mania routing. The activation-psychosis example also has sufficient other evidence for the current rules to return Bipolar I; psychosis reported in an otherwise incomplete assessment still needs mania review.
8. Choose **MDD with mixed features** to distinguish activation confined to depression from a distinct hypomanic period.
9. Open **Categories & question bank** to filter every registered live question by its actual intake category or search its ID. This includes conditional questions that do not appear in every scenario.

## Category mapping

- **Getting started** — existing `M00/M03` opening questions.
- **Past changes** — `B26/B27/B28`, `B01/B03/B23/B04/B29`, and `D22/B30`. Observable change and functional change have separate answers.
- **Mood and energy** — reused mood, energy and associated activation features.
- **Behaviour and experiences** — risky behavior, `B20/B21/B22/B25`, and `P01/P02/P03/P05/P06` psychosis evidence.
- **Health background** — episode-specific substance, medication and medical questions, including new timeline/persistence/independence follow-ups.
- **Mood and thoughts** — scoped `A01–A05` anxious distress and the `MX` mixed-features branch. These can appear later in the sequence after episode identification, even though the category was visited earlier.
- **Physical wellbeing**, **Safety and support**, **Daily life** — existing sections continue to provide physical symptoms, safety, clustering, depression timing and functional impact.

The five anxiety questions include frequency in their wording. Mixed-feature follow-ups refer to the same identified episode and do not borrow symptoms from a separate historical episode. Negative screens, absent symptoms, uncertain answers and unasked evidence remain distinguishable.

## Selected wording and timeline fixes

New intakes use `causal_timeline_v1`. Earlier saved intakes retain their pinned route. The new medication branch asks **MED07 only** for onset order; it does not also ask MED02 or fabricate a MED02 answer. Its before/after finding supplies timing evidence directly. Older retained MED02/MED07 disagreements are flagged for review.

Medication onset buttons explicitly refer to the medication change. Illness onset buttons say **Mood symptoms started first** / **The medical illness started first**. Medical-history and neurological questions refer to the selected episode rather than "recently".

MEDC10 establishes whether the illness was treated before MEDC04 treatment response is asked. MEDC11 establishes whether the illness improved or resolved before MEDC08 post-recovery persistence is asked. NO makes the corresponding response question inapplicable; UNSURE keeps the applicability unresolved without inventing a response. Substance/medication persistence follow-ups require an answered cessation-response question indicating cessation occurred. They are skipped when cessation is unknown or never occurred.

The corrected scripts identify fictional exposures, use consistent medication timing, introduce historical episodes explicitly in their opening answers, and consistently endorse the activation psychosis boundary in both the early screen and selected-period assessment. The medication scenario intentionally uses ongoing exposure to demonstrate skipping post-cessation persistence. The medical scenario records treatment and recovery before those follow-ups appear. The live depression-anchoring questions themselves were not changed by these selected fixes.

## Scope and verification

Sixteen rule-engine scenarios are generated, including expected-primary assertions and two clinician-adjudication transitions. The full report is available in the viewer. Category names and button mappings are read directly from application code rather than transcribed into the page.

The published scenarios also have an API parity check in `backend/tests/test_live_pathway_api.py`, `test_all_published_demo_scenarios_match_live_http_pathway`. It reads the generated HTML, submits each scripted response through `/api/session/start` and `/api/session/message`, and compares question order, wording, chips, module titles, normalized answers, episode classification, criterion findings/counts, specifiers, alternatives and final labels. It also checks the two review transitions through the clinician API, intake resumption, clinician records, packets, progress and correction sign-off.

These API checks isolate persistence in temporary files, use synthetic authentication, and mock external AI/safety classification. They exercise the live application's handlers without writing to the connected Supabase database. They do not establish production authentication, database round-trip behavior, browser rendering or free-text AI accuracy.

The lifetime-depression fallback, scale coverage, diagnosis-code integration, reproductive course, remission and other course specifiers remain outside this implemented scope. Existing safety handling is preserved. This demo does not implement or change clinical rules.

Rebuild after changes from the backend directory:

```sh
.venv/bin/python build_feature_demo.py
```

The generated file is `public/bipolar-feature-demo.html`; its template is `docs/qa/bipolar-feature-demo.template.html`. No commit or push is needed to view it locally.
