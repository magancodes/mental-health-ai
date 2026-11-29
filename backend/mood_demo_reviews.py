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
        if action["endpoint"] == "causality-review":
            payload["evidence_hash"] = session.mood_assessment()["episode_exclusions"][payload["episode_scope"]]["evidence_hash"]
        response = await client.post(f'/api/clinician/session/{session.id}/{action["endpoint"]}', json=payload)
        assert response.status_code == 200, (action, response.text)
        trail.append(dict(endpoint=action["endpoint"], review=response.json()["review"], report=deepcopy(session.diagnosis_report)))
    return trail
