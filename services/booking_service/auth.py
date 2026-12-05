"""Password hashing (PBKDF2, stdlib) and JWT bearer authentication."""

import base64
import hashlib
import hmac
import os
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from booking_service.config import settings
from booking_service.deps import get_session
from booking_service.models import Agent
from common.errors import APIError

PBKDF2_ITERATIONS = 100_000
_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_b64, digest_b64 = stored.split("$")
    except ValueError:
        return False
    candidate = hash_password(password, base64.b64decode(salt_b64)).split("$")[2]
    return hmac.compare_digest(candidate, digest_b64)


def create_token(agent_id: str) -> tuple[str, int]:
    ttl = timedelta(minutes=settings.jwt_ttl_minutes)
    now = datetime.now(UTC)
    claims = {"sub": agent_id, "iat": now, "exp": now + ttl}
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256"), int(ttl.total_seconds())


def current_agent(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: Session = Depends(get_session),
) -> Agent:
    if credentials is None:
        raise APIError(401, "UNAUTHORIZED", "Bearer token required")
    try:
        claims = jwt.decode(credentials.credentials, settings.jwt_secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError as exc:
        raise APIError(401, "TOKEN_EXPIRED", "Session expired, please log in again") from exc
    except jwt.PyJWTError as exc:
        raise APIError(401, "UNAUTHORIZED", "Invalid token") from exc
    agent = session.get(Agent, claims.get("sub", ""))
    if agent is None:
        raise APIError(401, "UNAUTHORIZED", "Unknown agent")
    return agent
