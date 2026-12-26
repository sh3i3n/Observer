import math
import os
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx


@dataclass(frozen=True)
class Config:
    api_url: str
    timeout: float


def load_config() -> Config:
    url = os.getenv("SPECTRE_API_URL", "http://127.0.0.1:8000").strip()
    try:
        parts = urlsplit(url)
        local = parts.hostname in {"localhost", "127.0.0.1", "::1"}
        if (
            not parts.hostname
            or parts.port == 0
            or parts.netloc.endswith(":")
            or parts.username is not None
            or any(c.isspace() or c in "?#\\" for c in url)
            or (parts.scheme != "https" and not (local and parts.scheme == "http"))
        ):
            raise ValueError
        httpx.URL(url)
    except (ValueError, httpx.InvalidURL) as exc:
        raise ValueError(
            "SPECTRE_API_URL: укажи адрес API без логина, пароля и параметров. "
            "Для удалённого сервера нужен HTTPS."
        ) from exc

    try:
        timeout = float(os.getenv("SPECTRE_TIMEOUT", "3"))
        if not math.isfinite(timeout) or not 0 < timeout <= 3600:
            raise ValueError
    except ValueError as exc:
        raise ValueError("SPECTRE_TIMEOUT: укажи число секунд больше 0 и до 3600.") from exc
    return Config(url.rstrip("/"), timeout)
