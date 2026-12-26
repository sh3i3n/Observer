from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlsplit

from rich.table import Table
from rich.text import Text

from .display import console


@dataclass(frozen=True)
class Link:
    source: str
    target: str
    checked: datetime


def valid_page(value: object) -> bool:
    if not isinstance(value, str) or not value.isprintable() or " " in value:
        return False
    try:
        url = urlsplit(value)
        return (
            url.scheme == "https" and bool(url.hostname)
            and url.hostname.endswith(".invalid") and "\\" not in value
            and url.username is None and url.port != 0
        )
    except ValueError:
        return False


def show_graph(entries: list[tuple[str, str, str]]) -> None:
    """Render each directed pair once, without following links."""
    console.print(Text("Граф ссылок • ДЕМО", style="bold cyan"))
    edges = dict.fromkeys(
        (source.removeprefix("https://"), target.removeprefix("https://"))
        for source, target, _ in entries
    )
    for source, target in edges:
        line = Text(source, style="cyan", overflow="fold")
        if len(source) + len(target) + 4 <= console.width:
            line.append(" -> ", style="bold yellow")
        else:
            line.append("\n -> ", style="bold yellow")
        line.append(target, style="green")
        console.print(line)
    console.print()


def show_results(rows: list[Link]) -> None:
    console.print(Text("Результаты анализа", style="bold cyan"))
    console.print("ДЕМО • Синтетические данные. Сайты не опрашивались.", style="yellow")
    if not isinstance(rows, list):
        console.print("Некорректный формат результатов.", style="red")
        return

    entries = []
    for row in rows:
        if not (
            isinstance(row, Link) and valid_page(row.source) and valid_page(row.target)
            and isinstance(row.checked, datetime) and row.checked.utcoffset() is not None
        ):
            continue
        try:
            stamp = row.checked.astimezone(timezone.utc).strftime("%d.%m.%Y %H:%M")
        except (OverflowError, ValueError):
            continue
        entries.append((row.source, row.target, stamp))

    console.print(Text(f"Число связей — {len({(src, dst) for src, dst, _ in entries})}", style="bold"))
    if len(rows) > len(entries):
        console.print(f"Пропущено некорректных записей — {len(rows) - len(entries)}", style="yellow")
    if not entries:
        console.print("Нет пригодных записей." if rows else "Подтверждённых ссылок нет.")
        return

    show_graph(entries)
    labels = ("Источник", "Цель", "Дата проверки (UTC)")
    if console.width < 72:
        for index, entry in enumerate(entries, 1):
            console.rule(f"Связь {index}", style="cyan")
            for label, value in zip(labels, entry):
                console.print(Text(label, style="bold cyan"))
                console.print(Text(value, overflow="fold"))
        return

    table = Table(expand=True, show_lines=True, header_style="bold cyan", border_style="dim")
    for label in labels[:2]:
        table.add_column(label, ratio=1, overflow="fold")
    table.add_column(labels[2], width=19)
    for source, target, stamp in entries:
        table.add_row(Text(source), Text(target), Text(stamp))
    console.print(table)
