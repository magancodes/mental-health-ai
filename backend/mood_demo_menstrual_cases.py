"""Fictional current-route menstrual boundaries; outcomes come from HTTP replay."""
from copy import deepcopy
from karma.menstrual_timing import ITEMS
from karma.menstrual_symptoms import DOMAINS


def add_menstrual_cases(add):
    positive=('lability','energy','sleep','appetite','physical')
    base=dict(B01='NO',D01='ABSENT',D02='ABSENT',D03='ABSENT',D04='ABSENT',D10='ABSENT',D12='ABSENT',D14='ABSENT',
        F07='NONE_OR_MINIMAL',F08='NO',PM00='YES',PM01='YES',PM02='YES',PM03='YES',PM04='YES',
        __menstrual={d:'CYCLICAL' for d in positive},__menstrual_impact={'distress':'YES'},
        __cycle_relations={'PM_DEP_REL':'INDEPENDENT','PM_ACT_REL':'INDEPENDENT','PM_CHRONIC_REL':'INDEPENDENT'})
    def case(name,story,**overrides):
        add('PMDD · '+name,story,{**deepcopy(base),**overrides})
    case('provisional pattern','Five qualifying domains, including one core affective domain, exact timing and distress. No prospective evidence is supplied; the result must remain provisional.')
    case('one tracked cycle','One recorded cycle is reported. The second tracking question is skipped and prospective confirmation remains pending.',PM08=1)
    case('two tracked cycles pending record review','Two or more cycles and a cyclical pattern are reported by the patient. Those answers alone cannot establish prospective confirmation.',PM08=2,PM09='YES')
    case('menstrual anxiety in focused review','Menstrual anxiety is entered in PM_REVIEW and supplies the only core domain. The broader PMDD result remains provisional.',
         __menstrual={domain:'CYCLICAL' for domain in ('anxiety','energy','sleep','appetite','physical')})
    case('applicability uncertain','Uncertain applicability opens clarification; it does not become confirmed applicability.',PM00='UNSURE')
    case('not applicable','Negative initial applicability skips the menstrual branch.',PM00='NO')
    for qid,item in ITEMS.items():
        for _,value,_ in item['options']:
            case(f'{qid} {value}','Vary one exact timing answer. Preserve negative and unresolved criteria separately.',
                __menstrual_timing={qid:value})
    for n in (0,4,5,11):
        order=positive+tuple(d for d in DOMAINS if d not in positive)
        case(f'{n} symptom domains','Grouped domains are counted once. Five symptoms and one core domain are independently required.',
            __menstrual={d:'CYCLICAL' for d in order[:n]})
    case('five domains without core','Five non-core symptoms cannot establish the core affective criterion.',
        __menstrual={d:'CYCLICAL' for d in ('interest','concentration','energy','appetite','sleep')})
    case('four confirmed one uncertain','A possible fifth domain must not count as confirmed.',
        __menstrual={**{d:'CYCLICAL' for d in positive[:4]},'physical':'UNCERTAIN'})
    for value in ('CONFINED_TO_WINDOW','PERSISTENT_WORSENING','PERSISTS','AFTER_UNCLEAR','ABSENT','UNCERTAIN'):
        case('energy '+value,'Specific symptom course remains distinct from the global timing answer.',
            __menstrual={**base['__menstrual'],'energy':value})
    for distress,functioning,name in [('YES','NONE_OR_MINIMAL','distress alone'),('NO','SIGNIFICANT_INTERFERENCE','interference alone'),
        ('NO','NONE_OR_MINIMAL','no significant impact'),('MILD','NONE_OR_MINIMAL','mild distress'),('UNSURE','NONE_OR_MINIMAL','impact uncertain')]:
        case(name,'Menstrual impact is attributed independently of episode and chronic impact.',
            __menstrual_impact={'distress':distress,'functioning':functioning})
    for value in ('PERSISTENT_WORSENING','PERSISTENT_NO_WORSENING','PERSISTENT_UNCLEAR','SEPARATE_EPISODES','UNSURE'):
        case('outside window '+value,'Compare existing symptoms outside the menstrual window without inventing an underlying diagnosis.',
            __outside_window={'energy':value})
    for condition,override in [('MDD',dict(D01='PRESENT',D02='PRESENT',D03='PRESENT',D04='PRESENT',D10='PRESENT',D12='PRESENT',D14='PRESENT',F07='CLEAR_BUT_MANAGEABLE')),
        ('Bipolar II',dict(B01='YES',D01='PRESENT',D02='PRESENT',D03='PRESENT',D04='PRESENT',D10='PRESENT',D12='PRESENT',D14='PRESENT',F07='CLEAR_BUT_MANAGEABLE')),
        ('current mania',dict(B26='YES',B27='YES',B03=14,B20='PRESENT',B23='CURRENT'))]:
        for relation in ('INDEPENDENT','CONFINED','NO_TIMING','UNSURE'):
            case(condition+' '+relation,'Retain existing disorder criteria and add only menstrual independence evidence.',
                **override,__cycle_relations={'PM_DEP_REL':relation,'PM_ACT_REL':relation,'PM_CHRONIC_REL':relation})
    for source,screen,detail in [('substance','SUB01_PM','SUB05_PM'),('medication','MED01_PM','MED05_PM'),('medical','MEDC01_PM','MEDC06_PM')]:
        for value in ('YES','UNSURE'):
            case(source+' exposure '+value,'Exposure opens menstrual-scoped timeline review; it does not automatically establish causation.',
                **{screen:value,detail:'Fictional '+source+' exposure/condition recorded for this menstrual presentation.'},
                __menstrual_exposure={screen.replace('_PM','_DEP'):{'exposure':value}})
    case('shared medication reused','Already recorded medication details are reused; menstrual overlap is collected separately.',
        MED01_DEP='YES',MED05_DEP='Steroid prescription started January 2025',MED07_DEP='AFTER',MED03_DEP='UNCHANGED',MED04_DEP='YES',MED06_DEP='YES',
        __menstrual_exposure={'MED01_DEP':{'exposure':'YES'},'MED05_PM':{'known_0':'APPLIES'}})
    case('chronic and menstrual contexts','Chronic, episode and menstrual symptom/impact findings remain independent in shared controls.',
        AGE01='30',PDD01='YES',PDD02='3 years',PDD03='UP_TO_TWO_MONTHS',PDD04='PURE_DYSTHYMIC',
        __chronic={k:'PRESENT' for k in ('energy','sleep','appetite','concentration','self_esteem','hopelessness')})
    case('safety interrupts','Existing urgent safety handling takes priority over the menstrual formulation.',D18='PRESENT',SR13='ABSENT')
