import ctypes
import queue
import threading
import unittest
from unittest.mock import Mock, patch

from hotkeys import Hotkey, parse_hotkey


class ParseHotkeyTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(parse_hotkey("Ctrl + ALT + s"), (3, ord("S")))
        self.assertEqual(parse_hotkey("shift+win+0"), (12, ord("0")))
        self.assertEqual(parse_hotkey("ctrl+F1"), (2, 0x70))
        self.assertEqual(parse_hotkey("alt+F24"), (1, 0x87))

    def test_invalid(self):
        for value in (
            None, "", "s", "ctrl", "ctrl+", "ctrl+ctrl+a", "ctrl++a",
            "ctrl+a+b", "other+a", "alt+ф", "win+f0", "alt+f12", "alt+f25",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_hotkey(value)


@patch("hotkeys._user32")
class HotkeyTests(unittest.TestCase):
    def test_registration_failure_propagates_to_start(self, user32):
        user32.RegisterHotKey.return_value = 0
        on_error = Mock()
        hotkey = Hotkey("ctrl+alt+s", Mock(), on_error)
        with self.assertRaises(OSError):
            hotkey.start()
        hotkey.stop()
        user32.GetMessageW.assert_not_called()
        user32.UnregisterHotKey.assert_not_called()
        on_error.assert_not_called()

    def test_listener_failure_reports_and_unregisters(self, user32):
        user32.RegisterHotKey.return_value = 1
        user32.GetMessageW.return_value = -1
        reported = threading.Event()
        callback = Mock()
        on_error = Mock(side_effect=reported.set)
        hotkey = Hotkey("ctrl+alt+s", callback, on_error)
        hotkey.start()
        self.assertTrue(reported.wait(2))
        hotkey.stop()
        callback.assert_not_called()
        on_error.assert_called_once_with()
        user32.UnregisterHotKey.assert_called_once_with(None, 1)

    def test_message_dispatch_and_release(self, user32):
        messages = queue.Queue()
        threads = []
        fired = threading.Event()
        callback = Mock(side_effect=fired.set)

        def record_thread(*args):
            threads.append(threading.get_native_id())
            return 1

        def get_message(pointer, *args):
            code, key_id = messages.get(timeout=5)
            msg = ctypes.cast(pointer, ctypes.wintypes.LPMSG).contents
            msg.message = code
            msg.wParam = key_id
            return int(code != 0x0012)

        def post_message(thread_id, code, wparam, lparam):
            messages.put((code, wparam))
            return 1

        user32.RegisterHotKey.side_effect = record_thread
        user32.GetMessageW.side_effect = get_message
        user32.PostThreadMessageW.side_effect = post_message
        user32.UnregisterHotKey.side_effect = record_thread
        on_error = Mock()
        hotkey = Hotkey("ctrl+alt+s", callback, on_error)
        hotkey.start()
        try:
            user32.RegisterHotKey.assert_called_once_with(None, 1, 0x4003, ord("S"))
            messages.put((0x0312, 2))
            messages.put((0x0400, 1))
            messages.put((0x0312, 1))
            self.assertTrue(fired.wait(2))
        finally:
            hotkey.stop()
            hotkey.stop()
        callback.assert_called_once_with()
        on_error.assert_not_called()
        self.assertNotEqual(threads[0], threading.get_native_id())
        self.assertEqual(threads[0], threads[1])
        user32.PostThreadMessageW.assert_called_once_with(threads[0], 0x0012, 0, 0)
        user32.UnregisterHotKey.assert_called_once_with(None, 1)
