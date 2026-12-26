from .demo import DemoRun, run_demo
from .display import APP_NAME, console, show_logo
from .export import export_demo
from .history import show_history



def retry() -> bool:
    while True:
        choice = console.input(r"\[1] Повторить подключение  \[0] Выход > ").strip()
        if choice in ("1", "0"):
            return choice == "1"
        console.print("Введи 1 или 0.")


def run_menu() -> None:
    runs: list[DemoRun] = []
    options = {"1": "Новый анализ", "2": "История", "3": "Настройки", "0": "Выход"}
    while True:
        for key, label in options.items():
            console.print(f"[{key}] {label}", markup=False)
        if runs:
            console.print("[E] Экспорт последнего демо", markup=False)
        choice = console.input(f"{APP_NAME} > ").strip()
        if choice == "0":
            return
        if choice == "1":
            run = run_demo()
            if run is not None:
                runs.append(run)
        elif choice.lower() == "e" and runs:
            export_demo(runs[-1])
        elif choice == "2":
            show_history(runs)
        elif choice in options:
            console.print(f"{options[choice]} — раздел в разработке.", style="yellow")
        else:
            console.print("Выбери пункт от 0 до 3.")


if __name__ == "__main__":
    show_logo()
    console.print("ДЕМО • Локальный режим. История исчезнет при выходе.", style="yellow")
    try:
        run_menu()
    except (KeyboardInterrupt, EOFError):
        console.print()
