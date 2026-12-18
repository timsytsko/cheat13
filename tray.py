"""Windows tray status and exit action."""

import ctypes
from collections.abc import Callable

import pystray
from PIL import Image, ImageDraw
from pystray._util import win32


_DESTINATION = "Все экраны → OpenAI"
_COLORS = {
    "ready": "#2563EB",
    "busy": "#D97706",
    "success": "#15803D",
    "error": "#DC2626",
}


def _icon(color: str) -> Image.Image:
    image = Image.new("RGBA", (64, 64))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((2, 2, 61, 61), radius=14, fill=color)
    draw.rounded_rectangle((12, 14, 51, 42), radius=4, outline="white", width=5)
    draw.line((32, 42, 32, 49), fill="white", width=5)
    draw.line((21, 49, 43, 49), fill="white", width=5)
    return image


def _limit(text: str, units: int) -> str:
    # Windows measures its fixed tray buffers in UTF-16 code units.
    return text.encode("utf-16-le")[: units * 2].decode("utf-16-le", errors="ignore")


def _verify_tray(icon: pystray.Icon) -> None:
    # pystray 0.19.5 ignores Shell_NotifyIcon's result and sets hID instead
    # of uID, so the shell identifies the icon by its window and uID zero.
    data = win32.NOTIFYICONDATAW(
        cbSize=ctypes.sizeof(win32.NOTIFYICONDATAW),
        hWnd=icon._hwnd,
        uID=0,
        uFlags=win32.NIF_TIP,
        szTip=icon.title,
    )
    if not win32.Shell_NotifyIcon(win32.NIM_MODIFY, data):
        raise OSError("Не удалось показать значок в области уведомлений Windows.")


class Tray:
    def __init__(self, on_exit: Callable[[], None]) -> None:
        menu = pystray.Menu(
            pystray.MenuItem(_DESTINATION, None, enabled=False),
            pystray.MenuItem("Выход", lambda: on_exit()),
        )
        self._icon = pystray.Icon(
            "cheat13", _icon("#64748B"), f"{_DESTINATION} · Запуск", menu
        )

    def run(self, on_ready: Callable[[], None]) -> None:
        # pystray calls setup in a separate thread. Propagate startup failures
        # to the coordinator instead of leaving an invisible event loop running.
        startup_error = None

        def setup(icon: pystray.Icon) -> None:
            nonlocal startup_error
            try:
                icon.visible = True
                _verify_tray(icon)
                on_ready()
            except Exception as exc:
                startup_error = exc
                icon.stop()

        self._icon.run(setup=setup)
        if startup_error is not None:
            raise startup_error

    def set_status(self, state: str, message: str) -> None:
        try:
            self._icon.icon = _icon(_COLORS[state])
        except OSError:
            # pystray needs a temporary ICO file even for an in-memory image.
            message = f"Значок не обновлён · {message}"
        self._icon.title = _limit(f"{_DESTINATION} · {message}", 127)

    def stop(self) -> None:
        self._icon.stop()
