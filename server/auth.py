"""Closed registration and revocable bearer sessions for the local CLI."""

import hashlib
import secrets
from collections import deque
from contextlib import contextmanager
from datetime import timedelta
from threading import Lock
from time import monotonic

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from server.database import get_engine
from server.models import LoginSession, User

router = APIRouter(tags=["Operators"])
bearer = HTTPBearer(auto_error=False)
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(32))
lifetime = timedelta(hours=8)
attempts = deque()
attempt_lock = Lock()


class Credentials(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9_.-]{3,64}$")
    password: SecretStr = Field(min_length=15, max_length=128)


def create_user(db: Session, credentials: Credentials) -> None:
    db.add(User(
        username=credentials.username.lower(),
        password_hash=hasher.hash(credentials.password.get_secret_value()),
    ))
    db.commit()


def limit_login():
    # A shared limit for the two-person, single-process development server.
    with attempt_lock:
        now = monotonic()
        while attempts and now - attempts[0] >= 60:
            attempts.popleft()
        if len(attempts) >= 10:
            raise HTTPException(429, "Too many logins. Try again in a minute.")
        attempts.append(now)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@contextmanager
def database():
    try:
        engine = get_engine()
        with Session(engine) as db:
            yield db
    except (ValueError, SQLAlchemyError, OSError):
        raise HTTPException(503, "Database unavailable") from None


def unauthorized():
    return HTTPException(401, "Invalid credentials or session", headers={"WWW-Authenticate": "Bearer"})


@router.post("/login")
def login(credentials: Credentials, response: Response):
    limit_login()
    with database() as db:
        # Serialize sign-in with password resets for this account.
        user = db.scalar(
            select(User).where(User.username == credentials.username.lower()).with_for_update()
        )
        # Do the same password verification work when the username is unknown.
        try:
            hasher.verify(user.password_hash if user else dummy_hash,
                          credentials.password.get_secret_value())
        except (VerificationError, InvalidHashError):
            raise unauthorized() from None
        if user is None:
            raise unauthorized()

        token = secrets.token_urlsafe(32)
        now = db.scalar(select(func.now()))
        db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
        db.add(LoginSession(token_hash=digest(token), user_id=user.id, expires_at=now + lifetime))
        db.commit()

    response.headers["Cache-Control"] = "no-store"
    return {"access_token": token, "token_type": "bearer", "expires_in": int(lifetime.total_seconds())}


def current_session(auth: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if auth is None:
        raise unauthorized()
    with database() as db:
        row = db.execute(
            select(User.id, User.username, LoginSession.token_hash)
            .join(LoginSession, LoginSession.user_id == User.id)
            .where(LoginSession.token_hash == digest(auth.credentials),
                   LoginSession.expires_at > func.now())
        ).one_or_none()
        if row is None:
            raise unauthorized()
        return row


@router.get("/me")
def me(session=Depends(current_session)):
    return {"id": session.id, "username": session.username}


@router.post("/logout", status_code=204)
def logout(session=Depends(current_session)):
    with database() as db:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == session.token_hash))
        db.commit()
    return Response(status_code=204)
