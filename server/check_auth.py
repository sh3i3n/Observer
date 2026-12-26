"""Run locally with python -m server.check_auth. No running API required."""

import secrets

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from server.auth import Credentials, create_user, digest
from server.check_support import make_request, run_check
from server.models import LoginSession, User


def exercise(port, connection):
    request = make_request(port)
    username = "test_" + secrets.token_hex(10)
    login = {"username": username, "password": secrets.token_urlsafe(24)}
    with Session(connection) as db:
        create_user(db, Credentials(**login))
    stored = connection.scalar(select(User.password_hash).where(User.username == username))
    if not stored.startswith("$argon2id$"):
        raise AssertionError("Unexpected password storage")
    request("GET", "/me", 401)
    error = request("POST", "/login", 422, dict(login, password="short_secret"))
    if "short_secret" in str(error):
        raise AssertionError("Password reflected")
    request("POST", "/login", 401, dict(login, password=secrets.token_urlsafe(20)))
    request("POST", "/login", 401, dict(login, username="unknown_" + username))
    token = request("POST", "/login", 200, login)["access_token"]
    if connection.scalar(select(LoginSession.token_hash).where(LoginSession.token_hash == digest(token))) is None:
        raise AssertionError("Missing session digest")
    profile = request("GET", "/me", 200, token=token)
    if set(profile) != {"id", "username"} or profile["username"] != username:
        raise AssertionError("Unexpected profile")
    request("POST", "/logout", 204, token=token)
    request("GET", "/me", 401, token=token)
    expired = request("POST", "/login", 200, login)["access_token"]
    connection.execute(update(LoginSession).where(
        LoginSession.token_hash == digest(expired)).values(expires_at=func.now()))
    request("GET", "/me", 401, token=expired)
    for _ in range(6):
        request("POST", "/login", 401, dict(login, password=secrets.token_urlsafe(20)))
    request("POST", "/login", 429, login)


if __name__ == "__main__":
    run_check(exercise)
