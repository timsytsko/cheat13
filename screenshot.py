"""Capture the Windows virtual desktop as an in-memory PNG."""

from io import BytesIO

from PIL import ImageGrab


def capture() -> bytes:
    with ImageGrab.grab(all_screens=True) as image, BytesIO() as data:
        image.save(data, format="PNG")
        return data.getvalue()
