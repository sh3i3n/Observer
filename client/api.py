import httpx

from .config import Config


def get_version(config: Config) -> str:
    response = httpx.get(f"{config.api_url}/health", timeout=config.timeout, trust_env=False)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict) or data.get("status") != "online":
        raise ValueError("Invalid status")
    version = data.get("version")
    if not isinstance(version, str) or not version.strip():
        raise ValueError("Missing version")
    return version.strip()
