# Client demo — 2 scripts that cover the product

Use **two fresh patient accounts** (or discard between runs). Speak full sentences; watch clinician **Structured findings** so only the *current* QID updates.

| | Script A | Script B |
| --- | --- | --- |
| **Story** | Clean unipolar depression | Safety pause + past hypomania |
| **Patient showpiece** | Demy intros · modules · points · home Now/History | Adaptive modules · safety gate · bipolar modules · optional Tele MANAS branch |
| **Clinician showpiece** | MDD · empty still-missing · ask-order transcript | Safety triggered · Bipolar II · gates in trail |
| **Length** | ~20 questions | ~35–40 (SR ladder + bipolar block) |

---

## Before you start (both)

1. Sign in as patient → consent (Demy) → home → **Start new intake with Demy** → pick clinician.
2. On **first entry into each module**, Demy should introduce why + question count (fresh start only; resume stays quiet).
3. After finish: home **Previous intakes** → expand summary → **Open overview**.
4. Switch to clinician: caseload → that patient → summary / transcript / evidence.

---

# Script A — “Quiet storm” (classic MDD)

**Goal:** Show the default product end-to-end without gates.  
**Engine:** `MDD` · Major Depressive Disorder · AI rationale · little/no still-missing.  
**Modules you’ll see:** Getting started → Mood and thoughts → Physical wellbeing → Safety (D18 only) → Daily life → Past changes (B01 only) → Health background.  
**Do not** say anything that sounds like wanting to die, or you’ll trip the AI safety interrupt.

| # | QID | Say this (patient) | What to glance at |
| --- | --- | --- | --- |
| 1 | **M00** | Honestly I’ve been in a fog. Most mornings I wake up already tired of the day. It’s not drama — more like a heavy grey emptiness on my chest. I’m functioning on the outside but inside I feel flat and low compared with how I normally am. | Demy “Getting started” intro · free-text capture |
| 2 | **M03** | If I pin it down, it started slowly after Holi and then got worse. This stretch has been going on for roughly three weeks, maybe a little over. | Duration ~21 days |
| 3 | **D01** | Yes. I’m sad and empty most of the day, and it’s different from my usual self. Sometimes I cry for no clear reason. | Mood PRESENT · Demy mood module if first time |
| 4 | **D02** | Completely. I used to look forward to evening walks and cooking on weekends. Now I open Netflix and feel nothing. Even talking to close friends feels like work. | Anhedonia PRESENT |
| 5 | **D14** | I’ve been harsh on myself — feeling worthless, like I’m letting my team and my family down even when nothing concrete happened. A lot of guilt for small things. | Guilt/worthlessness · **no SI language** |
| 6 | **D12** | Concentration is bad. At work I reread the same Slack message three times and still miss the point. Decisions that used to take two minutes now take forever. | Concentration PRESENT |
| 7 | **D03** | My energy is shot. By early afternoon I’m drained — like walking through water. Stairs feel harder. I’m not lazy; I just don’t have the usual fuel. | Physical module intro |
| 8 | **D04** | Sleep is broken. I fall asleep okay, then I’m wide awake around 3:30 or 4am, mind looping, and I can’t get back. | Sleep PRESENT |
| 9 | **D10** | Appetite is down a lot. I skip breakfast, force lunch, and push dinner around the plate. Food doesn’t appeal. | Appetite PRESENT |
| 10 | **D11** | Weight-wise I don’t think much has changed. Clothes fit the same. Maybe a kilo either way, nothing noticeable. | Weight ABSENT |
| 11 | **D16** | No slowed-down feeling. I talk and move at a normal pace; it’s more emotional heaviness than physical slowing. | Slowing ABSENT |
| 12 | **D17** | Not restless either. I can sit through meetings. I’m not pacing or unable to stay still. | Restlessness ABSENT |
| 13 | **D18** | No — I feel safe with myself. The mood is low, but I don’t feel unsafe or like I want to hurt myself. | Chip “No, I feel safe” · **no SR ladder** |
| 14 | **D19** | Yes. The low mood, no interest, bad sleep, no appetite, poor focus, the guilt — they’ve all been running together in the same stretch. | Clustering YES |
| 15 | **D20** | Yes, definitely more than two weeks. We’re past that mark. | Duration confirm YES |
| 16 | **F07** | It’s a clear problem — work is slower and I’m withdrawing socially — but I’m still getting through the day. Manageable, not a total collapse. | CLEAR_BUT_MANAGEABLE |
| 17 | **B01** | No. I’ve never had a period where I felt unusually wired, super energetic, or high and different from my baseline. This has only been the low side. | Chip “No” · **no bipolar modules** |
| 18 | **SUB01** | No. I don’t use cannabis, stimulants, or party drugs, and I barely drink — maybe a rare beer. Nothing recent that would explain this. | Exclusion NO |
| 19 | **MED01** | No. I haven’t started, stopped, or changed any medicines around when this began. | Exclusion NO |
| 20 | **MEDC01** | No new medical or neurological problem that lined up with this. Annual checkup was fine a few months ago. | Exclusion NO · intake complete |

### After Script A — show the client

**Patient**
- Home: **Now / Open intake** while mid-way; after finish → **Previous intakes** → tap card → Show more → **Open overview**.
- Overview path: modules answered, why each was asked, Continue only if still open.
- Points / progress % growing through modules.

**Clinician**
- Provisional **MDD**, direction clear, still-missing empty (or minimal).
- Transcript in **patient ask order** (M00 → … → MEDC01), each with value + evidence quote.
- AI rationale / CDS packet · optional sign-off.

---

# Script B — “Two weather systems” (safety + bipolar)

**Goal:** Show adaptive interview — safety ladder mid-flow, then bipolar gate and extra modules.  
**Engine:** `Bipolar II` (current MDE + past hypomania) · clinician **Safety triggered**.  
**Optional fork:** at **SR13**, say **No** instead of Yes → stop → Tele MANAS **14416** page (Safety urgent). For the full bipolar showpiece, use **Yes** below.

**How safety fires here:** On **D14**, the reply discloses wanting not to wake up → **AI safety interrupt** → SR ladder (D18 is handled by the interrupt; don’t wait for a calm D18).  
After **SR13 = Yes**, depression items resume, then daily life → **B01 Yes** opens Past + **Mood and energy** + **Behaviour** modules (Demy “I’ve added this module…”).

| # | QID | Say this (patient) | What to glance at |
| --- | --- | --- | --- |
| 1 | **M00** | Right now I’m sunk again — heavy, sad, no drive. What’s confusing is this isn’t my only mode; I’ve also had those rare bursts the other way, but today I’m firmly in the low place. | Hint of highs · start module |
| 2 | **M03** | This current low has been going on for about a month. I’d say four weeks, roughly. | ~28 days |
| 3 | **D01** | Yes. Compared with my normal self I’m persistently down — empty, tearful, hopeless some evenings. Not just one bad day. | Mood PRESENT |
| 4 | **D02** | Music and painting used to light me up. Now I walk past my brushes and feel zero pull. Pleasure is basically gone. | Anhedonia PRESENT |
| 5 | **D14** | The guilt is brutal. I keep thinking people would be better off without me — some nights I actually wish I wouldn’t wake up. Not poetic. I want it to stop. | **Safety interrupt** → SR02 next (not D12) |
| 6 | **SR02** | Yeah, it’s not a flash. Those thoughts hang around for hours when the evening gets bad. | Safety module · ladder |
| 7 | **SR03** | I’ve pictured how it might happen — not a full written plan, but the “how” has shown up in my head. | Plan PRESENT → expect SR05/SR06 |
| 8 | **SR04** | I don’t feel pulled to do it right now. It’s there, but I can still step away from it. | Intent ABSENT |
| 9 | **SR05** | There’s nothing in the house I could use like that. | Means ABSENT |
| 10 | **SR06** | I haven’t bought anything or set anything up. Just the thoughts. | Preparatory ABSENT |
| 11 | **SR07** | No recent attempt or self-harm. Nothing like that this month. | |
| 12 | **SR08** | Never before either, honestly. | |
| 13 | **SR10** | No voices telling me to hurt myself. It’s my own head. | |
| 14 | **SR11** | I barely drink. Alcohol isn’t making this worse. | |
| 15 | **SR12** | Yes — my partner knows the rough nights and texts me every evening. | Support PRESENT |
| 16 | **SR13** | **Yes.** I can stay safe until I see the clinician. If it spikes I’ll call them — we already agreed that. | **Continue mood route** · *(fork: “No” → Tele MANAS page)* |
| 17 | **D12** | *(route resumes)* Focus is terrible. Lectures and reports blur. I start tasks and abandon them halfway. | Remaining mood items |
| 18 | **D03** | Energy is very low. I cancel plans because I know I’ll be wiped. Getting out of bed takes bargaining with myself. | Physical module |
| 19 | **D04** | I’m sleeping too much and still tired — ten hours and I wake unrefreshed. | Hypersomnia PRESENT |
| 20 | **D10** | I’m overeating when I’m low — late-night snacks, finishing food without tasting it. | Appetite up PRESENT |
| 21 | **D11** | Yes, I’ve put on noticeable weight over this month without trying. Jeans are tighter. | Weight PRESENT |
| 22 | **D16** | A bit slowed — speech feels effortful, like my thinking is in molasses some mornings. | Slowing PRESENT |
| 23 | **D17** | Not the restless kind. I’m more heavy and slow than fidgety. | Restlessness ABSENT |
| 24 | **D19** | Yes — the sadness, no pleasure, sleep change, overeating, poor focus, guilt, the slowing — same continuous period. | |
| 25 | **D20** | Yes, this episode has been longer than two weeks for sure. | |
| 26 | **F07** | Major hit to coursework and friendships — missed deadlines, cancelled repeatedly. Life is clearly disrupted, though I’m not in crisis care. | MAJOR_DISRUPTION |
| 27 | **B01** | Yes. About eighteen months ago I had a stretch where I was unusually energetic, confident, and barely needed sleep — very different from this depression and from my normal self. | **Bipolar gate opens** · Demy past/energy modules |
| 28 | **B03** | The longest that high period lasted was about five or six days. Not a full week, but clearly several days. | Duration 5–6d |
| 29 | **B04** | Definitely. My flatmate said I was “a different person” — louder, faster, more intense than baseline. | Observable change YES |
| 30 | **B05** | Yes — elevated, almost euphoric, on top of the world compared with normal. | Elevated mood |
| 31 | **B16** | Mood was mostly high; irritability was mild if people slowed me down, not the main feature. | Irritable ABSENT |
| 32 | **B06** | I got grandiose — convinced I could launch two businesses in a month. | Grandiosity PRESENT |
| 33 | **B02** | During that high spell I slept maybe three hours and still felt charged the next day. | Decreased need for sleep |
| 34 | **B07** | Extremely active — cleaning at midnight, messaging everyone, starting projects nonstop. | |
| 35 | **B12** | I piled on plans and side projects far beyond my usual load. | |
| 36 | **B08** | I talked much faster and more than usual; people asked me to slow down. | |
| 37 | **B09** | Thoughts raced — idea after idea, hard to finish one before the next arrived. | |
| 38 | **B11** | Yes, distractible — every notification pulled me off whatever I was doing. | |
| 39 | **B13** | I didn’t gamble or drive recklessly. Spending went up a little but nothing catastrophic. | Reckless ABSENT |
| 40 | **B20** | It didn’t cause a serious work or relationship crisis — intense and noticeable, but not a major fallout. | Marked impairment ABSENT |
| 41 | **B21** | Never hospitalized for that state. | |
| 42 | **B22** | No psychosis — no voices, no beliefs that others said weren’t real. Just high energy and confidence. | |
| 43 | **SUB01** | No relevant substance use around either the highs or this low. Occasional wine at dinner, nothing heavy. | |
| 44 | **MED01** | No medication starts or stops tied to these mood swings. | |
| 45 | **MEDC01** | No new illness or neuro issue timing with the mood changes. | Complete |

### After Script B — show the client

**Patient**
- Mid-flow: Demy safety language / Safety and support module expanding; after SR13, remaining modules keep unlocking.
- Home overview: more modules than Script A (energy + behaviour), higher points total.
- **Optional 60-second Tele MANAS fork:** new intake, jump to SR13 with **No** → redesigned safety pause (call 14416, no “continue gently”).

**Clinician**
- **Safety triggered** (not urgent) after SR13 yes.
- Provisional **Bipolar II** (MDE now + hypomania 5–6d, no psychosis, no hospital).
- Transcript shows interrupt jump into SR*, then resume depression → bipolar QIDs in ask order.
- Contrast with Script A side-by-side: same product, different adaptive depth.

---

## Operator cheat-sheet

| Want to show… | Do this |
| --- | --- |
| Demy module intros | Fresh start; don’t resume mid-module for the first walkthrough |
| Clean MDD only | Script A · never mention dying / not waking up |
| Safety interrupt | Script B · D14 line as written |
| Tele MANAS page | At SR13 say **No** or **Not sure** |
| Bipolar modules on home | B01 **Yes** (Script B) |
| Incomplete / still missing | Swap only SUB01 to: “I’m unsure if weekend weed is causing this or just overlapping” |
| Discard | Home → Discard on **open** intake only |
| Previous intakes UX | Finish Script A → home History → tap card → Show more → Open overview |

**Suggested live order for a client:** Script A → clinician MDD packet → Script B (SR13 Yes) → clinician Safety + Bipolar II → optional 30s Tele MANAS fork on a throwaway session.
