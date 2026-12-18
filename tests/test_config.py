import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from config import ConfigError, load_config
from providers.base import RequestSettings
from providers.openai_api import OpenAIProvider


class ConfigTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name).resolve() / "config.json"
        self.key = self.enterContext(patch("config.os.getenv", return_value="fake-key"))

    def load(self, **values):
        self.path.write_text(json.dumps(values), encoding="utf-8")
        return load_config(self.path)

    def test_defaults_and_key_source(self):
        config = self.load()
        self.assertEqual(config.hotkey, "ctrl+alt+s")
        self.assertEqual(config.output_path, self.path.with_name("answer.txt"))
        self.assertIs(config.append_answers, False)
        self.assertEqual(config.request, RequestSettings("gpt-6-luna", "medium", "ru", 120))
        self.key.assert_called_with("OPENAI_API_KEY", "")
        self.assertNotIn("fake-key", repr(config))

    def test_settings_and_relative_path(self):
        config = self.load(hotkey="ctrl+f7", model="custom", reasoning_effort="max",
                           timeout=1, language="en", output_path="answers/ответ.txt")
        self.assertEqual(config.request, RequestSettings("custom", "max", "en", 1))
        self.assertEqual(config.hotkey, "ctrl+f7")
        self.assertEqual(config.output_path, self.path.parent / "answers" / "ответ.txt")

    def test_absolute_path(self):
        output = self.path.with_name("result.txt")
        self.assertEqual(self.load(output_path=str(output)).output_path, output)

    def test_append_answers_accepts_booleans(self):
        for value in (True, False):
            self.assertIs(self.load(append_answers=value).append_answers, value)

    def test_invalid_settings(self):
        examples = {
            "hotkey": ["invalid", "ctrl+ctrl+s", None],
            "provider": ["local", True],
            "model": [" ", 42],
            "reasoning_effort": ["unsupported", []],
            "language": [None, "", "ru\n"],
            "save_screenshots": [True, 0, "false"],
            "append_answers": [0, 1, "true", "false", None],
            "timeout": [0, -1, 1.2, True, "120", 10 ** 30],
            "output_path": ["", None, ".", "config.json", "other/../config.json", ".env",
                            str(self.path), "NUL", "a\x00b", "directory/"],
            "api_key": ["secret-in-json"],
        }
        for field, values in examples.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ConfigError) as caught:
                        self.load(**{field: value})
                    self.assertNotIn("secret-in-json", str(caught.exception))

    def test_unavailable_or_malformed_json(self):
        with self.assertRaises(ConfigError):
            load_config(self.path)
        for content in (b"[]", b"null", b"{", b"\xff"):
            with self.subTest(content=content):
                self.path.write_bytes(content)
                with self.assertRaises(ConfigError):
                    load_config(self.path)

    def test_missing_key(self):
        for key in ("", "  "):
            self.key.return_value = key
            with self.assertRaisesRegex(ConfigError, "OPENAI_API_KEY"):
                self.load()


class LocalKeyTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.path = root / "config.json"
        self.path.write_text("{}", encoding="utf-8")
        self.local = root / ".env"
        self.enterContext(patch.dict(os.environ, OPENAI_API_KEY=""))

    def test_local_key_reaches_provider_without_entering_config(self):
        self.local.write_text(
            '# local settings\n\nOTHER_SETTING=ignored\nOPENAI_API_KEY = "local-key"\n',
            encoding="utf-8-sig",
        )
        config = load_config(self.path)
        self.assertNotIn("local-key", repr(config))
        with patch("providers.openai_api._post") as post:
            post.return_value = (
                b'{"status":"completed","output":[{"type":"message","role":"assistant",'
                b'"status":"completed","content":[{"type":"output_text","text":"ok"}]}]}'
            )
            self.assertEqual(OpenAIProvider().analyze(b"png", config.request), "ok")
            self.assertEqual(post.call_args.args[1], "local-key")

    def test_nonempty_environment_skips_file(self):
        os.environ["OPENAI_API_KEY"] = "environment-key"
        self.local.write_bytes(b"\xff")
        load_config(self.path)
        self.assertEqual(os.environ["OPENAI_API_KEY"], "environment-key")

    def test_plain_key_without_existing_variable(self):
        del os.environ["OPENAI_API_KEY"]
        self.local.write_text("OPENAI_API_KEY=plain-key", encoding="utf-8")
        load_config(self.path)
        self.assertEqual(os.environ["OPENAI_API_KEY"], "plain-key")

    def test_invalid_key_file_never_exposes_contents(self):
        for data in (
            b"\xff", b"OPENAI_API_KEY=", b"OTHER=private", b"OPENAI_API_KEY=private token",
            b"OPENAI_API_KEY=private\nOPENAI_API_KEY=second", b"OPENAI_API_KEY='private",
        ):
            with self.subTest(data=data):
                self.local.write_bytes(data)
                with self.assertRaises(ConfigError) as error:
                    load_config(self.path)
                self.assertNotIn("private", str(error.exception))
                self.assertEqual(os.environ["OPENAI_API_KEY"], "")
