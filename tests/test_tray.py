import unittest
from unittest.mock import Mock, PropertyMock, patch

from tray import Tray, win32


@patch("tray.pystray.Icon")
class TrayTests(unittest.TestCase):
    def setUp(self):
        self.shell = self.enterContext(patch("tray.win32.Shell_NotifyIcon", return_value=1))

    def _mock_loop(self, icon_class):
        icon = icon_class.return_value
        icon._hwnd = 123
        icon.title = "Все экраны → OpenAI"
        icon.visible = False
        icon.run.side_effect = lambda setup: setup(icon)
        return icon

    def test_disclosure_before_ready_and_exit_callback(self, icon_class):
        icon = self._mock_loop(icon_class)
        on_exit = Mock()
        tray = Tray(on_exit)

        def check_disclosure():
            self.assertTrue(icon.visible)
            self.shell.assert_called_once()
            code, data = self.shell.call_args.args
            self.assertEqual(code, win32.NIM_MODIFY)
            self.assertEqual((data.hWnd, data.uID), (icon._hwnd, 0))
            self.assertEqual(data.uFlags, win32.NIF_TIP)
            self.assertEqual(data.szTip, icon.title)
            self.assertIn("Все экраны → OpenAI", data.szTip)
            icon.notify.assert_not_called()

        ready = Mock(side_effect=check_disclosure)
        tray.run(ready)
        ready.assert_called_once_with()
        menu = icon_class.call_args.args[3]
        menu.items[-1](icon)
        on_exit.assert_called_once_with()
        tray.stop()
        icon.stop.assert_called_once_with()

    def test_missing_tray_icon_blocks_startup(self, icon_class):
        icon = self._mock_loop(icon_class)
        self.shell.return_value = 0
        ready = Mock()
        with self.assertRaises(OSError):
            Tray(Mock()).run(ready)
        ready.assert_not_called()
        icon.notify.assert_not_called()
        icon.stop.assert_called_once_with()

    def test_startup_does_not_depend_on_notifications(self, icon_class):
        icon = self._mock_loop(icon_class)
        icon.notify.side_effect = OSError
        ready = Mock()
        Tray(Mock()).run(ready)
        icon.notify.assert_not_called()
        ready.assert_called_once_with()
        icon.stop.assert_not_called()

    def test_distinct_status_icons_without_notifications(self, icon_class):
        icon = icon_class.return_value
        tray = Tray(Mock())
        colors = set()
        for state in ("ready", "busy", "success", "error"):
            tray.set_status(state, state)
            self.assertIn("OpenAI", icon.title)
            self.assertIn(state, icon.title)
            colors.add(icon.icon.getpixel((32, 32)))
        self.assertEqual(len(colors), 4)
        icon.notify.assert_not_called()

    def test_windows_buffer_limits(self, icon_class):
        icon = icon_class.return_value
        tray = Tray(Mock())
        tray.set_status("error", "📁" * 300)
        self.assertLessEqual(len(icon.title.encode("utf-16-le")), 127 * 2)
        icon.notify.assert_not_called()

    def test_icon_file_error_keeps_text_status(self, icon_class):
        icon = icon_class.return_value
        type(icon).icon = PropertyMock(side_effect=OSError("sensitive path"))
        Tray(Mock()).set_status("busy", "Обработка")
        self.assertIn("Обработка", icon.title)
        self.assertIn("Значок не обновлён", icon.title)
        self.assertNotIn("sensitive", icon.title)
