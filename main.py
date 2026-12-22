"""Coordinate the macOS menu bar, explicit captures and answer publication."""

import os
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock, Thread

import screenshot
from config import Config, ConfigError, load_config
from hotkeys import Hotkey
from providers.base import AnalysisError, AnalysisProvider
from providers.openai_api import OpenAIProvider
from tray import Tray


_HOTKEY_ERROR = "Горячая клавиша недоступна. Перезапустите приложение."
_PENDING = b"..."
_ERROR = "Ошибка".encode("utf-8")


def _read_answer(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _write_answer(path: Path, answer: bytes) -> None:
    # Close the temporary file before replacement. The context also
    # removes the temporary file if writing, closing or replacing fails.
    with NamedTemporaryFile(
        mode="wb", dir=path.parent, delete_on_close=False
    ) as temp:
        temp.write(answer)
        temp.close()
        os.replace(temp.name, path)


@dataclass(frozen=True)
class _PendingAnswer:
    path: Path
    previous: bytes | None
    append: bool

    def contents(self, value: bytes) -> bytes:
        if not self.append or not self.previous:
            return value
        separator = b"" if self.previous.endswith((b"\n", b"\r")) else b"\n"
        return b"".join((self.previous, separator, value))


class Application:
    def __init__(self, path: Path, provider: AnalysisProvider):
        self._path = path
        self._provider = provider
        self._tray = Tray(self.shutdown)
        self._hotkey: Hotkey | None = None
        self._lock = Lock()
        self._closed = False
        self._pending: _PendingAnswer | None = None

    def run(self) -> None:
        try:
            self._tray.run(self._start)
        finally:
            self.shutdown()

    def _start(self) -> None:
        with self._lock:
            if self._closed:
                return
            try:
                config = load_config(self._path)
            except ConfigError as exc:
                self._tray.set_status("error", str(exc))
                return

            shortcut = Hotkey(
                config.hotkey, lambda: self._request(config), on_error=self._listener_failed
            )
            try:
                shortcut.start()
            except (OSError, RuntimeError):
                self._tray.set_status("error", "Не удалось зарегистрировать сочетание клавиш.")
                return
            self._hotkey = shortcut
            self._tray.set_status("ready", f"Готово к захвату · {config.hotkey}")

    def _listener_failed(self) -> None:
        with self._lock:
            if not self._closed:
                # The listener unregisters the shortcut on callback failure.
                self._hotkey = None
                self._tray.set_status("error", _HOTKEY_ERROR)

    def _request(self, config: Config) -> None:
        # A press during startup, publication or shutdown must not queue work.
        if not self._lock.acquire(blocking=False):
            return
        try:
            if self._closed or self._pending is not None or self._hotkey is None:
                return
            path = config.output_path
            try:
                pending = _PendingAnswer(path, _read_answer(path), config.append_answers)
                _write_answer(path, pending.contents(_PENDING))
            except (OSError, ValueError):
                self._report_result("error", "Не удалось обновить файл ответа.")
                return
            self._pending = pending
            self._tray.set_status("busy", "Обработка")
            try:
                Thread(target=self._process, args=(config,), daemon=True).start()
            except RuntimeError:
                self._fail_locked("Не удалось запустить обработку.")
        finally:
            self._lock.release()

    def _process(self, config: Config) -> None:
        try:
            png = screenshot.capture()
        except PermissionError:
            self._fail("Разрешите запись экрана в настройках macOS и перезапустите приложение.")
            return
        except Exception:
            self._fail("Не удалось сделать снимок экранов.")
            return
        try:
            with self._lock:
                if self._closed:
                    return
            answer = self._provider.analyze(png, config.request)
        except AnalysisError as exc:
            self._fail(str(exc))
            return
        except Exception:
            # Raw network errors can contain credentials or request data.
            self._fail("Не удалось обработать запрос к OpenAI.")
            return
        finally:
            del png

        if not isinstance(answer, str) or not answer.strip():
            self._fail("OpenAI не вернул текст ответа.")
            return

        # Shutdown and publication share a lock. Network I/O never holds it.
        with self._lock:
            if self._closed:
                return
            assert self._pending is not None
            try:
                _write_answer(self._pending.path, self._pending.contents(answer.encode("utf-8")))
            except (OSError, ValueError):
                self._fail_locked("Не удалось записать ответ.")
            else:
                self._pending = None
                self._report_result("success", "Новый ответ сохранён.")

    def _report_result(self, state: str, message: str) -> None:
        if self._hotkey is None:
            state = "error"
            message = f"{message} {_HOTKEY_ERROR}"
        self._tray.set_status(state, message)

    def _fail(self, error: str) -> None:
        with self._lock:
            if not self._closed:
                self._fail_locked(error)

    def _fail_locked(self, message: str) -> None:
        assert self._pending is not None
        pending = self._pending
        self._pending = None
        try:
            _write_answer(pending.path, pending.contents(_ERROR))
        except (OSError, ValueError):
            message = "Не удалось обновить файл ответа. " + message
        self._report_result("error", message)

    def shutdown(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            pending = self._pending
            self._pending = None
        try:
            if self._hotkey is not None:
                self._hotkey.stop()
            if pending is not None:
                # Only undo our own in-progress marker on an orderly exit.
                if _read_answer(pending.path) == pending.contents(_PENDING):
                    if pending.previous is None:
                        pending.path.unlink()
                    else:
                        _write_answer(pending.path, pending.previous)
        finally:
            self._tray.stop()


if __name__ == "__main__":
    Application(Path(__file__).with_name("config.json"), OpenAIProvider()).run()
