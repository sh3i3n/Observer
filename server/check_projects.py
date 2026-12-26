"""Exercise project CRUD under two accounts, rolling back all test changes."""

import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from server.auth import Credentials, create_user
from server.check_support import make_request, run_check
from server.models import Observation, Source


def exercise(port, connection):
    request = make_request(port)

    def login():
        data = {"username": "test_" + secrets.token_hex(10), "password": secrets.token_urlsafe(24)}
        with Session(connection) as db:
            create_user(db, Credentials(**data))
        return request("POST", "/login", 200, data)["access_token"]

    alice, bob = login(), login()
    name = {"name": "Demo"}
    for method, path, body in [
        ("POST", "/projects", name), ("GET", "/projects", None),
        ("GET", "/projects/1", None), ("PATCH", "/projects/1", name),
        ("DELETE", "/projects/1", None),
    ]:
        request(method, path, 401, body)

    for invalid in [{"name": "   "}, {"name": "a" * 121}, {"name": "a\x00b"}, dict(name, owner_id=1)]:
        request("POST", "/projects", 422, invalid, alice)
    request("GET", "/projects/0", 422, token=alice)

    first = request("POST", "/projects", 201, {"name": "  Демо  "}, alice)
    if first["name"] != "Демо" or set(first) != {"id", "name", "created_at"}:
        raise AssertionError("Unexpected project response")
    second = request("POST", "/projects", 201, name, alice)
    other = request("POST", "/projects", 201, name, bob)
    if request("GET", "/projects", 200, token=alice) != [second, first]:
        raise AssertionError("Unexpected project list")
    if request("GET", "/projects", 200, token=bob) != [other]:
        raise AssertionError("Unexpected project owner")

    path = f"/projects/{first['id']}"
    request("GET", path, 404, token=bob)
    request("PATCH", path, 404, name, bob)
    request("DELETE", path, 404, token=bob)
    request("PATCH", path, 422, {"name": " "}, alice)
    request("PATCH", path, 422, dict(name, owner_id=1), alice)
    if request("GET", path, 200, token=alice) != first:
        raise AssertionError("Unauthorized or invalid change succeeded")
    renamed = request("PATCH", path, 200, {"name": "Updated"}, alice)
    if renamed != dict(first, name="Updated") or request("GET", path, 200, token=alice) != renamed:
        raise AssertionError("Rename failed")

    with Session(connection) as db:
        source = Source(project_id=first["id"], url="https://example.org/demo")
        db.add(source)
        db.flush()
        item = Observation(source_id=source.id, field="title", value="Demo")
        db.add(item)
        db.flush()
        source_id, item_id = source.id, item.id
        db.commit()
    request("DELETE", path, 204, token=alice)
    if connection.scalar(select(Source.id).where(Source.id == source_id)) is not None:
        raise AssertionError("Source survived deletion")
    if connection.scalar(select(Observation.id).where(Observation.id == item_id)) is not None:
        raise AssertionError("Observation survived deletion")
    request("GET", path, 404, token=alice)
    request("DELETE", path, 404, token=alice)
    if request("GET", "/projects", 200, token=alice) != [second]:
        raise AssertionError("Unexpected deletion")
    if request("GET", "/projects", 200, token=bob) != [other]:
        raise AssertionError("Cross-account deletion")
    request("POST", "/logout", 204, token=alice)
    request("GET", "/projects", 401, token=alice)


if __name__ == "__main__":
    run_check(exercise)
