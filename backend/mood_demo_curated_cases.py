"""Patient histories for an untouched first clinician review; no clinician submissions."""
from copy import deepcopy
from build_feature_demo import build

SPECIFIERS=('Anxious distress','Mixed features','Psychotic features','Rapid cycling','Melancholic features',
    'Atypical features','Catatonia','Seasonal pattern','Peripartum onset','Remission')


def curated_data():
    data=build(publish_seed=False)
    seeds={s['title']:s for s in data['scenarios']}
    cases=[]

    def case(source, *, title=None, tags=(), inputs=None, story=None, pathways=None):
        s=deepcopy(seeds[source])
        if inputs:s['inputs'].update(deepcopy(inputs))
        if pathways is None:
            pathways=[{'Bipolar I':'BP1','Bipolar II':'BP2'}.get(t,t) for t in tags if t in {'MDD','PDD','Bipolar I','Bipolar II'}]
            if source.startswith('PMDD'):pathways=['PMDD']+(['MDD'] if source.startswith('PMDD · MDD ') else ['BP2'] if source.startswith('PMDD · Bipolar II ') else [])
            if source.startswith('Adjustment'):pathways=['Adjustment']
            if not pathways:pathways=['MDD'] if source.startswith('MDD') else ['PDD'] if source.startswith('PDD') else ['BP2']
            if 'Safety' in tags or 'safety interrupts' in source:pathways=['Safety',*pathways]
        s.update(title=title or source,tags=list(tags),focus=list(tags),pathways=list(dict.fromkeys(pathways)),
            group=' / '.join(pathways),related_group=next((t for t in tags if t in SPECIFIERS),pathways[0]),
            actions=[],after=None,checks=[],expected_primary=None,first_review_only=True)
        s['responses']=s['inputs'].get('__responses',{})
        if story:s['story']=story
        s.pop('assessment_overrides',None)
        cases.append(s)

    for source,tags in [
        ('MDD · current single episode',('MDD','Current episode')),('MDD · historical episode',('MDD','Historical episode')),
        ('MDD · recurrent',('MDD','Recurrence')),('MDD · distress only',('MDD','Attributed impact')),
        ('MDD · core uncertain',('MDD','Uncertainty')),('Clear Bipolar II',('Bipolar II','Depression')),
        ('Current hypomania',('Bipolar II','Hypomania')),('BP I · current mania',('Bipolar I','Mania')),
        ('BP I · both periods current',('Bipolar I','Episode priority')),('Both ended: clear chronology',('Bipolar II','Chronology'))]:case(source,tags=tags)
    negative_screens={
        **{f'A0{i}_{scope}':'ABSENT' for scope in ('DEP','ACT') for i in range(1,6)},
        'MX01_DEP':'NO','MX01_ACT':'NO','P01':'ABSENT','P06':'ABSENT','B22':'ABSENT',
        'RC01':'FEWER_THAN_FOUR',
        **dict.fromkeys(('MEL01','MEL02','MEL03','AT01','AT04','AT05'),'NO'),
        **dict.fromkeys(('CAT01','CAT02','CAT03'),'ABSENT'),
        'SEA01':'NO','PP01':'NO',
    }
    for source,target in [('MDD · current single episode','MDD'),('Clear Bipolar II','Bipolar II')]:
        case(source,title=f'{target} · optional screens answered negatively',tags=(target,'Negative screens'),inputs=negative_screens,
            story='Optional assessments stay enabled under the normal intake configuration. The patient answers applicable optional screens negatively. The current depressive episode remains present; clinician-only determinations retain the engine’s first-review status.')

    for source,target,suffix in [('MDD · current single episode','MDD','DEP'),('BP I · current mania','Bipolar I','ACT'),('Clear Bipolar II','Bipolar II','DEP')]:
        case(source,title=f'Anxious distress · {target}',tags=('Anxious distress',target),inputs={f'A01_{suffix}':'PRESENT',f'A02_{suffix}':'PRESENT'},
            story='Two qualifying anxious-distress symptoms are reported on most days of the identified episode. The clinician sees the engine assessment without a saved review.')
    case('PDD · pure dysthymic candidate',title='Anxious distress · PDD chronic presentation',tags=('Anxious distress','PDD'),inputs={'__chronic_anxiety':{'A01_DEP':'PRESENT','A02_DEP':'PRESENT'}})
    for source,target,suffix,symptoms in [('MDD · current single episode','MDD','DEP',('B05','B06','B08')),
        ('BP I · current mania','Bipolar I','ACT',('D01','D02','D03')),('Current hypomania','Bipolar II','ACT',('D01','D02','D03')),
        ('PDD · persistent full MDE','PDD','DEP',('B05','B06','B08'))]:
        vals={f'MX01_{suffix}':'YES',f'MX03_{suffix}':'YES',**{f'MX_{q}_{suffix}':'PRESENT' for q in symptoms}}
        if target in {'MDD','PDD'}:vals['MX02_DEP']='NO'
        case(source,title=f'Mixed features · {target}',tags=('Mixed features',target),inputs=vals,
            story='Three eligible opposite-pole symptoms overlap the relevant episode. The engine retains independent activation history and the period relationship; no clinician determination is supplied.')
    for source,target,manic in [('MDD · current single episode','MDD',False),('BP I · current mania','Bipolar I',True),('Clear Bipolar II','Bipolar II',False),('PDD · persistent full MDE','PDD',False)]:
        case(source,title=f'Psychotic features · {target} screening evidence',tags=('Psychotic features',target),
            inputs={'P01':'PRESENT','P02':'YES','P03':'NO','P06':'ABSENT' if manic else 'PRESENT',**({'B22':'PRESENT'} if manic else {})},
            story='The patient reports psychotic experiences during the assessed episode. Competing explanations, detailed phenomenology and mood congruence await clinician assessment.')
    for source,target in [('BP I · current mania','Bipolar I'),('Clear Bipolar II','Bipolar II')]:
        case(source,title=f'Rapid cycling · {target} reported episode history',tags=('Rapid cycling',target),
            inputs={'RC01':'FOUR_OR_MORE','E06':'Depression in January, activation in March, depression in June and activation in September 2026.'},
            story='A reported four-period timeline is available. Episode qualification, separation and the rapid-cycling conclusion remain unverified on first review.')
    case('Clear Bipolar II',title='Rapid cycling · uncertain period details',tags=('Rapid cycling','Bipolar II','Uncertainty'),inputs={'RC01':'FOUR_OR_MORE','E06':'I remember four mood changes, but cannot identify their duration or separation.'})
    for source,target in [('MDD · current single episode','MDD'),('PDD · persistent full MDE','PDD')]:
        case(source,title=f'Melancholic features · {target} screening evidence',tags=('Melancholic features',target),inputs={'MEL01':'YES','MEL02':'NO','MEL03':'YES'},
            story='Patient answers identify possible melancholic features. The qualifying feature count and most-severe-phase criteria have not been completed by a clinician.')
    case('MDD · current single episode',title='Melancholic features · negative core screens',tags=('Melancholic features','MDD','Negative screen'))
    for source,target in [('MDD · increased sleep and appetite','MDD'),('PDD · pure dysthymic candidate','PDD')]:
        case(source,title=f'Atypical features · {target} screening evidence',tags=('Atypical features',target),inputs={'MEL01':'NO','AT01':'YES','AT04':'YES'},
            story='Patient evidence includes preserved mood reactivity and heavy-limb experiences. Frequency, qualifying criteria and same-period exclusions remain clinical review tasks.')
    case('MDD · current single episode',title='Melancholic and atypical features · overlapping screening evidence',tags=('Atypical features','Melancholic features','MDD'),inputs={'MEL01':'YES','MEL02':'NO','MEL03':'YES','AT04':'YES'},
        story='The patient reports potentially overlapping features. No clinician has established either specifier or resolved their same-period exclusion.')
    case('MDD · current single episode',title='Catatonia · current immobility and mutism concerns',tags=('Catatonia','MDD'),inputs={'CAT01':'CURRENT','CAT02':'CURRENT','CAT03':'ABSENT','CAT04':'MOOD_LINKED'},
        story='Current immobility and mutism concerns are visible on first review. Screening answers do not supply a clinical sign count or a completed dedicated assessment.')
    case('MDD · historical episode',title='Catatonia · historical concern',tags=('Catatonia','MDD'),inputs={'CAT01':'HISTORICAL','CAT04':'MOOD_LINKED'})
    for source,target in [('MDD · recurrent','MDD'),('BP I · current mania','Bipolar I'),('Clear Bipolar II','Bipolar II')]:
        case(source,title=f'Seasonal pattern · {target} reported history',tags=('Seasonal pattern',target),
            inputs={'SEA01':'YES','SEA02':'YES','SEA03':'YES','SEA04':'I remember low or activated periods starting in winter and recovering in spring over several years.'},
            story='A recurring seasonal relationship is reported by the patient. Qualified episodes, recovery, longitudinal criteria and competing explanations await clinician verification.')
    for source,target,phase,text in [('MDD · current single episode','MDD','POSTPARTUM','3 weeks after delivery'),('BP I · current mania','Bipolar I','PREGNANCY','second trimester'),('Current hypomania','Bipolar II','POSTPARTUM','4 weeks after delivery')]:
        case(source,title=f'Peripartum onset · {target} reported timing',tags=('Peripartum onset',target),inputs={'PP01':'YES','PP02':phase,'PP03':text},
            story='The reported onset timing is available to the clinician. The engine does not replace verification of episode identity, first onset and timing with a completed clinical determination.')
    case('MDD · postpartum onset',title='Peripartum onset · six-week reported onset',tags=('Peripartum onset','MDD','Timing boundary'),
        story='The patient reports first onset six weeks after delivery. This is retained as reported evidence without a clinician-established specifier.')
    for source,target,residual in [('MDD · historical episode','MDD',True),('Remission · mostly recovered','Bipolar I',False),('Both ended: clear chronology','Bipolar II',False),('PDD · pure dysthymic candidate','PDD',True)]:
        case(source,title=f'Remission · {target} '+('reported residual symptoms' if residual else 'reported recovery'),tags=('Remission',target),
            inputs={'REM01':'SOME_REMAIN' if residual else 'MOSTLY_USUAL','REM02':'3 weeks' if residual else '3 months'},
            story='The patient describes current recovery and its duration. Partial/full remission remains unestablished until the clinician evaluates current symptom threshold and the preceding period.')
    for source in ('PDD · adolescent duration boundary','PDD · age unknown','PDD · adult below duration','PDD · longest gap over two months','PDD · intermittent MDE current','PDD · typed twelve-week interval'):
        case(source,tags=('PDD','Duration / course'))
    for source in ('PMDD · provisional pattern','PMDD · 4 symptom domains','PMDD · no significant impact','PMDD · energy PERSISTENT_WORSENING','PMDD · MDD INDEPENDENT','PMDD · Bipolar II INDEPENDENT','PMDD · medication exposure YES','PMDD · safety interrupts'):
        case(source,tags=('Menstrual patterns','Safety' if source.endswith('safety interrupts') else 'Timing / attribution'))
    for source in ('Safety · ability to stay safe PRESENT','Safety · ability to stay safe ABSENT','Safety · activation mixed trigger'):
        case(source,tags=('Safety','Intake priority'))
    for source in ('Cause · substance DEP stopped NO','Cause · medical DEP treatment NO','MDD · outside mood psychosis'):
        case(source,tags=('Competing explanations','Uncertainty'))
    case('Cause review and correction',title='Cause · substance exposure awaiting review',tags=('Competing explanations','Bipolar II'))
    case('Medication timeline',title='Cause · medication onset timeline awaiting review',tags=('Competing explanations','Bipolar II'))
    for source in ('Short activated period','BP II · hypomania without MDE','PDD · outside-mood psychosis','Adjustment · ongoing consequences'):
        case(source,tags=('Diagnostic boundary','PDD' if source.startswith('PDD') else 'Adjustment' if source.startswith('Adjustment') else 'Bipolar II'))
    for source in ('MDD · missing sleep and appetite direction','MDD · weight quantity and timeframe','Both ended: uncertain chronology','Adjustment · ended within six months'):
        case(source,tags=('Typed detail' if source.startswith('MDD') else 'Chronology' if source.startswith('Both') else 'Adjustment','Evidence clarification'))
    assert len(cases)==76 and len({s['title'] for s in cases})==76
    data.update(scenarios=cases,curated=True,first_review_only=True,default_scenario='MDD · current single episode',client_scenarios=[s['title'] for s in cases])
    return data
