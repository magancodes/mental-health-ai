from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from karma.auth import (
    STAFF_ROLES,
    authenticate,
    issue_token,
    list_users_public,
    refresh_user,
    revoke_token,
    user_from_token,
)
from karma.azure_client import AzureClient
from karma.clinical import build_clinical_record, patient_header
from karma.config import get_settings
from karma.interviewer import ask_record, handle_patient_message, resume_session, start_session
from karma.notes import patient_journal_fields
from karma.packet import build_doctor_packet, packet_markdown_for_role
from karma.session import SESSIONS, get_or_create

STATIC = Path(__file__).with_name("static")

# session_id -> (turn_count_at_build, record). The formulation is a real model
# call, so we only rebuild it when the conversation has actually moved on.
RECORD_CACHE: dict[str, tuple[int, dict]] = {}

# Mood MVP interview is text-only. STT/TTS providers stay unused.
VOICE_DISABLED_DETAIL = (
    "Voice is disabled for the Mood MVP text interview. "
    "Use /api/session/message with plain text."
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    app.state.http = httpx.AsyncClient(timeout=120.0)
    app.state.azure = AzureClient(settings, app.state.http)
    # Do not construct ElevenLabs / Sarvam clients — no STT/TTS calls.
    app.state.sarvam = None
    app.state.eleven = None
    if settings.database_url and settings.database_apply_schema_on_startup:
        try:
            from karma.db import apply_schema

            apply_schema()
        except Exception as exc:  # noqa: BLE001
            print(f"Supabase schema apply skipped: {exc}")
    yield
    await app.state.http.aclose()


# Disable default Swagger at /docs — that path is the clinician UI
app = FastAPI(title="Karmaa", lifespan=lifespan, docs_url="/api/swagger", redoc_url=None)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def require_user(authorization: str | None = None, x_karma_token: str | None = None):
    user = user_from_token(x_karma_token) or user_from_token(authorization)
    if not user:
        raise HTTPException(401, "login required")
    return user


def require_staff(authorization: str | None = None, x_karma_token: str | None = None):
    user = require_user(authorization, x_karma_token)
    if user.role not in STAFF_ROLES:
        raise HTTPException(403, "clinician login required")
    return user


def _optional_user(authorization: str | None = None, x_karma_token: str | None = None):
    return user_from_token(x_karma_token) or user_from_token(authorization)


def _clinician_row(clinician_id: str | None) -> dict | None:
    if not clinician_id:
        return None
    try:
        from karma.db import list_clinicians

        for row in list_clinicians():
            if row["id"] == clinician_id:
                return row
    except Exception:
        return None
    return None


def _clinician_owns(user, session) -> None:
    if user.role == "clinician" and session.assigned_to != user.id:
        raise HTTPException(403, "not assigned to you")


def _load_session(session_id: str):
    from karma.notes import resolve_session

    session = resolve_session(session_id)
    if not session:
        raise HTTPException(404, "session not found")
    return session


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    return (STATIC / "index.html").read_text(encoding="utf-8")


@app.get("/docs", response_class=HTMLResponse)
async def docs() -> str:
    return (STATIC / "docs.html").read_text(encoding="utf-8")


@app.get("/api/health")
async def health():
    s = app.state.settings
    db_ok = False
    db_err = ""
    try:
        from karma.db import db_available, db_error

        db_ok = db_available()
        db_err = db_error()
        if "password" in db_err.lower() or "postgres://" in db_err:
            db_err = "database unreachable"
    except Exception as exc:  # noqa: BLE001
        db_err = str(exc)[:80]
    return {
        "ok": True,
        "chat_model": s.chat_model,
        "chat_provider": "openrouter" if s.uses_openrouter else "azure",
        "endpoint": s.openai_base,
        "sarvam": False,
        "elevenlabs": False,
        "voice": "disabled",
        "supabase": bool(s.supabase_url and s.database_url),
        "database": db_ok,
        "database_error": db_err or None,
        "sessions": len(SESSIONS),
    }


@app.post("/api/admin/clear-db")
async def admin_clear_db(
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    """Wipe intake sessions / memory / sign-offs (profiles kept)."""
    user = require_user(authorization, x_karma_token)
    if user.role != "admin":
        raise HTTPException(403, "admin only")
    from karma.db import clear_intake_data

    removed = clear_intake_data()
    SESSIONS.clear()
    RECORD_CACHE.clear()
    return {"ok": True, **removed}


@app.get("/api/debug/llm-ping")
async def llm_ping():
    """Tiny live check: does the chat provider return any content?"""
    import time

    t0 = time.perf_counter()
    try:
        text = await app.state.azure.chat(
            [{"role": "user", "content": "Reply with exactly one word: PONG"}],
            temperature=0.0,
            max_tokens=32,
            reasoning=False,
        )
        ms = int((time.perf_counter() - t0) * 1000)
        return {
            "ok": bool((text or "").strip()),
            "ms": ms,
            "provider": "openrouter" if app.state.settings.uses_openrouter else "azure",
            "model": app.state.settings.chat_model,
            "reply": (text or "")[:120],
            "empty": not bool((text or "").strip()),
        }
    except Exception as exc:  # noqa: BLE001
        ms = int((time.perf_counter() - t0) * 1000)
        return {
            "ok": False,
            "ms": ms,
            "provider": "openrouter" if app.state.settings.uses_openrouter else "azure",
            "model": app.state.settings.chat_model,
            "error": str(exc)[:300],
        }


@app.get("/api/auth/users")
async def auth_users():
    return {"users": list_users_public()}


@app.post("/api/auth/login")
async def auth_login(payload: dict):
    user = authenticate(payload.get("username") or "", payload.get("password") or "")
    if not user:
        raise HTTPException(401, "invalid username or password")
    token = issue_token(user)
    return {
        "token": token,
        "user": {"id": user.id, "name": user.name, "role": user.role},
    }


@app.post("/api/auth/logout")
async def auth_logout(
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    revoke_token(x_karma_token or authorization)
    return {"ok": True}


@app.post("/api/auth/sync")
async def auth_sync(
    payload: dict | None = None,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    """After Google / email sign-in: lock the profile to the door they used."""
    payload = payload or {}
    raw = x_karma_token or authorization
    user = require_user(authorization, x_karma_token)
    intended = (payload.get("role") or "").strip()
    if intended in ("patient", "clinician", "nurse", "admin"):
        try:
            from karma.db import claim_role, upsert_profile

            upsert_profile(user.id, role=intended, name=user.name, email=user.email)
            claim_role(user.id, intended)
            user = refresh_user(raw) or user
        except Exception as exc:  # noqa: BLE001
            print(f"profile persist skipped: {exc}")
    return {"user": {"id": user.id, "name": user.name, "role": user.role, "email": user.email}}


@app.get("/api/auth/me")
async def auth_me(
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_user(authorization, x_karma_token)
    return {"user": {"id": user.id, "name": user.name, "role": user.role, "email": user.email}}


@app.get("/api/voice/languages")
async def voice_languages():
    raise HTTPException(410, VOICE_DISABLED_DETAIL)


@app.post("/api/voice/stt")
async def voice_stt(
    file: UploadFile = File(...),
    language_code: str = Form("unknown"),
    mode: str = Form("transcribe"),
):
    raise HTTPException(410, VOICE_DISABLED_DETAIL)


@app.post("/api/voice/tts")
async def voice_tts(payload: dict):
    raise HTTPException(410, VOICE_DISABLED_DETAIL)


@app.get("/api/clinicians")
async def public_clinicians():
    from karma.db import list_clinicians

    return {"clinicians": list_clinicians()}


@app.post("/api/patient/clinician")
async def link_patient_clinician(
    payload: dict | None = None,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_user(authorization, x_karma_token)
    if user.role != "patient":
        raise HTTPException(403, "patients only")
    payload = payload or {}
    cid = (payload.get("clinician_id") or payload.get("assigned_to") or "").strip()
    match = _clinician_row(cid)
    if not match:
        raise HTTPException(404, "clinician not found")
    try:
        from karma.db import set_patient_clinician

        set_patient_clinician(user.id, cid)
    except Exception as exc:  # noqa: BLE001
        print(f"clinician link persist skipped: {exc}")
    return {"ok": True, "clinician": match}


def _resolve_assigned_clinician(
    assigned_to: str | None,
    assigned_name: str | None,
) -> tuple[str | None, str | None]:
    """Return (id, display name), filling the name from the clinician directory when missing."""
    cid = (assigned_to or "").strip() or None
    name = (assigned_name or "").strip() or None
    if cid and not name:
        match = _clinician_row(cid)
        if match:
            name = match.get("name") or None
    return cid, name


@app.get("/api/patient/journal")
async def patient_journal(
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_user(authorization, x_karma_token)
    if user.role != "patient":
        raise HTTPException(403, "patients only")
    entries = []
    seen = set()
    linked = None
    for s in sorted(SESSIONS.values(), key=lambda x: x.created_at, reverse=True):
        if s.patient_user_id != user.id:
            continue
        cid, cname = _resolve_assigned_clinician(s.assigned_to, s.assigned_name)
        if cid and not s.assigned_name and cname:
            s.assigned_name = cname
        if not linked and cid:
            linked = {"id": cid, "name": cname}
        seen.add(s.id)
        topic, note = patient_journal_fields(session=s)
        entries.append(
            {
                "id": s.id,
                "created_at": s.created_at,
                "topic": topic,
                "note": note,
                "complete": s.complete,
                "coverage_pct": s.coverage_pct(),
                "answered_count": len(s.answers),
                "assigned_to": cid,
                "assigned_name": cname,
            }
        )
    try:
        from karma.notes import for_patient

        for row in for_patient(user.id):
            sid = row.get("session_id")
            if not sid or sid in seen:
                continue
            seen.add(sid)
            cid, cname = _resolve_assigned_clinician(
                row.get("assigned_to"),
                row.get("assigned_name"),
            )
            if not linked and cid:
                linked = {"id": cid, "name": cname}
            topic, body = patient_journal_fields(row=row)
            entries.append(
                {
                    "id": sid,
                    "created_at": row.get("created_at"),
                    "topic": topic,
                    "note": body,
                    "complete": bool(row.get("complete")),
                    "coverage_pct": row.get("coverage_pct") or 0,
                    "answered_count": row.get("answered_count") or 0,
                    "assigned_to": cid,
                    "assigned_name": cname,
                }
            )
    except Exception:
        pass
    entries.sort(key=lambda e: e.get("created_at") or 0, reverse=True)
    if not linked:
        try:
            from karma.db import get_profile

            profile = get_profile(user.id)
            cid = (profile or {}).get("clinician_id")
            match = _clinician_row(str(cid) if cid else None)
            if match:
                linked = match
        except Exception:
            pass
    return {"entries": entries, "clinician": linked}


@app.post("/api/patient/session/{session_id}/discard")
async def patient_discard_session(
    session_id: str,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_user(authorization, x_karma_token)
    if user.role != "patient":
        raise HTTPException(403, "patients only")
    from karma.notes import discard_patient_session, patient_intake_status

    ok = discard_patient_session(user.id, session_id)
    if not ok:
        raise HTTPException(404, "session not found")
    RECORD_CACHE.pop(session_id, None)
    return {"ok": True, "session_id": session_id, **patient_intake_status(user.id)}


@app.get("/api/patient/intake-status")
async def patient_intake_status_route(
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_user(authorization, x_karma_token)
    if user.role != "patient":
        raise HTTPException(403, "patients only")
    from karma.notes import patient_intake_status

    return patient_intake_status(user.id)


@app.get("/api/patient/progress")
async def patient_progress(
    session_id: str | None = None,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_user(authorization, x_karma_token)
    if user.role != "patient":
        raise HTTPException(403, "patients only")
    from karma.notes import (
        latest_complete_for_patient,
        latest_open_for_patient,
        progress_payload,
        resolve_session,
    )
    from karma.session import Session

    sid = (session_id or "").strip()
    session = resolve_session(sid) if sid else None
    if session and session.patient_user_id and session.patient_user_id != user.id:
        raise HTTPException(403, "not your session")
    if not session:
        session = latest_open_for_patient(user.id) or latest_complete_for_patient(user.id)
    if not session:
        # Last resort: live memory for this patient (not yet flushed to notes).
        mine = [s for s in SESSIONS.values() if s.patient_user_id == user.id]
        mine.sort(key=lambda s: s.created_at, reverse=True)
        session = mine[0] if mine else None
    if session:
        return progress_payload(session)
    empty = progress_payload(Session())
    empty["note"] = ""
    empty["session_id"] = None
    return empty


@app.post("/api/session/start")
async def session_start(
    payload: dict | None = None,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    payload = payload or {}
    user = _optional_user(authorization, x_karma_token)
    force_new = bool(payload.get("force_new"))
    if user and user.role == "patient":
        try:
            from karma.notes import (
                latest_complete_for_patient,
                latest_open_for_patient,
                resolve_session,
            )

            found = None
            existing = (payload.get("session_id") or "").strip()
            if existing:
                cand = resolve_session(existing)
                if cand and cand.patient_user_id == user.id:
                    found = cand
            if not found and not force_new:
                found = latest_open_for_patient(user.id)
            if found and found.turns and not found.complete and not force_new:
                return resume_session(found)
            if not force_new and not existing and not found:
                complete = latest_complete_for_patient(user.id)
                if complete:
                    out = resume_session(complete)
                    out["already_complete"] = True
                    return out
        except Exception:
            pass

    from karma.demographics import age_years, age_from_profile
    if payload.get("age") is not None and age_years(payload["age"]) is None:
        raise HTTPException(422,"Age must be a whole number between 0 and 130")
    session = get_or_create(None)
    assigned = (payload.get("assigned_to") or "").strip() or None
    assigned_name = (payload.get("clinician_name") or payload.get("assigned_name") or "").strip() or None

    if user and user.role == "patient":
        session.patient_user_id = user.id
        try:
            from karma.db import get_profile, db_available
            profile = get_profile(user.id) if db_available() else None
            session.patient_age = age_from_profile(profile)
        except Exception:
            pass
        if not payload.get("name"):
            session.patient_name = user.name
        if not assigned:
            try:
                from karma.db import get_profile

                profile = get_profile(user.id)
                cid = (profile or {}).get("clinician_id")
                if cid:
                    assigned = str(cid)
            except Exception:
                pass
        try:
            from karma.notes import drop_empty_for_patient

            drop_empty_for_patient(user.id)
            # Mood MVP intakes are independent — never seed from prior sessions.
            session.prior_notes = []
            session.prior_memory = {}
        except Exception:
            session.prior_notes = []
            session.prior_memory = {}

    if payload.get("name"):
        session.patient_name = str(payload["name"])[:80]
    if payload.get("age") is not None:
        session.patient_age = age_years(payload["age"])
    if session.patient_age is not None:
        session.store_normalized_answer("AGE01",normalized=str(session.patient_age),source="demographic",
            evidence="Age supplied in intake demographics",asked="Age at assessment (completed years)")
    if payload.get("sex"):
        session.patient_sex = str(payload["sex"])[:1].upper()
    if payload.get("appointment"):
        session.appointment = str(payload["appointment"])[:40]

    if assigned:
        session.assigned_to = assigned
        match = _clinician_row(assigned)
        session.assigned_name = assigned_name or (match["name"] if match else None)

    return await start_session(
        app.state.azure,
        session,
        language_code=None,
    )


def _bind_patient(session, authorization: str | None, x_karma_token: str | None) -> None:
    user = _optional_user(authorization, x_karma_token)
    if user and user.role == "patient" and not session.patient_user_id:
        session.patient_user_id = user.id
        if not session.patient_name:
            session.patient_name = user.name


@app.post("/api/session/message")
async def session_message(
    payload: dict,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    """Text-only patient turn. Voice/audio fields in the payload are ignored."""
    session = get_or_create(payload.get("session_id"))
    session.language_code = "en-IN"
    _bind_patient(session, authorization, x_karma_token)
    text = (payload.get("text") or "").strip()
    if not text:
        raise HTTPException(400, "text required")
    try:
        result = await handle_patient_message(
            app.state.azure,
            session,
            text,
            source="text",
            want_chips=bool(payload.get("want_chips", True)),
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, str(exc)) from exc
    # Strip any leftover voice-oriented fields from the public response.
    result.pop("tts_language", None)
    result.pop("audio", None)
    result.pop("audio_url", None)
    return result


@app.post("/api/session/voice_stream")
async def session_voice_stream(
    payload: dict,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    raise HTTPException(410, VOICE_DISABLED_DETAIL)


@app.post("/api/clinician/session/{session_id}/assign")
async def assign_session(
    session_id: str,
    payload: dict,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_staff(authorization, x_karma_token)
    if user.role not in ("admin", "clinician"):
        raise HTTPException(403, "only admin/clinician can assign")
    session = _load_session(session_id)
    target = payload.get("assigned_to")
    session.assigned_to = target
    match = _clinician_row(target)
    session.assigned_name = match["name"] if match else None
    try:
        from karma.notes import refresh_and_save

        refresh_and_save(session)
    except Exception:
        pass
    return {"ok": True, "assigned_to": target, "assigned_name": session.assigned_name}


@app.get("/api/clinician/sessions")
async def clinician_sessions(
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_staff(authorization, x_karma_token)
    from karma.notes import group_patient_profiles, is_useful, list_useful_intakes

    seen: set[str] = set()
    records: list[dict] = []
    for s in SESSIONS.values():
        if not is_useful(s):
            continue
        if user.role == "clinician" and (not s.assigned_to or s.assigned_to != user.id):
            continue
        seen.add(s.id)
        cached = RECORD_CACHE.get(s.id)
        record = cached[1] if cached else None
        row = patient_header(s, record)
        triggered = bool(
            getattr(s, "safety_triggered", False)
            or "safety_triggered" in {str(x).lower() for x in (s.safety_flags or [])}
        )
        urgent = bool(
            triggered
            or set(s.safety_flags) & {"suicidality", "violence", "psychosis"}
        )
        row.update(
            {
                "session_id": s.id,
                "note": s.note or row.get("intakeNote") or "",
                "turn_count": len(s.turns),
                "answered_count": len(s.answers),
                "language_code": s.language_code,
                "safety_flags": s.safety_flags,
                "safety_triggered": triggered,
                "assigned_to": s.assigned_to,
                "immediate_attention": urgent,
                "has_formulation": record is not None,
            }
        )
        if triggered:
            row["safety"] = "red"
            row["safetyLabel"] = "Safety triggered"
            row["impression"] = row.get("impression") or "Safety triggered"
            row["direction"] = row.get("direction") or "Safety triggered"
        records.append(row)

    stored = list_useful_intakes(clinician_id=user.id, staff=user.role != "clinician")
    for rec in stored:
        sid = rec.get("session_id")
        if not sid or sid in seen:
            continue
        if user.role == "clinician" and rec.get("assigned_to") != user.id:
            continue
        seen.add(sid)
        meta = rec.get("clinician_meta") if isinstance(rec.get("clinician_meta"), dict) else {}
        dx = rec.get("impression") or meta.get("impression")
        if not dx:
            from karma.clinical import impression_from_stored

            dx, _ = impression_from_stored(
                rec.get("answers"),
                rec.get("safety_flags"),
                diagnosis=rec.get("diagnosis") or meta.get("diagnosis"),
                diagnosis_report=rec.get("diagnosis_report") or meta.get("diagnosis_report"),
                complete=bool(rec.get("complete")),
                mood_route_version=meta.get("mood_route_version") or "legacy_mood_v1",
                assessment_config=rec.get("assessment_config") or meta.get("assessment_config"),
            )
        flags = set(rec.get("safety_flags") or [])
        triggered = bool(
            rec.get("safety_triggered")
            or meta.get("safety_triggered")
            or "safety_triggered" in {str(x).lower() for x in flags}
        )
        urgent = bool(triggered or flags & {"suicidality", "violence", "psychosis"})
        if triggered and (not dx or dx in {"Intake in progress", "Mood intake"}):
            dx = "Safety triggered"
        records.append(
            {
                "id": sid,
                "session_id": sid,
                "patient_user_id": rec.get("patient_user_id"),
                "name": rec.get("patient_name") or f"Intake {sid[:6]}",
                "note": rec.get("note") or "",
                "latest_note": rec.get("note") or "",
                "complete": rec.get("complete"),
                "coverage_pct": rec.get("coverage_pct") or 0,
                "safety_flags": list(flags),
                "safety_triggered": triggered,
                "safety": "red" if urgent else "clear",
                "safetyLabel": (
                    "Safety triggered"
                    if triggered
                    else ("Flagged" if flags else "Clear")
                ),
                "direction": dx,
                "impression": dx,
                "intake": {
                    "label": "Complete" if rec.get("complete") else "In progress",
                    "tone": "green" if rec.get("complete") else "amber",
                },
                "created_at": rec.get("created_at"),
                "assigned_to": rec.get("assigned_to"),
                "answered_count": rec.get("answered_count") or 0,
                "immediate_attention": urgent,
                "has_formulation": False,
                "appointment": "unscheduled",
                "scales": [],
            }
        )

    patients = group_patient_profiles(records)
    return {
        "sessions": patients,
        "patients": patients,
        "role": user.role,
        "user": {"id": user.id, "name": user.name, "role": user.role},
    }


@app.get("/api/clinician/patient/{patient_id}")
async def clinician_patient(
    patient_id: str,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_staff(authorization, x_karma_token)
    from karma.notes import for_patient, for_session, memory_for

    calls = for_patient(patient_id)
    if not calls:
        one = for_session(patient_id)
        if one and not one.get("dropped"):
            calls = [one]
    if user.role == "clinician":
        calls = [c for c in calls if not c.get("assigned_to") or c.get("assigned_to") == user.id]
    if not calls:
        raise HTTPException(404, "no calls for this patient")
    latest = _load_session(calls[0]["session_id"])
    _clinician_owns(user, latest)
    header = patient_header(latest)
    header["calls"] = [
        {
            "session_id": c.get("session_id"),
            "when": c.get("created_at"),
            "note": c.get("note") or "",
            "complete": bool(c.get("complete")),
        }
        for c in calls
    ]
    header["call_count"] = len(calls)
    return {
        "patient": header,
        "memory": memory_for(patient_id),
        "latest_session_id": latest.id,
        "view_role": user.role,
    }


@app.get("/api/clinician/session/{session_id}/packet.md", response_class=PlainTextResponse)
async def clinician_packet_md(
    session_id: str,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_staff(authorization, x_karma_token)
    session = _load_session(session_id)
    _clinician_owns(user, session)
    session.doctor_packet = build_doctor_packet(session)
    return packet_markdown_for_role(session.doctor_packet, user.role)


@app.get("/api/clinician/session/{session_id}/packet.json")
async def clinician_packet_json(
    session_id: str,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_staff(authorization, x_karma_token)
    session = _load_session(session_id)
    _clinician_owns(user, session)
    session.doctor_packet = build_doctor_packet(session)
    packet = dict(session.doctor_packet)
    packet["view_role"] = user.role
    if user.role == "nurse":
        packet = {
            "title": packet["title"],
            "session_id": packet["session_id"],
            "view_role": "nurse",
            "patient_narrative": packet.get("patient_narrative"),
            "safety": packet.get("safety"),
            "function": packet.get("function"),
            "questionnaire_completion": {
                "unresolved_gaps": packet["questionnaire_completion"]["unresolved_gaps"],
                "answered_count": packet["questionnaire_completion"]["answered_count"],
            },
        }
    elif user.role == "admin":
        packet = {
            "title": packet["title"],
            "session_id": packet["session_id"],
            "view_role": "admin",
            "generated_at": packet["generated_at"],
            "safety": packet.get("safety"),
            "pathway_suggestion": packet.get("pathway_suggestion"),
            "questionnaire_completion": packet.get("questionnaire_completion"),
            "patient_narrative": (packet.get("patient_narrative") or "")[:500],
        }
    return packet


@app.get("/api/clinician/session/{session_id}/record")
async def clinician_record(
    session_id: str,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    """Full provisional formulation for the clinician console."""
    user = require_staff(authorization, x_karma_token)
    session = _load_session(session_id)
    _clinician_owns(user, session)
    cached = RECORD_CACHE.get(session.id)
    use_cache = bool(cached and cached[0] == len(session.turns))
    if use_cache:
        # Older compact saves left findings without quotes — rebuild once so
        # transcript backfill can restore evidence for the clinician UI.
        findings = ((cached[1].get("mvp_cds") or {}).get("findings") or [])
        if findings and all(not (f.get("evidence") or f.get("raw")) for f in findings):
            use_cache = False
    if use_cache:
        record = cached[1]
    else:
        record = await build_clinical_record(app.state.azure, session)
        # Only cache a formulation that actually built. Caching a degraded one
        # pins the failure until the patient speaks again, so a single dropped
        # call would leave the console empty for the rest of the session.
        if not record.get("degraded"):
            RECORD_CACHE[session.id] = (len(session.turns), record)
    session.doctor_packet = build_doctor_packet(session)
    from karma.notes import for_patient, is_useful, memory_for, signoff_for
    from karma.clinical import impression_from_stored

    header = patient_header(session, record)
    # Prefer CDS direction on the open record so the rail matches the summary.
    if record.get("impression") or record.get("direction"):
        header["impression"] = record.get("impression") or record.get("direction")
        header["direction"] = record.get("direction") or record.get("impression")
    header["sign_off"] = signoff_for(session.id)
    header["memory"] = memory_for(session.patient_user_id)

    # All useful intakes for this patient, newest first — for the previous-intakes rail.
    calls: list[dict] = []
    seen_calls: set[str] = set()
    if session.patient_user_id:
        for c in for_patient(session.patient_user_id, useful_only=False):
            if not is_useful(rec=c) and c.get("session_id") != session.id:
                continue
            sid = c.get("session_id")
            if not sid or sid in seen_calls:
                continue
            if user.role == "clinician" and c.get("assigned_to") and c.get("assigned_to") != user.id:
                continue
            seen_calls.add(sid)
            cdx = c.get("impression") or ""
            if not cdx:
                try:
                    cdx, _ = impression_from_stored(
                        c.get("answers"),
                        c.get("safety_flags"),
                        diagnosis=c.get("diagnosis"),
                        complete=bool(c.get("complete")),
                    )
                except Exception:
                    cdx = ""
            calls.append(
                {
                    "session_id": sid,
                    "when": c.get("created_at"),
                    "note": c.get("note") or "",
                    "complete": bool(c.get("complete")),
                    "coverage_pct": c.get("coverage_pct") or 0,
                    "impression": cdx,
                }
            )
    if session.id not in seen_calls:
        calls.insert(
            0,
            {
                "session_id": session.id,
                "when": session.created_at,
                "note": session.note or "",
                "complete": bool(session.complete),
                "coverage_pct": session.coverage_pct(),
                "impression": header.get("impression") or header.get("direction") or "",
            },
        )
    calls.sort(key=lambda r: r.get("when") or 0, reverse=True)
    header["calls"] = calls
    header["call_count"] = len(calls)
    header["notes"] = calls
    return {
        "record": record,
        "patient": header,
        "view_role": user.role,
        "sign_off": header["sign_off"],
    }


@app.post("/api/clinician/session/{session_id}/ask")
async def clinician_ask(
    session_id: str,
    payload: dict,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_staff(authorization, x_karma_token)
    session = _load_session(session_id)
    _clinician_owns(user, session)
    question = (payload.get("question") or "").strip()
    if not question:
        raise HTTPException(400, "question required")
    session.doctor_packet = build_doctor_packet(session)
    try:
        answer = await ask_record(app.state.azure, session.doctor_packet, question, user.role)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, str(exc)) from exc
    return {"answer": answer, "session_id": session.id}


@app.post("/api/clinician/session/{session_id}/causality-review")
async def clinician_causality_review(
    session_id: str,
    payload: dict | None = None,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    from datetime import datetime, timezone
    from copy import deepcopy
    from karma.causality import SOURCES, DECISIONS, evidence_hash, scoped_evidence_hash
    from karma.mood_mvp_questions import EPISODE_REVIEW_ROUTES, causal_scopes_for_answers
    from karma.notes import refresh_and_save

    user = require_staff(authorization, x_karma_token)
    if user.role != "clinician":
        raise HTTPException(403, "causality decisions require a clinician")
    session = _load_session(session_id)
    _clinician_owns(user, session)
    payload = payload or {}
    source, decision = payload.get("source"), payload.get("decision")
    scope = payload.get("episode_scope")
    chronic_scope=scope=="chronic_pattern"
    menstrual_scope=scope=="menstrual_pattern"
    from karma.chronic_exclusions import REVIEW_SOURCES,review_hash
    allowed_sources=REVIEW_SOURCES if chronic_scope else SOURCES
    allowed_decisions={"BETTER_EXPLANATION","NO_BETTER_EXPLANATION","UNRESOLVED"} if chronic_scope and source=="psychosis" else DECISIONS
    rationale = payload.get("rationale")
    rationale = rationale.strip() if isinstance(rationale, str) else ""
    if not isinstance(source, str) or not isinstance(decision, str) or source not in allowed_sources or decision not in allowed_decisions or not rationale or len(rationale) > 2000:
        raise HTTPException(400, "valid source, LIKELY/UNLIKELY/UNRESOLVED decision and rationale (1–2000 characters) required")
    if menstrual_scope:
        from karma.menstrual_exclusions import active as menstrual_active,review_hash as menstrual_review_hash
        if not menstrual_active(session.answers,session.mood_route_version):
            raise HTTPException(409,"Establish an applicable menstrual presentation before menstrual causal review")
        snapshot=menstrual_review_hash(session.answers)
    elif chronic_scope:
        view=session.mood_assessment().get("chronic_exclusions") or {}
        if not view.get("applicable"):
            raise HTTPException(409,"Establish the chronic pattern and duration before whole-period exclusion review")
        snapshot=review_hash(session.answers)
    elif session.mood_route_version in EPISODE_REVIEW_ROUTES:
        if scope not in causal_scopes_for_answers(session.answers):
            raise HTTPException(400, "A valid assessed episode_scope is required")
        snapshot = scoped_evidence_hash(session.answers, scope)
    else:
        if scope is not None:
            raise HTTPException(400, "This intake uses a single assessed-period review")
        snapshot = evidence_hash(session.answers)
    if payload.get("evidence_hash") != snapshot:
        raise HTTPException(409, "Evidence changed; reload and review the current answers")
    staged = deepcopy(session)
    review = {
        "source": "clinician", "decision": decision, "rationale": rationale,
        "clinician_id": user.id, "clinician_name": user.name,
        "reviewed_at": datetime.now(timezone.utc).isoformat(), "evidence_hash": snapshot,
    }
    if scope:
        review["episode_scope"] = scope
        staged.causality_reviews.setdefault(scope, {})[source] = review
    else:
        staged.causality_reviews[source] = review
    staged.causality_reviews.setdefault("_history", []).append({**review, "causal_source": source})
    staged.cds_ai_rationale = None
    staged.doctor_packet = None
    staged.patient_summary = ""
    staged.patient_topic = ""
    report = staged.finalize_diagnosis()
    try:
        refresh_and_save(staged, require_persistence=True)
    except Exception as exc:
        raise HTTPException(503, "Causality review could not be confirmed saved; reload before retrying") from exc
    session.__dict__.update(staged.__dict__)
    RECORD_CACHE.pop(session.id, None)
    return {"ok": True, "assessment": report, "review": review}


@app.post("/api/clinician/session/{session_id}/psychosis-review")
async def clinician_psychosis_review(
    session_id: str,
    payload: dict | None = None,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    from copy import deepcopy
    from datetime import datetime, timezone
    from karma.causality import evidence_hash
    from karma.mood_mvp_questions import EPISODE_REVIEW_ROUTES
    from karma.psychosis import REVIEW_DECISIONS, TIMING_FIELDS
    from karma.notes import refresh_and_save

    user = require_staff(authorization, x_karma_token)
    session = _load_session(session_id)
    _clinician_owns(user, session)
    if user.role != "clinician":
        raise HTTPException(403, "Psychosis review requires a clinician")
    if session.mood_route_version not in EPISODE_REVIEW_ROUTES:
        raise HTTPException(400, "This intake uses the earlier psychosis review policy")
    payload = payload or {}
    decision = payload.get("decision")
    rationale = payload.get("rationale")
    if not isinstance(decision, str) or decision not in REVIEW_DECISIONS or not isinstance(rationale, str) or not rationale.strip() or len(rationale) > 2000:
        raise HTTPException(400, "A valid decision and clinical rationale are required")
    findings = payload.get("timing_findings") or {}
    if not isinstance(findings, dict):
        raise HTTPException(400, "timing_findings must be an object")
    for qid, value in findings.items():
        if qid not in TIMING_FIELDS:
            raise HTTPException(400, "Unknown timing question")
        allowed = TIMING_FIELDS[qid][1]
        if allowed is None:
            valid = type(value) is int and value >= 0
        else:
            valid = isinstance(value, str) and value in allowed
        if not valid:
            raise HTTPException(400, "Invalid clinician timing finding")
    snapshot = evidence_hash(session.answers)
    if payload.get("evidence_hash") != snapshot:
        raise HTTPException(409, "Evidence changed; reload and review the current answers")
    staged = deepcopy(session)
    review = {
        "source": "clinician", "decision": decision, "rationale": rationale.strip(),
        "timing_findings": findings, "clinician_id": user.id, "clinician_name": user.name,
        "reviewed_at": datetime.now(timezone.utc).isoformat(), "evidence_hash": snapshot,
        "review_id": "PSYCHOSIS_COMPETING_EXPLANATION",
    }
    staged.causality_reviews["psychosis"] = review
    assessment_before = deepcopy(session.diagnosis_report or session.mood_assessment())
    staged.cds_ai_rationale = None
    staged.doctor_packet = None
    staged.patient_summary = ""
    staged.patient_topic = ""
    report = staged.finalize_diagnosis()
    staged.causality_reviews.setdefault("_psychosis_history", []).append({
        **deepcopy(review), "assessment_before": assessment_before, "assessment_after": deepcopy(report),
    })
    try:
        refresh_and_save(staged, require_persistence=True)
    except Exception as exc:
        raise HTTPException(503, "Psychosis review could not be confirmed saved; reload before retrying") from exc
    session.__dict__.update(staged.__dict__)
    RECORD_CACHE.pop(session.id, None)
    return {"ok": True, "assessment": report, "review": review}


@app.post("/api/clinician/session/{session_id}/psychosis-congruence")
async def clinician_psychosis_congruence(
    session_id: str, payload: dict | None = None,
    authorization: str | None = Header(default=None), x_karma_token: str | None = Header(default=None),
):
    from copy import deepcopy
    from datetime import datetime, timezone
    from karma.psychosis import MOOD_CONGRUENCE_VALUES, valid_phenomenology
    from karma.notes import refresh_and_save
    user = require_staff(authorization, x_karma_token)
    session = _load_session(session_id)
    _clinician_owns(user, session)
    if user.role != "clinician":
        raise HTTPException(403, "Mood congruence requires a clinician")
    if not session.assessment_configuration()["specifiers"]["psychotic_features"]["enabled"]:
        raise HTTPException(409, "Psychotic-features assessment is deferred for this interview")
    payload = payload or {}
    finding, rationale = payload.get("finding"), payload.get("rationale")
    if not isinstance(finding, str) or finding not in MOOD_CONGRUENCE_VALUES or not isinstance(rationale, str) or not rationale.strip() or len(rationale) > 2000:
        raise HTTPException(400, "A valid P04 mood-congruence finding and rationale are required")
    timing = session.mood_assessment()["psychosis_timing"]
    context = timing.get("mood_congruence")
    scope = (context or {}).get("episode_scope", "assessed_depression")
    if not context or context.get("status") == "not_applicable" or timing.get("during_activation_state" if scope == "assessed_activation" else "during_depression_state") != "PRESENT":
        raise HTTPException(409, "Establish psychosis during the assessed episode before recording P04")
    if payload.get("episode_scope", "assessed_depression") != scope:
        raise HTTPException(409, "The assessed episode changed; reload before recording P04")
    details = payload.get("phenomenology")
    if context.get("requires_phenomenology"):
        if not valid_phenomenology(details):
            raise HTTPException(400, "Record hallucinations, delusions and their clinical content for this episode")
        if finding != "UNCLEAR" and (not details["content"].strip() or not any(details[key] == "PRESENT" for key in ("hallucinations", "delusions"))):
            raise HTTPException(400, "Establish hallucinations or delusions and describe their content before determining mood congruence")
        if context.get("pdd_relationship_required") and payload.get("pdd_period_relation") not in ("YES", "NO", "UNSURE"):
            raise HTTPException(400, "Clarify whether this depressive episode belongs to the chronic presentation")
    if payload.get("evidence_hash") != context["evidence_hash"] or payload.get("context_hash") != context["context_hash"]:
        raise HTTPException(409, "Evidence or psychosis review changed; reload before recording P04")
    review = {"source": "clinician", "question_id": "P04", "episode_scope": scope,
        "finding": finding, "rationale": rationale.strip(), "clinician_id": user.id, "clinician_name": user.name,
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "evidence_hash": context["evidence_hash"], "context_hash": context["context_hash"]}
    if context.get("requires_phenomenology"):
        review["phenomenology"] = deepcopy(details)
        if context.get("pdd_relationship_required"):
            review["pdd_period_relation"] = payload["pdd_period_relation"]
    staged = deepcopy(session)
    staged.causality_reviews["psychosis_congruence"] = review
    assessment_before = deepcopy(session.diagnosis_report or session.mood_assessment())
    staged.cds_ai_rationale = None
    staged.doctor_packet = None
    staged.patient_summary = ""
    staged.patient_topic = ""
    report = staged.finalize_diagnosis()
    staged.causality_reviews.setdefault("_psychosis_congruence_history", []).append({
        **deepcopy(review), "assessment_before": assessment_before, "assessment_after": deepcopy(report),
    })
    try:
        refresh_and_save(staged, require_persistence=True)
    except Exception as exc:
        raise HTTPException(503, "Mood congruence could not be confirmed saved; reload before retrying") from exc
    session.__dict__.update(staged.__dict__)
    RECORD_CACHE.pop(session.id, None)
    return {"ok": True, "assessment": report, "review": review}


@app.post("/api/clinician/session/{session_id}/specifier-review")
async def clinician_additional_specifier_review(
    session_id: str, payload: dict | None = None,
    authorization: str | None = Header(default=None), x_karma_token: str | None = Header(default=None),
):
    from copy import deepcopy
    from datetime import datetime, timezone
    from karma.notes import refresh_and_save
    from karma.specifier_review import SUPPORTED, determination_errors, field_errors
    user = require_staff(authorization, x_karma_token)
    session = _load_session(session_id)
    _clinician_owns(user, session)
    if user.role != "clinician":
        raise HTTPException(403, "Specifier establishment requires a clinician")
    payload = payload or {}
    identifier, decision, rationale = payload.get("specifier"), payload.get("decision"), payload.get("rationale")
    if not isinstance(identifier, str) or identifier not in SUPPORTED:
        raise HTTPException(400, "Unsupported clinician assessment")
    if decision not in ("CONFIRM", "NOT_SUPPORTED", "DEFER") or not isinstance(rationale, str) or not rationale.strip() or len(rationale) > 2000:
        raise HTTPException(400, "Choose a determination and provide a clinical rationale")
    before = session.mood_assessment()
    context = next((finding for finding in (before.get("additional_specifiers") or {}).values()
        if finding.get("id") == identifier and finding.get("target_disorder") == payload.get("target_disorder")), {})
    if context.get("status") == "deferred" or not context.get("applicable"):
        raise HTTPException(409, "This specifier is deferred or not applicable to the assessed disorder")
    if payload.get("evidence_hash") != context.get("evidence_hash") or payload.get("target_disorder") != context.get("target_disorder"):
        raise HTTPException(409, "Evidence or the underlying disorder changed; reload before reviewing")
    findings = payload.get("findings", {})
    if not isinstance(findings, dict):
        raise HTTPException(400, "Clinical findings must be supplied as an object")
    invalid_fields = field_errors(findings, context.get("review_fields") or [])
    if invalid_fields:
        raise HTTPException(400, " ".join(invalid_fields))
    errors = determination_errors(identifier, decision, findings, context)
    if errors:
        raise HTTPException(400, " ".join(errors))
    review = {"source": "clinician", "specifier": identifier, "decision": decision, "rationale": rationale.strip(),
        "findings": deepcopy(findings), "target_disorder": context["target_disorder"], "evidence_hash": context["evidence_hash"],
        "episode_scope": context.get("episode_scope"),
        "window_end": context.get("window_end"), "clinician_id": user.id, "clinician_name": user.name,
        "reviewed_at": datetime.now(timezone.utc).isoformat()}
    staged = deepcopy(session)
    staged.causality_reviews[context.get("review_key", "specifier_" + identifier)] = review
    staged.cds_ai_rationale = None
    staged.doctor_packet = None
    staged.patient_summary = ""
    staged.patient_topic = ""
    report = staged.finalize_diagnosis()
    staged.causality_reviews.setdefault("_specifier_review_history", []).append({
        **deepcopy(review), "assessment_before": deepcopy(before), "assessment_after": deepcopy(report)})
    try:
        refresh_and_save(staged, require_persistence=True)
    except Exception as exc:
        raise HTTPException(503, "Specifier review could not be confirmed saved; reload before retrying") from exc
    session.__dict__.update(staged.__dict__)
    RECORD_CACHE.pop(session.id, None)
    return {"ok": True, "assessment": report, "review": review}


@app.post("/api/clinician/session/{session_id}/remission-review")
@app.post("/api/clinician/session/{session_id}/bipolar-remission-review")
async def clinician_bipolar_remission_review(
    session_id: str, payload: dict | None = None,
    authorization: str | None = Header(default=None), x_karma_token: str | None = Header(default=None),
):
    from copy import deepcopy
    from datetime import datetime, timezone
    from karma.bipolar_remission import DECISIONS, confirmation_ready
    from karma.causality import evidence_hash
    from karma.notes import refresh_and_save
    user = require_staff(authorization, x_karma_token)
    session = _load_session(session_id)
    _clinician_owns(user, session)
    if user.role != "clinician":
        raise HTTPException(403, "Remission determination requires a clinician")
    payload = payload or {}
    decision, rationale = payload.get("decision"), payload.get("rationale")
    if not isinstance(decision, str) or decision not in DECISIONS or not isinstance(rationale, str) or not rationale.strip() or len(rationale) > 2000:
        raise HTTPException(400, "A valid remission determination and clinical rationale are required")
    before = session.mood_assessment()
    extended = "remission_assessments" in before
    context = next((c for c in before.get("remission_assessments", []) if c["target_disorder"] == payload.get("target_disorder")), None) if extended else before.get("remission_assessment")
    if extended and context is None:
        raise HTTPException(409, "Select an applicable enabled disorder remission assessment")
    if (context or {}).get("status") == "deferred":
        raise HTTPException(409, "Remission assessment is deferred for this interview")
    if not (context or {}).get("applicable"):
        raise HTTPException(409, "Remission review is not applicable to this assessed episode")
    snapshot = evidence_hash(session.answers)
    if payload.get("evidence_hash") != snapshot:
        raise HTTPException(409, "Evidence changed; reload before reviewing remission")
    no_episode, no_residual = payload.get("current_full_episode_absent"), payload.get("residual_symptoms_absent")
    if extended:
        from karma.remission_extensions import validation_errors
        errors = validation_errors(decision, payload.get("findings"), context)
        if errors:
            raise HTTPException(400, " ".join(errors))
    elif not confirmation_ready(session.answers, decision, no_episode, no_residual):
        raise HTTPException(400, "Confirmation requires residual-symptom and duration evidence and clinician confirmation that no current full episode is present; full remission also requires no significant residual symptoms")
    review = {"source": "clinician", "decision": decision, "rationale": rationale.strip(),
        "current_full_episode_absent": no_episode is True, "residual_symptoms_absent": no_residual is True,
        "clinician_id": user.id, "clinician_name": user.name, "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "evidence_hash": snapshot, "basis": "clinician_determination"}
    staged = deepcopy(session)
    if extended:
        review.update(ruleset=context["ruleset"], target_disorder=context["target_disorder"], episode_scope=context["episode_scope"],
            episode_type=context["episode_type"], findings=deepcopy(payload["findings"]))
    staged.causality_reviews[context["review_key"] if extended else "bipolar_remission"] = review
    staged.cds_ai_rationale = None
    staged.doctor_packet = None
    staged.patient_summary = ""
    staged.patient_topic = ""
    report = staged.finalize_diagnosis()
    staged.causality_reviews.setdefault("_bipolar_remission_history", []).append({
        **deepcopy(review), "assessment_before": deepcopy(before), "assessment_after": deepcopy(report)})
    try:
        refresh_and_save(staged, require_persistence=True)
    except Exception as exc:
        raise HTTPException(503, "Remission review could not be confirmed saved; reload before retrying") from exc
    session.__dict__.update(staged.__dict__)
    RECORD_CACHE.pop(session.id, None)
    return {"ok": True, "assessment": report, "review": review}


@app.post("/api/clinician/session/{session_id}/context-specifier-review")
@app.post("/api/clinician/session/{session_id}/mdd-context-specifier-review")
async def clinician_mdd_context_specifier_review(
    session_id: str, payload: dict | None = None,
    authorization: str | None = Header(default=None), x_karma_token: str | None = Header(default=None),
):
    from copy import deepcopy
    from datetime import datetime, timezone
    from karma.mdd_context_specifiers import DECISIONS, SPECIFIERS, RULESET, onset_timing_valid
    from karma.causality import evidence_hash
    from karma.notes import refresh_and_save
    user = require_staff(authorization, x_karma_token)
    session = _load_session(session_id)
    _clinician_owns(user, session)
    if user.role != "clinician":
        raise HTTPException(403, "Specifier determination requires a clinician")
    payload = payload or {}
    specifier, decision, rationale = payload.get("specifier"), payload.get("decision"), payload.get("rationale")
    if not isinstance(specifier, str) or specifier not in SPECIFIERS or not isinstance(decision, str) or decision not in DECISIONS or not isinstance(rationale, str) or not rationale.strip() or len(rationale) > 2000:
        raise HTTPException(400, "A valid seasonal/peripartum specifier, decision and clinical rationale are required")
    before = session.mood_assessment()
    finding = (before.get("context_specifiers") or {}).get(specifier)
    if finding and finding["status"] == "deferred":
        raise HTTPException(409, "This specifier assessment is deferred for this interview")
    if not finding or finding["status"] in {"not_applicable", "deferred"}:
        raise HTTPException(409, "Establish the applicable mood disorder/episode before determining this specifier")
    snapshot = evidence_hash(session.answers)
    if payload.get("evidence_hash") != snapshot:
        raise HTTPException(409, "Evidence changed; reload before reviewing this specifier")
    structured = finding.get("requires_structured_findings") is True
    findings = payload.get("findings", {})
    if structured:
        from karma.specifier_review import determination_errors, field_errors
        if payload.get("target_disorder") != finding.get("target_disorder"):
            raise HTTPException(409, "The underlying disorder changed; reload before reviewing")
        if not isinstance(findings, dict):
            raise HTTPException(400, "Clinical findings must be supplied as an object")
        if specifier == "peripartum_onset":
            findings = {**findings, **{key: payload.get(key) for key in ("onset_phase", "onset_interval", "onset_unit")}}
        errors = field_errors(findings, finding.get("review_fields") or []) + determination_errors(specifier, decision, findings, finding)
        if errors:
            raise HTTPException(400, " ".join(errors))
    phase, interval, unit = payload.get("onset_phase"), payload.get("onset_interval"), payload.get("onset_unit")
    if specifier == "peripartum_onset" and decision == "CONFIRM":
        if not onset_timing_valid(phase, interval, unit):
            raise HTTPException(400, "Peripartum confirmation requires pregnancy/postpartum onset phase and clinical timing evidence")
    review = {"source": "clinician", "specifier": specifier, "episode_scope": "assessed_depression",
        "decision": decision, "rationale": rationale.strip(), "ruleset": RULESET,
        "clinician_id": user.id, "clinician_name": user.name,
        "reviewed_at": datetime.now(timezone.utc).isoformat(), "evidence_hash": snapshot}
    if structured:
        review.update(episode_scope=finding["episode_scope"], target_disorder=finding["target_disorder"],
            ruleset=finding["ruleset"], findings=deepcopy(findings), window_end=finding.get("window_end"))
        if specifier == "peripartum_onset":
            review["episode_type"] = finding["episode_type"]
    if specifier == "peripartum_onset" and decision == "CONFIRM":
        anchor = "into pregnancy" if phase == "PREGNANCY" else "after delivery"
        review.update(onset_phase=phase, onset_interval=interval, onset_unit=unit,
            onset_timing=f"{interval} {unit.lower()} {anchor}")
    staged = deepcopy(session)
    staged.causality_reviews.setdefault("mdd_context_specifiers", {})[specifier] = review
    staged.cds_ai_rationale = None
    staged.doctor_packet = None
    staged.patient_summary = ""
    staged.patient_topic = ""
    report = staged.finalize_diagnosis()
    staged.causality_reviews.setdefault("_mdd_context_specifier_history", []).append({
        **deepcopy(review), "assessment_before": deepcopy(before), "assessment_after": deepcopy(report),
    })
    try:
        refresh_and_save(staged, require_persistence=True)
    except Exception as exc:
        raise HTTPException(503, "Specifier review could not be confirmed saved; reload before retrying") from exc
    session.__dict__.update(staged.__dict__)
    RECORD_CACHE.pop(session.id, None)
    return {"ok": True, "assessment": report, "review": review}


@app.post("/api/clinician/session/{session_id}/adjustment-review")
async def clinician_adjustment_review(session_id:str,payload:dict|None=None,
    authorization:str|None=Header(default=None),x_karma_token:str|None=Header(default=None)):
    from copy import deepcopy
    from datetime import datetime,timezone
    from karma.mood_mvp_questions import PDD_REVIEW_ROUTES
    from karma.adjustment import adjustment_review_hash,supported_review_ready
    from karma.notes import refresh_and_save
    user=require_staff(authorization,x_karma_token)
    session=_load_session(session_id)
    _clinician_owns(user,session)
    if user.role!="clinician":
        raise HTTPException(403,"Adjustment determinations require a clinician")
    if session.mood_route_version not in PDD_REVIEW_ROUTES or (session.answers.get("ST01") or {}).get("value")!="YES":
        raise HTTPException(409,"A reported stressor reaction in the current pathway is required")
    payload=payload or {}
    decision,rationale=payload.get("decision"),payload.get("rationale")
    if not isinstance(decision,str) or decision not in {"SUPPORTED","NOT_SUPPORTED","DEFER"} or not isinstance(rationale,str) or not rationale.strip() or len(rationale)>2000:
        raise HTTPException(400,"Choose a valid determination and provide a clinical rationale")
    snapshot=adjustment_review_hash(session.answers,session.causality_reviews)
    if payload.get("evidence_hash")!=snapshot:
        raise HTTPException(409,"Clinical evidence or competing-disorder review changed; reload before reviewing")
    report=session.mood_assessment()
    if decision=="SUPPORTED":
        if not supported_review_ready(payload):
            raise HTTPException(400,"Resolve clinical significance, stressor timing, duration, competing disorders, exacerbation and grief/trauma before supporting adjustment")
        required=("no_better_explanation","not_exacerbation","grief_trauma_reviewed","clinically_significant_reaction")
        if any(payload.get(key) is not True for key in required):
            raise HTTPException(400,"Explicit clinical significance, competing-disorder, exacerbation and grief/trauma determinations are required")
        if payload.get("onset")!="met" or payload.get("continuation")!="met" or type(payload.get("chronic_reaction")) is not bool:
            raise HTTPException(400,"Resolve onset and continuation and explicitly record whether the reaction is chronic")
        for key in ("stressor_description","reaction_duration"):
            if not isinstance(payload.get(key),str) or not payload[key].strip() or len(payload[key])>2000:
                raise HTTPException(400,"Record the identifiable stressor and the reaction's own duration")
        if report["adjustment_assessment"]["competing_mood_evidence"]:
            raise HTTPException(409,"Existing full mood criteria concern the same reaction; reconcile them before confirming adjustment")
        if any(view.get("blocks_primary_mood_diagnosis") for view in report["episode_exclusions"].values()) or report["chronic_exclusions"]["causal_state"]=="not_met" or report["chronic_exclusions"]["psychosis_state"]=="not_met":
            raise HTTPException(409,"A supported causal/psychotic explanation needs reconciliation before confirming adjustment")
    staged=deepcopy(session)
    allowed=("onset","continuation","chronic_reaction","reaction_duration","stressor_description","no_better_explanation","not_exacerbation","grief_trauma_reviewed","clinically_significant_reaction")
    review={"source":"clinician","clinician_id":user.id,"clinician_name":user.name,"decision":decision,
        "rationale":rationale.strip(),"reviewed_at":datetime.now(timezone.utc).isoformat(),"evidence_hash":snapshot,
        **{key:payload.get(key) for key in allowed}}
    staged.causality_reviews["adjustment"]=review
    staged.causality_reviews.setdefault("_adjustment_history",[]).append(deepcopy(review))
    staged.cds_ai_rationale=None; staged.doctor_packet=None; staged.patient_summary=""; staged.patient_topic=""
    assessment=staged.finalize_diagnosis()
    try:
        refresh_and_save(staged,require_persistence=True)
    except Exception as exc:
        raise HTTPException(503,"Adjustment review could not be confirmed saved; reload before retrying") from exc
    session.__dict__.update(staged.__dict__)
    RECORD_CACHE.pop(session.id,None)
    return {"ok":True,"assessment":assessment,"review":review}


@app.post("/api/clinician/session/{session_id}/sign-off")
async def clinician_signoff(
    session_id: str,
    payload: dict | None = None,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_staff(authorization, x_karma_token)
    session = _load_session(session_id)
    _clinician_owns(user, session)
    payload = payload or {}
    decision = (payload.get("decision") or "").strip().lower()
    if decision not in ("confirm", "modify", "reject"):
        raise HTTPException(400, "decision must be confirm, modify, or reject")
    comment = (payload.get("comment") or payload.get("reason") or "").strip()
    if decision != "confirm" and not comment:
        raise HTTPException(400, "a reason is required when you do not confirm")
    checklist = payload.get("checklist") or payload.get("reviewed") or []
    if not isinstance(checklist, list):
        checklist = []
    from karma.notes import save_signoff

    rec = save_signoff(
        {
            "session_id": session.id,
            "clinician_id": user.id,
            "clinician_name": user.name,
            "decision": decision,
            "comment": comment,
            "final_diagnosis": (payload.get("final_diagnosis") or "").strip(),
            "checklist": [str(x) for x in checklist][:12],
        }
    )
    return {"ok": True, "sign_off": rec}


@app.post("/api/clinician/session/{session_id}/annotation")
async def clinician_annotation(
    session_id: str,
    payload: dict | None = None,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_staff(authorization, x_karma_token)
    session = _load_session(session_id)
    _clinician_owns(user, session)
    payload = payload or {}
    from karma.notes import ANNOTATION_ACTIONS, save_annotation

    action = payload.get("action", "note")
    if not isinstance(action, str) or action.strip() not in ANNOTATION_ACTIONS:
        raise HTTPException(400, "supported annotation action required")
    action = action.strip()

    meta = save_annotation(
        session.id,
        {
            action: {
                "by": user.id,
                "name": user.name,
                "domain": payload.get("domain"),
                "score": payload.get("score"),
                "comment": payload.get("comment") or "",
                "at": __import__("time").time(),
            }
        },
    )
    return {"ok": True, "meta": meta}


@app.get("/api/clinician/stats")
async def clinician_stats(
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_staff(authorization, x_karma_token)
    if user.role != "admin":
        raise HTTPException(403, "admin only")
    total = len(SESSIONS)
    complete = sum(1 for s in SESSIONS.values() if s.complete)
    urgent = sum(
        1
        for s in SESSIONS.values()
        if set(s.safety_flags) & {"suicidality", "violence", "psychosis"}
    )
    by_lang: dict[str, int] = {}
    for s in SESSIONS.values():
        by_lang[s.language_code] = by_lang.get(s.language_code, 0) + 1
    return {
        "total": total,
        "complete": complete,
        "live": total - complete,
        "urgent": urgent,
        "by_language": by_lang,
        "users": list_users_public(),
    }
