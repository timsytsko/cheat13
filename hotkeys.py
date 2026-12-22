"""Register one physical shortcut on the macOS main event loop."""

import ctypes as c
from collections.abc import Callable


_MODIFIERS = {"cmd": 256, "shift": 512, "alt": 2048, "ctrl": 4096}
_KEYS = dict(zip("asdfhgzxcv", range(10)))
_KEYS.update(dict(zip("bqweryt123465", range(11, 24))))
_KEYS.update(dict(zip("9078", (25, 29, 26, 28))))
_KEYS.update(dict(zip("ouip", (31, 32, 34, 35))))
_KEYS.update(dict(zip("ljknm", (37, 38, 40, 45, 46))))
_FUNCTIONS = (122, 120, 99, 118, 96, 97, 98, 100, 101, 109,
              103, 111, 105, 107, 113, 106, 64, 79, 80, 90)
_KEYS.update({f"f{i}": code for i, code in enumerate(_FUNCTIONS, 1)})


def parse_hotkey(shortcut: str) -> tuple[int, int]:
    """Return Carbon flags and a US physical key code."""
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


class _Pair(c.Structure):
    # EventTypeSpec and EventHotKeyID both consist of two UInt32 fields.
    _fields_ = [("signature", c.c_uint32), ("number", c.c_uint32)]


_Handler = c.CFUNCTYPE(c.c_int32, c.c_void_p, c.c_void_p, c.c_void_p)
_ID = _Pair(int.from_bytes(b"Ch13"), 1)
_KEYBOARD = int.from_bytes(b"keyb")
_PRESSED, _RELEASED = 5, 6
_UNHANDLED = -9874


def _carbon():
    api = c.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
    ptr, uint = c.c_void_p, c.c_uint32
    api.GetApplicationEventTarget.restype = ptr
    api.GetEventKind.argtypes = [ptr]
    api.GetEventParameter.argtypes = [ptr, uint, uint, ptr, uint, ptr, ptr]
    api.InstallEventHandler.argtypes = [ptr, _Handler, uint, c.POINTER(_Pair), ptr, c.POINTER(ptr)]
    api.RegisterEventHotKey.argtypes = [uint, uint, _Pair, ptr, uint, c.POINTER(ptr)]
    api.UnregisterEventHotKey.argtypes = [ptr]
    api.RemoveEventHandler.argtypes = [ptr]
    return api


def _check(status):
    if status:
        raise OSError(f"Carbon returned {status}")


class Hotkey:
    def __init__(self, shortcut: str, callback: Callable[[], None],
                 on_error: Callable[[], None] | None = None):
        self._modifiers, self._key = parse_hotkey(shortcut)
        self._callback = callback
        self._on_error = on_error
        self._handler = _Handler(self._dispatch)
        self._listener = c.c_void_p()
        self._registration = c.c_void_p()
        self._held = False

    def start(self):
        self._api = _carbon()
        target = self._api.GetApplicationEventTarget()
        events = (_Pair * 2)(_Pair(_KEYBOARD, _PRESSED), _Pair(_KEYBOARD, _RELEASED))
        _check(self._api.InstallEventHandler(target, self._handler, 2, events,
                                             None, c.byref(self._listener)))
        try:
            _check(self._api.RegisterEventHotKey(self._key, self._modifiers, _ID,
                                                 target, 0, c.byref(self._registration)))
        except Exception:
            self.stop()
            raise

    def _dispatch(self, caller, event, context):
        identifier = _Pair()
        result = self._api.GetEventParameter(
            event, int.from_bytes(b"----"), int.from_bytes(b"hkid"), None,
            c.sizeof(identifier), None, c.byref(identifier))
        if result or bytes(identifier) != bytes(_ID):
            return _UNHANDLED
        pressed = self._api.GetEventKind(event) == _PRESSED
        fire = pressed and not self._held
        self._held = pressed
        if fire:
            try:
                self._callback()
            except Exception:
                self.stop()
                if self._on_error:
                    self._on_error()
                else:
                    raise
        return 0

    def stop(self):
        try:
            if self._registration:
                _check(self._api.UnregisterEventHotKey(self._registration))
                self._registration = c.c_void_p()
        finally:
            if self._listener:
                _check(self._api.RemoveEventHandler(self._listener))
                self._listener = c.c_void_p()
