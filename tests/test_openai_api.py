import base64
import json
import socket
import unittest
from http.client import IncompleteRead
from threading import Event
from unittest.mock import patch

from providers.base import AnalysisError, RequestSettings
from providers.openai_api import OpenAIProvider


def message(text, **fields):
    return {
        "type": "message",
        "role": "assistant",
        "status": "completed",
        "content": [{"type": "output_text", "text": text}],
        **fields,
    }


def completed(*output, **fields):
    return json.dumps({"status": "completed", "output": output, **fields}).encode()


class OpenAIProviderTests(unittest.TestCase):
    def setUp(self):
        self.key = self.enterContext(patch("providers.openai_api.os.getenv", return_value="fake-key"))
        self.https = self.enterContext(patch("providers.openai_api.HTTPSConnection"))
        self.connection = self.https.return_value
        self.response = self.connection.getresponse.return_value.__enter__.return_value
        self.response.status = 200
        self.response.read.return_value = completed(message("Ответ"))
        self.settings = RequestSettings("test-model", "high", "ru", 7)
        self.provider = OpenAIProvider()

    def analyze(self):
        return self.provider.analyze(b"test-image", self.settings)

    def test_one_independent_request(self):
        self.response.read.return_value = completed(
            {"type": "reasoning"}, message("Working", phase="commentary"),
            message("Ответ"), message("Пояснение", phase="final_answer"),
        )
        self.assertEqual(self.analyze(), "Ответ\nПояснение")
        self.https.assert_called_once_with("api.openai.com", timeout=7)
        self.connection.request.assert_called_once()
        args, kwargs = self.connection.request.call_args
        self.assertEqual(args, ("POST", "/v1/responses"))
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer fake-key")
        self.assertEqual(kwargs["headers"]["Content-Type"], "application/json")
        payload = json.loads(kwargs["body"])
        self.assertEqual(set(payload), {"model", "reasoning", "store", "input"})
        self.assertEqual(payload["model"], "test-model")
        self.assertEqual(payload["reasoning"], {"effort": "high"})
        self.assertIs(payload["store"], False)
        user, = payload["input"]
        self.assertEqual(user["role"], "user")
        prompt, image = user["content"]
        self.assertEqual(prompt["type"], "input_text")
        self.assertIn("ru", prompt["text"])
        self.assertIn("only the final answer in the exact format", prompt["text"])
        self.assertIn("preserve all leading zeros", prompt["text"])
        self.assertNotIn("as a single number", prompt["text"])
        self.assertEqual(image["type"], "input_image")
        prefix, data = image["image_url"].split(",")
        self.assertEqual(prefix, "data:image/png;base64")
        self.assertEqual(base64.b64decode(data), b"test-image")
        self.connection.close.assert_called_once()

    def test_codewords_preserve_leading_zeros(self):
        for code in ("01", "000", "00101"):
            with self.subTest(code=code):
                self.response.read.return_value = completed(message(code))
                self.assertEqual(self.analyze(), code)

    def test_http_errors_and_redirects_do_not_retry(self):
        for status in (301, 307, 400, 401, 403, 404, 408, 422, 429, 500, 504):
            with self.subTest(status=status):
                self.connection.request.reset_mock()
                self.response.status = status
                with self.assertRaises(AnalysisError):
                    self.analyze()
                self.connection.request.assert_called_once()
                self.response.read.assert_not_called()

    def test_invalid_results_and_refusals(self):
        refusal = {"type": "refusal", "refusal": "private"}
        mixed = message("private")
        mixed["content"].append(refusal)
        for raw in (
            b"private", b"[]", b"{}", b"\xff", completed(), completed("private"),
            completed(message("private"), status="incomplete"),
            completed(message("private"), error={"message": "private"}),
            completed(message("private"), incomplete_details={}),
            completed(message("private", status="incomplete")),
            completed(message("private", role="user")),
            completed(message("private", phase="commentary")),
            completed(message(None)), completed(message("  ")), completed(mixed),
            completed(message("private", content=None)), completed(message("private", content=[None])),
        ):
            with self.subTest(raw=raw):
                self.response.read.return_value = raw
                with self.assertRaises(AnalysisError) as caught:
                    self.analyze()
                self.assertNotIn("private", str(caught.exception))

    def test_transport_failures_are_safe(self):
        for error in (TimeoutError("fake-key"), OSError("fake-key"), IncompleteRead(b"fake-key")):
            with self.subTest(error=error):
                self.connection.reset_mock()
                self.response.read.side_effect = error
                with self.assertRaises(AnalysisError) as caught:
                    self.analyze()
                self.assertNotIn("fake-key", str(caught.exception))
                self.connection.request.assert_called_once()
                self.connection.close.assert_called_once()

    def test_expired_deadline_during_connection_prevents_upload(self):
        with patch("providers.openai_api.monotonic", side_effect=[0, 7]):
            with self.assertRaisesRegex(AnalysisError, "время"):
                self.analyze()
        self.connection.request.assert_not_called()

    def test_slow_connection_closed_after_cancellation_without_upload(self):
        release, closed = Event(), Event()
        self.settings = RequestSettings("test-model", "high", "ru", 1)
        self.connection.connect.side_effect = lambda: release.wait(5)
        self.connection.close.side_effect = closed.set
        try:
            with self.assertRaisesRegex(AnalysisError, "время"):
                self.analyze()
            self.assertFalse(closed.is_set())
        finally:
            release.set()
        self.assertTrue(closed.wait(2))
        self.connection.request.assert_not_called()
        self.connection.close.assert_called_once()

    def test_connection_finishing_during_cancellation_is_closed(self):
        with patch("providers.openai_api.Thread"), patch("providers.openai_api.Future") as future:
            result = future.return_value
            result.result.side_effect = [TimeoutError(), self.connection]
            result.cancel.return_value = False
            with self.assertRaisesRegex(AnalysisError, "время"):
                self.analyze()
            result.cancel.assert_called_once()
            self.connection.close.assert_called_once()
            self.connection.request.assert_not_called()

    def test_connection_failure_is_safe(self):
        for error in (TimeoutError("fake-key"), OSError("fake-key")):
            with self.subTest(error=error):
                self.connection.reset_mock()
                self.connection.connect.side_effect = error
                with self.assertRaises(AnalysisError) as caught:
                    self.analyze()
                self.assertNotIn("fake-key", str(caught.exception))
                self.connection.close.assert_called_once()
                self.connection.request.assert_not_called()

    def test_late_answer_rejected(self):
        with patch("providers.openai_api.monotonic", side_effect=[0, 1, 8]):
            with self.assertRaisesRegex(AnalysisError, "время"):
                self.analyze()
        self.connection.request.assert_called_once()

    def test_deadline_interrupts_a_slow_read(self):
        with patch("providers.openai_api.Timer") as timer:
            def blocked_read():
                delay, interrupt = timer.call_args.args
                self.assertEqual(delay, 6)
                interrupt(*timer.call_args.kwargs["args"])
                raise ConnectionResetError()

            self.response.read.side_effect = blocked_read
            with patch("providers.openai_api.monotonic", side_effect=[0, 1, 7]):
                with self.assertRaisesRegex(AnalysisError, "время"):
                    self.analyze()
            self.connection.sock.shutdown.assert_called_once_with(socket.SHUT_RDWR)
            timer.return_value.cancel.assert_called_once()

    def test_missing_image_or_invalid_key_prevents_connection(self):
        with self.assertRaises(AnalysisError):
            self.provider.analyze(b"", self.settings)
        for key in ("", "key\r\nheader", "не-ключ"):
            self.key.return_value = key
            with self.assertRaises(AnalysisError):
                self.analyze()
        self.https.assert_not_called()
