import ctypes
import string
import unittest
from unittest.mock import Mock, patch

import hotkeys
from hotkeys import Hotkey, parse_hotkey


class ParseHotkeyTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(parse_hotkey("Ctrl + ALT + s"), (6144, 1))
        self.assertEqual(parse_hotkey("shift+cmd+0"), (768, 29))
        self.assertEqual(parse_hotkey("ctrl+F1"), (4096, 122))
        self.assertEqual(parse_hotkey("alt+F20"), (2048, 90))
        keys = list(string.ascii_lowercase + string.digits) + [f"f{i}" for i in range(1, 21)]
        self.assertEqual(len({parse_hotkey("cmd+" + k) for k in keys}), len(keys))

    def test_invalid(self):
        for value in (None, "", "s", "ctrl", "ctrl+", "ctrl+ctrl+a", "ctrl++a",
                      "ctrl+a+b", "other+a", "alt+ф", "cmd+f0", "win+s", "alt+f21"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_hotkey(value)


class HotkeyTests(unittest.TestCase):
    def setUp(self):
        api = self.api = self.enterContext(patch("hotkeys._carbon")).return_value

        def register(*args):
            args[-1]._obj.value = 42
            return 0

        def identify(*args):
            ctypes.memmove(args[-1], ctypes.byref(hotkeys._ID), 8)
            return 0

        api.InstallEventHandler.side_effect = api.RegisterEventHotKey.side_effect = register
        api.GetEventParameter.side_effect = identify
        api.UnregisterEventHotKey.return_value = api.RemoveEventHandler.return_value = 0
        self.callback, self.error = Mock(), Mock()
        self.key = Hotkey("ctrl+alt+s", self.callback, self.error)

    def test_registration_failure_propagates_and_removes_handler(self):
        self.api.RegisterEventHotKey.side_effect = [-1]
        with self.assertRaises(OSError):
            self.key.start()
        self.key.stop()
        self.api.UnregisterEventHotKey.assert_not_called()
        self.api.RemoveEventHandler.assert_called_once()

    def test_listener_failure_reports_and_unregisters(self):
        self.key.start()
        self.api.GetEventKind.return_value = 5
        self.callback.side_effect = RuntimeError()
        self.key._handler(None, 1, None)
        self.error.assert_called_once_with()
        self.api.UnregisterEventHotKey.assert_called_once()
        self.api.RemoveEventHandler.assert_called_once()

    def test_dispatch_repeat_foreign_event_and_release(self):
        self.key.start()
        self.assertEqual(self.api.RegisterEventHotKey.call_args.args[:2], (1, 6144))
        self.api.GetEventKind.side_effect = [5, 5, 6, 5]
        for _ in range(4):
            self.assertEqual(self.key._handler(None, 1, None), 0)
        self.api.GetEventParameter.side_effect = [0]
        self.assertEqual(self.key._handler(None, 1, None), -9874)
        self.assertEqual(self.callback.call_count, 2)
        self.key.stop()
        self.key.stop()
        self.api.UnregisterEventHotKey.assert_called_once()
        self.api.RemoveEventHandler.assert_called_once()
        self.error.assert_not_called()
