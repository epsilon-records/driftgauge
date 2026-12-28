"""Who is asking, for each request.

DriftGauge keeps no login, password or profile of its own. People sign in with Epsilon ID
(Clerk); the browser and the native app send the short-lived session token Clerk issues and
this service checks its signature, issuer, lifetime and origin. A person's rows are found
through a keyed hash of their Epsilon ID user id, and nothing about their wellbeing is ever
sent back to Clerk.

Demo mode adds a second, keyless way in so the synthetic demonstration runs without real
accounts: an opaque session for a synthetic account, held in an HttpOnly, SameSite=Strict
cookie (with a custom header required on every change) or sent as a bearer credential.
"""

import base64
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import jwt
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from .config import get_settings
from .crypto import KeyRing, UserCipher, hash_token
from .db import bind_identity, get_db
from .models import AuditEvent, Session, Tenant, User

COOKIE = "dg_session"
CSRF_HEADER = "x-driftgauge-csrf"
SEEDED_DEMO_SUBJECT = "demo:seeded"


def keyring() -> KeyRing:
    return KeyRing(get_settings().master_key)


@dataclass
class Identity:
    user: User
    db: DbSession
    cipher: UserCipher
    session_id: uuid.UUID | None = None

    @property
    def user_id(self) -> uuid.UUID:
        return self.user.id

    @property
    def tenant_id(self) -> uuid.UUID:
        return self.user.tenant_id

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.user.timezone)

    def today(self):
        return datetime.now(self.tz).date()

    def audit(self, action: str, **detail) -> None:
        self.db.add(AuditEvent(tenant_id=self.tenant_id, user_id=self.user_id, action=action,
                               detail=detail))


def identity_for(db: DbSession, user: User, session_id: uuid.UUID | None = None) -> Identity:
    bind_identity(db, user.id, user.tenant_id)
    dek = keyring().unwrap_data_key(user.wrapped_dek, str(user.id))
    return Identity(user, db, UserCipher(dek, str(user.id)), session_id)


def issuer_from_publishable_key(key: str) -> str:
    """A Clerk publishable key carries the instance address: pk_<env>_<base64 of "host$">."""
    try:
        encoded = key.split("_", 2)[2]
        host = base64.b64decode(encoded + "=" * (-len(encoded) % 4)).decode().rstrip("$")
    except (IndexError, ValueError) as exc:
        raise ValueError("Not a Clerk publishable key.") from exc
    if not host or "/" in host or " " in host:
        raise ValueError("Not a Clerk publishable key.")
    return f"https://{host}"


def clerk_issuer() -> str | None:
    settings = get_settings()
    if settings.clerk_issuer:
        return settings.clerk_issuer.rstrip("/")
    if settings.clerk_publishable_key:
        try:
            return issuer_from_publishable_key(settings.clerk_publishable_key)
        except ValueError:  # a malformed key means sign-in is not set up, not a crash
            return None
    return None


@lru_cache(maxsize=4)
def _jwks(issuer: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{issuer}/.well-known/jwks.json", cache_keys=True, lifespan=3600,
                           timeout=5)


def signing_key(token: str, issuer: str):
    return _jwks(issuer).get_signing_key_from_jwt(token).key


def verify_epsilon_id(token: str) -> str:
    """Return the Epsilon ID user id a session token was issued for, or refuse it."""
    issuer = clerk_issuer()
    refused = HTTPException(401, "Your session has ended. Sign in again.")
    if issuer is None:
        raise HTTPException(401, "Epsilon ID sign-in is not configured on this server.")
    try:
        key = signing_key(token, issuer)
        claims = jwt.decode(token, key, algorithms=["RS256"], issuer=issuer, leeway=5,
                            options={"require": ["exp", "nbf", "iss", "sub"],
                                     "verify_aud": False})
    except jwt.PyJWTError as exc:
        raise refused from exc
    allowed = get_settings().authorized_parties
    party = claims.get("azp")
    # Browser tokens name the page that asked for them; refuse ones minted for another site.
    if party and party not in allowed:
        raise refused
    if claims.get("sts") == "pending" or not str(claims["sub"]).startswith("user_"):
        raise refused
    return claims["sub"]


def provision(db: DbSession, subject: str, *, is_demo: bool = False) -> User:
    """Find the person's DriftGauge record, creating an empty one on first sign-in. It holds
    their data key and time zone only: no name, email or picture is copied from Epsilon ID."""
    ring = keyring()
    lookup = ring.subject_lookup(subject)
    user = db.scalar(select(User).where(User.subject_lookup == lookup))
    if user is not None:
        return user
    try:
        with db.begin_nested():
            tenant = Tenant()
            db.add(tenant)
            db.flush()
            user_id = uuid.uuid4()
            _, wrapped = ring.new_data_key(str(user_id))
            user = User(id=user_id, tenant_id=tenant.id, subject_lookup=lookup,
                        wrapped_dek=wrapped, timezone="UTC", is_demo=is_demo)
            db.add(user)
            db.flush()
    except IntegrityError:  # two first requests at once: the other one created it
        user = db.scalar(select(User).where(User.subject_lookup == lookup))
        if user is None:
            raise
        return user
    bind_identity(db, user.id, user.tenant_id)
    db.add(AuditEvent(tenant_id=user.tenant_id, user_id=user.id, action="account_created",
                      detail={}))
    return user


def start_session(db: DbSession, user: User, response: Response) -> str:
    settings = get_settings()
    token = secrets.token_urlsafe(32)
    expires = datetime.now(UTC) + timedelta(hours=settings.session_hours)
    db.add(Session(user_id=user.id, token_hash=hash_token(token), expires_at=expires))
    response.set_cookie(
        COOKIE, token, httponly=True, samesite="strict", secure=settings.cookie_secure,
        max_age=settings.session_hours * 3600, path="/",
    )
    return token


def end_sessions(db: DbSession, user_id: uuid.UUID) -> None:
    db.execute(delete(Session).where(Session.user_id == user_id))


def _token(request: Request) -> tuple[str | None, bool]:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip(), False
    return request.cookies.get(COOKIE), True


def current_identity(request: Request, db: DbSession = Depends(get_db)) -> Identity:
    token, from_cookie = _token(request)
    if not token:
        raise HTTPException(401, "Sign in to continue.")
    if not from_cookie and token.count(".") == 2:
        return identity_for(db, provision(db, verify_epsilon_id(token)))
    if not get_settings().demo_mode:
        raise HTTPException(401, "Sign in to continue.")
    if from_cookie and request.method not in ("GET", "HEAD") and (
        request.headers.get(CSRF_HEADER) != "1"
    ):
        raise HTTPException(403, "Request blocked: missing anti-forgery header.")
    row = db.execute(
        select(Session, User).join(User, User.id == Session.user_id)
        .where(Session.token_hash == hash_token(token), User.is_demo.is_(True))
    ).first()
    if not row or row[0].expires_at < datetime.now(UTC):
        raise HTTPException(401, "Your session has ended. Sign in again.")
    return identity_for(db, row[1], row[0].id)
