"""Temporary loopback adapter until the backend login contract is agreed."""

import getpass
import warnings
from urllib.parse import urlsplit

import httpx

from .config import Config
from .display import console


def mock_login(config: Config, username: str, password: str) -> bool:
    if urlsplit(config.api_url).hostname not in {"127.0.0.1", "::1"}:
        raise ValueError
    response = httpx.post(
        f"{config.api_url}/mock/login",
        json={"username": username, "password": password},
        timeout=config.timeout,
        trust_env=False,
        follow_redirects=False,
    )
    if response.status_code in (401, 403):
        return False
    if response.status_code != 204:
        raise ValueError
    return True


def sign_in(config: Config) -> bool:
    if urlsplit(config.api_url).hostname not in {"127.0.0.1", "::1"}:
        console.print("Тестовый вход доступен только на 127.0.0.1 или ::1.")
        return False
    console.print("Тестовый вход. Используй только вымышленные данные.", style="yellow")
    while True:
        name = console.input("Логин (Enter — отмена) > ").strip()
        if not name:
            return False
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                password = getpass.getpass("Пароль (Enter — отмена) > ")
        except (getpass.GetPassWarning, OSError):
            console.print("Скрытый ввод недоступен. Открой интерактивный терминал.")
            return False
        try:
            if not password:
                return False
            if mock_login(config, name, password):
                console.print("Тестовый вход выполнен.", style="green")
                return True
            console.print("Неверный логин или пароль.", style="red")
        except httpx.RequestError:
            console.print("Ошибка сети при входе. Попробуй ещё раз.", style="red")
        except ValueError:
            console.print("Неожиданный ответ тестового API.", style="red")
        finally:
            del password
