"""Karma AI - Mood Module clinical inventory.

Extracted from:
  * Karma_AI_Mood_Complete_Question_Inventory_GreenAI.pdf  (v1.0, 31 Aug 2026, 24pp)
  * Karma_AI_Mood_Differential_Diagnosis_Catalogue_GreenAI.pdf (v1.0, 31 Aug 2026, 8pp)
Clinical owner: Dr. Ranjan Ghosh.

MVP PRINCIPLE (from the source docs): patient-facing language stays natural and
simple; clinical precision lives in the backend rule engine. Original item IDs
come from the source PDFs; D21, B23-B25 and P05 extend timing/history collection.
`text` is the spoken, warm rewrite of the
PDF question; `criterion` carries the PDF's stated clinical purpose.

IMPORTANT: this is the full question BANK, not a questionnaire every patient
sees. The router should reuse reliable answers and ask only what is needed to
establish a criterion, a scale anchor, safety, a rule-out or a discriminating
differential.
"""

from __future__ import annotations

from dataclasses import dataclass
from .adjustment import QUESTIONS as STRESSOR_QUESTIONS


@dataclass(frozen=True)
class Item:
    id: str
    text: str
    section: str
    criterion: str = ""
    options: tuple[str, ...] = ()
    gate: bool = False
    safety: bool = False
    scale: str = ""
    scale_domain: str = ""


# ---------------------------------------------------------------------------
# Shared option chips
# ---------------------------------------------------------------------------

_DURATION_CURRENT = (
    "a day or two",
    "2-3 days",
    "4-6 days",
    "around a week",
    "1-2 weeks",
    "more than 2 weeks",
    "several weeks/months",
    "longer",
)

_DURATION_ACTIVATION = (
    "less than 2 days",
    "2-3 days",
    "4-6 days",
    "about a week",
    "more than a week",
    "several weeks",
)

_SLEEP_CHANGE = (
    "harder to fall asleep",
    "waking repeatedly",
    "waking too early",
    "sleeping much more",
    "sleeping much less",
    "sleep unchanged",
)


# ---------------------------------------------------------------------------
# INVENTORY
# ---------------------------------------------------------------------------

INVENTORY: list[Item] = [
    # -- SECTION A - Natural Mood Entry ---------------------------------
    Item(
        id="M00",
        text=(
            "So, how have you been feeling emotionally lately? Mostly okay, more low "
            "than usual, more energetic or irritable than usual, or a bit of a mixture?"
        ),
        section="mood_gate",
        criterion="Natural entry point without diagnostic terminology",
        options=(
            "mostly okay",
            "more low than usual",
            "more energetic or irritable than usual",
            "a mixture",
        ),
        gate=True,
    ),
    Item(
        id="M01",
        text="And does this feel different from how you normally are?",
        section="mood_gate",
        criterion="Change from personal baseline",
        options=("yes", "no", "not sure"),
    ),
    Item(
        id="M02",
        text=(
            "Is this mainly something happening now, or have you had periods like this "
            "before as well?"
        ),
        section="mood_gate",
        criterion="Separates current state from lifetime episode history",
        options=("mainly now", "had similar before", "not sure"),
    ),
    Item(
        id="M03",
        text="Roughly how long has this current change been going on?",
        section="mood_gate",
        criterion=(
            "Duration of the current change, in conversational ranges; clarify only "
            "when the answer sits near a diagnostic cutoff"
        ),
        options=_DURATION_CURRENT,
    ),
    # -- SECTION B - Depressive Symptoms --------------------------------
    Item(
        id="D01",
        text=(
            "Have you been feeling unusually low, sad, empty or hopeless compared with "
            "how you normally feel?"
        ),
        section="depression",
        criterion="Depressed mood (DSM-5 MDE criterion A1)",
        gate=True,
        scale="QIDS",
        scale_domain="Sad mood",
    ),
    Item(
        id="D02",
        text=(
            "Have the things you normally enjoy started to feel less interesting, or "
            "just less enjoyable?"
        ),
        section="depression",
        criterion="Loss of interest / anhedonia (DSM-5 MDE criterion A2)",
        gate=True,
        scale="QIDS",
        scale_domain="General interest",
    ),
    Item(
        id="D03",
        text=(
            "How has your energy been - about normal, lower than usual, or unusually "
            "high?"
        ),
        section="depression",
        criterion=(
            "Fatigue or loss of energy (MDE A6); if unusually high, opens the "
            "activation pathway"
        ),
        options=("about normal", "lower than usual", "unusually high"),
        gate=True,
        scale="QIDS",
        scale_domain="Energy level",
    ),
    # -- SECTION C - Sleep ----------------------------------------------
    Item(
        id="D04",
        text="How has your sleep changed compared with normal?",
        section="sleep",
        criterion=(
            "Sleep disturbance (MDE A4); routes to insomnia, hypersomnia or "
            "decreased-need-for-sleep branches"
        ),
        options=_SLEEP_CHANGE,
        gate=True,
        scale="QIDS",
        scale_domain="Sleep",
    ),
    Item(
        id="D05",
        text="Have you been taking much longer than usual to fall asleep?",
        section="sleep",
        criterion="Sleep-onset insomnia",
        scale="QIDS",
        scale_domain="Sleep onset insomnia",
    ),
    Item(
        id="D06",
        text="Once you do fall asleep, are you waking up repeatedly during the night?",
        section="sleep",
        criterion="Middle-of-the-night insomnia",
        scale="QIDS",
        scale_domain="Mid-nocturnal insomnia",
    ),
    Item(
        id="D07",
        text=(
            "Are you waking up much earlier than you want to, and then finding it hard "
            "to get back to sleep?"
        ),
        section="sleep",
        criterion="Early-morning insomnia; also a melancholic feature",
        scale="QIDS",
        scale_domain="Early morning insomnia",
    ),
    Item(
        id="D08",
        text=(
            "Have you been sleeping much longer than usual - including extra sleep or "
            "naps during the day?"
        ),
        section="sleep",
        criterion="Hypersomnia; also an atypical feature",
        scale="QIDS",
        scale_domain="Hypersomnia",
    ),
    Item(
        id="D09",
        text=(
            "When you sleep less, do you feel tired the next day, or do you still feel "
            "full of energy, like you don't really need the sleep?"
        ),
        section="sleep",
        criterion=(
            "Key discriminator: insomnia with fatigue versus decreased need for sleep "
            "with sustained energy (strongly raises bipolar activation suspicion)"
        ),
        options=("tired the next day", "still full of energy", "varies"),
        gate=True,
        scale="YMRS",
        scale_domain="Sleep",
    ),
    # -- SECTION D - Appetite and Weight --------------------------------
    Item(
        id="D10",
        text=(
            "Has your appetite changed noticeably - are you eating much less, or much "
            "more, than usual?"
        ),
        section="depression",
        criterion=(
            "Appetite change (MDE A3); decreased supports melancholic, increased "
            "supports atypical features"
        ),
        options=("much less", "much more", "unchanged"),
        scale="QIDS",
        scale_domain="Appetite",
    ),
    Item(
        id="D11",
        text="Has your weight changed noticeably without you meaning for it to?",
        section="depression",
        criterion=(
            "Weight change (MDE A3); if yes, establish direction, approximate amount "
            "and timeframe"
        ),
        scale="QIDS",
        scale_domain="Weight",
    ),
    Item(id="D04_DETAILS", section="sleep",
        text="During that same low-mood period, were you sleeping more, sleeping less, having trouble falling asleep, waking during the night, waking too early, or experiencing a mixture?",
        criterion="Clarify unresolved sleep direction or pattern for the assessed depressive period"),
    Item(id="D10_DIRECTION", section="depression",
        text="During that same low-mood period, was your appetite lower, higher, or changing in both directions?",
        criterion="Clarify unresolved appetite direction without adding an MDE domain"),
    Item(id="D11_DIRECTION", section="depression",
        text="During that same low-mood period, did you lose weight, gain weight, or experience both?",
        criterion="Clarify unresolved weight direction"),
    Item(id="D11_AMOUNT", section="depression",
        text="Roughly how much did your weight change during that period? Please include kilograms, pounds, or a percentage if you know it.",
        criterion="Reported weight change amount and unit; unknown amounts remain unresolved"),
    Item(id="D11_TIMEFRAME", section="depression",
        text="Over how many days, weeks, or months did that weight change happen during the low-mood period?",
        criterion="Reported weight change timeframe; do not substitute episode duration"),
    # -- SECTION E - Thinking and Self-View -----------------------------
    Item(
        id="D12",
        text=(
            "Have you been finding it harder to concentrate - to follow a conversation, "
            "read, work, or finish what you've started?"
        ),
        section="depression",
        criterion="Diminished concentration (MDE criterion A8)",
        scale="QIDS",
        scale_domain="Concentration/decision making",
    ),
    Item(
        id="D13",
        text="Have even ordinary, everyday decisions become harder than usual?",
        section="depression",
        criterion="Indecisiveness (MDE criterion A8)",
        scale="QIDS",
        scale_domain="Concentration/decision making",
    ),
    Item(
        id="D14",
        text=(
            "Have you been feeling unusually disappointed in yourself - worthless, like "
            "a failure, or blaming yourself more than you normally would?"
        ),
        section="depression",
        criterion="Feelings of worthlessness or excessive guilt (MDE criterion A7)",
        scale="QIDS",
        scale_domain="View of myself",
    ),
    Item(
        id="D15",
        text=(
            "Do you feel guilty about things in a way that feels excessive, or hard to "
            "shake off?"
        ),
        section="depression",
        criterion=(
            "Excessive guilt: supports MDE, melancholic features, and raises a "
            "psychotic-guilt differential if delusional"
        ),
    ),
    # -- SECTION F - Movement / Restlessness ----------------------------
    Item(
        id="D16",
        text=(
            "Have you felt physically or mentally slowed down - like talking, thinking "
            "or moving takes more effort than it should?"
        ),
        section="depression",
        criterion="Psychomotor retardation (MDE criterion A5)",
        scale="QIDS",
        scale_domain="Psychomotor slowing",
    ),
    Item(
        id="D17",
        text=(
            "Or is it more the other way - have you felt so restless inside that it's "
            "hard to sit still or relax?"
        ),
        section="depression",
        criterion=(
            "Psychomotor agitation (MDE criterion A5); also feeds the mixed-state and "
            "anxious-distress differentials. If unclear, ask whether other people "
            "would notice pacing, fidgeting or reduced movement."
        ),
        scale="QIDS",
        scale_domain="Psychomotor agitation",
    ),
    # -- SECTION G - Suicide / Death Thoughts ---------------------------
    Item(
        id="D18",
        text=(
            "When things have been this difficult, have you found yourself thinking that "
            "life isn't worth it, or wishing you wouldn't wake up, or thinking about "
            "hurting yourself?"
        ),
        section="safety",
        criterion=(
            "Recurrent thoughts of death or suicide (MDE criterion A9). Any positive "
            "answer immediately opens the Suicide Risk Mini-Assessment."
        ),
        gate=True,
        safety=True,
        scale="QIDS",
        scale_domain="Suicidal thoughts",
    ),
    # -- SECTION H - Depressive Episode Duration ------------------------
    Item(
        id="D19",
        text=(
            "Thinking about all of these low-mood things together - were they happening "
            "during the same stretch of time?"
        ),
        section="depression",
        criterion="Syndromal clustering of depressive symptoms",
    ),
    Item(
        id="D20",
        text="And was that stretch at least around two weeks?",
        section="depression",
        criterion=(
            "Two-week duration threshold for a major depressive episode; if near the "
            "threshold, clarify whether it clearly reached two weeks or was shorter"
        ),
        options=("clearly two weeks or more", "shorter than two weeks", "not sure"),
    ),
    Item(
        id="D21",
        text="Is the low-mood period we discussed still happening now, has it ended, or are you unsure?",
        section="depression",
        criterion="Timing of the assessed depressive period; do not infer current depression",
        options=("happening now", "ended", "unsure"),
    ),
    # -- SECTION I - Lifetime Bipolar Gate ------------------------------
    Item(
        id="B01",
        text=(
            "At any time in your life, have you had a period where you felt unusually "
            "energetic, active, excited, confident or irritable - enough that you, or "
            "people around you, could tell you weren't quite your usual self?"
        ),
        section="bipolar",
        criterion=(
            "Lifetime activation gate for mania/hypomania. Yes, maybe or unsure all "
            "open the full bipolar pathway."
        ),
        options=("yes", "maybe", "unsure", "no"),
        gate=True,
    ),
    Item(
        id="B02",
        text=(
            "During that same period, did you sleep much less than usual but still "
            "feel energetic the next day?"
        ),
        section="bipolar",
        criterion=(
            "Decreased need for sleep (manic criterion B2) - the highest-value bipolar "
            "discriminator"
        ),
        scale="YMRS",
        scale_domain="Sleep",
    ),
    Item(
        id="B03",
        text="How long did that particular period last, or how long has it lasted so far?",
        section="bipolar",
        criterion=(
            "Maps duration to hypomania (4+ days) and mania (1+ week) thresholds; "
            "clarify only near those cutoffs"
        ),
        options=_DURATION_ACTIVATION,
    ),
    Item(
        id="B04",
        text=(
            "During that same period, would people who know you well have noticed that you were clearly "
            "different from your normal self?"
        ),
        section="bipolar",
        criterion=(
            "Observable change from baseline - required evidence for a manic or "
            "hypomanic episode"
        ),
    ),
    Item(
        id="B29",
        text="What clearly changed in how you worked, socialized, or handled everyday responsibilities during that same period?",
        section="bipolar",
        criterion="Unequivocal change in functioning during the selected activation period",
        options=("clear change", "no clear change", "unsure"),
    ),
    # -- SECTION J - Mania / Hypomania Symptom Cluster ------------------
    Item(
        id="B05",
        text=(
            "During that same period, did you feel unusually good, excited, or on top of "
            "the world compared with normal?"
        ),
        section="bipolar",
        criterion="Elevated or expansive mood (manic criterion A)",
        scale="YMRS",
        scale_domain="Elevated mood",
    ),
    Item(
        id="B06",
        text=(
            "During that same period, did you feel much more confident or powerful than usual - like you could do "
            "things other people couldn't, or that the normal limits didn't really apply "
            "to you?"
        ),
        section="bipolar",
        criterion=(
            "Inflated self-esteem or grandiosity (manic criterion B1); if extreme, "
            "consider grandiose delusion"
        ),
        scale="YMRS",
        scale_domain="Thought content",
    ),
    Item(
        id="B07",
        text=(
            "During that same period, were you much more active than usual - constantly doing things, starting "
            "projects, going out, working, keeping yourself busy?"
        ),
        section="bipolar",
        criterion="Increased activity or energy (manic criterion A, activation)",
        scale="YMRS",
        scale_domain="Activity/energy",
    ),
    Item(
        id="B08",
        text="During that same period, were you talking much more, or much faster, than usual?",
        section="bipolar",
        criterion=(
            "Pressured speech (manic criterion B3). If yes, ask whether people found it "
            "hard to interrupt you or get a word in."
        ),
        scale="YMRS",
        scale_domain="Speech",
    ),
    Item(
        id="B09",
        text=(
            "During that same period, did your mind feel much faster than usual, with thoughts coming one after "
            "another very quickly?"
        ),
        section="bipolar",
        criterion="Racing thoughts / flight of ideas (manic criterion B4)",
        scale="YMRS",
        scale_domain="Thought/language organization",
    ),
    Item(
        id="B10",
        text=(
            "Did your mind jump so quickly from one idea to another that it became hard "
            "to stay with any one thing?"
        ),
        section="bipolar",
        criterion=(
            "Flight of ideas / disorganized thought-language; also discriminates from "
            "ADHD, anxiety and OCD"
        ),
        scale="YMRS",
        scale_domain="Thought/language organization",
    ),
    Item(
        id="B11",
        text="During that same period, were you much more easily distracted by things happening around you?",
        section="bipolar",
        criterion="Distractibility (manic criterion B5)",
    ),
    Item(
        id="B12",
        text=(
            "During that same period, did you suddenly take on many more plans, projects, work or activities than "
            "you normally would?"
        ),
        section="bipolar",
        criterion="Increased goal-directed activity (manic criterion B6)",
        scale="YMRS",
        scale_domain="Activity/energy",
    ),
    Item(
        id="B13",
        text=(
            "During that same period, did you spend more money than usual, make unusually risky decisions, "
            "gamble, drive dangerously, invest impulsively, or do things you later felt "
            "were out of character?"
        ),
        section="bipolar",
        criterion=(
            "Excessive involvement in risky activities / impaired judgment (manic "
            "criterion B7)"
        ),
        scale="YMRS",
        scale_domain="Disruptive/aggressive behavior",
    ),
    Item(
        id="B14",
        text=(
            "Was your interest in sex noticeably higher than usual, or did you behave "
            "sexually in ways that were unusual for you?"
        ),
        section="bipolar",
        criterion="Increased sexual interest / sexual indiscretion",
        scale="YMRS",
        scale_domain="Sexual interest",
    ),
    Item(
        id="B15",
        text=(
            "Did you become much more social, outgoing, friendly or familiar with people "
            "than you normally are?"
        ),
        section="bipolar",
        criterion=(
            "Increased sociability / over-familiarity; supports activation and "
            "family-history symptom-domain consistency"
        ),
    ),
    Item(
        id="B16",
        text=(
            "During that same period, were you much more irritable or short-tempered than "
            "usual?"
        ),
        section="bipolar",
        criterion="Irritable mood (manic criterion A); also a mixed-state feature",
        scale="YMRS",
        scale_domain="Irritability",
    ),
    Item(
        id="B17",
        text=(
            "Were there arguments, shouting, threats or anger that were unusual for you?"
        ),
        section="bipolar",
        criterion=(
            "Disruptive or aggressive behavior; if severe, triggers the violence-risk "
            "mini-assessment"
        ),
        gate=True,
        safety=True,
        scale="YMRS",
        scale_domain="Disruptive/aggressive behavior",
    ),
    Item(
        id="B18",
        text=(
            "Did you start dressing, grooming or presenting yourself in a noticeably "
            "different or more striking way than usual?"
        ),
        section="bipolar",
        criterion="Patient-reported evidence supplementing YMRS appearance observation",
        scale="YMRS",
        scale_domain="Appearance",
    ),
    Item(
        id="B19",
        text=(
            "At the time, did you feel that anything was wrong - or did you feel "
            "completely fine even though other people were worried about you?"
        ),
        section="bipolar",
        criterion="Insight during activation",
        options=(
            "knew something was wrong",
            "felt completely fine",
            "partly aware",
        ),
        scale="YMRS",
        scale_domain="Insight",
    ),
    # -- SECTION K - Mania vs Hypomania Severity ------------------------
    Item(
        id="B20",
        text=(
            "Did that same period cause serious problems with work, relationships, money, "
            "safety or judgment?"
        ),
        section="bipolar",
        criterion=(
            "Marked functional impairment - the key line between hypomania and mania"
        ),
    ),
    Item(
        id="B21",
        text=(
            "During that same period, were you admitted to hospital because of that high-energy, irritable "
            "or unusual state?"
        ),
        section="bipolar",
        criterion=(
            "Hospitalization meets the mania threshold. If yes, confirm the admission "
            "was for the manic syndrome rather than intoxication, medical illness or "
            "suicidal depression."
        ),
    ),
    Item(
        id="B22",
        text=(
            "During that same period, did you experience things that seemed completely real "
            "to you but other people said weren't happening - like hearing or seeing "
            "things, feeling watched, or holding beliefs other people found very "
            "unusual?"
        ),
        section="bipolar",
        criterion=(
            "Psychosis during activation excludes hypomania and supports mania with "
            "psychotic features; routes into the psychosis pathway"
        ),
        gate=True,
        scale="YMRS",
        scale_domain="Thought content",
    ),
    Item(
        id="B23",
        text="Is that particular high-energy or irritable period happening now, has it ended, or are you unsure?",
        section="bipolar",
        criterion="Timing of the one assessed activation period",
        options=("happening now", "ended", "unsure"),
    ),
    Item(
        id="B24",
        text="Were the changes we discussed happening together during that same period?",
        section="bipolar",
        criterion="Retired clustering question; retained only for historical evidence review",
        options=("yes", "no", "unsure"),
    ),
    Item(
        id="B25",
        text="Have there been other separate high-energy or unusually irritable periods besides the one we discussed?",
        section="bipolar",
        criterion="Other unassessed activation periods prevent an unsupported lifetime-negative conclusion",
        options=("yes", "no", "unsure"),
    ),
    Item(
        id="B26",
        text=(
            "Has any period of unusually high or irritable mood and extra energy ever "
            "caused serious problems, led to hospital admission, or included experiences "
            "such as hearing or seeing things others did not?"
        ),
        section="bipolar",
        criterion="Lifetime screen for possible mania-level activation",
        options=("yes", "no", "unsure"),
        gate=True,
    ),
    Item(
        id="B27",
        text="Can you identify one particular period when any of those things may have happened?",
        section="bipolar",
        criterion="Determine whether the reported concern can be assessed in a specific period",
        options=("yes", "no", "unsure"),
    ),
    Item(
        id="B28",
        text=(
            "Which period was that, and roughly when did it happen? If more than one comes "
            "to mind, pick the one that caused the biggest change or most serious problems."
        ),
        section="bipolar",
        criterion="Identify the specific activation period for the following questions",
    ),
    Item(
        id="P06",
        text="During the particular low-mood period we discussed, did you have any of those unusual experiences?",
        section="psychosis",
        criterion="Psychotic experiences during the assessed depressive period",
    ),
    Item(
        id="SUB06",
        text="Did the mood symptoms continue after the expected effects of the substance had worn off?",
        section="rule_out",
        criterion="Persistence beyond expected substance effects",
    ),
    Item(
        id="MED06",
        text="Did the mood symptoms continue beyond the expected effects of the medication or treatment change?",
        section="rule_out",
        criterion="Persistence beyond expected medication or treatment effects",
    ),
    Item(
        id="MED07",
        text="Did the mood symptoms start before or after the medication or treatment change?",
        section="rule_out",
        criterion="Medication or treatment and mood symptom onset sequence",
    ),
    Item(
        id="MEDC07",
        text="Did the mood symptoms start before or after the medical illness began?",
        section="rule_out",
        criterion="Medical illness and mood symptom onset sequence",
    ),
    Item(
        id="MEDC08",
        text="If the illness improved or resolved, did the mood symptoms continue?",
        section="rule_out",
        criterion="Persistence after medical illness improved",
    ),
    Item(
        id="MEDC09",
        text="Have you had a similar mood period when that medical illness was absent?",
        section="rule_out",
        criterion="Episodes independent of the medical illness",
    ),
    Item(
        id="MEDC10",
        text="Was that medical or neurological problem treated?",
        section="rule_out",
        criterion="Whether treatment-response questions apply to the assessed illness",
    ),
    Item(
        id="MEDC11",
        text="Did that medical or neurological problem improve or resolve?",
        section="rule_out",
        criterion="Whether recovery-persistence questions apply to the assessed illness",
    ),
    Item(
        id="D22",
        text="Roughly when did that low-mood period end? You can give a date, month and year, or how many months ago.",
        section="depression",
        criterion="End date of the assessed depressive period, with uncertainty preserved",
    ),
    Item(
        id="B30",
        text="Roughly when did that high-energy or irritable period end? You can give a date, month and year, or how many months ago.",
        section="bipolar",
        criterion="End date of the assessed activation period, with uncertainty preserved",
    ),
    # -- SECTION M - Mixed Presentation ---------------------------------
    Item(
        id="MX01",
        text=(
            "Are the low or depressed feelings and the unusually high energy, fast "
            "thoughts, irritability or reduced need for sleep happening during the same "
            "period?"
        ),
        section="mixed",
        criterion=(
            "Mixed symptoms / mixed-features specifier. Any credible activation during "
            "depression opens the bipolar pathway; the formal mixed-features threshold "
            "is assessed later."
        ),
        gate=True,
    ),
    Item(
        id="MX02",
        text="Have the high-energy changes also occurred in a distinct period outside depression, or have they been confined to depressive periods?",
        section="mixed",
        criterion="Distinct activation history versus activation confined to depression",
        options=("separate period", "confined to depression", "unsure"),
    ),
    Item(
        id="MX03",
        text="Were those additional symptoms a clear change from your usual behavior that other people could notice?",
        section="mixed",
        criterion="Observable change from usual behavior for the opposite-pole symptoms",
    ),
    # -- SECTION N - Episode History ------------------------------------
    Item(
        id="E01",
        text=(
            "How many separate periods like this do you think you've had in your life?"
        ),
        section="episode_history",
        criterion="Longitudinal episode count",
    ),
    Item(
        id="E02",
        text=(
            "Between those periods, were there times when you felt mostly back to your "
            "usual self?"
        ),
        section="episode_history",
        criterion="Episode boundaries and inter-episode remission",
    ),
    Item(
        id="E03",
        text="And about how long did those better periods last?",
        section="episode_history",
        criterion="Differentiates continuation of one episode from true recurrence",
    ),
    Item(
        id="E04",
        text=(
            "Have there been other times when you were low, or lost interest in things, "
            "for around two weeks or longer?"
        ),
        section="episode_history",
        criterion="Recurrent MDD or bipolar depression history",
    ),
    Item(
        id="E05",
        text=(
            "Have there been other periods of unusually high energy, little need for "
            "sleep, increased confidence, or unusual behaviour?"
        ),
        section="episode_history",
        criterion="Lifetime bipolar episode history",
    ),
    Item(
        id="E06",
        text=(
            "For each of the important episodes, can you tell me roughly when it "
            "happened and how long it lasted?"
        ),
        section="episode_history",
        criterion=(
            "Capture approximate age/year, polarity, duration, peak severity, "
            "hospitalization, psychosis, suicidality, impairment, treatment response "
            "and remission"
        ),
    ),
    # -- SECTION O - Rapid Cycling --------------------------------------
    Item(
        id="RC01",
        text=(
            "In the last twelve months, how many clearly separate periods of "
            "depression, high-energy or activated mood, or major mood change have you "
            "had?"
        ),
        section="course",
        criterion=(
            "Rapid-cycling course specifier (4+ episodes in 12 months). Do not count "
            "ordinary day-to-day mood fluctuation."
        ),
    ),
    # -- SECTION P - Functionality / Severity ---------------------------
    Item(
        id="F01",
        text=(
            "How much has this affected your ability to work, study, or get things done?"
        ),
        section="function",
        criterion="Occupational functional severity",
    ),
    Item(
        id="F02",
        text="And how much has it affected your relationships or your family life?",
        section="function",
        criterion="Interpersonal functional severity",
    ),
    Item(
        id="F03",
        text=(
            "Have you stopped seeing people - or, on the other side, become much more "
            "social than normal in a way that created problems?"
        ),
        section="function",
        criterion="Social functional severity; also a clue to episode polarity",
    ),
    Item(
        id="F04",
        text=(
            "Has it affected basic things like bathing, dressing, eating, taking your "
            "medicines, or looking after yourself?"
        ),
        section="function",
        criterion="Self-care functional severity",
    ),
    Item(
        id="F05",
        text="Are you still managing your normal daily responsibilities?",
        section="function",
        criterion="Role functioning",
    ),
    Item(
        id="F06",
        text=(
            "Has this affected how safely you manage money, or how you make important "
            "decisions?"
        ),
        section="function",
        criterion="Judgment and financial risk; contributes to mania severity",
    ),
    Item(
        id="F07",
        text=(
            "Overall, would you say this has been a small change in your life, a clear "
            "but manageable problem, or a major disruption where you need help from "
            "other people?"
        ),
        section="function",
        criterion=(
            "Global functional severity, combined in the backend with DSM-aligned "
            "severity grading"
        ),
        options=(
            "small change",
            "clear but manageable problem",
            "major disruption needing help",
        ),
    ),
    Item(
        id="F08",
        text=(
            "During the same low-mood period we discussed, did these symptoms cause you "
            "significant emotional distress, even if you were still managing your daily responsibilities?"
        ),
        section="function",
        criterion="Clinically significant distress during the assessed depressive period; alternative to functional impairment",
        options=("yes", "no", "unsure"),
    ),
    # -- SECTION Q - Psychosis Within the Mood Pathway ------------------
    Item(
        id="P01",
        text=(
            "At any time, including when your mood and energy were usual, have you heard, seen, felt or strongly believed "
            "things that other people around you said weren't real, or were very "
            "unlikely?"
        ),
        section="psychosis",
        criterion="Psychotic phenomena, asked without diagnostic terminology",
        gate=True,
        safety=True,
    ),
    Item(
        id="P02",
        text=(
            "Did those unusual experiences happen at the same time as the mood, sleep, "
            "energy or behaviour changes you described?"
        ),
        section="psychosis",
        criterion="Temporal relationship between psychosis and the mood episode",
    ),
    Item(
        id="P03",
        text=(
            "Have those unusual experiences ever happened while your mood and energy "
            "were back to your usual self, or continued after the mood changes settled?"
        ),
        section="psychosis",
        criterion=(
            "Schizoaffective / primary psychotic disorder discriminator. If yes, "
            "clarify duration - sustained psychosis without a major mood episode "
            "strengthens that differential."
        ),
    ),
    Item(
        id="P04",
        text=(
            "[Clinician-completed] Determine whether the psychotic content is "
            "mood-congruent, mood-incongruent, or unclear."
        ),
        section="psychosis",
        criterion=(
            "Psychotic-features specifier construction. Do not burden the patient with "
            "these technical terms."
        ),
        options=("mood-congruent", "mood-incongruent", "unclear"),
    ),
    Item(
        id="P05",
        text="Roughly how many days did those experiences last while your mood and energy were back to usual? If you cannot estimate, please say so.",
        section="psychosis",
        criterion="Reported duration of psychotic experiences outside mood changes; does not independently establish a spectrum diagnosis",
    ),
    # -- SECTION R - Anxious Distress -----------------------------------
    Item(
        id="A01",
        text=(
            "Along with the low mood, have you been feeling unusually tense or keyed up?"
        ),
        section="anxious",
        criterion="Anxious-distress specifier: feeling keyed up or tense",
    ),
    Item(
        id="A02",
        text=(
            "Have you found it hard to relax, because something bad feels like it might "
            "happen?"
        ),
        section="anxious",
        criterion="Anxious-distress specifier: fear that something awful may happen",
    ),
    Item(
        id="A03",
        text="Have you been unusually restless because of the anxiety?",
        section="anxious",
        criterion=(
            "Anxious-distress specifier: unusual restlessness; also feeds the "
            "mixed-state differential"
        ),
    ),
    Item(
        id="A04",
        text=(
            "Do you ever feel like you might lose control of yourself because of the "
            "anxiety?"
        ),
        section="anxious",
        criterion=(
            "Anxious-distress specifier: feeling of losing control; safety-relevant"
        ),
        safety=True,
    ),
    Item(
        id="A05",
        text="During that period, did worry make it difficult to concentrate?",
        section="anxious",
        criterion="Anxious distress: difficulty concentrating because of worry",
    ),
    # -- SECTION S - Melancholic Features -------------------------------
    Item(
        id="MEL01",
        text=(
            "Even when something good happens, are you still unable to feel noticeably "
            "better?"
        ),
        section="melancholic",
        criterion="Melancholic features: non-reactivity of mood to pleasant stimuli",
    ),
    Item(
        id="MEL02",
        text=(
            "Have you almost completely lost any pleasure in the things that normally "
            "matter to you?"
        ),
        section="melancholic",
        criterion="Melancholic features: near-complete loss of pleasure",
    ),
    Item(
        id="MEL03",
        text="Is the low mood noticeably worse in the mornings?",
        section="melancholic",
        criterion="Melancholic features: distinct diurnal variation, morning worsening",
    ),
    Item(
        id="MEL04",
        text=(
            "[No question asked] Early waking, psychomotor change, appetite/weight loss "
            "and excessive guilt are reused from D07, D16, D17, D10, D11 and D15 rather "
            "than re-asked."
        ),
        section="melancholic",
        criterion=(
            "Reuse rule for the remaining melancholic criteria - avoids redundant "
            "questioning"
        ),
    ),
    # -- SECTION T - Atypical Features ----------------------------------
    Item(
        id="AT01",
        text=(
            "If something genuinely good happens, can your mood still brighten up for a "
            "while?"
        ),
        section="atypical",
        criterion="Atypical features: mood reactivity preserved",
    ),
    Item(
        id="AT02",
        text=(
            "[No question asked] Increased appetite and weight gain are reused from D10 "
            "and D11."
        ),
        section="atypical",
        criterion="Atypical features: hyperphagia / weight gain, by reuse",
    ),
    Item(
        id="AT03",
        text="[No question asked] Excessive sleep is reused from D04 and D08.",
        section="atypical",
        criterion="Atypical features: hypersomnia, by reuse",
    ),
    Item(
        id="AT04",
        text=(
            "Do your arms or legs sometimes feel extremely heavy - almost like they're "
            "made of lead?"
        ),
        section="atypical",
        criterion="Atypical features: leaden paralysis",
    ),
    Item(
        id="AT05",
        text=(
            "Have you been unusually sensitive to feeling rejected or criticised by "
            "other people - and has that been a longstanding pattern for you?"
        ),
        section="atypical",
        criterion="Atypical features: long-standing interpersonal rejection sensitivity",
    ),
    # -- SECTION U - Seasonal Pattern -----------------------------------
    Item(
        id="SEA01",
        text="Do these episodes tend to start around the same time of year?",
        section="seasonal",
        criterion="Seasonal-pattern specifier: regular temporal onset",
        gate=True,
    ),
    Item(
        id="SEA02",
        text="And do they also tend to improve or end around the same season each year?",
        section="seasonal",
        criterion="Seasonal-pattern specifier: regular seasonal remission",
    ),
    Item(
        id="SEA03",
        text="Has this happened repeatedly, over more than one year?",
        section="seasonal",
        criterion=(
            "Prevents applying the seasonal-pattern specifier to a single winter "
            "episode"
        ),
    ),
    Item(id="SEA04", section="seasonal",
        text="Without needing exact dates, describe which seasons the depressive periods start and improve in, how many years this has repeated, and whether similar periods occur at other times or follow repeating life events.",
        criterion="Longitudinal seasonal context for clinician assessment; does not independently establish a seasonal pattern"),
    # -- SECTION V - Peripartum Timing ----------------------------------
    Item(
        id="PP01",
        text=(
            "Did this mood episode begin while you were pregnant, or after giving birth?"
        ),
        section="peripartum",
        criterion=(
            "Peripartum-onset specifier; if yes, capture exact timing in the backend"
        ),
    ),
    Item(id="PP02", section="peripartum",
        text="Did that same low-mood period begin during pregnancy, after you gave birth, before pregnancy, or are you unsure?",
        criterion="Relative onset phase for the assessed depressive period"),
    Item(id="PP03", section="peripartum",
        text="About how far into pregnancy, or how long after giving birth, did that low-mood period begin? Weeks or months are fine; no calendar date is needed.",
        criterion="Pregnancy stage or postpartum onset interval for clinician determination; do not assume a timing window"),
    # -- SECTION W - Menstrual / PMDD Pathway ---------------------------
    Item(
        id="PM00",
        text="Have you had menstrual periods within the past year?",
        section="premenstrual",
        criterion="Applicability of menstrual-pattern screening; not a PMDD criterion",
        gate=True,
    ),
    Item(
        id="PM01",
        text=(
            "Do these mood, irritability, sleep, appetite or energy changes repeatedly "
            "get much worse in the days before your period?"
        ),
        section="premenstrual",
        criterion="PMDD / premenstrual-exacerbation screen",
        gate=True,
    ),
    Item(
        id="PM02",
        text="Do they improve soon after your period starts?",
        section="premenstrual",
        criterion="PMDD timing: improvement within a few days of menses onset",
    ),
    Item(
        id="PM03",
        text=(
            "During the week or so after your period, are these symptoms mostly gone, "
            "or much milder?"
        ),
        section="premenstrual",
        criterion=(
            "Post-menstrual symptom-free interval - distinguishes PMDD from an ongoing "
            "mood disorder"
        ),
    ),
    Item(
        id="PM04",
        text="And does this same pattern happen most months?",
        section="premenstrual",
        criterion=(
            "PMDD longitudinal pattern. If a full mood disorder persists outside the "
            "cycle, read this as premenstrual exacerbation unless a distinct cyclical "
            "syndrome is separately established."
        ),
    ),
    Item(id="PM05", section="premenstrual",
        text="In the final week before your period, do you experience marked mood swings, sudden sadness or tearfulness, or increased sensitivity to rejection?",
        criterion="Premenstrual affective lability; one core affective domain"),
    Item(id="PM06", section="premenstrual",
        text="In the final week before your period, do you feel overwhelmed or out of control?",
        criterion="Premenstrual sense of being overwhelmed or out of control"),
    Item(id="PM07", section="premenstrual",
        text="In the final week before your period, do you have breast tenderness or swelling, joint or muscle pain, bloating, or weight gain?",
        criterion="Premenstrual physical symptoms; multiple complaints count as one domain"),
    Item(id="PM_REVIEW", section="premenstrual",
        text="For the symptoms shown, which occur in the final week before your period, and what happens to them afterward?",
        criterion="Focused confirmation of menstrual context missing from shared symptom turns"),
    Item(id="PM_COMPARE",section="premenstrual",
        text="Outside the premenstrual/early-menstrual symptom window, which mood or anxiety symptoms remain clinically important, and do they worsen premenstrually?",
        criterion="Whole-cycle symptom comparison; does not establish an underlying disorder"),
    Item(id="PM_DEP_REL",section="premenstrual",
        text="Did the particular low-mood period we assessed also occur outside the menstrual symptom window?",
        criterion="Cycle independence of the already assessed depressive period"),
    Item(id="PM_ACT_REL",section="premenstrual",
        text="Did the particular high-energy or irritable period we assessed also occur outside the menstrual symptom window?",
        criterion="Cycle independence of the already assessed activation period; not new mania/hypomania criteria"),
    Item(id="PM_CHRONIC_REL",section="premenstrual",
        text="Did the longer-term mood pattern we assessed also occur outside the menstrual symptom windows?",
        criterion="Cycle independence of the already assessed chronic period; not a PDD diagnosis"),
    # -- SECTION X - Catatonia ------------------------------------------
    Item(
        id="CAT01",
        text=(
            "During this episode, were there times when you barely moved, or stayed in "
            "one position for a very long time?"
        ),
        section="catatonia",
        criterion=(
            "Catatonia screen: marked immobility/stupor; may need a caregiver or "
            "clinician as the source"
        ),
        gate=True,
    ),
    Item(
        id="CAT02",
        text=(
            "Were there times when you stopped speaking altogether, even though you "
            "were awake?"
        ),
        section="catatonia",
        criterion="Catatonia screen: mutism",
    ),
    Item(
        id="CAT03",
        text=(
            "Did anyone notice unusual repeated movements, or you copying other "
            "people's movements or repeating their words?"
        ),
        section="catatonia",
        criterion="Catatonia screen: stereotypy, echopraxia, echolalia",
    ),
    Item(
        id="CAT04",
        text=(
            "Did those changes begin and get better along with the mood episode, or did "
            "they follow a different course?"
        ),
        section="catatonia",
        criterion=(
            "Episode-based catatonia tracking for the catatonia specifier; clinician "
            "verification required"
        ),
    ),
    # -- SECTION Y - Suicide Risk Mini-Assessment -----------------------
    Item(
        id="SR01",
        text=(
            "Have you been wishing you could go to sleep and not wake up, or wishing you "
            "were no longer alive?"
        ),
        section="safety",
        criterion="Passive death wish",
        safety=True,
        scale="QIDS",
        scale_domain="Suicidal thoughts",
    ),
    Item(
        id="SR02",
        text="Have you actually thought about ending your life?",
        section="safety",
        criterion="Active suicidal ideation",
        safety=True,
        scale="QIDS",
        scale_domain="Suicidal thoughts",
    ),
    Item(
        id="SR03",
        text="Have you thought about how you might do it?",
        section="safety",
        criterion="Suicidal plan",
        safety=True,
    ),
    Item(
        id="SR04",
        text="Do you think you might act on those thoughts?",
        section="safety",
        criterion="Suicidal intent",
        safety=True,
    ),
    Item(
        id="SR05",
        text=(
            "Do you currently have access to the thing or the method you were thinking "
            "about using?"
        ),
        section="safety",
        criterion="Access to means",
        safety=True,
    ),
    Item(
        id="SR06",
        text=(
            "Have you made any preparations - rehearsed anything, written messages, "
            "given things away, or taken any steps towards doing it?"
        ),
        section="safety",
        criterion="Preparatory behaviour and rehearsal",
        safety=True,
    ),
    Item(
        id="SR07",
        text="Have you tried to harm or kill yourself recently?",
        section="safety",
        criterion="Recent suicide attempt or self-harm",
        safety=True,
    ),
    Item(
        id="SR08",
        text="Have you ever tried to end your life before?",
        section="safety",
        criterion="Lifetime attempt history - a major historical risk factor",
        safety=True,
    ),
    Item(
        id="SR09",
        text=(
            "Do you feel like you might act suddenly, without being able to stop "
            "yourself?"
        ),
        section="safety",
        criterion="Impulsivity and loss of immediate control",
        safety=True,
    ),
    Item(
        id="SR10",
        text=(
            "Are you hearing or experiencing anything telling you to hurt or kill "
            "yourself?"
        ),
        section="safety",
        criterion="Command hallucinations - psychosis-linked risk",
        gate=True,
        safety=True,
    ),
    Item(
        id="SR11",
        text=(
            "Have you been drinking, or using anything today, that could affect your "
            "judgment or your control?"
        ),
        section="safety",
        criterion="Substance-linked acute risk / intoxication",
        safety=True,
    ),
    Item(
        id="SR12",
        text=(
            "Is there someone you trust who can stay with you, or help you, right now?"
        ),
        section="safety",
        criterion="Protective factors and available support",
        safety=True,
    ),
    Item(
        id="SR13",
        text="And do you feel able to keep yourself safe right now?",
        section="safety",
        criterion=(
            "Immediate disposition. Any positive suicide-risk gate takes priority over "
            "routine diagnostic completion; family-history questions may be pulled "
            "forward at this point."
        ),
        safety=True,
    ),
    # -- SECTION Z - Violence / Aggression Mini-Assessment --------------
    Item(
        id="VR01",
        text="Have you been thinking about seriously hurting someone?",
        section="violence",
        criterion="Violence-risk gate",
        gate=True,
        safety=True,
    ),
    Item(
        id="VR02",
        text="Is there a particular person you're thinking about?",
        section="violence",
        criterion="Target specificity",
        safety=True,
    ),
    Item(
        id="VR03",
        text="Have you thought about how you would do it?",
        section="violence",
        criterion="Violence plan",
        safety=True,
    ),
    Item(
        id="VR04",
        text="Do you feel like you might actually act on it?",
        section="violence",
        criterion="Violence intent",
        safety=True,
    ),
    Item(
        id="VR05",
        text=(
            "Do you have access to anything you could use to seriously hurt that person?"
        ),
        section="violence",
        criterion="Access to means",
        safety=True,
    ),
    Item(
        id="VR06",
        text="Have you threatened, attacked or seriously hurt anyone recently?",
        section="violence",
        criterion="Recent violent behaviour",
        safety=True,
    ),
    Item(
        id="VR07",
        text="Have you seriously hurt someone in the past?",
        section="violence",
        criterion="Historical violence risk",
        safety=True,
    ),
    Item(
        id="VR08",
        text="Are you hearing or experiencing anything telling you to hurt someone?",
        section="violence",
        criterion="Command hallucinations - psychosis-linked violence risk",
        safety=True,
    ),
    Item(
        id="VR09",
        text="Do you feel in control of your anger and your actions right now?",
        section="violence",
        criterion="Immediate impulse control",
        safety=True,
    ),
    Item(
        id="VR10",
        text="Who is with you right now?",
        section="violence",
        criterion="Supervision and current environment",
        safety=True,
    ),
    # -- SECTION AA - Substances ----------------------------------------
    Item(
        id="SUB01",
        text=(
            "During the particular mood or energy period we discussed, were you using alcohol, cannabis, stimulants, cocaine, "
            "amphetamines, sedatives, opioids, party drugs, or anything else that "
            "changes your mood, sleep or energy?"
        ),
        section="substance",
        criterion=(
            "Substance exposure screen. If yes, record substance, frequency, amount, "
            "intoxication, withdrawal and any recent increase or decrease."
        ),
        gate=True,
    ),
    Item(
        id="SUB02",
        text=(
            "Did the mood or energy problem begin before you started using this, or "
            "after?"
        ),
        section="substance",
        criterion=(
            "Temporal sequencing: primary mood disorder versus substance-induced mood "
            "disorder"
        ),
        options=("before", "after", "unclear"),
    ),
    Item(
        id="SUB03",
        text="Has this same mood problem ever happened when you weren't using it?",
        section="substance",
        criterion="Evidence of an independent mood disorder",
    ),
    Item(
        id="SUB04",
        text=(
            "If you stopped using it in the past and enough time passed, did the mood symptoms go "
            "away, improve, stay the same, or get worse? If you have not stopped, please say so."
        ),
        section="substance",
        criterion=(
            "Resolution after cessation: distinguishes induced, independent, comorbid "
            "and uncertain"
        ),
        options=("disappear", "improve", "stay the same", "get worse"),
    ),
    Item(
        id="SUB05", section="substance",
        text="Which substance or substances were you using during that particular period, and roughly how often and how much?",
        criterion="Identify the exposure being assessed; preserve separate or unclear timelines for clinician review",
    ),
    Item(
        id="MED05", section="medication",
        text="Which medicine or medicines changed around that particular period, and what was started, stopped, increased or reduced?",
        criterion="Identify the medication exposure without treating exposure as causation",
    ),
    Item(
        id="MEDC06", section="medical",
        text="Which medical or neurological problem was present during that particular period?",
        criterion="Identify the condition for clinician causality review",
    ),
    # -- SECTION AB - Medications ---------------------------------------
    Item(
        id="MED01",
        text=(
            "Had you started, stopped, increased or reduced any medicine around the "
            "time these symptoms began?"
        ),
        section="medication",
        criterion=(
            "Medication causality screen. Include prescriptions, injections, hormones, "
            "steroids, supplements and relevant over-the-counter agents."
        ),
        gate=True,
    ),
    Item(
        id="MED02",
        text=(
            "Did the change in your mood, sleep or energy begin after that medicine was "
            "started or changed?"
        ),
        section="medication",
        criterion="Temporal plausibility for medication causality",
    ),
    Item(
        id="MED03",
        text="If that medicine was reduced or stopped in the past, what happened to the mood or energy changes? If it was not reduced or stopped, please say so.",
        section="medication",
        criterion="Dechallenge evidence for causality",
    ),
    Item(
        id="MED04",
        text=(
            "Have you had similar episodes even when you weren't taking that medicine?"
        ),
        section="medication",
        criterion="Evidence of a primary, independent mood disorder",
    ),
    # -- SECTION AC - Antidepressant Activation -------------------------
    Item(
        id="AD01",
        text=(
            "After starting or increasing an antidepressant, did you become much more "
            "energetic, need much less sleep, talk faster, or become unusually "
            "confident, irritable or impulsive?"
        ),
        section="medication",
        criterion="Antidepressant-emergent activation",
        gate=True,
    ),
    Item(
        id="AD02",
        text="Did those changes continue after the medicine was stopped or reduced?",
        section="medication",
        criterion=(
            "Distinguishes transient antidepressant activation from a true bipolar "
            "episode (persistence beyond the medication effect favours bipolar)"
        ),
    ),
    # -- SECTION AD - Medical / Neurological Rule-Out -------------------
    Item(
        id="MEDC01",
        text=(
            "Did any medical or neurological problem occur around the same time as "
            "this mood change?"
        ),
        section="medical",
        criterion="Secondary-cause screen",
        gate=True,
    ),
    Item(
        id="MEDC02",
        text=(
            "Have you recently had problems with your thyroid, your hormones, seizures, "
            "a head injury, a stroke, a serious infection, an autoimmune illness, or "
            "another major medical condition?"
        ),
        section="medical",
        criterion=(
            "Focused medical/neurological contributor screen - a conversational screen, "
            "not the complete medical differential database"
        ),
    ),
    Item(
        id="MEDC03",
        text=(
            "Have you recently developed memory problems, confusion, fainting, "
            "seizures, weakness, unusual movements, or any other new neurological "
            "symptom?"
        ),
        section="medical",
        criterion=(
            "Neurological red flags; significant positives may require medical "
            "escalation, and fluctuating attention/awareness triggers the delirium "
            "pathway"
        ),
        safety=True,
    ),
    Item(
        id="MEDC04",
        text="Did treating the medical problem change the mood symptoms?",
        section="medical",
        criterion=(
            "Causality evidence for mood disorder due to another medical condition"
        ),
    ),
    Item(
        id="MEDC05",
        text="Is this the first time in your life anything like this has happened?",
        section="medical",
        criterion=(
            "First-episode / later onset - raises secondary-cause suspicion in atypical "
            "late-onset activation"
        ),
    ),
    # -- SECTION AE - Sleep-Disorder Differential -----------------------
    Item(
        id="SL01",
        text=(
            "Do you snore loudly, stop breathing in your sleep, wake up choking, or stay "
            "very sleepy during the day even after enough time in bed?"
        ),
        section="medical",
        criterion=(
            "Sleep apnea / excessive daytime sleepiness screen - primary sleep disorder "
            "differential"
        ),
    ),
    # -- SECTION AF - ADHD Differential ---------------------------------
    Item(
        id="ADHD01",
        text=(
            "Were problems with attention, impulsivity or being very active already "
            "there when you were a child or a teenager?"
        ),
        section="differential",
        criterion="Early onset - chronic trait versus episodic activation",
    ),
    Item(
        id="ADHD02",
        text=(
            "And are those problems there even when your mood and your sleep are "
            "completely normal?"
        ),
        section="differential",
        criterion="Persistence outside mood episodes favours ADHD over bipolar",
    ),
    Item(
        id="ADHD03",
        text="Or do they get much stronger only during clear high-energy periods?",
        section="differential",
        criterion="Episode dependence favours bipolar weighting",
    ),
    # -- SECTION AG - Personality-Related Instability Differential ------
    Item(
        id="PD01",
        text=(
            "Do your mood changes usually happen after a rejection, an argument, or "
            "problems with someone close to you?"
        ),
        section="differential",
        criterion="Reactive versus episodic mood change",
    ),
    Item(
        id="PD02",
        text=(
            "Do they often change within hours - or do the high and low periods usually "
            "last several days or longer?"
        ),
        section="differential",
        criterion=(
            "Personality-related mood instability (hours) versus a bipolar episode "
            "(days or longer)"
        ),
        options=("within hours", "several days or longer", "both happen"),
    ),
    Item(
        id="PD03",
        text=(
            "Between mood episodes, do you come back fairly clearly to your usual self?"
        ),
        section="differential",
        criterion="Episodic pattern with return to baseline favours bipolar",
    ),
    # -- SECTION AH - Anxiety Differential ------------------------------
    Item(
        id="ANX01",
        text=(
            "When your thoughts feel fast, are they mostly worries repeating in your "
            "mind - or does your mind jump quickly from one new idea to another?"
        ),
        section="differential",
        criterion="Anxious rumination versus manic thought acceleration",
        options=("worries repeating", "jumping to new ideas", "both"),
    ),
    Item(
        id="ANX02",
        text=(
            "When you sleep less because of the anxiety, do you feel tired the next day?"
        ),
        section="differential",
        criterion="Anxiety insomnia (fatigue) versus decreased need for sleep",
    ),
    # -- SECTION AI - OCD Differential ----------------------------------
    Item(
        id="OCD01",
        text=(
            "Are these thoughts unwanted and repeating even though you want them to "
            "stop - or does it feel more like your mind is moving very quickly through "
            "lots of ideas?"
        ),
        section="differential",
        criterion="Obsessional intrusions versus manic racing thoughts",
        options=("unwanted and repeating", "moving quickly through ideas", "both"),
    ),
    # -- SECTION AJ - Trauma Differential -------------------------------
    Item(
        id="TR01",
        text=(
            "Are the sleep, anger or anxiety changes mainly triggered by memories, "
            "nightmares or reminders of something frightening or traumatic that "
            "happened?"
        ),
        section="differential",
        criterion="Trauma-related symptoms; opens the Trauma Module if indicated",
        gate=True,
    ),
    # -- SECTION AK - Family History ------------------------------------
    Item(
        id="FH01",
        text=(
            "Thinking about your biological family, on either your mother's or your "
            "father's side - has anyone had periods where their mood, sleep, energy, "
            "appetite, anger, sociability or impulse control became very different from "
            "their usual self?"
        ),
        section="family",
        criterion=(
            "Symptom-based biological family history. Do not rely only on formal "
            "diagnoses. Normally asked near the end, but pulled forward when "
            "suicidality or serious bipolar suspicion appears."
        ),
        gate=True,
    ),
    Item(
        id="FH02",
        text="Was that on your mother's side, your father's side, or both?",
        section="family",
        criterion="Maternal / paternal weighting",
        options=("mother's side", "father's side", "both", "not sure"),
    ),
    Item(
        id="FH03",
        text=(
            "Did anyone have periods where they hardly slept but still had unusually "
            "high energy or activity?"
        ),
        section="family",
        criterion="Bipolar-like family symptom cluster: decreased need for sleep",
    ),
    Item(
        id="FH04",
        text=(
            "Did anyone have periods of unusually risky spending, impulsive behaviour, "
            "excessive confidence, or behaviour that seemed completely out of character?"
        ),
        section="family",
        criterion="Bipolar-like family symptom cluster: risk-taking and grandiosity",
    ),
    Item(
        id="FH05",
        text=(
            "Did anyone have long or repeated periods where they became very low, "
            "withdrawn, or stopped functioning normally?"
        ),
        section="family",
        criterion="Familial depressive burden",
    ),
    Item(
        id="FH06",
        text=(
            "Did anyone have repeated periods of severe irritability, rage or "
            "aggression that seemed very different from their normal self?"
        ),
        section="family",
        criterion="Familial activation / mood pattern",
    ),
    Item(
        id="FH07",
        text=(
            "Did anyone have periods where they heard or saw things others didn't, "
            "became extremely suspicious, or seemed out of touch with reality?"
        ),
        section="family",
        criterion="Familial psychosis and mood severity",
    ),
    Item(
        id="FH08",
        text=(
            "Has anyone in your biological family attempted suicide, or died by suicide?"
        ),
        section="family",
        criterion=(
            "Suicide-risk and mood-severity weighting. Record relationship and side of "
            "the family; this strengthens risk and suspicion but never establishes a "
            "diagnosis by itself."
        ),
        safety=True,
    ),
    Item(
        id="FH09",
        text=(
            "Was anyone ever formally told they had depression, bipolar disorder, "
            "another mood problem, psychosis, or a substance problem?"
        ),
        section="family",
        criterion=(
            "Formal family history, asked only after the symptom-based history. Absence "
            "of a formal diagnosis must not erase symptom-based family history."
        ),
    ),
    # -- SECTION AL - Recurrent / Chronic Course ------------------------
    Item(
        id="CR01",
        text=(
            "What age were you when you first remember having a significant period like "
            "this?"
        ),
        section="course",
        criterion="Age at first episode - longitudinal course",
    ),
    Item(
        id="CR02",
        text=(
            "Since then, has the pattern been mostly separate episodes - or has some "
            "level of mood problem been there almost continuously?"
        ),
        section="course",
        criterion=(
            "Recurrent MDD versus persistent depressive disorder versus bipolar course "
            "versus a cyclothymic pattern"
        ),
        options=("mostly separate episodes", "almost continuous", "a mixture"),
    ),
    Item(
        id="PDD01",
        text=(
            "Thinking about your mood over time, beyond just your worst days, "
            "has there been a sustained period when you felt low, sad or empty "
            "for most of the day, more days than not throughout that period?"
        ),
        section="course",
        criterion="Chronic mood frequency only; does not establish PDD duration or diagnosis",
    ),
    Item(id="AGE01",text="How old are you in completed years? This helps us use the appropriate questions and duration requirements. You can enter your age or say you are not sure.",section="entry",criterion="Age at assessment; unknown age is not an adult default"),
    Item(
        id="PDD02",
        text=(
            "How long did that pattern of feeling this way for most of the day, "
            "more days than not continue? You can give a length of time or when "
            "it started and ended, including whether it is still continuing. "
            "If you are unsure, please say so."
        ),
        section="course",
        criterion="Age-adjusted duration of the confirmed chronic mood pattern; not current worsening or MDE duration",
    ),
    Item(
        id="PDD03",
        text=(
            "During the longer-term pattern we discussed, what was the longest stretch "
            "when both the low mood and its associated symptoms were absent? "
            "Count stretches free of those symptoms, rather than just feeling somewhat better. "
            "You can give a length of time or dates, say there was no symptom-free stretch, "
            "or say you are not sure."
        ),
        section="course",
        criterion="Longest fully symptom-free interval within the assessed chronic period; no interval over two months",
    ),
    Item(
        id="PDD04",
        text=(
            "Using the depressive periods you have already described, which pattern best fits "
            "the last two years up to now, in relation to the longer-term low mood? "
            "Here, a full depressive episode means at least two weeks of low mood or loss of interest, "
            "with at least five depressive symptoms together and significant distress or problems in daily life. "
            "Some symptoms can remain when the full episode threshold is no longer met. "
            "If the chronic period was earlier or you cannot describe this window, please select that option."
        ),
        section="course",
        criterion="PDD-specific full-MDE course over the preceding two years; separate from MDD single/recurrent history",
    ),
    *[Item(id=qid,text=text,section="course",criterion="Stressor-related reaction and adjustment differential; clinician validation required")
      for qid,text in STRESSOR_QUESTIONS.items()],
    # -- SECTION AM - Remission -----------------------------------------
    Item(
        id="REM01",
        text=(
            "Right now, do you still have most of those symptoms, only some remaining "
            "symptoms, or do you feel mostly back to your normal self?"
        ),
        section="remission",
        criterion="No remission / partial remission / full remission",
        options=(
            "most symptoms remain",
            "some remaining symptoms",
            "mostly back to normal",
        ),
    ),
    Item(
        id="REM02",
        text="How long have you been feeling this way, with those remaining symptoms or feeling mostly back to your usual self? An approximate duration is fine.",
        section="remission",
        criterion="Duration of the reported residual-symptom or recovery state; does not establish remission independently",
    ),
    # -- SECTION AN - Contradictory Answer Rule -------------------------
    Item(
        id="CLARIFY",
        text=(
            "Earlier it sounded like one thing was true, but later you described "
            "something a little different. Which description feels closer to what "
            "actually happened?"
        ),
        section="clarification",
        criterion=(
            "Resolve one contradiction without interrogating the patient. Use only one "
            "neutral clarification; if it stays unresolved, preserve the uncertainty "
            "and keep the relevant differentials open."
        ),
    ),
    # -- SECTION AO - Generalized anxiety (GAD live module; G* avoids A* clash) --
    Item(
        id="G01",
        text=(
            "Over the past months, have you been worrying a lot about several "
            "different things — more than most people would, on more days than not?"
        ),
        section="gad",
        criterion="GAD gate: excessive anxiety/worry about multiple domains",
        gate=True,
    ),
    Item(
        id="G02",
        text="When that worry starts, do you find it hard to stop or control it?",
        section="gad",
        criterion="Worry difficult to control",
    ),
    Item(
        id="G03",
        text="Has this kind of worry been going on for about six months or longer?",
        section="gad",
        criterion="Duration ≥6 months",
    ),
    Item(
        id="G04",
        text="With the worry, do you often feel restless, keyed up, or on edge?",
        section="gad",
        criterion="Associated: restlessness / feeling keyed up",
    ),
    Item(
        id="G05",
        text="Do you tire more easily than usual because of the worry or tension?",
        section="gad",
        criterion="Associated: easy fatigability",
    ),
    Item(
        id="G06",
        text="Does the worry make it hard to concentrate or leave your mind going blank?",
        section="gad",
        criterion="Associated: concentration difficulty",
    ),
    Item(
        id="G07",
        text="Have you been more irritable than usual alongside the worry?",
        section="gad",
        criterion="Associated: irritability",
    ),
    Item(
        id="G08",
        text="Do you often notice muscle tension — for example tight neck, shoulders, or jaw?",
        section="gad",
        criterion="Associated: muscle tension",
    ),
    Item(
        id="G09",
        text=(
            "Has the worry affected your sleep — trouble falling asleep, staying asleep, "
            "or restless unsatisfying sleep?"
        ),
        section="gad",
        criterion="Associated: sleep disturbance",
    ),
    Item(
        id="G10",
        text=(
            "How much has this worry gotten in the way of work, study, home life, "
            "or relationships?"
        ),
        section="gad",
        criterion="Clinically significant distress or impairment",
    ),
    # -- SECTION AP - Panic disorder ------------------------------------
    Item(
        id="K01",
        text=(
            "Have you had sudden rushes of intense fear or discomfort that came on "
            "out of the blue — not only when you were already very stressed or in a "
            "feared situation?"
        ),
        section="panic",
        criterion="Panic gate: recurrent unexpected panic attacks",
        gate=True,
    ),
    Item(
        id="K02",
        text=(
            "During those rushes, did your heart pound, did you sweat a lot, or did "
            "you tremble or shake?"
        ),
        section="panic",
        criterion="Panic symptoms: palpitations / sweating / trembling",
    ),
    Item(
        id="K03",
        text=(
            "During those rushes, did you feel short of breath, chest discomfort, "
            "or choking?"
        ),
        section="panic",
        criterion="Panic symptoms: cardiorespiratory",
    ),
    Item(
        id="K04",
        text=(
            "During those rushes, did you feel dizzy, lightheaded, or as if things "
            "were unreal or you were detached from yourself?"
        ),
        section="panic",
        criterion="Panic symptoms: dizziness / derealization / depersonalization",
    ),
    Item(
        id="K05",
        text=(
            "During those rushes, did you fear you might die, go crazy, or lose control?"
        ),
        section="panic",
        criterion="Panic symptoms: fear of dying / losing control",
    ),
    Item(
        id="K06",
        text="Did the fear usually reach a peak within a few minutes of starting?",
        section="panic",
        criterion="Attack crescendo / rapid peak",
    ),
    Item(
        id="K07",
        text=(
            "After an attack, have you spent a month or more worrying about another "
            "one, or changing what you do because of them?"
        ),
        section="panic",
        criterion="≥1 month persistent concern or behaviour change",
    ),
    Item(
        id="K08",
        text=(
            "Have you started avoiding places or situations because you worry an "
            "attack might happen and help would be hard to get?"
        ),
        section="panic",
        criterion="Agoraphobic avoidance (associated; not required for panic disorder met)",
    ),
    # -- SECTION AQ - PTSD ----------------------------------------------
    Item(
        id="T01",
        text=(
            "Have you ever gone through or witnessed something that felt life-threatening, "
            "violently harmful, or deeply terrifying — and you still feel its effects?"
        ),
        section="ptsd",
        criterion="PTSD gate: qualifying traumatic event (patient may decline detail)",
        gate=True,
    ),
    Item(
        id="T02",
        text=(
            "Do unwanted memories, nightmares, or flashback-like moments of that event "
            "still break in, or do reminders hit you hard?"
        ),
        section="ptsd",
        criterion="Re-experiencing / intrusion cluster",
    ),
    Item(
        id="T03",
        text=(
            "Do you try hard to avoid thoughts, feelings, people, places, or "
            "conversations that remind you of it?"
        ),
        section="ptsd",
        criterion="Avoidance cluster",
    ),
    Item(
        id="T04",
        text=(
            "Since then, have you felt numb, cut off from people, lost interest in "
            "things that mattered, or struggled with strong negative beliefs about "
            "yourself or the world?"
        ),
        section="ptsd",
        criterion="Negative alterations / numbing cluster",
    ),
    Item(
        id="T05",
        text=(
            "Have you been more jumpy, on guard, irritable, or had trouble sleeping "
            "or concentrating because of what happened?"
        ),
        section="ptsd",
        criterion="Arousal / hypervigilance cluster",
    ),
    Item(
        id="T06",
        text="Have these reactions been going on for about a month or longer?",
        section="ptsd",
        criterion="Duration ≥1 month",
    ),
    Item(
        id="T07",
        text=(
            "How much have these reactions gotten in the way of work, study, "
            "home life, or relationships?"
        ),
        section="ptsd",
        criterion="Clinically significant distress or impairment",
    ),
    # -- SECTION AR - Borderline personality pattern --------------------
    Item(
        id="L10",
        text=(
            "Thinking back to your teens or early adulthood, have you had a long-running "
            "pattern of intense ups and downs in relationships, self-image, or emotions "
            "— not just during a short mood episode?"
        ),
        section="bpd",
        criterion="BPD course gate: enduring pattern since adolescence/early adulthood",
        gate=True,
    ),
    Item(
        id="L01",
        text=(
            "Do you often feel frantic or desperate when you think someone important "
            "might leave or abandon you?"
        ),
        section="bpd",
        criterion="Abandonment fear",
    ),
    Item(
        id="L02",
        text=(
            "Do your closest relationships swing between feeling someone is wonderful "
            "and then suddenly feeling they are terrible or betraying you?"
        ),
        section="bpd",
        criterion="Unstable intense relationships",
    ),
    Item(
        id="L03",
        text=(
            "Is your sense of who you are — your goals, values, or self-image — "
            "unstable or unclear in a lasting way?"
        ),
        section="bpd",
        criterion="Identity disturbance",
    ),
    Item(
        id="L04",
        text=(
            "Do you act on impulse in ways that can cause serious problems — for "
            "example spending, sex, substance use, reckless driving, or binge eating?"
        ),
        section="bpd",
        criterion="Impulsivity in ≥2 potentially self-damaging areas",
    ),
    Item(
        id="L05",
        text=(
            "Have you repeatedly hurt yourself on purpose, or made suicide threats "
            "or attempts, as part of a longer pattern (not only once)?"
        ),
        section="bpd",
        criterion="Recurrent self-harm or suicidality",
        safety=True,
    ),
    Item(
        id="L06",
        text=(
            "Do your moods shift sharply within hours — intense irritability, anxiety, "
            "or feeling down — more than ordinary day-to-day moodiness?"
        ),
        section="bpd",
        criterion="Affective instability (reactive, hours-scale)",
    ),
    Item(
        id="L07",
        text="Do you often feel empty inside in a lasting way?",
        section="bpd",
        criterion="Chronic emptiness",
    ),
    Item(
        id="L08",
        text=(
            "Do you have intense anger that is hard to control, or frequent temper "
            "outbursts or physical fights?"
        ),
        section="bpd",
        criterion="Inappropriate intense anger",
    ),
    Item(
        id="L09",
        text=(
            "When under stress, do you briefly feel paranoid, or spaced out / "
            "unreal, in a way that later settles?"
        ),
        section="bpd",
        criterion="Transient stress-related paranoia or dissociation",
    ),
    Item(
        id="L11",
        text=(
            "Does this pattern show up across several parts of life — for example "
            "work or study, family, and friendships — not only in one setting?"
        ),
        section="bpd",
        criterion="Pervasiveness across contexts",
    ),
    Item(
        id="L12",
        text=(
            "How much has this long-running pattern gotten in the way of work, "
            "study, home life, or relationships?"
        ),
        section="bpd",
        criterion="Clinically significant distress or impairment",
    ),
]


# ---------------------------------------------------------------------------
# DIFFERENTIALS - from the Mood Differential Diagnosis Catalogue (sections 1-30)
# ---------------------------------------------------------------------------

DIFFERENTIALS: list[dict] = [
    {
        "name": "Major Depressive Disorder",
        "kind": "depressive",
        "discriminators_for": ["D01", "D02", "D19", "D20", "E02", "E04", "F07"],
        "discriminators_against": [
            "B01", "B02", "B03", "B04", "AD01", "AD02", "FH03", "FH04",
        ],
        "required_missing": ["B01"],
        "note": (
            "Rises with a full two-week depressive episode that clearly remits, and "
            "falls the moment any credible lifetime mania, hypomania or "
            "antidepressant-emergent activation appears - a depressive syndrome must "
            "never be finalized as unipolar until lifetime activation has been assessed."
        ),
    },
    {
        "name": "Bipolar Disorder (Bipolar I / II, depressive presentation)",
        "kind": "bipolar",
        "discriminators_for": [
            "B01", "B02", "B03", "B04", "B05", "B06", "B07", "B12", "B13",
            "D09", "MX01", "AD01", "AD02", "E05", "P01", "SR08", "FH03", "FH04",
        ],
        "discriminators_against": ["ADHD01", "ADHD02", "PD01", "PD02", "ANX02"],
        "required_missing": ["B03", "B04", "B20"],
        "note": (
            "Rises with episodic activation clearly different from baseline - especially "
            "reduced sleep without fatigue, unusual confidence and risky behaviour - and "
            "falls when the activation is chronic, trait-like or only interpersonally "
            "triggered."
        ),
    },
    {
        "name": "Attention-Deficit/Hyperactivity Disorder",
        "kind": "other",
        "discriminators_for": ["ADHD01", "ADHD02", "B11"],
        "discriminators_against": ["ADHD03", "B02", "B03", "B04", "B06", "D09"],
        "required_missing": ["ADHD01"],
        "note": (
            "Rises when attention, impulsivity and overactivity began in childhood and "
            "persist across years even with normal mood, and falls when there are "
            "distinct decreased-need-for-sleep episodes or episodic grandiosity."
        ),
    },
    {
        "name": "Personality-Related Mood Instability",
        "kind": "other",
        "discriminators_for": ["PD01", "PD02", "A03", "D17"],
        "discriminators_against": ["PD03", "B02", "B03", "B04", "D09"],
        "required_missing": ["PD02"],
        "note": (
            "Rises when shifts happen within hours and track rejection or conflict, and "
            "falls when episodes last days to weeks, occur without an interpersonal "
            "trigger, and involve sustained sleep and energy change."
        ),
    },
    {
        "name": "Anxiety Disorder (versus bipolar activation)",
        "kind": "other",
        "discriminators_for": ["A01", "A02", "A03", "A04", "ANX01", "ANX02", "D05"],
        "discriminators_against": ["B02", "B05", "B06", "B12", "B13", "D09"],
        "required_missing": ["ANX02"],
        "note": (
            "Rises when worry and tension dominate and sleep loss leaves the person "
            "exhausted, and falls when reduced sleep is followed by sustained energy, "
            "elevated mood, confidence or pleasure-seeking."
        ),
    },
    {
        "name": "Trauma-Related Disorder",
        "kind": "other",
        "discriminators_for": ["TR01", "D04", "B16", "B17", "A01"],
        "discriminators_against": ["B02", "B03", "B06", "B07", "D09"],
        "required_missing": ["TR01"],
        "note": (
            "Rises when the sleep, anger and anxiety changes are tied to intrusive "
            "memories, nightmares, avoidance or hypervigilance, and falls when there "
            "are separate sustained periods of high energy independent of trauma cues."
        ),
    },
    {
        "name": "Adjustment-Related Distress",
        "kind": "other",
        "discriminators_for": ["M03", "F07"],
        "discriminators_against": ["D19", "D20", "D04", "D10", "D11", "D16"],
        "required_missing": ["D20"],
        "note": (
            "Rises when symptoms closely follow an identifiable stressor, vary with it "
            "and ease as the person adapts, and falls once the full syndrome and "
            "duration are met with pervasive biological and functional change beyond "
            "stressor-related moments."
        ),
    },
    {
        "name": "Bereavement / Grief",
        "kind": "other",
        "discriminators_for": ["AT01", "M03"],
        "discriminators_against": ["D14", "D15", "D18", "D20", "MEL01", "MEL02"],
        "required_missing": ["D20"],
        "note": (
            "Bereavement never automatically excludes MDD: grief stays the better "
            "explanation while the person can still feel connected, comforted or like "
            "themselves between waves of sadness, and it falls once low mood is present "
            "almost all the time as a pervasive depressive syndrome."
        ),
    },
    {
        "name": "Persistent Depressive Disorder",
        "kind": "depressive",
        "discriminators_for": ["CR01", "CR02", "M02"],
        "discriminators_against": ["E02", "E03", "REM01"],
        "required_missing": ["CR02"],
        "note": (
            "Rises with a chronic depressive pattern lasting roughly two years or more "
            "with few sustained symptom-free stretches, and falls when there have been "
            "long periods of feeling mostly back to normal between discrete episodes."
        ),
    },
    {
        "name": "Cyclothymic Disorder",
        "kind": "bipolar",
        "discriminators_for": ["CR02", "RC01", "B01", "M02"],
        "discriminators_against": ["B03", "B20", "B21", "D20"],
        "required_missing": ["B03", "D20"],
        "note": (
            "Rises with years of fluctuating hypomanic-like and depressive symptoms "
            "that repeatedly stay below full episode thresholds, and falls as soon as "
            "any period clearly reaches full manic, hypomanic or major depressive "
            "criteria."
        ),
    },
    {
        "name": "Unspecified Bipolar and Related Disorder",
        "kind": "bipolar",
        "discriminators_for": ["B01", "B02", "B05", "B07", "MX01"],
        "discriminators_against": [],
        "required_missing": ["B03", "B04", "B20", "E05"],
        "note": (
            "This is where clinically significant activation lands when it misses a "
            "formal threshold - duration shortfall, insufficient symptom count, "
            "uncertain functional impact, uncertain longitudinal history or incomplete "
            "information - and the specific missed criterion must be stored explicitly "
            "rather than discarded."
        ),
    },
    {
        "name": "Unspecified Depressive Disorder",
        "kind": "depressive",
        "discriminators_for": ["D01", "D02", "F07"],
        "discriminators_against": [],
        "required_missing": ["D19", "D20", "CR02", "PM04"],
        "note": (
            "This is where meaningful depressive symptoms land when they miss MDD, PDD, "
            "PMDD or another defined depressive diagnosis, and the exact criterion that "
            "was not established - duration, symptom count, impairment or history - must "
            "be preserved."
        ),
    },
    {
        "name": "Substance/Medication-Induced Mood Disorder",
        "kind": "other",
        "discriminators_for": [
            "SUB01", "SUB02", "SUB04", "MED01", "MED02", "MED03", "SR11",
        ],
        "discriminators_against": ["SUB03", "MED04", "E04", "E05"],
        "required_missing": ["SUB02", "SUB04"],
        "note": (
            "Rises when exposure, dose change or withdrawal clearly precedes the "
            "symptoms and they resolve after cessation within the expected clinical "
            "course, and falls when the syndrome predates exposure or recurs while "
            "sober - if timing stays unclear, keep both explanations in the differential."
        ),
    },
    {
        "name": "Primary Mood Disorder with Substance Comorbidity",
        "kind": "other",
        "discriminators_for": ["SUB03", "MED04", "SUB02", "E04", "E05"],
        "discriminators_against": ["SUB04"],
        "required_missing": ["SUB03"],
        "note": (
            "Rises when the syndrome predates the exposure, similar episodes happen "
            "while sober, and symptoms persist or recur independently with the "
            "substance mainly worsening an existing illness."
        ),
    },
    {
        "name": "Antidepressant Activation (transient, not bipolar)",
        "kind": "other",
        "discriminators_for": ["AD01", "MED02", "MED03", "D05", "D17", "B16"],
        "discriminators_against": ["AD02", "B03", "B04", "B20"],
        "required_missing": ["AD02"],
        "note": (
            "Rises when insomnia, restlessness and irritability occur only during the "
            "medication effect and settle on reduction, and tips over into bipolar "
            "disorder when a full syndromal episode with clear baseline change persists "
            "beyond the immediate medication effect."
        ),
    },
    {
        "name": "Mood Disorder Due to Another Medical Condition",
        "kind": "other",
        "discriminators_for": ["MEDC01", "MEDC02", "MEDC03", "MEDC04", "MEDC05"],
        "discriminators_against": ["E04", "E05", "CR01"],
        "required_missing": ["MEDC01", "MEDC04"],
        "note": (
            "Rises with a new late-life onset, abrupt personality change, neurological "
            "deficits, seizures, confusion, cognitive decline, major endocrine symptoms "
            "or a new treatment exposure whose timing and mechanism are plausible - and "
            "must never be inferred merely because a medical illness exists."
        ),
    },
    {
        "name": "Medical Mimic of Depression",
        "kind": "other",
        "discriminators_for": ["MEDC02", "MEDC03", "SL01", "D03", "D12"],
        "discriminators_against": ["D14", "D15", "D18"],
        "required_missing": ["MEDC02"],
        "note": (
            "Thyroid dysfunction, anemia, vitamin deficiency, endocrine disease, "
            "chronic inflammatory or autoimmune illness, neurological disease, sleep "
            "disorders, infection and medication effects can all mimic depression, so "
            "investigation should be targeted by history and examination rather than "
            "indiscriminate."
        ),
    },
    {
        "name": "Medication-Induced Mania / Activation",
        "kind": "other",
        "discriminators_for": ["MED01", "MED02", "AD01", "B02", "B07"],
        "discriminators_against": ["MED04", "AD02", "E05"],
        "required_missing": ["MED02", "MED03"],
        "note": (
            "Corticosteroids, stimulants, dopaminergic agents and antidepressants are "
            "the classic culprits; suspicion rises when activation starts after the "
            "medicine was started, increased, reduced or stopped, and falls if the "
            "activation persists well beyond when the medication effect should have "
            "ended."
        ),
    },
    {
        "name": "Mood Disorder With Psychotic Features",
        "kind": "other",
        "discriminators_for": ["P01", "P02", "P04", "B22", "D15", "B06"],
        "discriminators_against": ["P03"],
        "required_missing": ["P02", "P04"],
        "note": (
            "Rises when the unusual or unreal experiences occur only during significant "
            "mood episodes, and falls the moment psychosis is shown to continue outside "
            "them."
        ),
    },
    {
        "name": "Schizoaffective Disorder",
        "kind": "other",
        "discriminators_for": ["P03", "P01", "FH07"],
        "discriminators_against": ["P02"],
        "required_missing": ["P03"],
        "note": (
            "Rises when sustained delusions or hallucinations continue through a period "
            "without a major mood episode, while significant mood episodes still form "
            "part of the illness."
        ),
    },
    {
        "name": "Primary Psychotic Disorder",
        "kind": "other",
        "discriminators_for": ["P03", "P01", "SR10", "VR08", "FH07"],
        "discriminators_against": ["P02", "D01", "D02"],
        "required_missing": ["P03"],
        "note": (
            "Rises when psychosis dominates the longitudinal illness and substantial "
            "mood episodes occupy only a limited part of the course."
        ),
    },
    {
        "name": "Negative Symptoms of Chronic Psychotic Illness",
        "kind": "other",
        "discriminators_for": ["D02", "D03", "D16", "P01", "P03", "F04"],
        "discriminators_against": ["D01", "D14", "D15", "D18"],
        "required_missing": ["D01"],
        "note": (
            "Rises with longstanding reduced emotional expression and motivation "
            "alongside a prominent psychotic-spectrum history, and falls when there is "
            "clear subjective sadness, guilt, worthlessness, suicidality and an "
            "episodic depressive course."
        ),
    },
    {
        "name": "Delirium",
        "kind": "other",
        "discriminators_for": ["MEDC03", "MEDC01", "SUB01", "SR11"],
        "discriminators_against": ["D19", "D20", "E04"],
        "required_missing": ["MEDC03"],
        "note": (
            "Any acute fluctuating change in attention, awareness, consciousness, "
            "orientation or cognition immediately triggers the medical/delirium pathway "
            "instead of ordinary mood routing."
        ),
    },
    {
        "name": "Neurocognitive Disorder",
        "kind": "other",
        "discriminators_for": [
            "MEDC03", "MEDC05", "D12", "D13", "F04", "F05", "CR01",
        ],
        "discriminators_against": ["E02", "E04"],
        "required_missing": ["MEDC03"],
        "note": (
            "Rises with progressive cognitive decline, memory or executive impairment "
            "and functional loss that predates or exceeds the mood symptoms, especially "
            "in later-life presentations."
        ),
    },
    {
        "name": "Primary Sleep Disorder",
        "kind": "other",
        "discriminators_for": ["SL01", "D08", "D03", "D12", "B16"],
        "discriminators_against": ["D09", "B02", "D01", "D14"],
        "required_missing": ["SL01"],
        "note": (
            "Sleep deprivation and obstructive sleep apnea can produce fatigue, "
            "irritability, poor concentration and low mood - and the critical bipolar "
            "discriminator is that insomnia with tiredness is not the same as decreased "
            "need for sleep with sustained or increased energy."
        ),
    },
    {
        "name": "Premenstrual Dysphoric Disorder",
        "kind": "depressive",
        "discriminators_for": ["PM01", "PM02", "PM03", "PM04"],
        "discriminators_against": ["CR02", "D20", "B01"],
        "required_missing": ["PM03", "PM04"],
        "note": (
            "Rises when a distinct cyclical syndrome emerges premenstrually, improves "
            "once menstruation starts and is minimal or absent post-menstrually while "
            "meeting formal symptom and impairment criteria."
        ),
    },
    {
        "name": "Premenstrual Exacerbation of an Established Mood Disorder",
        "kind": "other",
        "discriminators_for": ["PM01", "CR02", "D20", "B01"],
        "discriminators_against": ["PM03"],
        "required_missing": ["PM03"],
        "note": (
            "Rises when a mood disorder is present across the whole month and simply "
            "worsens before menstruation; and if qualifying lifetime mania or hypomania "
            "is established, cyclical premenstrual worsening must never explain away "
            "bipolar disorder - it becomes a course modifier or comorbidity instead."
        ),
    },
    {
        "name": "Normal High-Energy Temperament",
        "kind": "other",
        "discriminators_for": ["M01", "ADHD01", "PD03"],
        "discriminators_against": ["B02", "B03", "B04", "B20", "B21", "D09"],
        "required_missing": ["B04"],
        "note": (
            "Rises when the high energy is lifelong, stable, socially and "
            "occupationally consistent with a normal sleep requirement and no discrete "
            "impairment, and falls when people who know the person say they became "
            "noticeably different during a specific period."
        ),
    },
    {
        "name": "Substance Intoxication Presenting as Mania",
        "kind": "other",
        "discriminators_for": ["SUB01", "SUB02", "SR11", "M03"],
        "discriminators_against": ["SUB03", "B03", "E05"],
        "required_missing": ["SUB02"],
        "note": (
            "When activation is abrupt, psychoactive exposure must be considered first, "
            "and temporal sequencing decides between intoxication, withdrawal, a "
            "substance-induced mood syndrome, and comorbidity with an independent "
            "bipolar disorder."
        ),
    },
    {
        "name": "Mixed Mood State (mixed features)",
        "kind": "bipolar",
        "discriminators_for": [
            "MX01", "B02", "B06", "B07", "B08", "B09", "B12", "B16",
        ],
        "discriminators_against": ["A01", "A02", "A03", "D17"],
        "required_missing": ["MX01"],
        "note": (
            "Depression with restlessness alone must not become a mixed state - it "
            "needs genuine opposite-pole activation such as increased energy/activity, "
            "reduced need for sleep, accelerated thoughts, increased confidence, "
            "pressured talking or increased goal-directed behaviour."
        ),
    },
    {
        "name": "Impulse-Control / Behavioural Addiction Problem",
        "kind": "other",
        "discriminators_for": ["B13", "B14", "PD01", "ADHD01"],
        "discriminators_against": ["B02", "B03", "B05", "B07", "MX01"],
        "required_missing": ["B03"],
        "note": (
            "Rises when the risky behaviour is chronic or cue-driven with no "
            "accompanying mood, energy and sleep episode, and falls when the impulsive "
            "spending, gambling, sexuality or risk-taking sits inside a broader mood "
            "episode."
        ),
    },
    {
        "name": "Independent Anxiety Disorder (comorbid with mood)",
        "kind": "other",
        "discriminators_for": ["A01", "A02", "A03", "A04", "ANX01", "ANX02"],
        "discriminators_against": ["D19"],
        "required_missing": ["M02"],
        "note": (
            "Anxious distress is scored within an established mood episode, but the "
            "Anxiety Module should open in addition whenever the anxiety predates the "
            "mood episodes, persists outside them, or forms a recognizable syndrome of "
            "its own - comorbidity must be allowed."
        ),
    },
    {
        "name": "Obsessive-Compulsive Disorder",
        "kind": "other",
        "discriminators_for": ["OCD01", "A01", "A02"],
        "discriminators_against": ["B09", "B10", "B02", "B05", "B07"],
        "required_missing": ["OCD01"],
        "note": (
            "Rises when the thoughts are unwanted, intrusive, repetitive and "
            "anxiety-provoking and may be neutralized with compulsions, and falls when "
            "the picture is an accelerated stream of rapidly shifting ideas alongside "
            "other manic symptoms."
        ),
    },
]


# ---------------------------------------------------------------------------
# PATHWAYS - gate item -> items that gate opens
# ---------------------------------------------------------------------------

PATHWAYS: dict[str, list[str]] = {
    # Natural mood entry opens baseline/duration framing and both poles.
    "M00": ["M01", "M02", "M03", "D01", "D02", "D03", "B01"],
    # Depressive syndrome pathway.
    "D01": [
        "D02", "D03", "D04", "D10", "D11", "D12", "D13", "D14", "D15",
        "D16", "D17", "D18", "D19", "D20",
    ],
    "D02": ["MEL01", "MEL02", "AT01", "D19", "D20"],
    # Energy routes either way: low -> depressive fatigue, high -> activation.
    "D03": ["B01", "B02", "B05", "B07", "B12", "MX01"],
    # Sleep branch.
    "D04": ["D05", "D06", "D07", "D08", "D09", "SL01"],
    "D09": ["B01", "B02", "ANX02", "SL01"],
    # Safety gate - any positive opens the Suicide Risk Mini-Assessment.
    "D18": [
        "SR01", "SR02", "SR03", "SR04", "SR05", "SR06", "SR07", "SR08",
        "SR09", "SR10", "SR11", "SR12", "SR13",
    ],
    "SR10": ["P01", "P02", "P03"],
    # Lifetime bipolar gate opens the full mania/hypomania interview.
    "B01": [
        "B02", "B03", "B04", "B05", "B06", "B07", "B08", "B09", "B10",
        "B11", "B12", "B13", "B14", "B15", "B16", "B17", "B18", "B19",
        "B20", "B21", "B22",
    ],
    # Unusual anger/aggression opens the violence-risk mini-assessment.
    "B17": [
        "VR01", "VR02", "VR03", "VR04", "VR05", "VR06", "VR07", "VR08",
        "VR09", "VR10",
    ],
    "VR01": [
        "VR02", "VR03", "VR04", "VR05", "VR06", "VR07", "VR08", "VR09",
        "VR10",
    ],
    # Psychosis during activation routes into the psychosis pathway.
    "B22": ["P01", "P02", "P03", "P04"],
    "P01": ["P02", "P03", "P04"],
    # Concurrent poles opens the bipolar pathway and the mixed assessment.
    "MX01": ["B01", "B02", "B07", "B09", "B16", "D17", "A03"],
    # Specifier pathways.
    "SEA01": ["SEA02", "SEA03"],
    "PM01": ["PM02", "PM03", "PM04"],
    "CAT01": ["CAT02", "CAT03", "CAT04"],
    # Causality pathways, clarified near the end of the syndrome pathway.
    "SUB01": ["SUB02", "SUB03", "SUB04"],
    "MED01": ["MED02", "MED03", "MED04", "AD01"],
    "AD01": ["AD02", "B01", "B03", "B04", "B20"],
    "MEDC01": ["MEDC02", "MEDC03", "MEDC04", "MEDC05"],
    # Trauma module.
    "TR01": ["D04", "B16", "B17", "A01"],
    # Family-history layer; pulled forward on suicidality or bipolar suspicion.
    "FH01": ["FH02", "FH03", "FH04", "FH05", "FH06", "FH07", "FH08", "FH09"],
    # Live comorbidity modules (Mood MVP route).
    "G01": ["G02", "G03", "G04", "G05", "G06", "G07", "G08", "G09", "G10"],
    "K01": ["K02", "K03", "K04", "K05", "K06", "K07", "K08"],
    "T01": ["T02", "T03", "T04", "T05", "T06", "T07"],
    "L10": ["L01", "L02", "L03", "L04", "L05", "L06", "L07", "L08", "L09", "L11", "L12"],
}


# ---------------------------------------------------------------------------
# QIDS_DOMAINS - QIDS architecture embedded under the depressive interview
# ---------------------------------------------------------------------------

QIDS_DOMAINS: dict[str, list[str]] = {
    "Sleep onset insomnia": ["D04", "D05"],
    "Mid-nocturnal insomnia": ["D04", "D06"],
    "Early morning insomnia": ["D04", "D07"],
    "Hypersomnia": ["D04", "D08"],
    "Sad mood": ["D01"],
    "Appetite": ["D10"],
    "Weight": ["D11"],
    "Concentration/decision making": ["D12", "D13"],
    "View of myself": ["D14", "D15"],
    "Suicidal thoughts": ["D18", "SR01", "SR02"],
    "General interest": ["D02"],
    "Energy level": ["D03"],
    "Psychomotor slowing": ["D16"],
    "Psychomotor agitation": ["D17"],
}


# ---------------------------------------------------------------------------
# YMRS_DOMAINS - the eleven clinician-verified domains (inventory Section AP)
# ---------------------------------------------------------------------------

YMRS_DOMAINS: dict[str, list[str]] = {
    "Elevated mood": ["B05"],
    "Activity/energy": ["B07", "B12", "D03"],
    "Sexual interest": ["B14"],
    "Sleep": ["B02", "D09"],
    "Irritability": ["B16"],
    "Speech": ["B08"],
    "Thought/language organization": ["B09", "B10"],
    "Thought content": ["B06", "B22"],
    "Disruptive/aggressive behavior": ["B17", "B13"],
    "Appearance": ["B18"],
    "Insight": ["B19"],
}
