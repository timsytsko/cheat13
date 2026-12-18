import unittest
from io import BytesIO
from unittest.mock import patch

from PIL import Image

from screenshot import capture


class ScreenshotTests(unittest.TestCase):
    @patch("screenshot.ImageGrab.grab")
    def test_complete_desktop_in_one_png(self, grab):
        desktop = Image.new("RGB", (240, 80))
        desktop.putpixel((0, 0), (255, 0, 0))
        desktop.putpixel((239, 79), (0, 0, 255))
        grab.return_value = desktop
        data = capture()
        grab.assert_called_once_with(all_screens=True)
        with Image.open(BytesIO(data)) as image:
            self.assertEqual(image.format, "PNG")
            self.assertEqual(image.size, (240, 80))
            self.assertEqual(image.getpixel((0, 0)), (255, 0, 0))
            self.assertEqual(image.getpixel((239, 79)), (0, 0, 255))

    @patch("screenshot.ImageGrab.grab", side_effect=OSError)
    def test_capture_failure(self, grab):
        with self.assertRaises(OSError):
            capture()
        grab.assert_called_once()
