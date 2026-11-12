# B24 retirement and activation-period scope

B24 is removed from the live registry, route, patient modules, required answers
and routine bipolar-screen output. Mania and hypomania no longer require an
answer to that global clustering question. Depression's D19 is unchanged.

B03 continues to select one particular high-energy/irritable period, now with
an explicit reminder to retain that period even if it has ended. Every activation
criterion question refers to that same period; B04 baseline change and B21
hospitalization now use the literal same-period wording too.

The normalizer handles each answer only for its selected-period question.
Evidence from another period, or uncertain placement in the selected period,
remains UNCERTAIN/UNSURE. Explicit selected-period evidence can be extracted
when a reply discusses multiple periods; a denial in the selected period stays
a denial. Concrete mixed/other-period guards supplement the model prompt;
these are conservative checks, not comprehensive semantic verification.
No new episode tables, global confirmation question, or invented B24 answer
are introduced. Associated-symptom counts and other diagnostic thresholds stay
unchanged. Unknown individual findings can still leave an episode unresolved.

Archived B24 answers remain readable in the findings, packet and interview trail,
with their original raw evidence and review hash intact. Missing B24 is no longer
a gap. An explicit historical NO/UNSURE remains a clinician timeline-review gap;
retiring a question must not erase a patient's earlier contradictory evidence.
A session paused at B24 advances to its next live question on resume and saves
that state. If no questions remain, it completes without returning to the opener.

The assessment version is `activation-question-scope-1`, refreshing prior
derived reports, patient cards and clinician rationale through existing version
and fingerprint checks. New reports describe selected-period evidence scope
instead of displaying an unasked global clustering confirmation.

There are 66 active questions. The supplied intake pattern with positive B22
now has a 39-question route. Previous 40/42-question audit examples describe
the earlier builds and do not define the current route.

Verification covers positive mania/hypomania without B24, duration exceptions,
other-history uncertainty, old contradictory answers, archived evidence hashes,
resume and file persistence, scoping prompts, chip handling, mixed-period
normalization, and current-psychosis protection. Full interview replay, summaries
and previous regression cases are also retained. Hosted-model responses and
database calls are mocked in the automated tests; local file persistence is real.
