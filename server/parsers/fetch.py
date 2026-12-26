"""Download only explicitly supported resources over HTTPS."""

import asyncio
import ipaddress
import re
import socket
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException

DEMO = "https://demo.example/portfolio"
MAX_BYTES = 1024 * 1024
REPOSITORY = re.compile(r"https://github\.com/[a-z0-9][a-z0-9-]{0,38}/[a-z0-9_.-]{1,100}")
busy = Lock()
last_request = {}


def canonical_url(value: str) -> str:
    url = value.strip().removesuffix("/")
    if url == DEMO:
        return DEMO
    url = url.lower()
    if url == "https://example.org":
        return url + "/"
    if REPOSITORY.fullmatch(url) and url.rsplit("/", 1)[1] not in {".", ".."}:
        return url
    raise ValueError("Use https://demo.example/portfolio, https://example.org/ or a GitHub repository URL")


async def resolve(host: str) -> str:
    records = await asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    addresses = [ipaddress.ip_address(row[4][0]) for row in records]
    if not addresses or any(not ip.is_global or ip.is_multicast for ip in addresses):
        raise HTTPException(502, "Source address is not allowed")
    return str(min(addresses, key=lambda ip: ip.version))


async def download(url: str) -> str:
    parts = urlsplit(url)
    host = parts.hostname
    # Connect to the checked address, retaining the original TLS name and Host.
    address = await resolve(host)
    target = httpx.URL(url).copy_with(host=address)
    headers = {"Host": host, "Accept-Encoding": "identity", "User-Agent": "Observer-Study/0.1"}
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=5) as client:
        async with client.stream("GET", target, headers=headers,
                                 extensions={"sni_hostname": host}) as response:
            if response.status_code != 200:
                raise HTTPException(502, f"Source returned HTTP {response.status_code}")
            content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
            if content_type != "text/html" or response.headers.get("content-encoding", "identity") != "identity":
                raise HTTPException(415, "Expected uncompressed HTML")
            data = bytearray()
            async for chunk in response.aiter_raw():
                if len(data) + len(chunk) > MAX_BYTES:
                    raise HTTPException(413, "Source exceeds 1 MiB")
                data.extend(chunk)
            return data.decode("utf-8", errors="replace")


async def fetch_page(value: str) -> str:
    url = canonical_url(value)
    if url == DEMO:
        return Path(__file__).with_name("demo.html").read_text(encoding="utf-8")

    host = urlsplit(url).hostname
    if not busy.acquire(blocking=False):
        raise HTTPException(429, "Another import is running")
    try:
        now = monotonic()
        if host in last_request and now - last_request[host] < 3:
            raise HTTPException(429, "Wait three seconds between requests to this site")
        last_request[host] = now
        async with asyncio.timeout(10):
            return await download(url)
    except (TimeoutError, httpx.TimeoutException):
        raise HTTPException(504, "Source timed out") from None
    except (httpx.HTTPError, OSError):
        raise HTTPException(502, "Cannot reach source") from None
    finally:
        busy.release()
