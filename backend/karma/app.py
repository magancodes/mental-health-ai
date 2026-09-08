from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from karma.auth import authenticate, issue_token, list_users_public, revoke_token, user_from_token
from karma.azure_client import AzureClient
from karma.clinical import build_clinical_record, patient_header
from karma.config import get_settings
from karma.interviewer import ask_record, handle_patient_message, start_session, stream_voice_turn
from karma.packet import build_doctor_packet, packet_markdown_for_role
from karma.sarvam import SarvamClient, language_catalog, tts_language_for
from karma.session import SESSIONS, get_or_create

STATIC = Path(__file__).with_name("static")

# session_id -> (turn_count_at_build, record). The formulation is a real model
# call, so we only rebuild it when the conversation has actually moved on.
RECORD_CACHE: dict[str, tuple[int, dict]] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    app.state.http = httpx.AsyncClient(timeout=120.0)
    app.state.azure = AzureClient(settings, app.state.http)
    app.state.sarvam = SarvamClient(
        api_key=settings.sarvam_api_key or "",
        http=app.state.http,
        stt_model=settings.sarvam_stt_model,
        tts_model=settings.sarvam_tts_model,
        speaker=settings.sarvam_tts_speaker,
    )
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


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    return (STATIC / "index.html").read_text(encoding="utf-8")


@app.get("/docs", response_class=HTMLResponse)
async def docs() -> str:
    return (STATIC / "docs.html").read_text(encoding="utf-8")


@app.get("/api/health")
async def health():
    s = app.state.settings
    return {
        "ok": True,
        "chat_model": s.chat_model,
        "endpoint": s.openai_base,
        "sarvam": bool(s.sarvam_api_key),
        "voice": "sarvam" if s.sarvam_api_key else "browser",
        "sessions": len(SESSIONS),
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


@app.get("/api/auth/me")
async def auth_me(
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_user(authorization, x_karma_token)
    return {"user": {"id": user.id, "name": user.name, "role": user.role}}


@app.get("/api/voice/languages")
async def voice_languages():
    return {"languages": language_catalog()}


@app.post("/api/voice/stt")
async def voice_stt(
    file: UploadFile = File(...),
    language_code: str = Form("unknown"),
    mode: str = Form("transcribe"),
):
    if not app.state.settings.sarvam_api_key:
        raise HTTPException(503, "Sarvam API key not configured")
    audio = await file.read()
    if not audio:
        raise HTTPException(400, "empty audio")
    name = file.filename or "audio.wav"
    ctype = file.content_type or "audio/wav"
    # Hinglish chats: codemix reads more naturally for Gen-Z Hindi
    use_mode = mode or "transcribe"
    if language_code == "hi-IN" and use_mode == "transcribe":
        use_mode = "codemix"
    try:
        data = await app.state.sarvam.transcribe(
            audio,
            filename=name,
            content_type=ctype,
            language_code=language_code or "unknown",
            mode=use_mode,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, str(exc)) from exc
    detected = data.get("language_code") or language_code
    return {
        "transcript": (data.get("transcript") or "").strip(),
        "language_code": detected,
        "tts_language": tts_language_for(detected if detected != "unknown" else language_code),
        "request_id": data.get("request_id"),
        "mode": use_mode,
    }


@app.post("/api/voice/tts")
async def voice_tts(payload: dict):
    if not app.state.settings.sarvam_api_key:
        raise HTTPException(503, "Sarvam API key not configured")
    text = (payload.get("text") or "").strip()
    if not text:
        raise HTTPException(400, "text required")
    lang = payload.get("language_code") or "hi-IN"
    try:
        wav = await app.state.sarvam.synthesize(text, language_code=lang)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, str(exc)) from exc
    return Response(content=wav, media_type="audio/wav")


@app.post("/api/session/start")
async def session_start(payload: dict | None = None):
    payload = payload or {}
    session = get_or_create(None)
    if payload.get("assigned_to"):
        session.assigned_to = payload["assigned_to"]
    if payload.get("name"):
        session.patient_name = str(payload["name"])[:80]
    if payload.get("age") is not None:
        try:
            session.patient_age = int(payload["age"])
        except (TypeError, ValueError):
            pass
    if payload.get("sex"):
        session.patient_sex = str(payload["sex"])[:1].upper()
    if payload.get("appointment"):
        session.appointment = str(payload["appointment"])[:40]
    return await start_session(
        app.state.azure,
        session,
        language_code=payload.get("language_code"),
    )


@app.post("/api/session/message")
async def session_message(payload: dict):
    session = get_or_create(payload.get("session_id"))
    if payload.get("language_code"):
        session.language_code = payload["language_code"]
    text = (payload.get("text") or "").strip()
    if not text:
        raise HTTPException(400, "text required")
    try:
        return await handle_patient_message(
            app.state.azure,
            session,
            text,
            source=payload.get("source") or "text",
            want_chips=payload.get("want_chips", True),
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/session/voice_stream")
async def session_voice_stream(payload: dict):
    session = get_or_create(payload.get("session_id"))
    if payload.get("language_code"):
        session.language_code = payload["language_code"]
    text = (payload.get("text") or "").strip()
    if not text:
        raise HTTPException(400, "text required")

    async def gen():
        try:
            async for event in stream_voice_turn(
                app.state.azure,
                session,
                text,
                source=payload.get("source") or "voice",
                want_chips=bool(payload.get("want_chips")),
            ):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except Exception as exc:  # noqa: BLE001
            yield f"data: {json.dumps({'type': 'error', 'error': str(exc)})}\n\n"

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


@app.post("/api/clinician/session/{session_id}/assign")
async def assign_session(
    session_id: str,
    payload: dict,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_user(authorization, x_karma_token)
    if user.role not in ("admin", "clinician"):
        raise HTTPException(403, "only admin/clinician can assign")
    if session_id not in SESSIONS:
        raise HTTPException(404, "session not found")
    target = payload.get("assigned_to")
    SESSIONS[session_id].assigned_to = target
    return {"ok": True, "assigned_to": target}


@app.get("/api/clinician/sessions")
async def clinician_sessions(
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_user(authorization, x_karma_token)
    rows = []
    for s in sorted(SESSIONS.values(), key=lambda x: x.created_at, reverse=True):
        if user.role == "clinician" and s.assigned_to and s.assigned_to != user.id:
            continue
        # Reuse a cached formulation for the caseload row so listing the ward
        # never fans out into one model call per patient.
        cached = RECORD_CACHE.get(s.id)
        record = cached[1] if cached else None
        row = patient_header(s, record)
        row.update(
            {
                "turn_count": len(s.turns),
                "answered_count": len(s.answers),
                "language_code": s.language_code,
                "safety_flags": s.safety_flags,
                "assigned_to": s.assigned_to,
                "immediate_attention": bool(
                    set(s.safety_flags) & {"suicidality", "violence", "psychosis"}
                ),
                "has_formulation": record is not None,
            }
        )
        rows.append(row)
    return {
        "sessions": rows,
        "role": user.role,
        "user": {"id": user.id, "name": user.name, "role": user.role},
    }


@app.get("/api/clinician/session/{session_id}/packet.md", response_class=PlainTextResponse)
async def clinician_packet_md(
    session_id: str,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_user(authorization, x_karma_token)
    if session_id not in SESSIONS:
        raise HTTPException(404, "session not found")
    session = SESSIONS[session_id]
    if user.role == "clinician" and session.assigned_to and session.assigned_to != user.id:
        raise HTTPException(403, "not assigned to you")
    session.doctor_packet = build_doctor_packet(session)
    return packet_markdown_for_role(session.doctor_packet, user.role)


@app.get("/api/clinician/session/{session_id}/packet.json")
async def clinician_packet_json(
    session_id: str,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_user(authorization, x_karma_token)
    if session_id not in SESSIONS:
        raise HTTPException(404, "session not found")
    session = SESSIONS[session_id]
    if user.role == "clinician" and session.assigned_to and session.assigned_to != user.id:
        raise HTTPException(403, "not assigned to you")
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
    user = require_user(authorization, x_karma_token)
    if session_id not in SESSIONS:
        raise HTTPException(404, "session not found")
    session = SESSIONS[session_id]
    if user.role == "clinician" and session.assigned_to and session.assigned_to != user.id:
        raise HTTPException(403, "not assigned to you")
    if session_id in RECORD_CACHE and RECORD_CACHE[session_id][0] == len(session.turns):
        record = RECORD_CACHE[session_id][1]
    else:
        record = await build_clinical_record(app.state.azure, session)
        # Only cache a formulation that actually built. Caching a degraded one
        # pins the failure until the patient speaks again, so a single dropped
        # call would leave the console empty for the rest of the session.
        if not record.get("degraded"):
            RECORD_CACHE[session_id] = (len(session.turns), record)
    session.doctor_packet = build_doctor_packet(session)
    return {
        "record": record,
        "patient": patient_header(session),
        "view_role": user.role,
    }


@app.post("/api/clinician/session/{session_id}/ask")
async def clinician_ask(
    session_id: str,
    payload: dict,
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_user(authorization, x_karma_token)
    if session_id not in SESSIONS:
        raise HTTPException(404, "session not found")
    session = SESSIONS[session_id]
    if user.role == "clinician" and session.assigned_to and session.assigned_to != user.id:
        raise HTTPException(403, "not assigned to you")
    question = (payload.get("question") or "").strip()
    if not question:
        raise HTTPException(400, "question required")
    session.doctor_packet = build_doctor_packet(session)
    try:
        answer = await ask_record(app.state.azure, session.doctor_packet, question, user.role)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, str(exc)) from exc
    return {"answer": answer, "session_id": session_id}


@app.get("/api/clinician/stats")
async def clinician_stats(
    authorization: str | None = Header(default=None),
    x_karma_token: str | None = Header(default=None),
):
    user = require_user(authorization, x_karma_token)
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
