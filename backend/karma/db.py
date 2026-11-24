from __future__ import annotations

import time
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Json

from karma.config import get_settings

STAFF_ROLES = ("clinician", "nurse", "admin")

_DB_OK: bool | None = None
_DB_CHECKED = 0.0
_LAST_ERR = ""


def _with_ssl(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return url
    if "sslmode=" not in url:
        url += ("&" if "?" in url else "?") + "sslmode=require"
    return url


def _dsn_candidates() -> list[str]:
    s = get_settings()
    out: list[str] = []
    for raw in (s.database_url, s.database_pooler_url):
        url = _with_ssl(raw)
        if url and url not in out:
            out.append(url)
    return out


def _dsn() -> str:
    urls = _dsn_candidates()
    if not urls:
        raise RuntimeError("DATABASE_URL is not set")
    return urls[0]


def connect() -> psycopg.Connection:
    last: Exception | None = None
    for url in _dsn_candidates():
        try:
            return psycopg.connect(url, row_factory=dict_row, connect_timeout=5)
        except Exception as exc:  # noqa: BLE001
            last = exc
            continue
    if last:
        raise last
    raise RuntimeError("DATABASE_URL is not set")


def db_error() -> str:
    return _LAST_ERR


def db_available() -> bool:
    """Fast fail-to-file when Supabase DNS is down. Retry a miss every 15s."""
    global _DB_OK, _DB_CHECKED, _LAST_ERR
    now = time.time()
    if _DB_OK is True:
        return True
    if _DB_OK is False and now - _DB_CHECKED < 15:
        return False
    try:
        with connect() as conn:
            conn.execute("select 1")
        _DB_OK = True
        _LAST_ERR = ""
        return True
    except Exception as exc:  # noqa: BLE001
        _DB_OK = False
        _DB_CHECKED = now
        _LAST_ERR = str(exc)[:200]
        return False


def _epoch(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(value.timestamp())
    except Exception:
        return None


def _intake_row(row: dict[str, Any]) -> dict[str, Any]:
    meta = row.get("clinician_meta") or {}
    meta = meta if isinstance(meta, dict) else {}
    journal = meta.get("patient_journal") if isinstance(meta.get("patient_journal"), dict) else {}
    rationale = meta.get("cds_ai_rationale") if isinstance(meta.get("cds_ai_rationale"), dict) else None
    assigned_to = row.get("clinician_id") or row.get("assigned_to") or meta.get("assigned_to")
    assigned_name = (
        str(meta.get("assigned_name") or row.get("assigned_name") or "").strip() or None
    )
    return {
        "session_id": row.get("id") or row.get("session_id"),
        "patient_user_id": row.get("patient_id") or row.get("patient_user_id"),
        "assigned_to": assigned_to,
        "assigned_name": assigned_name,
        "patient_name": row.get("patient_name"),
        "created_at": _epoch(row.get("created_at")) or 0,
        "updated_at": _epoch(row.get("updated_at")) or 0,
        "language_code": row.get("language") or row.get("language_code") or "hi-IN",
        "complete": bool(row.get("complete")),
        "dropped": bool(row.get("dropped")),
        "answers": row.get("answers") or {},
        "safety_flags": row.get("safety_flags") or [],
        "note": row.get("note") or "",
        "patient_topic": journal.get("topic") or row.get("patient_topic") or "",
        "patient_summary": journal.get("summary") or row.get("patient_summary") or "",
        "patient_journal_meta": row.get("patient_journal_meta") or {
            key: journal[key] for key in ("schema_version", "fingerprint", "source") if key in journal
        },
        "cds_ai_rationale": rationale,
        "impression": meta.get("impression") or row.get("impression") or "",
        "diagnosis": meta.get("diagnosis") or row.get("diagnosis"),
        "diagnosis_report": meta.get("diagnosis_report") or row.get("diagnosis_report"),
        "coverage_pct": row.get("coverage") if row.get("coverage") is not None else row.get("coverage_pct") or 0,
        "answered_count": row.get("answered_count") or 0,
        "recent_utterances": row.get("recent_utterances") or [],
        "covered_gates": row.get("covered_gates") or [],
        "left_gates": row.get("left_gates") or [],
        "clinician_meta": meta,
        "transcript": row.get("transcript") or [],
        "current_qid": meta.get("current_qid") or row.get("current_qid"),
        "safety_triggered": bool(
            row.get("safety_triggered") or meta.get("safety_triggered")
        ),
    }


def apply_schema() -> None:
    from psycopg import ClientCursor

    schema_path = __import__("pathlib").Path(__file__).resolve().parent.parent / "schema.sql"
    schema = schema_path.read_text(encoding="utf-8")
    last: Exception | None = None
    for url in _dsn_candidates():
        try:
            with psycopg.connect(url, cursor_factory=ClientCursor, autocommit=True, connect_timeout=5) as conn:
                conn.execute(schema)
            return
        except Exception as exc:  # noqa: BLE001
            last = exc
    if last:
        raise last
    raise RuntimeError("DATABASE_URL is not set")


def get_profile(user_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("select * from public.profiles where id = %s", (user_id,)).fetchone()
        return dict(row) if row else None


def upsert_profile(
    user_id: str,
    *,
    role: str,
    name: str | None,
    email: str | None,
) -> dict[str, Any]:
    if role not in ("patient", "clinician", "nurse", "admin"):
        role = "patient"
    with connect() as conn:
        conn.execute(
            """
            insert into public.profiles (id, role, name, email, updated_at)
            values (%s, %s, %s, %s, now())
            on conflict (id) do update set
              name = coalesce(excluded.name, public.profiles.name),
              email = coalesce(excluded.email, public.profiles.email),
              updated_at = now()
            """,
            (user_id, role, name, email),
        )
        # Role is set only on insert — never silently promote a patient to clinician
        # from a later login on the other door.
        row = conn.execute("select * from public.profiles where id = %s", (user_id,)).fetchone()
        conn.commit()
        return dict(row) if row else {"id": user_id, "role": role, "name": name, "email": email}


def claim_role(user_id: str, role: str) -> dict[str, Any] | None:
    """Deprecated: client-chosen roles are never applied.

    Staff privileges must be granted out-of-band (SQL / admin tooling).
    Kept as a no-op so older callers do not escalate.
    """
    _ = role
    return get_profile(user_id)


def set_profile_role(user_id: str, role: str) -> dict[str, Any] | None:
    """Backend-only role assignment (service DB connection, not client RLS)."""
    if role not in ("patient", "clinician", "nurse", "admin"):
        raise ValueError("invalid role")
    with connect() as conn:
        conn.execute(
            """
            update public.profiles
               set role = %s, updated_at = now()
             where id = %s
            """,
            (role, user_id),
        )
        row = conn.execute("select * from public.profiles where id = %s", (user_id,)).fetchone()
        conn.commit()
        return dict(row) if row else None


def list_staff() -> list[dict[str, str]]:
    with connect() as conn:
        rows = conn.execute(
            """
            select id::text as id, coalesce(name, email, id::text) as name, role,
                   coalesce(clinic, 'Good Karma Mental Health') as clinic
            from public.profiles
            where role = any(%s)
            order by name
            """,
            (list(STAFF_ROLES),),
        ).fetchall()
        return [dict(r) for r in rows]


def list_clinicians() -> list[dict[str, str]]:
    """Doctors a patient can link to. Nurses and admins stay off this list."""
    from karma.auth import USERS

    found: dict[str, dict[str, str]] = {}
    try:
        for row in list_staff():
            if row.get("role") == "clinician":
                found[row["id"]] = {
                    "id": row["id"],
                    "name": row["name"],
                    "role": "clinician",
                    "clinic": row.get("clinic") or "Good Karma Mental Health",
                }
    except Exception:
        pass
    for u in USERS.values():
        if u.role == "clinician" and u.id not in found:
            found[u.id] = {
                "id": u.id,
                "name": u.name,
                "role": "clinician",
                "clinic": "Good Karma Mental Health",
            }
    return sorted(found.values(), key=lambda r: (r["name"] or "").lower())


def set_patient_clinician(patient_id: str, clinician_id: str) -> None:
    with connect() as conn:
        conn.execute(
            """
            update public.profiles
               set clinician_id = %s, updated_at = now()
             where id = %s::uuid
            """,
            (clinician_id, patient_id),
        )
        conn.commit()


def upsert_intake(rec: dict[str, Any]) -> None:
    created = rec.get("created_at") or time.time()
    meta = dict(rec.get("clinician_meta") or {})
    if rec.get("patient_topic") or rec.get("patient_summary"):
        meta["patient_journal"] = {
            "topic": rec.get("patient_topic") or "",
            "summary": rec.get("patient_summary") or "",
            **(rec.get("patient_journal_meta") or {}),
        }
    if rec.get("cds_ai_rationale"):
        meta["cds_ai_rationale"] = rec.get("cds_ai_rationale")
    # Intakes table has clinician_id but no name column — keep the display name in meta.
    if rec.get("assigned_to"):
        meta["assigned_to"] = rec.get("assigned_to")
    if rec.get("assigned_name"):
        meta["assigned_name"] = str(rec.get("assigned_name"))[:120]
    if rec.get("impression"):
        meta["impression"] = str(rec.get("impression"))[:240]
    if rec.get("diagnosis"):
        meta["diagnosis"] = rec.get("diagnosis")
    if rec.get("diagnosis_report"):
        meta["diagnosis_report"] = rec.get("diagnosis_report")
    with connect() as conn:
        conn.execute(
            """
            insert into public.intakes (
              id, patient_id, clinician_id, patient_name, created_at, updated_at,
              language, complete, dropped, answers, safety_flags, note, coverage,
              answered_count, recent_utterances, covered_gates, left_gates, clinician_meta,
              transcript
            )
            values (
              %s, %s, %s, %s, to_timestamp(%s), now(),
              %s, %s, %s, %s, %s, %s, %s,
              %s, %s, %s, %s, %s, %s
            )
            on conflict (id) do update set
              patient_id = excluded.patient_id,
              clinician_id = excluded.clinician_id,
              patient_name = excluded.patient_name,
              updated_at = now(),
              language = excluded.language,
              complete = excluded.complete,
              dropped = excluded.dropped,
              answers = excluded.answers,
              safety_flags = excluded.safety_flags,
              note = excluded.note,
              coverage = excluded.coverage,
              answered_count = excluded.answered_count,
              recent_utterances = excluded.recent_utterances,
              covered_gates = excluded.covered_gates,
              left_gates = excluded.left_gates,
              clinician_meta = coalesce(public.intakes.clinician_meta, '{}'::jsonb)
                                 || excluded.clinician_meta,
              transcript = excluded.transcript
            """,
            (
                rec.get("session_id"),
                rec.get("patient_user_id"),
                rec.get("assigned_to"),
                rec.get("patient_name"),
                created,
                rec.get("language_code"),
                bool(rec.get("complete")),
                bool(rec.get("dropped")),
                Json(rec.get("answers") or {}),
                Json(rec.get("safety_flags") or []),
                rec.get("note") or "",
                rec.get("coverage_pct"),
                rec.get("answered_count") or 0,
                Json(rec.get("recent_utterances") or []),
                Json(rec.get("covered_gates") or []),
                Json(rec.get("left_gates") or []),
                Json(meta),
                Json(rec.get("transcript") or []),
            ),
        )
        conn.commit()


def mark_intake_dropped(session_id: str) -> None:
    with connect() as conn:
        conn.execute(
            "update public.intakes set dropped = true, updated_at = now() where id = %s",
            (session_id,),
        )
        conn.commit()


def get_intake(session_id: str | None) -> dict[str, Any] | None:
    if not session_id:
        return None
    with connect() as conn:
        row = conn.execute("select * from public.intakes where id = %s", (session_id,)).fetchone()
    return _intake_row(dict(row)) if row else None


def list_intakes(*, clinician_id: str | None = None, include_dropped: bool = False) -> list[dict[str, Any]]:
    sql = "select * from public.intakes"
    args: list[Any] = []
    clauses: list[str] = []
    if not include_dropped:
        clauses.append("dropped = false")
    if clinician_id:
        clauses.append("clinician_id = %s")
        args.append(clinician_id)
    if clauses:
        sql += " where " + " and ".join(clauses)
    sql += " order by created_at desc"
    with connect() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [_intake_row(dict(r)) for r in rows]


def intakes_for_patient(patient_id: str | None, *, include_dropped: bool = False) -> list[dict[str, Any]]:
    if not patient_id:
        return []
    sql = "select * from public.intakes where patient_id = %s"
    args: list[Any] = [patient_id]
    if not include_dropped:
        sql += " and dropped = false"
    sql += " order by created_at desc"
    with connect() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [_intake_row(dict(r)) for r in rows]


def upsert_memory(patient_id: str, mem: dict[str, Any]) -> None:
    with connect() as conn:
        conn.execute(
            """
            insert into public.patient_memory (
              patient_id, clinician_id, patient_name, last_note,
              not_asked, follow_ups, last_quotes, known_answers, updated_at
            )
            values (%s, %s, %s, %s, %s, %s, %s, %s, now())
            on conflict (patient_id) do update set
              clinician_id = excluded.clinician_id,
              patient_name = excluded.patient_name,
              last_note = excluded.last_note,
              not_asked = excluded.not_asked,
              follow_ups = excluded.follow_ups,
              last_quotes = excluded.last_quotes,
              known_answers = excluded.known_answers,
              updated_at = now()
            """,
            (
                patient_id,
                mem.get("clinician_id"),
                mem.get("patient_name"),
                mem.get("last_note") or "",
                Json(mem.get("not_asked") or []),
                Json(mem.get("follow_ups") or []),
                Json(mem.get("last_quotes") or []),
                Json(mem.get("known_answers") or {}),
            ),
        )
        conn.commit()


def get_memory(patient_id: str | None) -> dict[str, Any] | None:
    if not patient_id:
        return None
    with connect() as conn:
        row = conn.execute(
            "select * from public.patient_memory where patient_id = %s",
            (patient_id,),
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    d["updated_at"] = _epoch(d.get("updated_at"))
    return d


def clear_intake_data() -> dict[str, int]:
    """Wipe intakes / memory / sign-offs. Does not touch profiles or auth users."""
    with connect() as conn:
        before = conn.execute(
            """
            select
              (select count(*)::int from public.intakes) as intakes,
              (select count(*)::int from public.patient_memory) as memory,
              (select count(*)::int from public.sign_offs) as sign_offs
            """
        ).fetchone()
        conn.execute(
            "truncate table public.sign_offs, public.patient_memory, public.intakes "
            "restart identity cascade"
        )
        conn.commit()
    return {
        "intakes_removed": int((before or {}).get("intakes") or 0),
        "memory_removed": int((before or {}).get("memory") or 0),
        "sign_offs_removed": int((before or {}).get("sign_offs") or 0),
    }


def clear_memory(patient_id: str | None) -> None:
    if not patient_id:
        return
    with connect() as conn:
        conn.execute(
            "delete from public.patient_memory where patient_id = %s",
            (patient_id,),
        )
        conn.commit()


def upsert_signoff(payload: dict[str, Any]) -> dict[str, Any]:
    with connect() as conn:
        conn.execute(
            """
            insert into public.sign_offs (
              session_id, clinician_id, clinician_name, decision, comment, checklist, signed_at
            )
            values (%s, %s, %s, %s, %s, %s, now())
            on conflict (session_id) do update set
              clinician_id = excluded.clinician_id,
              clinician_name = excluded.clinician_name,
              decision = excluded.decision,
              comment = excluded.comment,
              checklist = excluded.checklist,
              signed_at = now()
            """,
            (
                payload["session_id"],
                payload.get("clinician_id"),
                payload.get("clinician_name"),
                payload.get("decision"),
                payload.get("comment") or "",
                Json(payload.get("checklist") or []),
            ),
        )
        row = conn.execute(
            "select * from public.sign_offs where session_id = %s",
            (payload["session_id"],),
        ).fetchone()
        conn.commit()
    out = dict(row) if row else dict(payload)
    out["signed_at"] = _epoch(out.get("signed_at")) or time.time()
    return out


def get_signoff(session_id: str | None) -> dict[str, Any] | None:
    if not session_id:
        return None
    with connect() as conn:
        row = conn.execute(
            "select * from public.sign_offs where session_id = %s",
            (session_id,),
        ).fetchone()
    if not row:
        return None
    out = dict(row)
    out["signed_at"] = _epoch(out.get("signed_at"))
    return out


def patch_intake_meta(session_id: str, meta: dict[str, Any]) -> dict[str, Any] | None:
    with connect() as conn:
        conn.execute(
            """
            update public.intakes
               set clinician_meta = coalesce(clinician_meta, '{}'::jsonb) || %s,
                   updated_at = now()
             where id = %s
            """,
            (Json(meta), session_id),
        )
        row = conn.execute("select * from public.intakes where id = %s", (session_id,)).fetchone()
        conn.commit()
    return _intake_row(dict(row)) if row else None
