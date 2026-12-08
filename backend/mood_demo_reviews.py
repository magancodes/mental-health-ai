"""Replay fictional clinician actions using production endpoints, with current hashes."""
from copy import deepcopy
from karma.causality import evidence_hash


def clinician_snapshot(cds, packet):
    """Keep actual clinical projections, excluding transport IDs and timestamps."""
    shared = ('diagnosis_label', 'assessment_status', 'missing_information', 'differential',
              'consolidated_formulation', 'episode_classification', 'episode_diagnosis',
              'pdd_assessment', 'pmdd_assessment', 'chronic_mood', 'chronic_exclusions',
              'menstrual_exclusions', 'psychosis_timing', 'episode_exclusions', 'diagnostic_completion')
    return dict(record={key: deepcopy(cds.get(key)) for key in (*shared, 'primary', 'direction',
                'current_state', 'engine_result', 'assessment_status_label', 'confidence')},
                packet={key: deepcopy(packet.get(key)) for key in (*shared, 'provisional_diagnosis')})


async def apply_actions(client, session, actions):
    trail = []
    for action in actions:
        payload = deepcopy(action["payload"])
        payload.setdefault("rationale", "Fictional clinician review for software testing; not a clinical recommendation.")
        payload["evidence_hash"] = evidence_hash(session.answers)
        if action["endpoint"] == "pmdd-prospective-review":
            payload["evidence_hash"] = session.mood_assessment()["pmdd_assessment"]["prospective_support"]["evidence_hash"]
        if action["endpoint"] == "psychosis-congruence":
            context = session.mood_assessment()["psychosis_timing"]["mood_congruence"]
            payload.update(evidence_hash=context["evidence_hash"], context_hash=context["context_hash"])
        if action["endpoint"] == "causality-review":
            report=session.mood_assessment()
            payload["evidence_hash"] = (report["menstrual_exclusions"]["evidence_hash"] if payload.get("episode_scope")=="menstrual_pattern" else report["chronic_exclusions"]["evidence_hash"] if payload.get("episode_scope")=="chronic_pattern" else report["episode_exclusions"][payload["episode_scope"]]["evidence_hash"])
        if action["endpoint"]=="adjustment-review":
            payload["evidence_hash"]=session.mood_assessment()["adjustment_assessment"]["evidence_hash"]
        if action["endpoint"]=="sign-off":
            payload.pop("evidence_hash",None)
            payload.setdefault("final_diagnosis",session.diagnosis_report["diagnosis_label"])
        response = await client.post(f'/api/clinician/session/{session.id}/{action["endpoint"]}', json=payload)
        assert response.status_code == 200, (action, response.text)
        from karma.notes import _patient_provisional
        saved=response.json().get("review") or response.json().get("sign_off")
        record = await client.get(f'/api/clinician/session/{session.id}/record')
        packet = await client.get(f'/api/clinician/session/{session.id}/packet.json')
        assert record.status_code == packet.status_code == 200, (action, record.text, packet.text)
        snapshot = clinician_snapshot(record.json()['record']['mvp_cds'], packet.json())
        assert snapshot['record']['primary'] == snapshot['packet']['provisional_diagnosis']['primary'] == session.diagnosis_report['primary']
        for endpoint in snapshot.values():
            for key in ('diagnosis_label', 'pmdd_assessment', 'pdd_assessment', 'consolidated_formulation', 'psychosis_timing', 'missing_information'):
                assert endpoint[key] == session.diagnosis_report.get(key), (action, key)
        trail.append(dict(endpoint=action["endpoint"],review=saved,submitted=payload,
            report=deepcopy(session.diagnosis_report),patient_view=_patient_provisional(session),clinician_view=snapshot))
    return trail
