import unittest
from threading import Thread
from unittest.mock import Mock, patch

from tray import Tray


class TrayTests(unittest.TestCase):
    def setUp(self):
        self.kit = Mock()
        self.helper = Mock()
        self.enterContext(patch.dict("sys.modules", {
            "AppKit": self.kit, "PyObjCTools.AppHelper": self.helper}))
        self.target = self.enterContext(patch("tray._exit_target"))
        self.app = self.kit.NSApplication.sharedApplication.return_value
        self.bar = self.kit.NSStatusBar.systemStatusBar.return_value
        self.item = self.bar.statusItemWithLength_.return_value
        self.button = self.item.button.return_value
        self.tray = Tray(Mock())

    def test_disclosure_before_ready_and_exit_callback(self):
        def ready():
            self.assertIn("Все экраны → OpenAI", self.button.setToolTip_.call_args.args[0])
            self.item.setMenu_.assert_called_once()
            self.target.assert_called_once_with(self.tray._on_exit)

        self.tray.run(ready)
        self.app.run.assert_called_once()
        self.bar.removeStatusItem_.assert_called_once_with(self.item)
        self.tray.stop()
        self.app.stop_.assert_called_once_with(None)

    def test_missing_tray_icon_blocks_startup(self):
        self.item.button.return_value = None
        ready = Mock()
        with self.assertRaises(OSError):
            self.tray.run(ready)
        ready.assert_not_called()
        self.app.run.assert_not_called()

    def test_distinct_status_icons_and_full_tooltip(self):
        self.tray.run(Mock())
        icons = set()
        for state in ("ready", "busy", "success", "error"):
            self.tray.set_status(state, state)
            text = self.button.setToolTip_.call_args.args[0]
            self.assertIn("OpenAI", text)
            self.assertIn(state, text)
            icons.add(self.button.setTitle_.call_args.args[0])
        self.assertEqual(len(icons), 4)

    def test_worker_updates_are_scheduled_on_main_loop(self):
        self.tray.run(Mock())
        worker = Thread(target=self.tray.set_status, args=("ready", "OK"))
        worker.start()
        worker.join()
        self.helper.callAfter.assert_called_once_with(self.tray.set_status, "ready", "OK")
        self.button.setTitle_.assert_called_once()
