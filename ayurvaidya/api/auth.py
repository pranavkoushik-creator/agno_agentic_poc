"""JWT authentication + RBAC for the AyurVaidya REST API.

Roles: ``patient`` (own consultations only — per-user isolation), ``clinician``
(review queue, approvals), ``admin`` (audit, governance).

When ``AYURVAIDYA_AUTH_ENABLED=false`` (default for local demos) the role is taken from the
``X-Demo-Role`` / ``X-Demo-User`` headers so the UI can switch personas. When enabled,
only a valid Bearer JWT is accepted. The same secret/claims also satisfy AgentOS's native
authorization (see ``app.py``), so one token works on both surfaces.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Optional

import jwt
from fastapi import Depends, Header, HTTPException

from ayurvaidya.config import get_settings

ROLES = ("patient", "clinician", "admin")
AUDIENCE = "ayurvaidya-os"

# Agno scopes carried in the token so the same JWT works on AgentOS's native routes.
ROLE_SCOPES = {
    "patient": ["agents:read", "teams:read", "workflows:read", "workflows:*:run", "sessions:read", "sessions:write"],
    "clinician": ["agents:read", "teams:read", "workflows:read", "workflows:*:run", "agents:*:run", "sessions:read", "sessions:write", "approvals:read", "approvals:write"],
    "admin": ["agent_os:admin"],
}


@dataclass
class User:
    id: str
    role: str
    name: str = ""

    @property
    def is_staff(self) -> bool:
        return self.role in ("clinician", "admin")


def mint_token(user_id: str, role: str, name: str = "", ttl_s: int = 8 * 3600) -> str:
    s = get_settings()
    now = int(time.time())
    return jwt.encode(
        {"sub": user_id, "role": role, "name": name, "scopes": ROLE_SCOPES[role], "aud": AUDIENCE, "iat": now, "exp": now + ttl_s},
        s.jwt_secret,
        algorithm=s.jwt_algorithm,
    )


def current_user(
    authorization: Optional[str] = Header(None),
    x_demo_user: Optional[str] = Header(None),
    x_demo_role: Optional[str] = Header(None),
) -> User:
    s = get_settings()
    if not s.auth_enabled:
        role = (x_demo_role or "patient").lower()
        if role not in ROLES:
            raise HTTPException(400, f"Unknown role {role}")
        return User(id=x_demo_user or f"demo-{role}", role=role, name=x_demo_user or role.title())
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Bearer token required")
    try:
        claims = jwt.decode(authorization[7:], s.jwt_secret, algorithms=[s.jwt_algorithm], audience=AUDIENCE)
    except jwt.PyJWTError as e:
        raise HTTPException(401, f"Invalid token: {e}") from e
    role = claims.get("role", "patient")
    if role not in ROLES:
        raise HTTPException(403, "Unknown role in token")
    return User(id=str(claims["sub"]), role=role, name=claims.get("name", ""))


def require(*roles: str) -> Callable[[User], User]:
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, f"Requires role: {', '.join(roles)}")
        return user

    return dep
