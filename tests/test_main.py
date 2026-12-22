import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import main
from providers.base import AnalysisError, AnalysisProvider


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = root / "config.json"
        self.config.write_text("{}", encoding="utf-8")
        self.output = root / "answer.txt"
        self.output.write_bytes(b"old")
        self.enterContext(patch.dict(os.environ, OPENAI_API_KEY="test-key"))
        self.tray = self.enterContext(patch("main.Tray")).return_value
        self.hotkey = self.enterContext(patch("main.Hotkey"))
        self.capture = self.enterContext(patch("main.screenshot.capture", return_value=b"png"))
        self.provider = Mock(spec=AnalysisProvider)
        self.provider.analyze.return_value = "Ответ — 42"
        self.app = main.Application(self.config, self.provider)
        self.addCleanup(self.app.shutdown)
        self.threads = []

        def make_thread(**kwargs):
            worker = threading.Thread(**kwargs)
            self.threads.append(worker)
            return worker

        self.enterContext(patch("main.Thread", side_effect=make_thread))

    def start(self):
        self.app._start()
        self.hotkey.return_value.start.assert_called_once_with()
        shortcut, self.press = self.hotkey.call_args.args
        self.assertEqual(shortcut, "ctrl+alt+s")

    def wait_for_worker(self):
        worker = self.threads[-1]
        worker.join(timeout=5)
        self.assertFalse(worker.is_alive())

    def assert_failure(self, expected="old"):
        self.assertEqual(self.tray.set_status.call_args.args[0], "error")
        self.assertEqual(self.output.read_bytes(), expected.encode("utf-8"))
        self.assertEqual(set(self.output.parent.iterdir()), {self.config, self.output})

    def test_tray_controls_startup_and_shutdown(self):
        def tray_loop(ready):
            self.hotkey.assert_not_called()
            ready()
            self.hotkey.return_value.start.assert_called_once_with()
            self.app.shutdown()

        self.tray.run.side_effect = tray_loop
        self.app.run()
        self.hotkey.return_value.stop.assert_called_once_with()
        self.tray.stop.assert_called_once_with()
        self.capture.assert_not_called()

    def test_codeword_written_with_leading_zero(self):
        self.start()
        self.provider.analyze.return_value = "01"
        self.press()
        self.wait_for_worker()
        self.assertEqual(self.output.read_bytes(), b"01")

    def test_invalid_config_never_arms_hotkey(self):
        self.config.write_text('{"timeout":false}', encoding="utf-8")
        self.app._start()
        self.hotkey.assert_not_called()
        self.assert_failure()

    def test_unavailable_shortcut(self):
        self.hotkey.return_value.start.side_effect = OSError()
        self.app._start()
        self.assert_failure()
        self.capture.assert_not_called()

    def test_listener_failure_disables_requests_and_reports_error(self):
        self.start()
        self.hotkey.call_args.kwargs["on_error"]()
        self.press()
        self.assert_failure()
        self.capture.assert_not_called()

    def test_request_error_keeps_listener_restart_instruction(self):
        self.start()

        def analyze(png, settings):
            self.hotkey.call_args.kwargs["on_error"]()
            raise AnalysisError("Отказ.")

        self.provider.analyze.side_effect = analyze
        self.press()
        self.wait_for_worker()
        self.assert_failure("Ошибка")
        message = self.tray.set_status.call_args.args[1]
        self.assertIn("Отказ.", message)
        self.assertIn("Перезапустите", message)

    def test_worker_start_failure_does_not_block_next_press(self):
        self.start()
        with patch("main.Thread") as thread:
            thread.return_value.start.side_effect = RuntimeError()
            self.press()
        self.assert_failure("Ошибка")
        self.capture.assert_not_called()
        self.press()
        self.wait_for_worker()
        self.assertEqual(self.output.read_text(encoding="utf-8"), "Ответ — 42")

    def test_busy_presses_are_ignored_and_next_request_works(self):
        self.start()
        entered, release = threading.Event(), threading.Event()

        def analyze(png, settings):
            entered.set()
            release.wait(5)
            return "Ответ — 42"

        self.provider.analyze.side_effect = analyze
        self.press()
        try:
            self.assertTrue(entered.wait(5))
            with patch("main._write_answer") as write:
                self.press()
                write.assert_not_called()
            self.assertEqual(len(self.threads), 1)
            self.assertEqual(self.tray.set_status.call_args.args[0], "busy")
            self.assertEqual(self.output.read_bytes(), b"...")
        finally:
            release.set()
            self.wait_for_worker()
        self.capture.assert_called_once_with()
        self.provider.analyze.assert_called_once_with(b"png", main.load_config(self.config).request)
        self.assertEqual(self.output.read_bytes(), "Ответ — 42".encode())
        self.assertEqual(self.tray.set_status.call_args.args[0], "success")
        self.press()
        self.wait_for_worker()
        self.assertEqual(self.provider.analyze.call_count, 2)

    def test_denied_permission_prevents_upload(self):
        self.start()
        self.capture.side_effect = PermissionError()
        self.press()
        self.wait_for_worker()
        self.provider.analyze.assert_not_called()
        self.assert_failure("Ошибка")
        self.assertIn("запись экрана", str(self.tray.set_status.call_args))

    def test_capture_failure_then_recovery(self):
        self.start()
        self.capture.side_effect = [OSError("sensitive"), b"png"]
        self.press()
        self.wait_for_worker()
        self.provider.analyze.assert_not_called()
        self.assert_failure("Ошибка")
        self.assertNotIn("sensitive", str(self.tray.set_status.call_args))
        self.press()
        self.wait_for_worker()
        self.assertEqual(self.output.read_text(encoding="utf-8"), "Ответ — 42")

    def test_provider_errors_or_bad_answers_write_error_marker(self):
        self.start()
        for result in (AnalysisError("Отказ"), RuntimeError("sensitive"), "   ", None):
            with self.subTest(result=result):
                self.provider.analyze.side_effect = [result]
                self.press()
                self.wait_for_worker()
                self.assert_failure("Ошибка")
                self.assertNotIn("sensitive", str(self.tray.set_status.call_args))

    def test_failed_marker_preserves_answer_and_skips_capture(self):
        self.start()
        with patch("main.os.replace", side_effect=PermissionError()) as replace:
            self.press()
        replace.assert_called_once()
        source, target = replace.call_args.args
        self.assertEqual(target, self.output)
        self.assertEqual(Path(source).parent, self.output.parent)
        self.assert_failure()
        self.capture.assert_not_called()
        self.provider.analyze.assert_not_called()
        self.press()
        self.wait_for_worker()
        self.assertEqual(self.output.read_text(encoding="utf-8"), "Ответ — 42")

    def test_failed_answer_replace_tries_to_publish_error(self):
        self.start()
        replace = os.replace
        writes = []

        def fail_answer(source, target):
            writes.append(Path(source).read_text(encoding="utf-8"))
            if len(writes) == 2:
                raise PermissionError()
            replace(source, target)

        with patch("main.os.replace", side_effect=fail_answer):
            self.press()
            self.wait_for_worker()
        self.assertEqual(writes, ["...", "Ответ — 42", "Ошибка"])
        self.assert_failure("Ошибка")

    def test_first_request_creates_marker_before_capture(self):
        self.output.unlink()
        self.start()
        observed = []

        def capture():
            observed.append(self.output.read_bytes())
            return b"png"

        self.capture.side_effect = capture
        self.press()
        self.wait_for_worker()
        self.assertEqual(observed, [b"..."])
        self.assertEqual(self.output.read_text(encoding="utf-8"), "Ответ — 42")

    def start_appending(self):
        self.config.write_text('{"append_answers":true}', encoding="utf-8")
        self.start()

    def test_append_replaces_only_the_new_marker_on_error_and_success(self):
        self.start_appending()
        observed = []

        def capture():
            observed.append(self.output.read_bytes())
            return b"png"

        self.capture.side_effect = capture
        self.provider.analyze.side_effect = ["42", AnalysisError("Отказ"), "17"]
        for result in ("42", "Ошибка", "17"):
            previous = self.output.read_bytes()
            self.press()
            self.wait_for_worker()
            self.assertEqual(observed[-1], previous + b"\n...")
            self.assertEqual(self.output.read_bytes(), previous + b"\n" + result.encode())

    def test_append_avoids_extra_blank_lines(self):
        self.start_appending()
        self.provider.analyze.return_value = "42"
        for previous in (None, b"", b"17\n", b"17\r\n"):
            with self.subTest(previous=previous):
                if previous is None:
                    self.output.unlink()
                else:
                    self.output.write_bytes(previous)
                self.press()
                self.wait_for_worker()
                self.assertEqual(self.output.read_bytes(), (previous or b"") + b"42")

    def test_append_shutdown_restores_original_bytes(self):
        self.start_appending()
        previous = "Ответ\r\n42".encode()
        self.output.write_bytes(previous)

        def analyze(png, settings):
            self.app.shutdown()
            return "late"

        self.provider.analyze.side_effect = analyze
        self.press()
        self.wait_for_worker()
        self.assertEqual(self.output.read_bytes(), previous)

    def test_error_marker_write_failure_reports_file_error_and_allows_retry(self):
        self.start()
        self.provider.analyze.side_effect = [AnalysisError("Отказ."), "42"]
        write = main._write_answer

        def fail_error_marker(path, data):
            if data == "Ошибка".encode("utf-8"):
                raise PermissionError("sensitive path")
            write(path, data)

        with patch("main._write_answer", side_effect=fail_error_marker):
            self.press()
            self.wait_for_worker()
        self.assert_failure("...")
        message = self.tray.set_status.call_args.args[1]
        self.assertIn("файл ответа", message)
        self.assertNotIn("sensitive", message)
        self.press()
        self.wait_for_worker()
        self.assertEqual(self.output.read_bytes(), b"42")

    def test_shutdown_removes_new_marker_and_discards_late_failure(self):
        self.output.unlink()
        self.start()

        def analyze(png, settings):
            self.app.shutdown()
            raise AnalysisError("Отказ.")

        self.provider.analyze.side_effect = analyze
        self.press()
        self.wait_for_worker()
        self.provider.analyze.assert_called_once()
        self.assertFalse(self.output.exists())

    def test_shutdown_preserves_external_edit(self):
        self.start()

        def analyze(png, settings):
            self.output.write_bytes(b"edited")
            self.app.shutdown()
            return "late"

        self.provider.analyze.side_effect = analyze
        self.press()
        self.wait_for_worker()
        self.assertEqual(self.output.read_bytes(), b"edited")

    def test_shutdown_during_capture(self):
        self.start()
        entered, release = threading.Event(), threading.Event()

        def capture():
            entered.set()
            release.wait(5)
            return b"png"

        self.capture.side_effect = capture
        self.press()
        try:
            self.assertTrue(entered.wait(5))
            self.assertEqual(self.output.read_bytes(), b"...")
            self.app.shutdown()
        finally:
            release.set()
            self.wait_for_worker()
        self.provider.analyze.assert_not_called()
        self.assertEqual(self.output.read_bytes(), b"old")

    def test_shutdown_during_request_disarms_hotkey_and_discards_late_answer(self):
        self.start()
        entered, release = threading.Event(), threading.Event()

        def analyze(png, settings):
            entered.set()
            release.wait(5)
            return "late"

        self.provider.analyze.side_effect = analyze
        self.press()
        try:
            self.assertTrue(entered.wait(5))
            self.app.shutdown()
            self.hotkey.return_value.stop.assert_called_once_with()
            self.press()
        finally:
            release.set()
            self.wait_for_worker()
        self.assertEqual(len(self.threads), 1)
        self.assertEqual(self.output.read_bytes(), b"old")
        self.assertEqual(self.tray.set_status.call_args.args[0], "busy")
