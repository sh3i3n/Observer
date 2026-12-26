"""Local examples only. These records do not define the backend API."""

import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from .display import console, show_logo

from .results import Link, show_results


def demo_results() -> list[Link]:
    home = "https://lab.invalid"
    notes = "https://log.invalid"
    return [
        Link(home, notes, datetime(2026, 1, 10, 9, 15, tzinfo=timezone.utc)),
        Link(notes, "https://art.invalid", datetime(2026, 1, 10, 9, 17, tzinfo=timezone.utc)),
    ]


def normalize_page(raw: str) -> str | None:
    match = re.fullmatch(
        r"(?:https://)?((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+invalid)"
        r"((?:/[a-z0-9._~-]+)*/?)",
        raw.strip(), re.ASCII | re.IGNORECASE,
    )
    if not match or len(match[1]) > 253:
        return None
    return "https://" + match[1].lower() + match[2].rstrip("/")


@dataclass(frozen=True)
class DemoRun:
    finished: datetime
    links: tuple[Link, ...]


def run_demo() -> DemoRun | None:
    console.print("ДЕМО • Только локальные записи, без обращения к сайтам.", style="cyan")
    console.print("Пример — log.invalid или https://lab.invalid. Для отмены нажми Enter или 0.")
    try:
        while True:
            raw = console.input("Адрес страницы > ").strip()
            if raw in ("", "0"):
                console.print("Отменено.")
                return
            page = normalize_page(raw)
            if page:
                break
            console.print("Нужен домен .invalid без порта и параметров. Допустим HTTPS.", style="yellow")

        label = "Сверяем адрес с локальными примерами…"
        if not console.is_terminal:
            console.print(label)
        with console.status(label, spinner="dots"):
            rows = [r for r in demo_results() if page in (r.source, r.target)]
            if console.is_terminal:
                time.sleep(0.7)  # Give the demo spinner time to render.
        console.print(f"Связи страницы {page}", markup=False)
        show_results(rows)
        return DemoRun(datetime.now(timezone.utc), tuple(rows))
    except (KeyboardInterrupt, EOFError):
        console.print("\nОтменено.")


if __name__ == "__main__":
    show_logo()
    run_demo()

