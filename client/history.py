"""Display synthetic runs supplied by the current menu session."""

from .demo import DemoRun
from .display import console
from .export import export_demo
from .results import show_results


def show_history(runs: list[DemoRun]) -> None:
    console.print("ДЕМО • История текущего сеанса", style="bold cyan")
    if not runs:
        console.print("История пуста. Выбери «Новый анализ» в меню.")
        return

    choices = {str(i): run for i, run in enumerate(reversed(runs), 1)}
    for number, run in choices.items():
        status = "Готово" if run.links else "Нет совпадений"
        console.print(
            f"[{number}] {run.finished:%d.%m.%Y %H:%M:%S} UTC | {status} | Связей — {len(run.links)}",
            markup=False, highlight=False,
        )

    selected = None
    while True:
        try:
            choice = console.input("Номер записи • Enter или 0 — в меню > ").strip()
        except (KeyboardInterrupt, EOFError):
            console.print()
            return
        if choice in ("", "0"):
            return
        if choice.lower() == "e" and selected is not None:
            export_demo(selected)
            continue
        if choice not in choices:
            console.print("Выбери номер из списка.", style="yellow")
            continue
        run = choices[choice]
        console.print(f"ДЕМО • Запись №{choice} • {run.finished:%d.%m.%Y %H:%M:%S} UTC")
        selected = run
        show_results(list(run.links))
        console.print(f"[E] Экспорт записи №{choice}", markup=False)
