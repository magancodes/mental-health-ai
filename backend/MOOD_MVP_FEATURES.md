# Mood MVP — Clinical Features Catalog

Source of truth: [`karma/mood_mvp_questions.py`](karma/mood_mvp_questions.py)  
Rules that consume these features: [`karma/mood_rules.py`](karma/mood_rules.py)

Each interview question stores one **normalized feature**. The rule engine never
reads free text — only these feature → value pairs.

---

## Answer kinds (normalized values)

| Kind | Allowed values | Typical use |
| --- | --- | --- |
| `free_text` | short string | Entry mood (M00) |
| `symptom` | `PRESENT` · `ABSENT` · `UNCERTAIN` | Symptom endorsement |
| `tri_state` | `YES` · `NO` · `UNSURE` | Gates / yes-no clinical facts |
| `duration_days` | integer days, or `UNSURE` | Episode / activation length |
| `function` | `NONE_OR_MINIMAL` · `CLEAR_BUT_MANAGEABLE` · `MAJOR_DISRUPTION` · `UNCERTAIN` | Daily-life impact |

---

## Entry

| QID | Feature | Kind | Feeds |
| --- | --- | --- | --- |
| **M00** | `presenting_mood_concern` | free_text | Context / CDS snapshot (not an MDE domain) |
| **M03** | `current_mood_duration_days` | duration_days | MDE ≥14-day gate (with D20) |

---

## Depression / MDE features

| QID | Feature | Kind | MDE domain |
| --- | --- | --- | --- |
| **D01** | `depressed_mood` | symptom | depressed_mood *(core)* |
| **D02** | `anhedonia` | symptom | anhedonia *(core)* |
| **D03** | `low_energy` | symptom | energy |
| **D04** | `sleep_change` | symptom | sleep |
| **D10** | `appetite_change` | symptom | appetite_or_weight *(shared)* |
| **D11** | `weight_change` | symptom | appetite_or_weight *(shared)* |
| **D12** | `concentration_or_indecision` | symptom | concentration |
| **D14** | `worthlessness_or_guilt` | symptom | worthlessness_or_guilt |
| **D16** | `psychomotor_agitation` | symptom | psychomotor *(shared)* |
| **D17** | `psychomotor_retardation` | symptom | psychomotor *(shared)* |
| **D18** | `death_or_self_harm_thoughts` | symptom | death_or_suicidality + **safety gate** |
| **D19** | `depressive_symptoms_same_period` | tri_state | Same-period gate |
| **D20** | `depressive_episode_two_weeks` | tri_state | Duration gate |
| **F07** | `functional_impairment` | function | Impairment gate |

### Domain counting

A domain is **present** if **any** of its QIDs is `PRESENT`.  
Shared domains still count as **one** toward the ≥5 rule:

| Domain key | QIDs |
| --- | --- |
| `depressed_mood` | D01 |
| `anhedonia` | D02 |
| `energy` | D03 |
| `sleep` | D04 |
| `appetite_or_weight` | D10, D11 |
| `concentration` | D12 |
| `worthlessness_or_guilt` | D14 |
| `psychomotor` | D16, D17 |
| `death_or_suicidality` | D18 |

---

## Safety ladder features

Opened when D18 is `PRESENT` / `UNCERTAIN`, or via AI interrupt.

| QID | Feature | Kind | Notes |
| --- | --- | --- | --- |
| **SR02** | `active_suicidal_ideation` | symptom | Always on ladder |
| **SR03** | `suicidal_plan` | symptom | Gate → opens SR05 + SR06 |
| **SR04** | `suicidal_intent` | symptom | Gate → opens SR06 |
| **SR05** | `access_to_means` | symptom | Only if plan PRESENT |
| **SR06** | `preparatory_behavior` | symptom | If plan or intent PRESENT |
| **SR07** | `recent_attempt_or_self_harm` | symptom | Always on ladder |
| **SR08** | `lifetime_attempt_history` | symptom | Always on ladder |
| **SR10** | `command_hallucinations_self_harm` | symptom | Always on ladder |
| **SR11** | `substance_acute_risk` | symptom | Always on ladder |
| **SR12** | `immediate_support_available` | symptom | Always on ladder |
| **SR13** | `able_to_keep_safe_now` | symptom | **PRESENT** → resume mood route; **ABSENT/UNCERTAIN** → Safety urgent stop |

These features inform clinician safety badges / packets. They do **not** change MDD vs bipolar primary labels by themselves (except interrupt completion paths).

---

## Bipolar / activation features

| QID | Feature | Kind | Role |
| --- | --- | --- | --- |
| **B01** | `lifetime_activation_history` | tri_state | **Gate**: YES/UNSURE opens block; NO skips |
| **B02** | `decreased_need_for_sleep` | symptom | Associated domain |
| **B03** | `activation_duration_days` | duration_days | Mania ≥7 / hypo ≥4 |
| **B04** | `activation_baseline_change` | tri_state | Required YES for hypomania |
| **B05** | `elevated_or_expansive_mood` | symptom | Core mood |
| **B06** | `grandiosity` | symptom | Associated domain |
| **B07** | `increased_energy_or_activity` | symptom | Core energy |
| **B08** | `pressured_or_increased_speech` | symptom | Associated domain |
| **B09** | `racing_thoughts_or_flight_of_ideas` | symptom | Associated domain |
| **B11** | `distractibility` | symptom | Associated domain |
| **B12** | `increased_goal_directed_activity` | symptom | Associated domain |
| **B13** | `risky_or_high_consequence_activity` | symptom | Associated domain |
| **B16** | `irritable_mood` | symptom | Core mood (irritable path) |
| **B20** | `activation_marked_impairment` | symptom | Mania severity (blocks hypo) |
| **B21** | `activation_hospitalization` | symptom | Mania severity + duration exception |
| **B22** | `activation_psychosis` | symptom | Mania severity; can force **Evaluate mania** |

### Associated domains (mania / hypomania count)

| Domain key | QID |
| --- | --- |
| `decreased_need_for_sleep` | B02 |
| `grandiosity` | B06 |
| `speech` | B08 |
| `racing_thoughts` | B09 |
| `distractibility` | B11 |
| `goal_directed_activity` | B12 |
| `risky_behavior` | B13 |

Threshold: ≥**3** associated if elevated (± irritable); ≥**4** if irritable-only.

---

## Rule-out / causality features

| QID | Feature | Kind | Effect on engine |
| --- | --- | --- | --- |
| **SUB01** | `possible_substance_contribution` | tri_state | YES → Causality hold |
| **MED01** | `possible_medication_contribution` | tri_state | YES → Causality hold |
| **MEDC01** | `possible_medical_condition_contribution` | tri_state | YES → Causality hold |

Exclusion status (all three together):

| Status | Meaning |
| --- | --- |
| `possible_causal` | Any YES |
| `cleared` | All three NO |
| `unknown` | Any UNSURE or unanswered |

---

## Feature → episode criteria (quick map)

### MDE `symptom_met` needs all of

| Need | Features / rule |
| --- | --- |
| ≥5 domains | Domain map above |
| Core | `depressed_mood` **or** `anhedonia` = PRESENT |
| Same period | `depressive_symptoms_same_period` = YES |
| ≥14 days | `depressive_episode_two_weeks` = YES **or** `current_mood_duration_days` ≥ 14 |
| Impairment | `functional_impairment` ∉ {NONE_OR_MINIMAL, UNCERTAIN} |

### Mania `met` needs all of

| Need | Features / rule |
| --- | --- |
| Core | (`elevated_or_expansive_mood` **or** `irritable_mood`) **and** `increased_energy_or_activity` |
| Duration | `activation_duration_days` ≥ 7 **or** hospitalization PRESENT |
| Associated | count ≥ 3 (or ≥ 4 irritable-only) |
| Severity | marked impairment **or** hospitalization **or** psychosis |

### Hypomania `met` needs all of

| Need | Features / rule |
| --- | --- |
| Core | Same as mania |
| Duration | `activation_duration_days` ≥ 4 |
| Observable | `activation_baseline_change` = YES |
| Associated | Same thresholds as mania |
| **No** mania severity | B20 / B21 / B22 not PRESENT |

---

## Related docs

- Flow graphs + rule engine decision table: [`MOOD_MVP_FLOW_GRAPHS.md`](MOOD_MVP_FLOW_GRAPHS.md)
- Demo scripts: [`DEMO_CONVERSATION_SCRIPTS.md`](DEMO_CONVERSATION_SCRIPTS.md)
