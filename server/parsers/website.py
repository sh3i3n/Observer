"""Parse a single static page without running scripts or following links."""

import re
from dataclasses import dataclass
from urllib.parse import urldefrag, urljoin, urlsplit

from bs4 import BeautifulSoup


@dataclass
class Page:
    title: str
    description: str
    links: list[str]


def clean(value: str, limit: int) -> str:
    return " ".join(value.replace("\x00", "").split())[:limit]


def parse_page(html: str, url: str) -> Page:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title or soup.find("h1")
    meta = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
    if not meta:
        meta = soup.find("meta", property="og:description")
    links = []
    for tag in soup.find_all("a", href=True):
        href = tag["href"].strip()
        if not href or href.startswith("#") or len(href) > 2048:
            continue
        try:
            link = urldefrag(urljoin(url, href)).url
            parts = urlsplit(link)
            if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                    or parts.port not in (None, 443) or parts.query or len(link) > 2048
                    or not link.isprintable() or "\\" in link):
                continue
        except ValueError:
            continue
        if link != url and link not in links:
            links.append(link)
        if len(links) == 30:
            break

    return Page(
        title=clean(title.get_text(" ", strip=True), 300) if title else "",
        description=clean(meta.get("content", ""), 1000) if meta else "",
        links=links,
    )
