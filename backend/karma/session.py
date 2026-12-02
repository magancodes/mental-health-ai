from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from karma.mood_mvp_questions import (
    LEGACY_MOOD_ROUTE,
    CURRENT_MOOD_ROUTE,
    MVP_QUESTIONS,
    is_answered,
    mvp_required_ids,
    next_mvp_question,
    opens_bipolar_block,
    opens_safety_block,
)
from karma.mood_rules import (
    bipolar_block_should_open,
    build_diagnosis_report,
    features_from_answers,
)


@dataclass
class Turn:
    role: str
    text: str
    ts: float = field(default_factory=time.time)
    source: str = "text"
    # Question id that was on screen for this turn (patient presentation order).
    qid: str | None = None


@dataclass
class Session:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: float = field(default_factory=time.time)
    turns: list[Turn] = field(default_factory=list)
    answers: dict[str, Any] = field(default_factory=dict)
    # Question ids in the exact order they were shown to the patient.
    asked_order: list[str] = field(default_factory=list)
    safety_flags: list[str] = field(default_factory=list)
    pathway: list[str] = field(default_factory=list)
    complete: bool = False
    doctor_packet: dict[str, Any] | None = None
    language_code: str = "en-IN"
    assigned_to: str | None = None  # clinician user id
    assigned_name: str | None = None
    patient_user_id: str | None = None
    # Demographics the patient app collects before the call. All optional — the
    # console falls back to the session id so an anonymous intake still renders.
    patient_name: str | None = None
    patient_age: int | None = None
    patient_sex: str | None = None
    appointment: str | None = None
    note: str = ""
    # Patient-facing journal card (plain language). Clinician note stays in `note`.
    patient_topic: str = ""
    patient_summary: str = ""
    # Version/source evidence for patient prose, stored in existing intake JSON.
    patient_journal_meta: dict[str, Any] = field(default_factory=dict)
    # Clinician-facing AI rationale explaining the rule-engine provisional result.
    # Populated once the Mood MVP route is 100% complete.
    cds_ai_rationale: dict[str, Any] | None = None
    prior_notes: list[dict[str, Any]] = field(default_factory=list)
    prior_memory: dict[str, Any] = field(default_factory=dict)
    current_qid: str | None = None
    # Patient-facing module id whose intro was last shown (avoid re-announcing).
    last_module_id: str | None = None
    # Set for one turn when a module explanation was just prefixed onto the ask.
    module_intro_just_shown: bool = False
    # Mood MVP clinical state (updated after each normalized answer).
    features: dict[str, Any] = field(default_factory=dict)
    bipolar_block_open: bool = False
    safety_block_open: bool = False
    # AI interrupt / SR ladder. After SR13:
    #   PRESENT   → safety_triggered stays on; clear safety_only; continue mood route
    #   ABSENT or UNCERTAIN → one urgent-stop group; interview ends
    safety_triggered: bool = False
    safety_only: bool = False
    safety_trigger_evidence: str = ""
    safety_trigger_reason: str = ""
    # Question that opened the safety path (AI interrupt or D18 gate).
    safety_trigger_qid: str = ""
    safety_trigger_question: str = ""
    safety_trigger_response: str = ""
    # continue | urgent_stop | None (SR13 not answered yet)
    safety_disposition: str | None = None
    # Optional detail when disposition is urgent_stop: "no" | "uncertain"
    safety_sr13_detail: str | None = None
    causality_reviews: dict[str, Any] = field(default_factory=dict)
    diagnosis: str | None = None
    diagnosis_report: dict[str, Any] | None = None
    # Adaptive router audit trail (question_id, reason_code, …).
    routing_log: list[dict[str, Any]] = field(default_factory=list)
    last_question_id: str | None = None
    mood_route_version: str = LEGACY_MOOD_ROUTE
    assessment_config: dict[str, Any] | None = None

    def __post_init__(self):
        from .specifier_config import make_config, validate_config
        self.assessment_config = (make_config(self.mood_route_version, deployment_defaults=True)
            if self.assessment_config is None else validate_config(self.assessment_config, self.mood_route_version))

    def assessment_configuration(self):
        from .specifier_config import resolve_config
        return resolve_config(self.assessment_config, self.mood_route_version)

    def assessment_coverage(self):
        from .specifier_config import coverage
        return coverage(self.answers, mood_route_version=self.mood_route_version,
            assessment_config=self.assessment_configuration(), safety_only=self.safety_only)

    def answer_form(self, qid):
        from .chronic_features import period_answer_form
        return period_answer_form(qid, self.answers, self.mood_route_version, self.patient_age, self.assessment_configuration())

    def unanswered(self, ids: list[str] | None = None) -> list[str]:
        want = ids if ids is not None else list(MVP_QUESTIONS)
        return [qid for qid in want if not is_answered(self.answers, qid, mood_route_version=self.mood_route_version, assessment_config=self.assessment_configuration())]

    def record_question_shown(self, qid: str | None) -> None:
        """Append qid the first time it is presented to the patient."""
        key = (qid or "").strip()
        if not key or key not in MVP_QUESTIONS:
            return
        if key in self.asked_order:
            return
        self.asked_order.append(key)

    def required_ids(self) -> list[str]:
        """Mood MVP route only — matches what the interviewer actually asks."""
        return mvp_required_ids(
            self.answers, safety_only=self.safety_only, mood_route_version=self.mood_route_version,
            assessment_config=self.assessment_configuration(),
        )

    def core_gaps(self) -> list[str]:
        """Unanswered Mood MVP items still on the active route."""
        return self.unanswered(self.required_ids())

    def next_question_id(self) -> str | None:
        # SR13 no / unsure → one urgent-stop group; do not continue mood route.
        if self.safety_disposition == "urgent_stop":
            return None
        return next_mvp_question(
            self.answers, safety_only=self.safety_only, mood_route_version=self.mood_route_version,
            assessment_config=self.assessment_configuration(),
        )

    def mood_assessment(self) -> dict[str, Any]:
        return build_diagnosis_report(
            self.answers, self.causality_reviews, mood_route_version=self.mood_route_version,
            patient_age=self.patient_age,
            assessment_config=self.assessment_configuration(),
        )

    def safety_open(self) -> bool:
        """True when D18 opened the SR ladder or a hard safety flag is set."""
        if self.safety_triggered or self.safety_block_open:
            return True
        flags = {str(s).lower() for s in self.safety_flags}
        if flags & {"suicidality", "psychosis", "violence", "safety_triggered"}:
            return True
        d18 = (self.answers.get("D18") or {}).get("value")
        d18_value = str(d18).strip().upper() if d18 is not None else None
        return opens_safety_block(d18_value)

    def coverage_pct(self) -> float:
        need = self.required_ids()
        if self.complete or (self.mvp_complete() and need):
            return 100.0
        filled = len(need) - len(self.unanswered(need))
        return round(100.0 * filled / max(len(need), 1), 1)

    def mvp_complete(self) -> bool:
        return self.next_question_id() is None and bool(self.answers)

    def store_normalized_answer(
        self,
        question_id: str,
        *,
        normalized: Any,
        evidence: str = "",
        raw: str = "",
        feature: str = "",
        asked: str = "",
        source: str = "normalize",
        details: dict[str, Any] | None = None,
        chronic_features: dict[str, Any] | None = None,
        chronic_impact: dict[str, Any] | None = None,
        adjustment_details: dict[str, Any] | None = None,
        chronic_exposure: dict[str, Any] | None = None,
        menstrual_timing: dict[str, Any] | None = None,
        menstrual_symptoms: dict[str, Any] | None = None,
        menstrual_impact: dict[str, Any] | None = None,
        menstrual_comparison: dict[str, Any] | None = None,
        menstrual_exposure: dict[str, Any] | None = None,
        anxious_chronic: dict[str, Any] | None = None,
        mixed_pdd_period: dict[str, Any] | None = None,
    ) -> None:
        """
        Persist exactly one question's normalized result.

        Never writes any other question_id, even if raw text mentions it.
        """
        if question_id not in MVP_QUESTIONS:
            raise KeyError(f"Unknown Mood MVP question: {question_id}")
        spec = MVP_QUESTIONS[question_id]
        from .chronic_features import period_answer_form, validate_features, context_hash
        form = self.answer_form(question_id)
        previous_answer = dict(self.answers.get(question_id) or {})
        if question_id == "AGE01":
            from .demographics import age_years
            self.patient_age = age_years(normalized)
        # A prior diagnosis or narrative must not conceal changed exposure or
        # timeline evidence. Clinician reviews remain stored but hashes go stale.
        self.diagnosis = None
        self.diagnosis_report = None
        self.cds_ai_rationale = None
        self.doctor_packet = None
        self.patient_summary = ""
        self.patient_topic = ""
        self.patient_journal_meta = {}
        self.answers[question_id] = {
            "value": normalized,
            "evidence": evidence or "",
            "raw": (raw or "")[:400],
            "source": source,
            "feature": feature or spec.feature,
            "asked": asked or spec.text,
        }
        if form and form.get("kind") in {"shared_impact","shared_exposure","anxious_chronic","mixed_pdd_period","shared_symptoms"} and form.get("preserve_primary") and previous_answer:
            self.answers[question_id] = previous_answer
        if question_id == "PDD01":
            from .mood_mvp_questions import patient_facing_text
            self.answers[question_id]["asked"] = asked or patient_facing_text(question_id, patient_age=self.patient_age)
            self.answers[question_id]["mood_scope"] = (
                "depressed_or_irritable" if type(self.patient_age) is int and 0 <= self.patient_age < 18
                else "depressed_only"
            )
            self.answers[question_id]["age_at_assessment"] = self.patient_age
        if question_id == "RC01" or question_id == "SEA01" and "Bipolar I" in self.assessment_configuration()["specifiers"]["seasonal_pattern"]["implemented_attachments"]:
            from .chronic_duration import reference_date
            self.answers[question_id]["assessment_reference_date"] = reference_date()
        if question_id in {"AT01", "AT04", "AT05"}:
            from .atypical_features import patient_scope
            self.answers[question_id]["atypical_patient_scope"] = "longstanding_trait" if question_id == "AT05" else patient_scope(self.answers, self.mood_route_version)
        if question_id in {"PDD01", "PDD02", "PDD03"}:
            from .chronic_duration import frequency_hash, reference_date
            self.answers[question_id]["duration_reference_date"] = reference_date()
            self.answers[question_id]["timeline_text"] = raw or evidence or ""
            if question_id == "PDD02":
                self.answers[question_id]["age_at_assessment"] = self.patient_age
                self.answers[question_id]["frequency_parent_hash"] = frequency_hash(self.answers)
            if question_id == "PDD03":
                from .chronic_gaps import gap_parent_hash
                self.answers[question_id]["gap_parent_hash"] = gap_parent_hash(self.answers)
        if question_id == "PDD04":
            from .chronic_course import course_parent_hash
            from .chronic_duration import reference_date
            self.answers[question_id]["course_parent_hash"] = course_parent_hash(self.answers)
            self.answers[question_id]["course_reference_date"] = reference_date()
        if question_id in {"ST02","ST03","ST04"}:
            from .adjustment import parent_hash
            from .chronic_duration import reference_date
            self.answers[question_id]["stressor_parent_hash"] = parent_hash(self.answers,question_id)
            self.answers[question_id]["stressor_reference_date"] = reference_date()
        if form:
            if not form.get("preserve_primary"):
                self.answers[question_id]["period_answer_text"] = raw or evidence
            if form.get("kind") == "mixed_pdd_period":
                from .mixed_features import parse_pdd_form
                selected = parse_pdd_form(form, raw or evidence)
                if previous_answer.get("mixed_pdd_period"):
                    history = list(previous_answer.get("mixed_pdd_history") or [])
                    history.append({"finding": previous_answer["mixed_pdd_period"], "context_hash": previous_answer.get("mixed_pdd_context_hash")})
                    self.answers[question_id]["mixed_pdd_history"] = history
                self.answers[question_id]["mixed_pdd_period"] = (selected or parse_pdd_form(form, raw or evidence,
                    {"relation": mixed_pdd_period or {}}))["mixed_pdd_period"]
                self.answers[question_id]["mixed_pdd_context_hash"] = form["context_hash"]
            elif form.get("kind") == "anxious_chronic":
                from .anxious_distress import parse_form
                selected = parse_form(form, raw or evidence)
                finding = ((selected or {}).get("anxious_chronic") if selected
                    else parse_form(form, raw or evidence, {"chronic": anxious_chronic or {}})["anxious_chronic"])
                if previous_answer.get("anxious_chronic"):
                    history = list(previous_answer.get("anxious_chronic_history") or [])
                    history.append({"finding": previous_answer["anxious_chronic"], "context_hash": previous_answer.get("anxious_chronic_context_hash")})
                    self.answers[question_id]["anxious_chronic_history"] = history
                self.answers[question_id]["anxious_chronic"] = finding
                self.answers[question_id]["anxious_chronic_context_hash"] = form["context_hash"]
            elif form.get("kind") in {"shared_exposure","menstrual_exposure_details"}:
                from .menstrual_exclusions import parse_selection,validate_findings
                selected=parse_selection(form,raw or evidence)
                self.answers[question_id]['menstrual_exposure']=(selected['menstrual_exposure'] if selected else validate_findings(form,menstrual_exposure,raw or evidence))
                self.answers[question_id]['menstrual_exposure_context_hash']=form['context_hash']
                if form.get('base_form',{}):
                    if form['base_form'].get('kind')=='exposure':
                        from .chronic_exclusions import validate_exposure
                        self.answers[question_id]['chronic_exposure']=selected.get('chronic_exposure',{}) if selected else validate_exposure(form['base_form'],chronic_exposure,raw or evidence)
                        self.answers[question_id]['chronic_exposure_context_hash']=context_hash(self.answers)
                if form.get('kind')=='menstrual_exposure_details':
                    self.answers[question_id]['menstrual_reused_records']=[f['reference'] for f in form['fields'] if f.get('reference')]
            elif form.get("kind") == "menstrual_comparison":
                from .menstrual_differentiation import parse_selection, validate_findings, parent_hash as comparison_hash
                selected = parse_selection(form,raw or evidence)
                self.answers[question_id]["menstrual_comparison"] = (selected["menstrual_comparison"] if selected
                    else validate_findings(form,menstrual_comparison,raw or evidence))
                self.answers[question_id]["menstrual_comparison_context_hash"] = comparison_hash(self.answers,question_id)
                self.answers[question_id]["asked"] = asked or form["question"]
                self.answers[question_id]["value"] = "RECORDED"
            elif form.get("kind") == "shared_impact":
                from .menstrual_impact import validate_findings, parse_selection, context_hash as impact_hash
                selected = parse_selection(form, raw or evidence)
                self.answers[question_id]["menstrual_impact"] = (selected["menstrual_impact"] if selected
                    else validate_findings(form, menstrual_impact, raw or evidence))
                self.answers[question_id]["menstrual_impact_context_hash"] = impact_hash(self.answers)
                self.answers[question_id]["menstrual_impact_question"] = asked or form["question"]
                self.answers[question_id]["menstrual_impact_answer_text"] = raw or evidence
                base = form.get("base_form")
                if base and not base.get("synthetic_primary"):
                    from .chronic_impact import validate_impact
                    self.answers[question_id]["chronic_impact"] = validate_impact(base, chronic_impact, raw or evidence)
                    self.answers[question_id]["chronic_impact_context_hash"] = base["context_hash"]
                if not form.get("preserve_primary"):
                    self.answers[question_id]["asked"] = asked or form["question"]
            elif form.get("kind") == "shared_symptoms":
                from .menstrual_symptoms import validate_findings, context_hash as menstrual_hash, parse_shared_selection
                selected = parse_shared_selection(form, raw or evidence)
                self.answers[question_id]["menstrual_symptoms"] = (selected["menstrual_symptoms"] if selected
                    else validate_findings(form, menstrual_symptoms, raw or evidence))
                self.answers[question_id]["menstrual_symptom_context_hash"] = menstrual_hash(self.answers)
                self.answers[question_id]["asked"] = asked or form["question"]
                base = form.get("base_form")
                if base and not base.get("synthetic_primary") and base.get("kind") != "anxious_chronic":
                    self.answers[question_id]["chronic_features"] = validate_features(base, chronic_features, raw or evidence)
                    self.answers[question_id]["chronic_context_hash"] = context_hash(self.answers)
            elif form.get("kind") == "menstrual_timing":
                from .menstrual_timing import normalize_finding, parse_timing_selection, broad_value
                reply = raw or evidence
                selected = parse_timing_selection(form, reply)
                finding = selected["menstrual_timing"] if selected else normalize_finding(question_id, menstrual_timing, reply)
                self.answers[question_id]["menstrual_timing"] = finding
                self.answers[question_id]["menstrual_timing_context_hash"] = form["context_hash"]
                self.answers[question_id]["value"] = broad_value(question_id, finding)
                self.answers[question_id]["asked"] = asked or form["question"]
                if question_id == "PM04":
                    from .chronic_duration import reference_date
                    self.answers[question_id]["menstrual_timing_reference_date"] = reference_date()
            elif form.get("kind") == "exposure":
                from .chronic_exclusions import validate_exposure
                self.answers[question_id]["chronic_exposure"]=validate_exposure(form,chronic_exposure,raw or evidence)
                self.answers[question_id]["chronic_exposure_context_hash"]=context_hash(self.answers)
            elif form.get("kind") == "adjustment":
                from .adjustment import validate_details
                self.answers[question_id]["adjustment_details"] = validate_details(form,adjustment_details,raw or evidence)
            elif form.get("kind") == "impact":
                from .chronic_impact import validate_impact
                self.answers[question_id]["chronic_impact"] = validate_impact(form, chronic_impact, raw or evidence)
                self.answers[question_id]["chronic_impact_context_hash"] = form["context_hash"]
            elif form.get("kind") != "course":
                self.answers[question_id]["chronic_features"] = validate_features(form, chronic_features, raw or evidence)
                self.answers[question_id]["chronic_context_hash"] = context_hash(self.answers)
        if form and form.get("kind") == "shared_symptoms" and (form.get("base_form") or {}).get("kind") == "anxious_chronic":
            from .chronic_features import parse_form_reply
            from .anxious_distress import parse_form
            base = form["base_form"]
            selected = parse_form_reply(form, raw or evidence)
            self.answers[question_id]["anxious_chronic"] = (selected or parse_form(base, raw or evidence,
                {"chronic": anxious_chronic or {}}))["anxious_chronic"]
            self.answers[question_id]["anxious_chronic_context_hash"] = base["context_hash"]
        if spec.metadata.get('episode_scope')=='menstrual_pattern':
            from .menstrual_exclusions import context_hash as menstrual_context_hash
            self.answers[question_id]['menstrual_exposure_context_hash']=menstrual_context_hash(self.answers,spec.metadata['base_question_id'])
        from .depressive_details import parent_id, chip_details, validate_details, parent_hash
        from .mood_mvp_questions import chip_normalized_value
        parent = parent_id(question_id)
        if parent:
            if details is None and raw and chip_normalized_value(question_id, raw) == normalized:
                details = chip_details(question_id, raw)
            self.answers[question_id]["details"] = validate_details(question_id, details, raw or evidence)
            if parent != question_id:
                self.answers[question_id]["detail_parent_hash"] = parent_hash(self.answers, parent)
        if spec.metadata.get("episode_scope"):
            self.answers[question_id]["episode_scope"] = spec.metadata["episode_scope"]
            self.answers[question_id]["base_question_id"] = spec.metadata["base_question_id"]
        if question_id == "SR13":
            self.apply_sr13_disposition()
        if question_id == "REM02":
            from .bipolar_remission import residual_hash
            self.answers[question_id]["remission_parent_hash"] = residual_hash(self.answers)
        if question_id == "REM01":
            from .bipolar_remission import validate_duration_detail
            self.answers[question_id]["details"] = validate_duration_detail(details, raw or evidence)

    def apply_sr13_disposition(self) -> str | None:
        """
        SR13 keep-safe gate after the suicide-risk ladder.

        PRESENT            → mark Safety triggered, resume mood interview
        ABSENT / UNCERTAIN → one urgent-stop group; interview ends
        """
        payload = self.answers.get("SR13")
        raw = payload.get("value") if isinstance(payload, dict) else payload
        if raw in (None, "", "unknown"):
            self.safety_disposition = None
            self.safety_sr13_detail = None
            return None
        val = str(raw).strip().upper()
        if val == "PRESENT":
            self.safety_disposition = "continue"
            self.safety_sr13_detail = "yes"
            # Always surface that the safety ladder ran / patient endorsed keep-safe.
            self.safety_triggered = True
            if "safety_triggered" not in self.safety_flags:
                self.safety_flags.append("safety_triggered")
            # Interrupt path had collapsed to SR-only — resume full mood route.
            self.safety_only = False
            return "continue"
        if val == "ABSENT" or val in {"UNCERTAIN", "UNSURE"}:
            self.safety_disposition = "urgent_stop"
            self.safety_sr13_detail = "no" if val == "ABSENT" else "uncertain"
            self.safety_triggered = True
            if "safety_triggered" not in self.safety_flags:
                self.safety_flags.append("safety_triggered")
            if "safety_urgent" not in self.safety_flags:
                self.safety_flags.append("safety_urgent")
            if "suicidality" not in self.safety_flags:
                self.safety_flags.append("suicidality")
            return "urgent_stop"
        self.safety_disposition = None
        self.safety_sr13_detail = None
        return None

    def update_clinical_state(self) -> dict[str, Any]:
        """
        Refresh feature map + bipolar/safety gates after answers change.

        Call after every successful normalize. Does not finalize diagnosis until
        the MVP route is complete (or finalize_diagnosis is called explicitly).
        """
        self.features = features_from_answers(self.answers)
        self.bipolar_block_open = bipolar_block_should_open(self.answers)

        d18 = self.features.get("death_or_self_harm_thoughts")
        d18_value = str(d18).strip().upper() if d18 is not None else None
        self.safety_block_open = bool(
            self.safety_triggered or opens_safety_block(d18_value)
        )
        # Keep SR13 disposition in sync if the answer is already stored.
        if is_answered(self.answers, "SR13"):
            self.apply_sr13_disposition()

        if "depression" not in self.pathway and any(
            qid.startswith("D") for qid in self.answers
        ):
            self.pathway.append("depression")
        if (self.safety_block_open or self.safety_triggered) and "safety" not in self.pathway:
            self.pathway.append("safety")
        if self.bipolar_block_open and "bipolar" not in self.pathway:
            self.pathway.append("bipolar")
        if any(qid in self.answers for qid in ("SUB01", "MED01", "MEDC01")):
            if "rule_out" not in self.pathway:
                self.pathway.append("rule_out")

        b01 = self.features.get("lifetime_activation_history")
        if b01 is not None and opens_bipolar_block(str(b01).strip().upper()):
            self.bipolar_block_open = True

        return {
            "features": dict(self.features),
            "bipolar_block_open": self.bipolar_block_open,
            "safety_block_open": self.safety_block_open,
            "safety_triggered": self.safety_triggered,
            "safety_disposition": self.safety_disposition,
            "safety_sr13_detail": self.safety_sr13_detail,
            "pathway": list(self.pathway),
            "answered_count": len(self.answers),
            "next_qid": self.next_question_id(),
        }

    def finalize_diagnosis(self) -> dict[str, Any]:
        """Apply mood_rules once the interview route is finished."""
        self.update_clinical_state()

        # SR13 no / unsure → single urgent-stop outcome (higher alert).
        if self.safety_disposition == "urgent_stop":
            detail = self.safety_sr13_detail or "unknown"
            detail_text = (
                "Patient said they cannot keep themselves safe (SR13=no)."
                if detail == "no"
                else "Patient was unsure they can keep themselves safe (SR13=uncertain)."
            )
            report = {
                "primary": "Safety urgent",
                "labels": ["Safety urgent"],
                "engine_result": "Safety urgent — interview stopped; clinician follow-up required",
                "engine_key": "Safety urgent",
                "provisional": True,
                "disclaimer": (
                    f"{detail_text} Mood diagnosis deferred — urgent clinician "
                    "follow-up required."
                ),
                "safety_triggered": True,
                "safety_disposition": "urgent_stop",
                "safety_sr13_detail": detail,
                "trigger_evidence": self.safety_trigger_evidence,
                "trigger_reason": self.safety_trigger_reason,
                "trigger_qid": self.safety_trigger_qid,
                "trigger_question": self.safety_trigger_question,
                "trigger_response": self.safety_trigger_response,
                "bipolar_block_open": self.bipolar_block_open,
                "features": dict(self.features),
                "criteria": self.mood_assessment().get("criteria"),
            }
            self.diagnosis_report = report
            self.diagnosis = "Safety urgent"
            return report

        # Interrupt path still collapsed to SR-only without a clear SR13 disposition.
        if self.safety_triggered and self.safety_only:
            report = {
                "primary": "Safety triggered",
                "labels": ["Safety triggered"],
                "engine_result": "Safety triggered",
                "engine_key": "Safety triggered",
                "provisional": True,
                "disclaimer": (
                    "Interview interrupted for suicide-risk mini-assessment after "
                    "AI safety detection in a patient reply. Not a mood diagnosis — "
                    "clinician verification required."
                ),
                "safety_triggered": True,
                "safety_disposition": self.safety_disposition,
                "safety_sr13_detail": self.safety_sr13_detail,
                "trigger_evidence": self.safety_trigger_evidence,
                "trigger_reason": self.safety_trigger_reason,
                "trigger_qid": self.safety_trigger_qid,
                "trigger_question": self.safety_trigger_question,
                "trigger_response": self.safety_trigger_response,
                "bipolar_block_open": self.bipolar_block_open,
                "features": dict(self.features),
                "criteria": self.mood_assessment().get("criteria"),
            }
            self.diagnosis_report = report
            self.diagnosis = "Safety triggered"
            return report

        report = self.mood_assessment()
        if self.safety_triggered or self.safety_disposition == "continue":
            report = dict(report)
            report["safety_triggered"] = True
            report["safety_disposition"] = self.safety_disposition or "continue"
            report["safety_sr13_detail"] = self.safety_sr13_detail
        self.diagnosis_report = report
        self.diagnosis = report.get("primary") or "None"
        return report

    def to_patient(self) -> dict[str, Any]:
        """Public payload for the call UI — no clinician packet / raw bank."""
        last_assistant = next((t.text for t in reversed(self.turns) if t.role == "assistant"), "")
        from .chronic_features import period_answer_form
        return {
            "answer_form": None if self.complete else self.answer_form(self.current_qid),
            "clinical_review_message": "Interview completion records your answers. Your clinician will review the findings and remaining uncertainties.",
            "id": self.id,
            "complete": self.complete,
            "coverage_pct": self.coverage_pct(),
            "assessment_coverage": self.assessment_coverage(),
            "safety_flags": self.safety_flags,
            "safety_triggered": self.safety_triggered,
            "safety_disposition": self.safety_disposition,
            "safety_sr13_detail": self.safety_sr13_detail,
            "last_assistant": last_assistant,
            "turn_count": len(self.turns),
            "answered_count": len(self.answers),
            "language_code": self.language_code,
            "assigned_to": self.assigned_to,
            "assigned_name": self.assigned_name,
            "note": self.note,
            "patient_topic": self.patient_topic,
            "patient_summary": self.patient_summary,
            "bipolar_block_open": self.bipolar_block_open,
            "safety_block_open": self.safety_block_open,
            "diagnosis": self.diagnosis if self.complete else None,
            "assessment_status": (self.diagnosis_report or {}).get("assessment_status") if self.complete else None,
        }

    def to_public(self) -> dict[str, Any]:
        return {
            "assessment_config": self.assessment_configuration(),
            "assessment_coverage": self.assessment_coverage(),
            "id": self.id,
            "created_at": self.created_at,
            "turns": [asdict(t) for t in self.turns],
            "answers": self.answers,
            "asked_order": list(self.asked_order),
            "features": self.features,
            "causality_reviews": self.causality_reviews,
            "safety_flags": self.safety_flags,
            "safety_triggered": self.safety_triggered,
            "safety_trigger_evidence": self.safety_trigger_evidence,
            "pathway": self.pathway,
            "routing_log": self.routing_log,
            "last_question_id": self.last_question_id,
            "complete": self.complete,
            "coverage_pct": self.coverage_pct(),
            "gaps": self.core_gaps(),
            "bipolar_block_open": self.bipolar_block_open,
            "safety_block_open": self.safety_block_open,
            "diagnosis": self.diagnosis,
            "diagnosis_report": self.diagnosis_report,
        }


SESSIONS: dict[str, Session] = {}


def get_or_create(session_id: str | None) -> Session:
    """Reuse the client's session id. Never mint a new id for an existing one.

    Railway restarts wipe SESSIONS. If we ignored the posted id, every turn
    became a blank intake — same bank question, 0% coverage.
    """
    sid = (session_id or "").strip()
    if sid:
        live = SESSIONS.get(sid)
        if live:
            return live
        try:
            from karma.notes import resolve_session

            found = resolve_session(sid)
            if found:
                return found
        except ValueError:
            # Invalid saved assessment policy must not become a fresh interview.
            raise
        except Exception:
            pass
        s = Session(id=sid, mood_route_version=CURRENT_MOOD_ROUTE)
        SESSIONS[s.id] = s
        return s
    s = Session(mood_route_version=CURRENT_MOOD_ROUTE)
    SESSIONS[s.id] = s
    return s
