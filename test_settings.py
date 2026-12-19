"""Settings and hotkey regression tests. Never write to the actual registry."""

import os
import time
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication

from snapocr import Controller, user32

app = QApplication([])
ctrl = Controller(app, testing=True)
try:
    ctrl.settings()
    dialog = ctrl.dialog
    dialog.policy.setCurrentIndex(dialog.policy.findData("idle"))
    dialog.minutes.setValue(7)
    dialog.keys["shortcut"].setKeySequence(QKeySequence("Ctrl+Alt+F8"))
    dialog.keys["instant"].setKeySequence(QKeySequence("Ctrl+Alt+F9"))
    dialog.keys["clipboard"].setKeySequence(QKeySequence("Ctrl+Alt+F10"))
    assert dialog.minutes.isVisible()
    with patch("preferences.QMessageBox.warning", side_effect=AssertionError):
        dialog.commit()
    assert ctrl.service.policy == "idle" and ctrl.service.idle.interval() == 420000
    assert ctrl.prefs["shortcut"] == "Ctrl+Alt+F8"
    assert ctrl.hotkey.registered
    with patch.object(ctrl, "start") as trigger:
        user32.PostThreadMessageW(ctrl.hotkey.tid, 0x312, 0x541A, 0)
        for _ in range(50):
            app.processEvents()
            if trigger.called:
                break
            time.sleep(0.01)
        trigger.assert_called_once_with(True)
    assert user32.RegisterHotKey(None, 123, 3, ord("J"))
    try:
        try:
            ctrl.apply_preferences(
                dict(ctrl.prefs, shortcut="Ctrl+Alt+J"), False, False
            )
        except ValueError:
            assert ctrl.prefs["shortcut"] == "Ctrl+Alt+F8" and ctrl.hotkey.registered
        else:
            raise AssertionError("hotkey collision was ignored")
    finally:
        user32.UnregisterHotKey(None, 123)
    print("Settings, instant shortcut and conflict rollback passed")
finally:
    ctrl.stop()
