import unittest
from io import BytesIO
from unittest.mock import patch

from PIL import Image

from screenshot import capture, _wait


class ScreenshotTests(unittest.TestCase):
    @patch("screenshot._screens")
    def test_complete_desktop_in_one_png(self, screens):
        screens.return_value = [(0, 0, Image.new("RGB", (160, 80), "blue")),
                                (-80, 0, Image.new("RGB", (80, 40), "red"))]
        with Image.open(BytesIO(capture())) as image:
            self.assertEqual(image.format, "PNG")
            self.assertEqual(image.size, (240, 80))
            self.assertEqual(image.getpixel((0, 0)), (255, 0, 0))
            self.assertEqual(image.getpixel((239, 79)), (0, 0, 255))
            self.assertEqual(image.getpixel((79, 40)), (0, 0, 0))

    def test_capture_failure(self):
        with patch("screenshot._screens", side_effect=PermissionError), self.assertRaises(PermissionError):
            capture()
        with patch("screenshot._screens", return_value=[]), self.assertRaises(OSError):
            capture()

    def test_completion_and_errors(self):
        self.assertEqual(_wait(lambda callback: callback(42, None)), 42)
        with self.assertRaises(OSError):
            _wait(lambda callback: callback(None, object()))
        with patch("screenshot.Event.wait", return_value=False), self.assertRaises(TimeoutError):
            _wait(lambda callback: None)
