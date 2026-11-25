from __future__ import annotations

import secrets
import time
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from karma.config import get_settings

Role = Literal["patient", "clinician", "nurse", "admin"]

STAFF_ROLES = ("clinician", "nurse", "admin")


@dataclass
class User:
    id: str
    name: str
    role: Role
    password: str = ""
    email: str | None = None


# Demo users — kept so existing local consoles still open if Supabase is down.
USERS: dict[str, User] = {
    # Patients
    "patient": User("patient", "Demo Patient", "patient", "patient"),
    "meera": User("meera", "Meera Sen", "patient", "meera"),
    "arjun": User("arjun", "Arjun Nair", "patient", "arjun"),
    "leela": User("leela", "Leela Iyer", "patient", "leela"),
    "kabir": User("kabir", "Kabir Das", "patient", "kabir"),
    # Staff
    "dr.mehta": User("dr.mehta", "Dr. Ananya Mehta", "clinician", "mehta"),
    "dr.khan": User("dr.khan", "Dr. Omar Khan", "clinician", "khan"),
    "nurse.ria": User("nurse.ria", "Ria Joseph", "nurse", "ria"),
    "admin": User("admin", "Clinic Admin", "admin", "admin"),
}

TOKENS: dict[str, dict[str, Any]] = {}
_SUPA_CACHE: dict[str, tuple[float, User]] = {}


def authenticate(username: str, password: str) -> User | None:
    u = USERS.get((username or "").strip().lower())
    if not u or u.password != password:
        return None
    return u


def issue_token(user: User) -> str:
    tok = secrets.token_urlsafe(24)
    TOKENS[tok] = {"user_id": user.id, "created_at": time.time()}
    return tok


def revoke_token(token: str | None) -> None:
    if not token:
        return
    raw = _bare(token)
    TOKENS.pop(raw, None)
    _SUPA_CACHE.pop(raw, None)


def list_users_public() -> list[dict[str, str]]:
    settings = get_settings()
    if settings.database_url:
        try:
            from karma.db import list_staff

            staff = list_staff()
            if staff:
                return staff
        except Exception:
            pass
    return [{"id": u.id, "name": u.name, "role": u.role} for u in USERS.values()]


def refresh_user(token: str | None) -> User | None:
    if not token:
        return None
    _SUPA_CACHE.pop(_bare(token), None)
    return user_from_token(token)


def user_from_token(token: str | None) -> User | None:
    if not token:
        return None
    raw = _bare(token)
    meta = TOKENS.get(raw)
    if meta:
        return USERS.get(meta["user_id"])
    return _user_from_supabase(raw)


def _bare(token: str) -> str:
    t = token.strip()
    if t.lower().startswith("bearer "):
        t = t[7:].strip()
    return t


def _user_from_supabase(access_token: str) -> User | None:
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_anon_key:
        return None
    cached = _SUPA_CACHE.get(access_token)
    if cached and time.time() - cached[0] < 45:
        return cached[1]
    try:
        r = httpx.get(
            f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
            headers={
                "Authorization": f"Bearer {access_token}",
                "apikey": settings.supabase_anon_key,
            },
            timeout=10.0,
        )
    except httpx.HTTPError:
        return None
    if r.status_code >= 400:
        return None
    data = r.json()
    uid = data.get("id")
    if not uid:
        return None
    email = data.get("email")
    meta = data.get("user_metadata") or {}
    name = meta.get("name") or meta.get("full_name") or (email.split("@")[0] if email else "Member")
    role = meta.get("role") or "patient"
    profile = None
    try:
        from karma.db import get_profile, upsert_profile

        profile = get_profile(uid)
        if not profile:
            profile = upsert_profile(uid, role=role, name=name, email=email)
    except Exception:
        profile = {"id": uid, "role": role, "name": name, "email": email}
    user = User(
        id=str(profile["id"]),
        name=profile.get("name") or name,
        role=profile.get("role") or role,  # type: ignore[arg-type]
        email=profile.get("email") or email,
    )
    _SUPA_CACHE[access_token] = (time.time(), user)
    return user
