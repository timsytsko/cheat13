"""Register a single Windows hotkey on a dedicated message thread."""

import ctypes
import threading
from collections.abc import Callable
from ctypes import wintypes
from string import ascii_lowercase, digits


_MODIFIERS = {"alt": 0x01, "ctrl": 0x02, "shift": 0x04, "win": 0x08}
_KEYS = {key: ord(key.upper()) for key in ascii_lowercase + digits}
# VK_F1 starts at 0x70. Windows reserves F12 for the debugger.
_KEYS.update({f"f{n}": 0x70 + n - 1 for n in range(1, 25) if n != 12})
_MOD_NOREPEAT = 0x4000
_WM_HOTKEY = 0x0312
_WM_QUIT = 0x0012
_HOTKEY_ID = 1

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.RegisterHotKey.argtypes = (
    wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT
)
_user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
_user32.GetMessageW.argtypes = (
    wintypes.LPMSG, wintypes.HWND, wintypes.UINT, wintypes.UINT
)
_user32.PostThreadMessageW.argtypes = (
    wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)


def parse_hotkey(shortcut: str) -> tuple[int, int]:
    """Return the modifier mask and virtual key for a shortcut."""
    if not isinstance(shortcut, str):
        raise ValueError("Expected a hotkey string")
    *modifiers, key = [part.strip().lower() for part in shortcut.split("+")]
    if not modifiers or key not in _KEYS:
        raise ValueError("Expected modifiers followed by a letter, digit or function key")
    mask = 0
    for modifier in modifiers:
        flag = _MODIFIERS.get(modifier)
        if not flag or mask & flag:
            raise ValueError("Unknown or repeated hotkey modifier")
        mask |= flag
    return mask, _KEYS[key]


class Hotkey:
    def __init__(
        self,
        shortcut: str,
        callback: Callable[[], None],
        on_error: Callable[[], None] | None = None,
    ) -> None:
        self._modifiers, self._key = parse_hotkey(shortcut)
        self._callback = callback
        self._on_error = on_error
        self._startup_done = threading.Event()
        self._error: Exception | None = None
        self._thread = threading.Thread(target=self._listen, name="hotkey", daemon=True)

    def start(self) -> None:
        self._thread.start()
        self._startup_done.wait()
        if self._error is not None:
            raise self._error

    def stop(self) -> None:
        if not self._thread.is_alive():
            return
        self._startup_done.wait()
        if self._error is None:
            if not _user32.PostThreadMessageW(self._thread.native_id, _WM_QUIT, 0, 0):
                raise ctypes.WinError(ctypes.get_last_error())
        self._thread.join()

    def _listen(self) -> None:
        try:
            if not _user32.RegisterHotKey(
                None, _HOTKEY_ID, self._modifiers | _MOD_NOREPEAT, self._key
            ):
                raise ctypes.WinError(ctypes.get_last_error())
        except Exception as exc:
            self._error = exc
            return
        finally:
            self._startup_done.set()

        try:
            msg = wintypes.MSG()
            while True:
                result = _user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if result == 0:
                    return
                if result == -1:
                    if self._on_error is None:
                        raise ctypes.WinError(ctypes.get_last_error())
                    self._on_error()
                    return
                if msg.message == _WM_HOTKEY and msg.wParam == _HOTKEY_ID:
                    self._callback()
        finally:
            if not _user32.UnregisterHotKey(None, _HOTKEY_ID):
                raise ctypes.WinError(ctypes.get_last_error())
