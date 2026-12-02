"""Inventory and exercise categorical controls observed in production traces.

This is one-control-at-a-time coverage, not the Cartesian product of histories.
No clinical outcome is calculated here.
"""
from copy import deepcopy
import json


def choices(scenarios):
    controls={}
    for scenario in scenarios:
        for index,q in enumerate(scenario['steps']):
            form=q.get('answer_form')
            fields=form['fields'] if form else [dict(id='answer',scope='chips',options=[dict(label=l,value=v) for l,v in q['options']])]
            for field in fields:
                options=field.get('options')
                if not options:continue
                key=(q['id'],field['id'],field.get('scope',''),json.dumps([o['value'] for o in options]))
                row=controls.setdefault(key,dict(question_id=q['id'],field=field['id'],scope=field.get('scope',''),
                    options=options,selected=set(),source=scenario,index=index))
                if form:
                    line=next((line for line in q['selected'].splitlines() if line.startswith(field['label']+': ')),None)
                    selected=next((o['value'] for o in options if line==field['label']+': '+o['label']),None)
                else:
                    selected=next((v for l,v in q['options'] if l==q['selected']),None)
                if selected is not None:row['selected'].add(json.dumps(selected))
    return controls


def inventory(scenarios):
    rows=[]
    for item in choices(scenarios).values():
        rows.append({k:item[k] for k in ('question_id','field','scope')}|dict(
            tested=[o['value'] for o in item['options'] if json.dumps(o['value']) in item['selected']],
            untested=[o['value'] for o in item['options'] if json.dumps(o['value']) not in item['selected']]))
    return dict(controls=len(rows),options=sum(len(r['tested'])+len(r['untested']) for r in rows),
        exercised=sum(len(r['tested']) for r in rows),unexercised=[r for r in rows if r['untested']])


def variants(scenarios,attempted):
    for key,control in choices(scenarios).items():
        for option in control['options']:
            token=(*key,json.dumps(option['value']))
            if token in attempted or json.dumps(option['value']) in control['selected']:continue
            attempted.add(token)
            source=control['source'];index=control['index'];q=source['steps'][index]
            values=deepcopy(source['inputs'])
            # Exact existing controls preserve the source prefix and its context.
            form_values=values.setdefault('__form_values',{})
            for step in source['steps']:
                values[step['id']]=step['value']
                if step.get('answer_form'):
                    selected={}
                    for f in step['answer_form']['fields']:
                        line=next((l for l in step['selected'].splitlines() if l.startswith(f['label']+': ')),None)
                        if line is None:continue
                        if f.get('options'):
                            item=next((o for o in f['options'] if line==f['label']+': '+o['label']),None)
                            if item:selected[f['id']]=item['value']
                        else:selected[f['id']]=line[len(f['label'])+2:]
                    form_values[step['id']]=selected
            values.get('__responses',{}).pop(q['id'],None)
            if q.get('answer_form'):
                form_values.setdefault(q['id'],{})[control['field']]=option['value']
            else:
                values[q['id']]=option['value']
                # Free-text questions can also expose buttons (for example age).
                # Submit the displayed label, rather than the internal enum.
                values.setdefault('__responses',{})[q['id']]={'raw':option['label'],'value':option['value']}
            yield dict(title=f"Option · {q['id']} / {control['field']} = {option['value']} ({len(attempted)})",
                story=f"Change one displayed control from '{source['title']}'. The preceding submitted answers are preserved. Later routing and outcomes are taken from the live handlers.",
                inputs=values,responses=values.get('__responses',{}),steps=[],report=None,after=None,actions=[],expected_primary=None,
                coverage_target=dict(question_id=q['id'],field=control['field'],value=option['value']),
                source_scenario=source['title'],source_prefix=[(step['id'],step['selected']) for step in source['steps'][:index]])
