import os

import httpx

from .api import get_version
from .auth import sign_in
from .config import load_config
from .display import console, show_logo
from .menu import retry, run_menu


def main() -> int:
    show_logo()
    try:
        config = load_config()
    except ValueError as exc:
        console.print(str(exc), style="red", markup=False)
        return 2

    while True:
        try:
            version = get_version(config)
        except httpx.RequestError:
            console.print("OFFLINE | Сервер недоступен.", style="red")
        except (httpx.HTTPStatusError, ValueError):
            console.print("Ответ /health не соответствует контракту API.", style="yellow")
        else:
            console.print(f"ONLINE | v{version}", style="green", markup=False)
            if os.getenv("SPECTRE_MOCK_LOGIN") == "1" and not sign_in(config):
                return 0
            run_menu()
            return 0
        if not retry():
            return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyboardInterrupt, EOFError):
        console.print()
