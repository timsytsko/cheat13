import sys
import unittest


@unittest.skipUnless(sys.platform == "darwin", "Requires macOS frameworks")
class NativeTests(unittest.TestCase):
    def test_native_bindings(self):
        import AppKit
        import Quartz
        import ScreenCaptureKit as sc
        from PyObjCTools.AppHelper import callAfter

        from hotkeys import _carbon

        self.assertTrue(callable(_carbon().RegisterEventHotKey))
        self.assertTrue(callable(callAfter))
        self.assertTrue(callable(Quartz.CGPreflightScreenCaptureAccess))
        self.assertTrue(callable(sc.SCShareableContent.getShareableContentWithCompletionHandler_))
        self.assertTrue(callable(sc.SCContentFilter.pointPixelScale))
        self.assertTrue(callable(sc.SCScreenshotManager
                                 .captureImageWithFilter_configuration_completionHandler_))
        self.assertIsInstance(AppKit.NSBitmapImageFileTypePNG, int)
