"""Native menu bar status and exit action."""

from threading import current_thread, main_thread

_DESTINATION = "Все экраны → OpenAI"
_ICONS = {"ready": "🔵", "busy": "🟠", "success": "🟢", "error": "🔴"}


def _exit_target(on_exit):
    import objc
    from Foundation import NSObject

    class Cheat13ExitTarget(NSObject):
        @objc.IBAction
        def quit_(self, sender):
            on_exit()

    return Cheat13ExitTarget.alloc().init()


class Tray:
    def __init__(self, on_exit):
        self._on_exit = on_exit
        self._app = None

    def run(self, on_ready):
        import AppKit as kit
        from PyObjCTools.AppHelper import callAfter

        self._call_after = callAfter
        self._app = kit.NSApplication.sharedApplication()
        self._app.setActivationPolicy_(kit.NSApplicationActivationPolicyAccessory)
        bar = kit.NSStatusBar.systemStatusBar()
        item = bar.statusItemWithLength_(kit.NSVariableStatusItemLength)
        if item is None or item.button() is None:
            raise OSError("Не удалось создать значок в строке меню.")
        self._button = item.button()
        menu = kit.NSMenu.alloc().init()
        self._status = menu.addItemWithTitle_action_keyEquivalent_(_DESTINATION, None, "")
        self._target = _exit_target(self._on_exit)
        exit_item = menu.addItemWithTitle_action_keyEquivalent_("Выход", "quit:", "")
        exit_item.setTarget_(self._target)
        item.setMenu_(menu)
        try:
            self.set_status("starting", "Запуск")
            on_ready()
            self._app.run()
        finally:
            bar.removeStatusItem_(item)

    def set_status(self, state, message):
        if current_thread() is not main_thread():
            self._call_after(self.set_status, state, message)
            return
        text = f"{_DESTINATION} · {message}"
        self._button.setTitle_(_ICONS.get(state, "⚪"))
        self._button.setToolTip_(text)
        self._status.setTitle_(text)

    def stop(self):
        if self._app is not None:
            self._app.stop_(None)
