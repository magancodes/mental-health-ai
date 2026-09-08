from __future__ import annotations

import secrets
import time
from dataclasses import dataclass
from typing import Any, Literal

Role = Literal["clinician", "nurse", "admin"]

@dataclass
class User:
    id: str
    name: str
    role: Role
    password: str


# Demo users — swap for real auth later
USERS: dict[str, User] = {
    "dr.mehta": User("dr.mehta", "Dr. Ananya Mehta", "clinician", "mehta"),
    "dr.khan": User("dr.khan", "Dr. Omar Khan", "clinician", "khan"),
    "nurse.ria": User("nurse.ria", "Ria Joseph", "nurse", "ria"),
    "admin": User("admin", "Clinic Admin", "admin", "admin"),
}

# token -> {user_id, created_at}
TOKENS: dict[str, dict[str, Any]] = {}


def authenticate(username: str, password: str) -> User | None:
    u = USERS.get((username or "").strip().lower())
    if not u or u.password != password:
        return None
    return u


def issue_token(user: User) -> str:
    tok = secrets.token_urlsafe(24)
    TOKENS[tok] = {"user_id": user.id, "created_at": time.time()}
    return tok


def user_from_token(token: str | None) -> User | None:
    if not token:
        return None
    raw = token.removeprefix("Bearer ").strip() if token.startswith("Bearer ") else token.strip()
    meta = TOKENS.get(raw)
    if not meta:
        return None
    return USERS.get(meta["user_id"])


def revoke_token(token: str | None) -> None:
    if not token:
        return
    raw = token.removeprefix("Bearer ").strip() if token.startswith("Bearer ") else token.strip()
    TOKENS.pop(raw, None)


def list_users_public() -> list[dict[str, str]]:
    return [{"id": u.id, "name": u.name, "role": u.role} for u in USERS.values()]
