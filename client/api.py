import re

import httpx

from .config import Config

# Three ASCII decimal components, at most 32 characters including dots.
_VERSION = re.compile(r"(?:0|[1-9][0-9]{0,9})(?:\.(?:0|[1-9][0-9]{0,9})){2}")


def get_version(config: Config) -> str:
    response = httpx.get(f"{config.api_url}/health", timeout=config.timeout, trust_env=False)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict) or data.get("status") != "online":
        raise ValueError("Invalid status")
    version = data.get("version")
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise ValueError("Invalid version")
    return version
