"""Load and validate application settings before enabling screen capture."""

import json
import os
from dataclasses import dataclass
from pathlib import Path
from threading import TIMEOUT_MAX

from hotkeys import parse_hotkey
from providers.base import RequestSettings


class ConfigError(Exception):
    """A configuration error safe to display in the tray."""


@dataclass(frozen=True)
class Config:
    hotkey: str
    output_path: Path
    request: RequestSettings
    append_answers: bool = False


_DEFAULTS = {
    "hotkey": "ctrl+alt+s",
    "provider": "openai",
    "model": "gpt-6-luna",
    "reasoning_effort": "medium",
    "output_path": "answer.txt",
    "append_answers": False,
    "timeout": 120,
    "save_screenshots": False,
    "language": "ru",
}


def _ensure_api_key(path: Path) -> None:
    """Load only the local API key into this process if the environment did not supply it."""
    if os.getenv("OPENAI_API_KEY", "").strip():
        return
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        raise ConfigError("Задайте OPENAI_API_KEY в окружении или в .env.") from None
    except (OSError, UnicodeError):
        raise ConfigError("Не удалось прочитать .env в кодировке UTF-8.") from None

    key = None
    for line in lines:
        name, _, value = line.partition("=")
        if name.strip() != "OPENAI_API_KEY":
            continue
        if key is not None:
            raise ConfigError("Оставьте только одну строку OPENAI_API_KEY в .env.")
        key = value.strip()
        if len(key) >= 2 and key[0] in ("'", '"') and key[-1] == key[0]:
            key = key[1:-1]
    if not key or not key.isascii() or not key.isprintable() or any(c in key for c in " '\""):
        raise ConfigError("Проверьте значение OPENAI_API_KEY в .env.")
    try:
        os.environ["OPENAI_API_KEY"] = key
    except (OSError, ValueError):
        raise ConfigError("Не удалось загрузить OPENAI_API_KEY из .env.") from None


def _output_path(path: Path, value: str) -> Path:
    target = Path(value)
    if (
        (target.anchor and not target.is_absolute())
        or os.path.isreserved(value)
        or value.endswith(("/", "\\"))
    ):
        raise ConfigError("Недопустимый путь output_path.")
    try:
        output = (path.absolute().parent / target).resolve()
        if output.is_dir() or output in (path.resolve(), path.with_name(".env").resolve()):
            raise ConfigError("output_path должен указывать на отдельный файл ответа.")
    except (OSError, ValueError):
        raise ConfigError("Недопустимый путь output_path.") from None
    return output


def load_config(path: Path) -> Config:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        raise ConfigError("Не удалось прочитать настройки JSON.") from None
    if not isinstance(data, dict) or data.keys() - _DEFAULTS.keys():
        raise ConfigError("Ожидается объект JSON только с поддерживаемыми параметрами.")

    settings = _DEFAULTS | data
    if settings["provider"] != "openai":
        raise ConfigError("Поддерживается только provider openai.")
    if settings["save_screenshots"] is not False:
        raise ConfigError("Значение save_screenshots должно быть false.")
    if not isinstance(settings["append_answers"], bool):
        raise ConfigError("Значение append_answers должно быть true или false.")
    timeout = settings["timeout"]
    if type(timeout) is not int or not 0 < timeout <= TIMEOUT_MAX:
        raise ConfigError(f"timeout должен быть целым числом от 1 до {int(TIMEOUT_MAX)} с.")
    if settings["reasoning_effort"] not in ("none", "low", "medium", "high", "xhigh", "max"):
        raise ConfigError("Неподдерживаемое значение reasoning_effort.")

    for field in ("hotkey", "model", "language", "output_path"):
        value = settings[field]
        if not isinstance(value, str) or not value.strip() or not value.isprintable():
            raise ConfigError(f"Некорректное значение {field}.")
    try:
        parse_hotkey(settings["hotkey"])
    except ValueError:
        raise ConfigError("Некорректное сочетание клавиш hotkey.") from None
    output = _output_path(path, settings["output_path"])
    _ensure_api_key(path.with_name(".env"))

    request = RequestSettings(
        model=settings["model"].strip(),
        reasoning_effort=settings["reasoning_effort"],
        language=settings["language"].strip(),
        timeout=timeout,
    )
    return Config(settings["hotkey"], output, request, settings["append_answers"])
