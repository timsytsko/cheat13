"""Capture displays in memory with ScreenCaptureKit on macOS 14+."""

from io import BytesIO
from threading import Event

from PIL import Image


def _wait(start):
    done = Event()
    result = []

    def complete(value, error):
        result.extend((value, error))
        done.set()

    start(complete)
    if not done.wait(15):
        raise TimeoutError("ScreenCaptureKit timed out")
    value, error = result
    if error is not None or value is None:
        raise OSError("ScreenCaptureKit failed")
    return value


def _screens():
    import AppKit
    import Quartz
    import ScreenCaptureKit as sc
    import objc

    with objc.autorelease_pool():
        if not Quartz.CGPreflightScreenCaptureAccess():
            Quartz.CGRequestScreenCaptureAccess()
            raise PermissionError("Screen recording permission required")
        content = _wait(sc.SCShareableContent.getShareableContentWithCompletionHandler_)
        screens = []
        for display in content.displays():
            filter_ = sc.SCContentFilter.alloc().initWithDisplay_excludingWindows_(display, [])
            config = sc.SCStreamConfiguration.alloc().init()
            frame = display.frame()
            scale = filter_.pointPixelScale()
            config.setWidth_(round(frame.size.width * scale))
            config.setHeight_(round(frame.size.height * scale))
            raw = _wait(lambda callback: sc.SCScreenshotManager
                        .captureImageWithFilter_configuration_completionHandler_(
                            filter_, config, callback))
            bitmap = AppKit.NSBitmapImageRep.alloc().initWithCGImage_(raw)
            data = bitmap.representationUsingType_properties_(AppKit.NSBitmapImageFileTypePNG, {})
            with Image.open(BytesIO(bytes(data))) as image:
                screens.append((frame.origin.x, frame.origin.y, image.convert("RGB")))
        return screens


def capture() -> bytes:
    # Preserve native resolution even when Retina and standard displays differ.
    screens = sorted(_screens(), key=lambda screen: screen[:2])
    if not screens:
        raise OSError("No displays available")
    images = [image for _, _, image in screens]
    desktop = Image.new("RGB", (sum(i.width for i in images), max(i.height for i in images)))
    left = 0
    for image in images:
        desktop.paste(image, (left, 0))
        left += image.width
    with BytesIO() as data:
        desktop.save(data, format="PNG")
        return data.getvalue()
