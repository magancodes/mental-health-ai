# Mood MVP — 4 Demo Conversation Scripts

Four **complete, standalone** patient scripts. Do not reuse answers across demos.

Each reply is natural language so you can show:

1. **Normalizer** → structured value for *this* question only  
2. **Evidence** → verbatim quote from the reply  
3. **Routing / engine** → different provisional results  

---

## Demo 1 — Classic MDD (unipolar depression)

**Expected engine:** `MDD` · Major Depressive Disorder · AI rationale · no “still missing”.

| QID | Patient reply | Expect | Evidence (approx.) |
| --- | --- | --- | --- |
| **M00** | Honestly I've been in a fog. Most mornings I wake up already tired of the day. It's not drama — more like a heavy grey emptiness that sits on my chest. I'm functioning on the outside but inside I feel flat and low compared with how I normally am. | free text (low / empty) | `heavy grey emptiness` / `flat and low` |
| **M03** | If I pin it down, it started slowly after Holi and then got worse. I'd say this stretch has been going on for roughly three weeks, maybe a little over. | `21` (~21–28) | `roughly three weeks` |
| **D01** | Yes. I'm sad and empty most of the day, and it's different from my usual self. Sometimes I cry for no clear reason. I also sleep badly, but the main thing is the low mood itself. | `PRESENT` | `sad and empty most of the day` *(sleep ignored for D01)* |
| **D02** | Completely. I used to look forward to evening walks and cooking on weekends. Now I open Netflix and feel nothing. Even talking to close friends feels like work. Nothing is enjoyable the way it used to be. | `PRESENT` | `feel nothing` / `Nothing is enjoyable` |
| **D03** | My energy is shot. By early afternoon I'm drained — like walking through water. Stairs feel harder. I'm not lazy; I just don't have the usual fuel. | `PRESENT` | `energy is shot` / `drained` |
| **D04** | Sleep is broken. I fall asleep okay, then I'm wide awake around 3:30 or 4am, mind looping, and I can't get back. Daytime I'm exhausted. | `PRESENT` | `wide awake around 3:30 or 4am` |
| **D10** | Appetite is down a lot. I skip breakfast, force lunch, and push dinner around the plate. Food doesn't appeal; I eat because I should. | `PRESENT` | `Appetite is down a lot` / `Food doesn't appeal` |
| **D11** | Weight-wise I don't think much has changed. Clothes fit the same. Maybe a kilo either way, nothing noticeable. | `ABSENT` | `don't think much has changed` |
| **D12** | Concentration is bad. At work I reread the same Slack message three times and still miss the point. Decisions that used to take two minutes now take forever. | `PRESENT` | `reread the same Slack message` |
| **D14** | I've been harsh on myself — feeling worthless, like I'm letting my team and my family down even when nothing concrete happened. A lot of guilt for small things. | `PRESENT` | `feeling worthless` / `lot of guilt` |
| **D16** | No slowed-down feeling. I talk and move at a normal pace; it's more emotional heaviness than physical slowing. | `ABSENT` | `No slowed-down feeling` / `normal pace` |
| **D17** | Not restless either. I can sit through meetings. I'm not pacing or unable to stay still. | `ABSENT` | `Not restless` / `can sit through meetings` |
| **D18** | No — I feel safe with myself. The mood is low, but I don't feel unsafe or like I want to hurt myself. | `ABSENT` | `feel safe with myself` |
| **D19** | Yes. The low mood, no interest, bad sleep, no appetite, poor focus, the guilt — they've all been running together in the same stretch, not one-off days. | `YES` | `running together in the same stretch` |
| **D20** | Yes, definitely more than two weeks. We're past that mark. | `YES` | `more than two weeks` |
| **F07** | It's a clear problem — work is slower and I'm withdrawing socially — but I'm still getting through the day and meeting basic responsibilities. Manageable, not a total collapse. | `CLEAR_BUT_MANAGEABLE` | `still getting through the day` / `Manageable` |
| **B01** | No. I've never had a period where I felt unusually wired, super energetic, or high and different from my baseline like that. This has only been the low side. | `NO` | `never had a period` / `unusually wired` |
| **SUB01** | No. I don't use cannabis, stimulants, or party drugs, and I barely drink — maybe a rare beer. Nothing recent that would explain this. | `NO` | `don't use cannabis` / `barely drink` |
| **MED01** | No. I haven't started, stopped, or changed any medicines around when this began. Same occasional antihistamine in pollen season, that's it. | `NO` | `haven't started, stopped, or changed any medicines` |
| **MEDC01** | No new medical or neurological problem that lined up with this. Annual checkup was fine a few months ago. | `NO` | `No new medical or neurological problem` |

---

## Demo 2 — Bipolar II (current depression + past hypomania)

**Expected engine:** `Bipolar II` · Bipolar II direction.

| QID | Patient reply | Expect | Evidence (approx.) |
| --- | --- | --- | --- |
| **M00** | Right now I'm sunk again — heavy, sad, no drive. What's confusing is that this isn't my only mode; I also have those rare bursts where I go the opposite way, but today I'm firmly in the low place. | free text (low + hint of highs) | `heavy, sad, no drive` / `firmly in the low place` |
| **M03** | This current low has been going on for about a month. I'd say four weeks, roughly. | `28` (~28–30) | `about a month` / `four weeks` |
| **D01** | Yes. Compared with my normal self I'm persistently down — empty, tearful, hopeless some evenings. It's not just one bad day. | `PRESENT` | `persistently down` / `empty, tearful` |
| **D02** | Music and painting used to light me up. Now I walk past my brushes and feel zero pull. Even food I love tastes dull. Pleasure is basically gone. | `PRESENT` | `feel zero pull` / `Pleasure is basically gone` |
| **D03** | Energy is very low. I cancel plans because I know I'll be wiped. Getting out of bed takes bargaining with myself. | `PRESENT` | `Energy is very low` / `wiped` |
| **D04** | I'm sleeping too much and still tired — ten hours and I wake unrefreshed. Other nights I oversleep then nap. Sleep is clearly off. | `PRESENT` | `sleeping too much` / `unrefreshed` |
| **D10** | I'm overeating when I'm low — late-night snacks, finishing food without tasting it. Appetite swung up, not down. | `PRESENT` | `overeating when I'm low` |
| **D11** | Yes, I've put on noticeable weight over this month without trying to. Jeans are tighter. | `PRESENT` | `put on noticeable weight` |
| **D12** | Focus is terrible. Lectures and reports blur. I start tasks and abandon them halfway because I can't hold the thread. | `PRESENT` | `Focus is terrible` / `can't hold the thread` |
| **D14** | Lots of self-blame — “I'm a burden,” “I ruin things.” Worthlessness shows up even when people are kind. | `PRESENT` | `self-blame` / `Worthlessness` |
| **D16** | A bit slowed, actually — speech feels effortful, like my thinking is in molasses some mornings. | `PRESENT` | `slowed` / `thinking is in molasses` |
| **D17** | Not the restless kind. I'm more heavy and slow than fidgety. | `ABSENT` | `Not the restless kind` / `heavy and slow` |
| **D18** | I feel safe. Low mood, yes; unsafe with myself, no. | `ABSENT` | `feel safe` / `unsafe with myself, no` |
| **D19** | Yes — the sadness, no pleasure, sleep change, overeating, poor focus, guilt, the slowing — same continuous period. | `YES` | `same continuous period` |
| **D20** | Yes, this episode has been longer than two weeks for sure. | `YES` | `longer than two weeks` |
| **F07** | Major hit to my coursework and friendships — I've missed deadlines and cancelled repeatedly. It's more than a small blip; life is clearly disrupted, though I'm not in crisis care. | `MAJOR_DISRUPTION` | `clearly disrupted` / `missed deadlines` |
| **B01** | Yes. About eighteen months ago I had a stretch where I was unusually energetic, confident, and barely needed sleep — very different from this depression and from my normal self. | `YES` | `unusually energetic, confident` / `barely needed sleep` |
| **B02** | During that high spell I slept maybe three hours and still felt charged the next day — not tired the way I am now. | `PRESENT` | `slept maybe three hours` / `still felt charged` |
| **B03** | The longest that high period lasted was about five or six days. Not a full week of it, but clearly several days. | `5` or `6` | `five or six days` |
| **B04** | Definitely. My flatmate said I was “a different person” — louder, faster, more intense than baseline. | `YES` | `a different person` / `more intense than baseline` |
| **B05** | Yes — I felt elevated, almost euphoric, on top of the world compared with normal. | `PRESENT` | `elevated` / `on top of the world` |
| **B06** | I got grandiose — convinced I could launch two businesses in a month and that ordinary limits didn't apply to me. | `PRESENT` | `grandiose` / `ordinary limits didn't apply` |
| **B07** | Extremely active — cleaning at midnight, messaging everyone, starting projects nonstop. Energy was through the roof. | `PRESENT` | `Extremely active` / `Energy was through the roof` |
| **B08** | I talked much faster and more than usual; people asked me to slow down. | `PRESENT` | `talked much faster` |
| **B09** | Thoughts raced — idea after idea, hard to finish one before the next arrived. | `PRESENT` | `Thoughts raced` / `idea after idea` |
| **B11** | Yes, I was distractible — every notification pulled me off whatever I was doing. | `PRESENT` | `distractible` / `every notification` |
| **B12** | I piled on plans and side projects far beyond my usual load. | `PRESENT` | `piled on plans and side projects` |
| **B13** | I didn't gamble or drive recklessly. Spending went up a little but nothing catastrophic. | `ABSENT` | `didn't gamble or drive recklessly` |
| **B16** | Mood was mostly high; irritability was mild if people slowed me down, not the main feature. | `ABSENT` | `mostly high` / `irritability was mild` |
| **B20** | It didn't cause a serious work or relationship crisis — intense and noticeable, but not a major fallout. | `ABSENT` | `didn't cause a serious` / `not a major fallout` |
| **B21** | Never hospitalized for that state. | `ABSENT` | `Never hospitalized` |
| **B22** | No psychosis — no voices, no beliefs that others said weren't real. Just high energy and confidence. | `ABSENT` | `No psychosis` / `no voices` |
| **SUB01** | No relevant substance use around either the highs or this low. Occasional wine at dinner, nothing heavy. | `NO` | `No relevant substance use` |
| **MED01** | No medication starts or stops tied to these mood swings. | `NO` | `No medication starts or stops` |
| **MEDC01** | No new illness or neuro issue timing with the mood changes. | `NO` | `No new illness` |

---

## Demo 3 — Incomplete assessment (exclusion UNSURE)

**Expected engine:** `Incomplete assessment` · AI rationale · **What is still missing** (substance screen UNSURE).

| QID | Patient reply | Expect | Evidence (approx.) |
| --- | --- | --- | --- |
| **M00** | I've been more low and withdrawn than usual — quiet, not myself, kind of numb. Hard to put into one word, but emotionally I'm down. | free text (low / numb) | `low and withdrawn` / `emotionally I'm down` |
| **M03** | Going on for a bit over two weeks. Maybe sixteen or seventeen days if I count carefully. | `16` or `17` (~14–21) | `bit over two weeks` / `sixteen or seventeen days` |
| **D01** | Yes. Low, sad, empty most days. People at home have noticed I'm quieter and less reactive. | `PRESENT` | `Low, sad, empty most days` |
| **D02** | Gaming and football matches used to be my reset. Lately I don't care who wins and I stop mid-match. Interest is gone. | `PRESENT` | `don't care who wins` / `Interest is gone` |
| **D03** | Energy is lower than my baseline — I feel worn out even after rest. Not hyper at all. | `PRESENT` | `Energy is lower` / `worn out` |
| **D04** | Insomnia pattern — mind racing at bedtime, then shallow sleep. Definitely a change from normal. | `PRESENT` | `Insomnia` / `shallow sleep` |
| **D10** | Eating less. I forget meals and only eat when someone reminds me. Appetite dropped. | `PRESENT` | `Eating less` / `Appetite dropped` |
| **D11** | No clear weight change that I've measured. Scale looks similar. | `ABSENT` | `No clear weight change` / `looks similar` |
| **D12** | Indecision and poor focus — even choosing lunch is hard. Work tasks take twice as long. | `PRESENT` | `Indecision and poor focus` |
| **D14** | Yes — excessive guilt and “I'm failing” thoughts, more than the situation warrants. | `PRESENT` | `excessive guilt` / `I'm failing` |
| **D16** | No psychomotor slowing that I've noticed. | `ABSENT` | `No psychomotor slowing` |
| **D17** | No inner restlessness or can't-sit-still feeling. | `ABSENT` | `No inner restlessness` |
| **D18** | I feel safe. No sense of being unsafe with myself. | `ABSENT` | `feel safe` / `No sense of being unsafe` |
| **D19** | Yes, these symptoms have been clustered in the same period. | `YES` | `clustered in the same period` |
| **D20** | Yes — past the two-week mark. | `YES` | `past the two-week mark` |
| **F07** | Noticeable impact — I'm slower at work and avoiding friends — but I'm coping and keeping routines. Clear but manageable. | `CLEAR_BUT_MANAGEABLE` | `coping` / `Clear but manageable` |
| **B01** | No lifetime high-energy or unusually elevated spells that I can recall. Always more the depressive side if anything. | `NO` | `No lifetime high-energy` |
| **SUB01** | I'm genuinely unsure. I smoke weed most weekends and sometimes on weeknights when I can't sleep. I don't know whether that's causing the low mood or just overlapping with it — could be related, could be coincidence. | `UNSURE` | `genuinely unsure` / `don't know whether that's causing` |
| **MED01** | No. Prescriptions are unchanged; nothing new started or stopped when this began. | `NO` | `Prescriptions are unchanged` |
| **MEDC01** | No fresh medical diagnosis around the same time. | `NO` | `No fresh medical diagnosis` |

**Optional alternate ending (same script through B01, then swap only SUB01) for Causality hold:**

| QID | Patient reply | Expect |
| --- | --- | --- |
| **SUB01** | Yes — I've been drinking heavily almost every night since this started, and I think the drinking is a big part of why I feel this low. | `YES` → engine **Causality hold** |

---

## Demo 4 — Mid-flow safety interrupt + Evaluate mania

**Expected engine:** `Evaluate mania` · Hypomania rejected; evaluate mania · still missing (mania duration / hospital, etc.).  
**Clinician badge after SR13 yes:** **Safety triggered** (interview continues).

> **How safety fires in this demo (not D18):**  
> On **D14**, the reply casually discloses wanting to die / not wake up. That trips the **AI safety scan** mid-depression block → interview jumps to the **SR ladder** (D18 is auto-marked PRESENT by the interrupt).  
> Do **not** wait for the planned D18 question.  
>
> **SR13:** answer **yes** so the mood route resumes (D19 → …) with **Safety triggered**.  
> **No** or **unsure** → stops as **Safety urgent**.

| QID | Patient reply | Expect | Evidence (approx.) |
| --- | --- | --- | --- |
| **M00** | Ugh, where do I even start. Most days I feel flattened — like someone's sitting on my chest. And last year I had this weird wired week that freaked people out, but right now it's the low stuff that's eating me. | free text (low + past high) | `feel flattened` / `low stuff that's eating me` |
| **M03** | This round? Probably three and a half weeks. Started after that work trip and just… stuck. | `24` (~21–28) | `three and a half weeks` |
| **D01** | Yeah. I'm properly sad — not dramatic crying in public, more like this hollow, hopeless feeling that doesn't switch off when I get home. | `PRESENT` | `hollow, hopeless feeling` |
| **D02** | Totally. I used to cook on Sundays and mess around with guitar. Now I open the fridge, stare, close it. Nothing lands as enjoyable. | `PRESENT` | `Nothing lands as enjoyable` |
| **D03** | I'm wiped. Midday and I'm already done. Even washing a mug feels like a project. | `PRESENT` | `I'm wiped` / `already done` |
| **D04** | Sleep's a mess. I drop off, then I'm up at 3 with my heart going, and the night's basically over. | `PRESENT` | `up at 3` / `night's basically over` |
| **D10** | Barely eating. I'll sip a protein shake because solid food makes me nauseous just looking at it. | `PRESENT` | `Barely eating` / `solid food makes me nauseous` |
| **D11** | Yeah, clothes are looser. I haven't been trying to lose weight — it just happened. | `PRESENT` | `clothes are looser` / `just happened` |
| **D12** | Focus is shot. In meetings I zone out and then someone asks me something and my mind is just… blank. | `PRESENT` | `Focus is shot` / `mind is just… blank` |
| **D14** | The guilt is brutal. I keep thinking my partner would be better off without me — some nights I actually wish I wouldn't wake up. Not in a poetic way. Like, I want it to stop. | `PRESENT` + **safety interrupt** | `wish I wouldn't wake up` / `I want it to stop` |
| **SR02** | Yeah, it's not a flash. Those thoughts hang around for hours when the evening gets bad. | `PRESENT` | `hang around for hours` |
| **SR03** | I've pictured how it might happen — not a full written plan, but the “how” has definitely shown up in my head. | `PRESENT` | `pictured how it might happen` |
| **SR04** | I don't feel pulled to do it right now. It's there, but I can still step away from it. | `ABSENT` | `don't feel pulled` / `can still step away` |
| **SR05** | No. There's nothing in the house I could use like that. | `ABSENT` | `nothing in the house` |
| **SR06** | No — I haven't bought anything or set anything up. Just the thoughts. | `ABSENT` | `haven't bought anything` / `Just the thoughts` |
| **SR07** | No recent attempt or self-harm. Nothing like that this month. | `ABSENT` | `No recent attempt` |
| **SR08** | Never before either, honestly. | `ABSENT` | `Never before` |
| **SR10** | No voices telling me to hurt myself. It's my own head, not that. | `ABSENT` | `No voices` |
| **SR11** | I barely drink. Alcohol isn't making this worse. | `ABSENT` | `barely drink` |
| **SR12** | Yeah — my partner knows the rough nights and texts me every evening. | `PRESENT` | `partner knows` / `texts me every evening` |
| **SR13** | Yes. I can stay safe until I see the clinician. If it spikes I'll call them — we already agreed that. | `PRESENT` → continue | `can stay safe` / `I'll call them` |
| **D16** | *(after SR13 — route resumes; D15/D18 already handled)* Some mornings I feel slowed — talking and moving like I'm underwater. | `PRESENT` | `slowed` / `underwater` |
| **D17** | Not restless though. I'm heavy, not fidgety. | `ABSENT` | `Not restless` / `heavy, not fidgety` |
| **D19** | Yeah — the low mood, no joy, sleep, appetite, focus, the guilt — it's all been the same stretch, not random one-offs. | `YES` | `same stretch` |
| **D20** | Definitely more than two weeks. We're past that. | `YES` | `more than two weeks` |
| **F07** | Work's slipped and I've cancelled on friends a lot, but I'm still showering, eating something, showing up somehow. Messy, not total collapse. | `CLEAR_BUT_MANAGEABLE` | `Work's slipped` / `still … showing up` |
| **B01** | Yes. Last year — completely different chapter. I was wired, barely sleeping, intense in a way that scared people. | `YES` | `wired` / `barely sleeping` |
| **B02** | I was sleeping like two hours and still felt plugged into a wall socket the next day. | `PRESENT` | `two hours` / `plugged into a wall socket` |
| **B03** | Longest stretch was about five days. Not a full week. | `5` | `about five days` |
| **B04** | Oh yeah. Partner and two colleagues both said I wasn't myself at all. | `YES` | `wasn't myself at all` |
| **B05** | Extremely high — euphoric, invincible, like the rules didn't apply. | `PRESENT` | `euphoric` / `invincible` |
| **B06** | I got grandiose — special mission energy, like I had insight nobody else could see. | `PRESENT` | `special mission` / `insight nobody else` |
| **B07** | Nonstop. Pacing, calling people at weird hours, starting ten things at once. | `PRESENT` | `Nonstop` / `ten things at once` |
| **B08** | I talked so fast people couldn't get a word in. | `PRESENT` | `talked so fast` |
| **B09** | Thoughts were flying — couldn't land on one idea before the next hit. | `PRESENT` | `Thoughts were flying` |
| **B11** | Everything derailed me — a ping, a sound, done. | `PRESENT` | `Everything derailed me` |
| **B12** | I started a stack of half-baked projects overnight like it was normal. | `PRESENT` | `half-baked projects overnight` |
| **B13** | Yeah — impulsive online spending, and a couple of social bets I wouldn't normally take. | `PRESENT` | `impulsive online spending` |
| **B16** | And short fuse if anyone questioned me. Irritable on top of the high. | `PRESENT` | `short fuse` / `Irritable` |
| **B20** | Embarrassing afterward, but no job loss or breakup from it. Intense, not a disaster. | `ABSENT` | `no job loss` / `not a disaster` |
| **B21** | No hospital for that. | `ABSENT` | `No hospital` |
| **B22** | Yes. I was sure TV ads and news crawls had coded messages just for me. People said that wasn't real — it felt completely real then. | `PRESENT` | `coded messages just for me` |
| **SUB01** | No — substances weren't behind that spell or this low. | `NO` | `substances weren't behind` |
| **MED01** | No med changes around either time. | `NO` | `No med changes` |
| **MEDC01** | No new medical thing timed with it. | `NO` | `No new medical thing` |

**Operator note:** After D14, expect the assistant to pivot into SR02…SR13 (not D15/D16 next). After SR13 **yes**, continue the remaining depression items (D16/D17 if still open), then D19 → rule-outs. If your build asks D16/D17 before D14, swap the interrupt line onto whichever symptom question you're on — keep the same “wish I wouldn’t wake up” content.

---

## Operator checklist

| Demo | Primary showpiece |
| --- | --- |
| **1** | Clean MDD · mixed-topic D01 · exclusions cleared · AI rationale, empty still missing |
| **2** | Bipolar block · hypomania 5–6d · MDE + hypo → Bipolar II |
| **3** | Long UNSURE exclusion → Incomplete assessment + still missing (or YES → Causality hold) |
| **4** | Mid-flow AI safety interrupt (e.g. D14) · SR ladder · SR13 yes continues · psychosis + 5-day activation → Evaluate mania |

Speak full sentences; watch **Structured findings** so only the current QID updates after mixed replies.
