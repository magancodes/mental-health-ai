# Mood MVP — Interview & Diagnosis Flow Graphs

Source of truth in code:

- Route / questions: `[karma/mood_mvp_questions.py](karma/mood_mvp_questions.py)`
- Episode rules / labels: `[karma/mood_rules.py](karma/mood_rules.py)`
- Turn loop: `[karma/interviewer.py](karma/interviewer.py)`
- Feature catalog: `[MOOD_MVP_FEATURES.md](MOOD_MVP_FEATURES.md)`

This is a **provisional screening** flow for clinician review — not a diagnosis.

The interview asks **one fixed bank question per turn**. The route is linear until a gate opens; gates splice or skip a block. When `next_mvp_question(...)` returns `None`, `mood_rules` assigns a provisional label.

---



## High-level turn loop

```text
Patient reply
    │
    ├─① Safety scan (LLM) — may divert into safety-only SR ladder
    ├─② Normalize current question only (LLM → value + evidence)
    └─③ Ask next fixed bank question (no paraphrase LLM)
```

---



## 1. Main interview route

```mermaid
flowchart TD
  start([Start]) --> M00[M00 Presenting mood]
  M00 --> M03[M03 Duration days]
  M03 --> D01[D01 Depressed mood]
  D01 --> D02[D02 Anhedonia]
  D02 --> D03[D03 Low energy]
  D03 --> D04[D04 Sleep]
  D04 --> D10[D10 Appetite]
  D10 --> D11[D11 Weight]
  D11 --> D12[D12 Concentration]
  D12 --> D14[D14 Worthlessness or guilt]
  D14 --> D16[D16 Psychomotor agitation]
  D16 --> D17[D17 Psychomotor retardation]
  D17 --> D18{D18 Death or self-harm}

  D18 -->|ABSENT| D19
  D18 -->|PRESENT or UNCERTAIN| SR[Safety ladder SR02 to SR13]
  SR --> D19[D19 Same period]
  D19 --> D20[D20 Episode at least 2 weeks]
  D20 --> F07[F07 Functional impairment]
  F07 --> B01{B01 Lifetime activation}

  B01 -->|NO| RO
  B01 -->|YES or UNSURE| BIP[Bipolar block B02 to B22]
  BIP --> RO[SUB01 then MED01 then MEDC01]

  RO --> done([Route complete])
  done --> rules[mood_rules provisional label]

  interrupt([Any turn: AI safety scan hits]) --> SRonly[SR ladder only]
  SRonly --> safetyEnd([Complete: Safety triggered])
```







---



## 2. Depression block (always asked, in order)


| Order | ID      | Role                                           |
| ----- | ------- | ---------------------------------------------- |
| 1     | **M00** | Presenting mood concern (free text)            |
| 2     | **M03** | Current mood duration (days)                   |
| 3     | **D01** | Depressed mood                                 |
| 4     | **D02** | Anhedonia                                      |
| 5     | **D03** | Low energy                                     |
| 6     | **D04** | Sleep change                                   |
| 7     | **D10** | Appetite change                                |
| 8     | **D11** | Weight change                                  |
| 9     | **D12** | Concentration / indecision                     |
| 10    | **D14** | Worthlessness / guilt                          |
| 11    | **D16** | Psychomotor agitation                          |
| 12    | **D17** | Psychomotor retardation                        |
| 13    | **D18** | Death / self-harm thoughts (**safety gate**)   |
| 14*   | *SR…*   | *Safety ladder — only if D18 opens*            |
| 15    | **D19** | Symptoms in the same period                    |
| 16    | **D20** | Episode ≥ 2 weeks                              |
| 17    | **F07** | Functional impairment                          |
| 18    | **B01** | Lifetime activation history (**bipolar gate**) |


 SR items are spliced **immediately after D18** when the safety gate opens; then the route continues with D19 → …

### MDE symptom domains (9)

Each domain counts **once** toward the ≥5 rule:


| Domain                | Question(s)    |
| --------------------- | -------------- |
| Depressed mood        | D01            |
| Anhedonia             | D02            |
| Energy                | D03            |
| Sleep                 | D04            |
| Appetite or weight    | D10 **or** D11 |
| Concentration         | D12            |
| Worthlessness / guilt | D14            |
| Psychomotor           | D16 **or** D17 |
| Death / suicidality   | D18            |


---



## 3. Gate A — Safety ladder

**Opens when** D18 is `PRESENT` or `UNCERTAIN`, **or** the AI safety interrupt fires.  
**Skipped when** D18 is `ABSENT` (normal path).

```mermaid
flowchart TD
  open([D18 PRESENT or UNCERTAIN<br/>or AI interrupt]) --> SR02[SR02 Active ideation]
  SR02 --> SR03[SR03 Plan]
  SR03 --> SR04[SR04 Intent]

  SR03 -->|PRESENT| SR05[SR05 Means]
  SR05 --> SR06a[SR06 Preparatory]
  SR04 -->|PRESENT| SR06b[SR06 Preparatory]
  SR03 -->|ABSENT| afterPlan
  SR04 -->|ABSENT| afterIntent

  SR06a --> afterPlan
  SR06b --> afterIntent
  afterPlan[Continue] --> afterIntent
  afterIntent --> SR07[SR07 Recent attempt]
  SR07 --> SR08[SR08 Lifetime attempt]
  SR08 --> SR10[SR10 Command hallucinations]
  SR10 --> SR11[SR11 Substance acute risk]
  SR11 --> SR12[SR12 Support available]
  SR12 --> SR13[SR13 Able to keep safe]

  SR13 -->|PRESENT yes| back[Continue: Safety triggered badge → resume mood route]
  SR13 -->|ABSENT no OR UNCERTAIN unsure| endUrgent([End: Safety urgent])
```





### Conditional SR items


| If…                         | Also ask                                    |
| --------------------------- | ------------------------------------------- |
| **SR03** = PRESENT (plan)   | **SR05** means, **SR06** preparatory        |
| **SR04** = PRESENT (intent) | **SR06** preparatory (if not already added) |




### SR13 keep-safe gate


| Answer                                    | Interview                           | Clinician badge                            |
| ----------------------------------------- | ----------------------------------- | ------------------------------------------ |
| **PRESENT** (yes)                         | Resume mood route where it left off | **Safety triggered**                       |
| **ABSENT** (no) or **UNCERTAIN** (unsure) | Stop                                | **Safety urgent** (one higher-alert group) |




### AI interrupt path

If the per-turn safety scan fires **before** D18 (or mid-route):

- Session switches to `safety_only`
- Route becomes **SR ladder only** (forced open)
- After **SR13 PRESENT**: clear `safety_only`, keep **Safety triggered**, resume mood route
- After **SR13 ABSENT/UNCERTAIN**: end as **Safety urgent**
- Depression / bipolar / rule-out route is abandoned only on urgent stop

---



## 4. Gate B — Bipolar block

**Opens when** B01 is `YES` or `UNSURE`.  
**Skipped when** B01 is `NO`.

```mermaid
flowchart TD
  B01yes([B01 YES or UNSURE]) --> B02[B02 Decreased need for sleep]
  B02 --> B03[B03 Activation duration days]
  B03 --> B04[B04 Baseline change]
  B04 --> B05[B05 Elevated mood]
  B05 --> B06[B06 Grandiosity]
  B06 --> B07[B07 Increased energy]
  B07 --> B08[B08 Pressured speech]
  B08 --> B09[B09 Racing thoughts]
  B09 --> B11[B11 Distractibility]
  B11 --> B12[B12 Goal-directed activity]
  B12 --> B13[B13 Risky activity]
  B13 --> B16[B16 Irritable mood]
  B16 --> B20[B20 Marked impairment]
  B20 --> B21[B21 Hospitalization]
  B21 --> B22[B22 Psychosis]
  B22 --> RO[Rule-outs SUB01 → MED01 → MEDC01]
```




| Order | ID  | Role                              |
| ----- | --- | --------------------------------- |
| 1     | B02 | Decreased need for sleep          |
| 2     | B03 | Activation duration (days)        |
| 3     | B04 | Observable baseline change        |
| 4     | B05 | Elevated / expansive mood         |
| 5     | B06 | Grandiosity                       |
| 6     | B07 | Increased energy / activity       |
| 7     | B08 | Pressured / increased speech      |
| 8     | B09 | Racing thoughts                   |
| 9     | B11 | Distractibility                   |
| 10    | B12 | Goal-directed activity            |
| 11    | B13 | Risky / high-consequence activity |
| 12    | B16 | Irritable mood                    |
| 13    | B20 | Marked impairment (activation)    |
| 14    | B21 | Hospitalization                   |
| 15    | B22 | Psychosis                         |


Associated symptom domains for mania/hypomania counts: B02, B06, B08, B09, B11, B12, B13.

---



## 5. Rule-outs (always after the mood route)


| ID         | Feature                                      |
| ---------- | -------------------------------------------- |
| **SUB01**  | Possible substance contribution              |
| **MED01**  | Possible medication contribution             |
| **MEDC01** | Possible medical / neurological contribution |


Follow-ups (`SUB02…`, `MED02…`, `MEDC02…`) exist in inventory notes but are **not** on the MVP route yet.

If any of SUB01 / MED01 / MEDC01 is **YES**, the engine emits **Causality hold**. `UNSURE` / unanswered exclusions block MDD finalization (`Incomplete assessment`).

---



## 6. After the route — provisional engine result

Evaluated once the route is complete (or on finalize). Implementation: `determine_diagnosis` in `[karma/mood_rules.py](karma/mood_rules.py)`.

```mermaid
flowchart TD
  complete([All route questions answered]) --> excl{Exclusions YES?}
  excl -->|YES| hold[Causality hold]
  excl -->|cleared or unknown| psych{Psychosis plus hypo candidate?}
  psych -->|yes| evalM[Evaluate mania]
  psych -->|no| mania{Mania met?}
  mania -->|yes| bp1[Bipolar I]
  mania -->|no| hypo{Hypomania met?}
  hypo -->|yes + MDE| bp2[Bipolar II]
  hypo -->|yes no MDE| long[Longitudinal review]
  hypo -->|unknown| bipInc[Complete bipolar assessment]
  hypo -->|not met| mde{MDE symptom met?}
  mde -->|yes + bipolar cleared| mdd[MDD]
  mde -->|subthreshold| cne[Criteria not established]
  mde -->|incomplete| inc[Incomplete assessment]
```





### Label summary


| Condition                                | Provisional primary             | Engine result                                              |
| ---------------------------------------- | ------------------------------- | ---------------------------------------------------------- |
| Exclusion YES                            | **Causality hold**              | Primary mood diagnosis held for clinician causality review |
| Psychosis + hypo candidate               | **Evaluate mania**              | Hypomania rejected; evaluate mania                         |
| Mania met                                | **Bipolar I**                   | Bipolar I direction                                        |
| Hypomania + MDE                          | **Bipolar II**                  | Bipolar II direction                                       |
| Hypomania without MDE                    | **Longitudinal review**         | BP-II not established; longitudinal review                 |
| MDE + bipolar incomplete                 | **Complete bipolar assessment** | Do not finalize MDD; complete bipolar assessment           |
| MDE only (bipolar cleared)               | **MDD**                         | MDD direction                                              |
| Subthreshold MDE only                    | **Criteria not established**    | Criteria not established                                   |
| Incomplete poles / exclusions            | **Incomplete assessment**       | Incomplete assessment; show criteria met/missing           |
| AI safety interrupt (SR13 keep-safe yes) | **Safety triggered**            | Safety triggered                                           |
| AI safety interrupt (SR13 no/unsure)     | **Safety urgent**               | Safety urgent — interview stopped                          |
| Otherwise                                | **None**                        | No mood episode established                                |


---



## 7. Rule engine — question states → outcomes

The engine never reads free text. Each QID is normalized to a **feature value**, then collapsed into episode statuses, then a single **priority decision table** picks the primary label.

```text
Answers (QID → value)
        │
        ▼
features_from_answers()
        │
        ├─► exclusion_gate_criteria  → cleared | possible_causal | unknown
        ├─► mde_gate_criteria        → met | subthreshold | not_met | unknown_incomplete
        ├─► manic_gate_criteria      → met | candidate | not_met | unknown_incomplete
        └─► hypomanic_gate_criteria  → met | candidate | not_met | unknown_incomplete
                │
                ▼
        determine_diagnosis()  (priority rows below)
                │
                ▼
        primary + engine_result  (clinician CDS)
```

Feature catalog: `[MOOD_MVP_FEATURES.md](MOOD_MVP_FEATURES.md)`.

---



### 7.1 Intermediate statuses from question states



#### Exclusions (`SUB01`, `MED01`, `MEDC01`)


| Question states              | Exclusion status  |
| ---------------------------- | ----------------- |
| Any of the three = **YES**   | `possible_causal` |
| All three = **NO**           | `cleared`         |
| Any **UNSURE** or unanswered | `unknown`         |




#### MDE (`D01`…`D20`, `M03`, `F07` + exclusions)


| Question / domain states                                         | MDE status                                                                        | Notes                                   |
| ---------------------------------------------------------------- | --------------------------------------------------------------------------------- | --------------------------------------- |
| ≥5 domains PRESENT, core (D01                                    | D02) PRESENT, D19=YES, (D20=YES **or** M03≥14), F07 impairing, exclusions not YES | `symptom_met` (+ `met` if not excluded) |
| Core present, 2–4 domains, gates answered                        | `subthreshold`                                                                    | Not enough domains                      |
| ≥5 domains + core, but same-period / duration / impairment fails | `subthreshold`                                                                    | Gate failed                             |
| Core or domains missing / gates unanswered                       | `unknown_incomplete`                                                              | Cannot decide yet                       |
| No core, domains done, gates done                                | `not_met`                                                                         | Depression pole negative                |


**Impairing F07** = `CLEAR_BUT_MANAGEABLE` or `MAJOR_DISRUPTION` (not `NONE_OR_MINIMAL` / `UNCERTAIN`).

#### Mania / hypomania (`B01`…`B22`)


| B01        | Activation findings                              | Mania status         | Hypomania status                 |
| ---------- | ------------------------------------------------ | -------------------- | -------------------------------- |
| **NO**     | (block skipped)                                  | `not_met`            | `not_met`                        |
| unanswered | —                                                | `unknown_incomplete` | `unknown_incomplete`             |
| YES/UNSURE | Core + dur≥7 (or hosp) + assoc + severity        | `met`                | `not_met` (severity blocks hypo) |
| YES/UNSURE | Core + dur≥4 + B04=YES + assoc + **no** severity | `not_met`            | `met`                            |
| YES/UNSURE | Would be hypo except B20/B21/B22 PRESENT         | often `candidate`    | `candidate`                      |
| YES/UNSURE | Key B-items still unanswered                     | `unknown_incomplete` | `unknown_incomplete`             |
| YES/UNSURE | Enough answered negatives                        | `not_met`            | `not_met`                        |


**Core** = (B05 elevated **or** B16 irritable) **and** B07 increased energy.  
**Associated** = count of B02/B06/B08/B09/B11/B12/B13 PRESENT (≥3, or ≥4 if irritable-only).  
**Severity** = B20 **or** B21 **or** B22 PRESENT.

---



### 7.2 Decision table (priority order)

Rows are checked **top to bottom**. First match wins.


| #   | If these statuses / states…                                                | → Primary                                       | Clinician engine result                                    |
| --- | -------------------------------------------------------------------------- | ----------------------------------------------- | ---------------------------------------------------------- |
| 1   | Exclusions = `possible_causal` (any SUB/MED/MEDC **YES**)                  | **Causality hold**                              | Primary mood diagnosis held for clinician causality review |
| 2   | Not mania met, **and** psychosis on activation with hypo/mania `candidate` | **Evaluate mania**                              | Hypomania rejected; evaluate mania                         |
| 3   | Mania = `met` (and hypo also `met`)                                        | **Bipolar I** *(stored)* / longitudinal wording | Bipolar I takes longitudinal precedence                    |
| 4   | Mania = `met`                                                              | **Bipolar I**                                   | Bipolar I direction                                        |
| 5   | Hypomania = `met` **and** MDE `symptom_met`                                | **Bipolar II**                                  | Bipolar II direction                                       |
| 6   | Hypomania = `met` **and** MDE not fully met                                | **Longitudinal review**                         | BP-II not established; needs further longitudinal review   |
| 7   | MDE `symptom_met` **and** mania/hypo `unknown_incomplete`                  | **Complete bipolar assessment**                 | Do not finalize MDD; complete bipolar assessment           |
| 8   | MDE `symptom_met`, bipolar both `not_met`, exclusions `unknown`            | **Incomplete assessment**                       | Incomplete assessment; show criteria met/missing           |
| 9   | MDE `symptom_met`, bipolar both `not_met`, exclusions `cleared`            | **MDD**                                         | MDD direction                                              |
| 10  | MDE `subthreshold`, bipolar both `not_met`, exclusions `cleared`           | **Criteria not established**                    | Criteria not established                                   |
| 11  | Any of MDE / bipolar / exclusions still `unknown*`                         | **Incomplete assessment**                       | Incomplete assessment; show criteria met/missing           |
| 12  | Else                                                                       | **None**                                        | No mood episode established                                |


Safety completion labels (**Safety triggered** / **Safety urgent**) are set by the interview path (SR13 / interrupt), not by this mood decision table.

---



### 7.3 Concrete “these answers → this label” examples



#### A → MDD


| Key answers                                          | Why                    |
| ---------------------------------------------------- | ---------------------- |
| D01+D02 PRESENT, ≥3 more domains PRESENT             | ≥5 domains + core      |
| D19=YES, M03≥14 or D20=YES, F07=CLEAR_BUT_MANAGEABLE | Gates pass             |
| B01=NO                                               | Bipolar pole `not_met` |
| SUB01=MED01=MEDC01=NO                                | Exclusions `cleared`   |
| **→ MDD**                                            |                        |




#### B → Bipolar II


| Key answers                                             | Why                |
| ------------------------------------------------------- | ------------------ |
| MDE pattern as in A (`symptom_met`)                     | Depressive episode |
| B01=YES, B05+B07 PRESENT, B03≥4, B04=YES, ≥3 associated | Hypomania `met`    |
| B20/B21/B22 ABSENT                                      | Not mania severity |
| Exclusions not YES                                      |                    |
| **→ Bipolar II**                                        |                    |




#### C → Bipolar I


| Key answers                                          | Why |
| ---------------------------------------------------- | --- |
| Activation core + B03≥7 (or B21) + associated + (B20 | B21 |
| **→ Bipolar I** (outranks hypo / BP-II)              |     |




#### D → Causality hold


| Key answers                                  | Why                          |
| -------------------------------------------- | ---------------------------- |
| Even if MDE/mania would otherwise meet       |                              |
| SUB01 **or** MED01 **or** MEDC01 = YES       | Exclusions `possible_causal` |
| **→ Causality hold** (highest mood priority) |                              |




#### E → Complete bipolar assessment


| Key answers                                             | Why                             |
| ------------------------------------------------------- | ------------------------------- |
| Full MDE `symptom_met`                                  | Depression ready                |
| B01=YES/UNSURE but B03/B05/… still unanswered           | Mania/hypo `unknown_incomplete` |
| **→ Complete bipolar assessment** (do not finalize MDD) |                                 |




#### F → Longitudinal review


| Key answers                                 | Why                      |
| ------------------------------------------- | ------------------------ |
| Hypomania `met`                             | Activation history clear |
| MDE `not_met` / `subthreshold` / incomplete | No current MDE           |
| **→ Longitudinal review**                   |                          |




#### G → Evaluate mania


| Key answers                                                         | Why              |
| ------------------------------------------------------------------- | ---------------- |
| Hypomania-shaped episode **except** B22 (or other severity) PRESENT | Hypo `candidate` |
| Full mania duration/severity not yet `met`                          |                  |
| **→ Evaluate mania**                                                |                  |


---



### 7.4 Routing gates vs diagnosis (do not confuse)


| Gate                  | Changes the **interview path** | Changes the **diagnosis label**                         |
| --------------------- | ------------------------------ | ------------------------------------------------------- |
| D18 PRESENT/UNCERTAIN | Asks SR ladder                 | Indirect (safety badges; D18 also counts as MDE domain) |
| SR03/SR04 PRESENT     | Adds SR05/SR06                 | Safety detail only                                      |
| SR13 ABSENT/UNCERTAIN | Stop → Safety urgent           | Safety urgent (not MDD/BP)                              |
| B01 YES/UNSURE        | Asks bipolar block             | Enables mania/hypo evaluation                           |
| B01 NO                | Skips bipolar block            | Forces mania/hypo `not_met` → allows MDD if MDE met     |
| SUB/MED/MEDC YES      | Still asked (end of route)     | **Causality hold**                                      |


---



## Related docs

- Feature catalog (QID → feature → values): `[MOOD_MVP_FEATURES.md](DEMO_CONVERSATION_SCRIPTS.md)`

