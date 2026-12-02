"""Replay fictional clinician actions using production endpoints, with current hashes."""
from copy import deepcopy
from karma.causality import evidence_hash


async def apply_actions(client, session, actions):
    trail = []
    for action in actions:
        payload = deepcopy(action["payload"])
        payload.setdefault("rationale", "Fictional clinician review for software testing; not a clinical recommendation.")
        payload["evidence_hash"] = evidence_hash(session.answers)
        if action["endpoint"] == "psychosis-congruence":
            context = session.mood_assessment()["psychosis_timing"]["mood_congruence"]
            payload.update(evidence_hash=context["evidence_hash"], context_hash=context["context_hash"])
            if context.get("episode_scope"):
                payload.setdefault("episode_scope",context["episode_scope"])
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
        trail.append(dict(endpoint=action["endpoint"],review=saved,submitted=payload,
            report=deepcopy(session.diagnosis_report),patient_view=_patient_provisional(session)))
    return trail
