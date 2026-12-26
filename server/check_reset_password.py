"""Check the administrative reset using temporary accounts and real HTTP requests."""

import secrets
from unittest.mock import patch

from sqlalchemy.orm import Session

from server.auth import Credentials, create_user
from server.check_support import make_request, run_check
from server.reset_password import main as reset


def exercise(port, connection):
    request = make_request(port)

    def account():
        data = {"username": "test_" + secrets.token_hex(10), "password": secrets.token_urlsafe(24)}
        with Session(connection) as db:
            create_user(db, Credentials(**data))
        return data

    def login(data):
        return request("POST", "/login", 200, data)["access_token"]

    account_a, account_b = account(), account()
    first, second, other = login(account_a), login(account_a), login(account_b)
    project = request("POST", "/projects", 201, {"name": "Demo"}, first)
    profile = request("GET", "/me", 200, token=first)
    new_password = secrets.token_urlsafe(24)
    with patch("server.reset_password.get_engine", return_value=connection):
        with patch("builtins.input", return_value="missing_" + account_a["username"]):
            try:
                reset()
            except SystemExit as error:
                if "not found" not in str(error):
                    raise
            else:
                raise AssertionError("Unknown operator accepted")
        entries = ["short", new_password, "mismatch", new_password, new_password]
        with patch("builtins.input", return_value=account_a["username"].upper()), patch(
            "server.password_input.masked_password", side_effect=entries
        ):
            reset()

    for token in (first, second):
        request("GET", "/me", 401, token=token)
    request("GET", "/me", 200, token=other)
    request("POST", "/login", 401, account_a)
    fresh = login(dict(account_a, password=new_password))
    if request("GET", "/me", 200, token=fresh) != profile:
        raise AssertionError("Account identity changed")
    if request("GET", "/projects", 200, token=fresh) != [project]:
        raise AssertionError("Project lost")


if __name__ == "__main__":
    run_check(exercise)
