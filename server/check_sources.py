"""Run with python -m server.check_sources. No external sites are contacted."""

import asyncio
import secrets
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from server.auth import Credentials, create_user
from server.check_support import make_request, run_check
from server.models import Observation
from server.parsers import fetch


async def check_limits():
    for ip in ("127.0.0.1", "169.254.169.254", "::1", "192.168.1.1"):
        with patch.object(asyncio.get_running_loop(), "getaddrinfo", new=AsyncMock(
            return_value=[(0, 0, 0, "", (ip, 443))]
        )):
            try:
                await fetch.resolve("example.org")
            except HTTPException as error:
                assert error.status_code == 502
            else:
                raise AssertionError("Private address accepted")

    for status, mime, body, expected in [
        (302, "text/html", b"", 502),
        (200, "application/json", b"{}", 415),
        (200, "text/html", b"x" * (fetch.MAX_BYTES + 1), 413),
    ]:
        async def handler(request):
            assert request.headers["Host"] == "example.org"
            assert request.extensions["sni_hostname"] == "example.org"
            return httpx.Response(status, headers={"Content-Type": mime},
                                  stream=httpx.ByteStream(body))

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch.object(fetch, "resolve", return_value="93.184.216.34"), patch.object(
            httpx, "AsyncClient", return_value=client
        ):
            try:
                await fetch.download("https://example.org/")
            except HTTPException as error:
                assert error.status_code == expected
            else:
                raise AssertionError("Invalid response accepted")
    print("OK  address, redirect, media type and size limits")


def exercise(port, connection):
    request = make_request(port)

    def login():
        data = {"username": "test_" + secrets.token_hex(10), "password": secrets.token_urlsafe(24)}
        with Session(connection) as db:
            create_user(db, Credentials(**data))
        return request("POST", "/login", 200, data)["access_token"]

    alice, bob = login(), login()
    project = request("POST", "/projects", 201, {"name": "Demo"}, alice)
    path = f"/projects/{project['id']}/sources"
    demo = {"url": fetch.DEMO}
    request("POST", path, 401, demo)
    request("POST", path, 404, demo, bob)
    request("GET", path, 404, token=bob)
    for url in ["http://example.org/", "https://127.0.0.1/", "https://github.com@localhost/a/b",
                "https://github.com/a/..", "https://github.com/a/b?secret=1"]:
        request("POST", path, 422, {"url": url}, alice)
    assert request("GET", path, 200, token=alice) == []
    result = request("POST", path, 201, demo, alice)
    assert result["title"] == "Учебное портфолио" and result["fetched_at"]
    assert result["links"] == ["https://demo.example/projects/demo", "https://example.org/"]
    item = f"{path}/{result['id']}"
    request("POST", path, 409, demo, alice)
    request("GET", item, 404, token=bob)
    request("DELETE", item, 404, token=bob)
    assert request("GET", item, 200, token=alice) == result

    repo = {"url": "https://github.com/TestOwner/Demo"}
    html = """<title>Demo</title><meta property="og:description" content="Repo">
    <a href="/abc">Link</a><a href="/abc#here">Duplicate</a>
    <a href="javascript:void(0)">Ignore</a><a href="/?token=secret">Ignore</a>"""
    with patch.object(fetch, "last_request", {}), patch.object(fetch, "download", return_value=html):
        imported = request("POST", path, 201, repo, alice)
        assert imported["description"] == "Repo" and imported["links"] == ["https://github.com/abc"]
        request("POST", path, 429, {"url": "https://github.com/testowner/second"}, alice)
    for failure, status in [(httpx.ConnectError("offline"), 502), (TimeoutError(), 504)]:
        with patch.object(fetch, "last_request", {}), patch.object(fetch, "download", side_effect=failure):
            request("POST", path, status, {"url": "https://example.org/"}, alice)
    with patch("server.routes.sources.fetch_page", return_value="<html></html>"):
        request("POST", path, 422, {"url": "https://example.org/"}, alice)
    assert len(request("GET", path, 200, token=alice)) == 2
    request("DELETE", item, 204, token=alice)
    request("GET", item, 404, token=alice)
    assert connection.scalar(select(Observation.id).where(Observation.source_id == result["id"])) is None
    assert len(request("GET", path, 200, token=alice)) == 1


if __name__ == "__main__":
    asyncio.run(check_limits())
    run_check(exercise)
