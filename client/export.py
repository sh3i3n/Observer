"""Offline reports restricted to the built-in synthetic fixtures."""

import csv
import json
from datetime import timezone
from html import escape
from io import StringIO
from pathlib import Path
from tempfile import NamedTemporaryFile

from .demo import DemoRun, demo_results
from .display import console

FORMATS = {"1": "json", "2": "csv", "3": "html"}


def render_report(run: DemoRun, fmt: str) -> str:
    if fmt not in FORMATS.values() or not run.links:
        raise ValueError("Нет данных или неизвестный формат.")
    # Only emit canonical fixture values. No free-form user or API fields.
    fixtures = demo_results()
    if any(link not in fixtures for link in run.links):
        raise ValueError("Экспорт разрешён только для встроенных демоданных.")
    rows = [
        dict(source=item.source, target=item.target,
             checked_utc=item.checked.astimezone(timezone.utc).isoformat())
        for item in fixtures if item in run.links
    ]
    finished = run.finished.astimezone(timezone.utc).isoformat()
    if fmt == "json":
        return json.dumps({"synthetic": True, "finished_utc": finished, "links": rows},
                          ensure_ascii=False, indent=2) + "\n"
    if fmt == "csv":
        output = StringIO()
        writer = csv.writer(output)
        writer.writerow(["dataset", "finished_utc", "source", "target", "checked_utc"])
        for row in rows:
            cells = ["SYNTHETIC", finished, row["source"], row["target"], row["checked_utc"]]
            if any(cell.lstrip().startswith(("=", "+", "-", "@")) for cell in cells):
                raise ValueError("Недопустимое значение CSV.")
            writer.writerow(cells)
        return output.getvalue()

    body = "".join(
        "<tr>" + "".join(f"<td>{escape(row[key])}</td>"
                         for key in ("source", "target", "checked_utc")) + "</tr>"
        for row in rows
    )
    return f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Observer • ДЕМО</title>
<style>body{{font:16px system-ui;margin:4%;color:#153245}}table{{border-collapse:collapse}}
td,th{{padding:.7em;text-align:left;border:1px solid #aec4cc}}th{{background:#def3ef}}</style>
</head><body><h1>Observer • Синтетические данные</h1>
<p>Анализ завершён (UTC) — {escape(finished)}</p>
<table><thead><tr><th>Источник</th><th>Цель</th><th>Проверка (UTC)</th></tr></thead>
<tbody>{body}</tbody></table></body></html>
"""


def save_report(run: DemoRun, fmt: str, directory: Path) -> Path:
    content = render_report(run, fmt)
    directory.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=directory, prefix="Observer-demo-", suffix=f".{fmt}",
                            delete=False) as report:
        try:
            report.write(content.encode("utf-8-sig" if fmt == "csv" else "utf-8"))
            report.flush()
        except OSError:
            report.close()
            Path(report.name).unlink(missing_ok=True)
            raise
    return Path(report.name)


def export_demo(run: DemoRun) -> None:
    if not run.links:
        console.print("Нет связей для экспорта.", style="yellow")
        return
    console.print("ДЕМО • Экспорт   [1] JSON   [2] CSV   [3] HTML", markup=False)
    while True:
        try:
            choice = console.input("Формат • Enter или 0 — отмена > ").strip()
            if choice in ("", "0"):
                return
            if choice not in FORMATS:
                console.print("Выбери 1, 2 или 3.")
                continue
            path = save_report(run, FORMATS[choice], Path.home() / "Observer-Exports")
            print(f"Сохранено — {path}")
        except (KeyboardInterrupt, EOFError):
            console.print()
        except (OSError, RuntimeError):
            console.print("Не удалось записать отчёт. Проверь доступ к папке Observer-Exports и место на диске.", style="red")
        except ValueError as exc:
            console.print(str(exc), markup=False, style="yellow")
        return
