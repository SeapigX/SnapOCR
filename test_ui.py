"""Exercise the Win32 hotkey handler, Qt selection and real NPU without reading the desktop."""

import sys
import time
from unittest.mock import Mock, patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from snapocr import HOTKEY, STYLE, Controller, make_icon, user32
from test_engine import sample

app = QApplication([])
app.setQuitOnLastWindowClosed(False)
app.setStyleSheet(STYLE)
app.setWindowIcon(make_icon())


class TestController(Controller):
    def capture(self):
        self.capturing = False
        screen = app.primaryScreen()
        pix = QPixmap(screen.size())
        pix.fill(Qt.white)
        from PySide6.QtGui import QPainter

        p = QPainter(pix)
        data = sample()
        text_img = QImage(data.data, 576, 120, 576 * 3, QImage.Format_BGR888)
        if "--window" in sys.argv:
            label = QLabel(None, Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
            label.setPixmap(QPixmap.fromImage(text_img))
            label.setFixedSize(576, 120)
            label.show()
            QTest.qWait(150)
            shot = screen.grabWindow(int(label.winId()))
            assert not shot.isNull()
            label.close()
            p.drawPixmap(60, 60, shot)
        else:
            p.drawImage(60, 60, text_img)
        p.end()
        self.show_shots([(screen, pix)])


def wait_for(fn, timeout=12):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
        if fn():
            return
    raise TimeoutError(ctrl.status.text() + " " + ctrl.result.edit.placeholderText())


def hotkey():
    assert user32.PostThreadMessageW(ctrl.hotkey.tid, 0x0312, HOTKEY, 0)
    wait_for(lambda: ctrl.windows, 2)
    return ctrl.windows[0]


ctrl = TestController(app, testing=True)
auto = Mock()
auto.text.side_effect = lambda: auto.setText.call_args.args[0]
clipboard_patch = patch.object(QApplication, "clipboard", return_value=auto)
clipboard_patch.start()
try:
    print("Registered", ctrl.hotkey.registered, flush=True)
    wait_for(lambda: "就绪" in ctrl.status.text())
    print(ctrl.status.text())
    w = hotkey()
    QTest.keyClick(w, Qt.Key_Escape)
    assert not ctrl.windows
    for i in range(3):
        auto.reset_mock()
        w = hotkey()
        a, b = QPoint(60, 60), QPoint(635, 179)
        if i:
            a, b = b, a
        QTest.mousePress(w, Qt.LeftButton, pos=a)
        QTest.mouseMove(w, b)
        QTest.mouseRelease(w, Qt.LeftButton, pos=b)
        assert w.bar.isVisible()
        print(w.rect_sel, w.scale)
        assert w.cropped().width() == 576
        if i == 2 and "--failover" in sys.argv:
            ctrl.service.proc.kill()
        if "--preview" in sys.argv:
            w.grab().copy(0, 0, 720, 270).save("check1.png")
        if i:
            QTest.keyClick(w, Qt.Key_Return)
        else:
            QTest.mouseClick(w.ocr, Qt.LeftButton)
        wait_for(lambda: ctrl.result.edit.toPlainText(), 4)
        app.processEvents()
        if "--preview" in sys.argv:
            ctrl.result.grab().save("check2.png")
        text = ctrl.result.edit.toPlainText()
        print(ctrl.result.meta.text(), text)
        assert "截图识别测试12345" in text and "Hello" in text
        assert ctrl.result.copy.isEnabled()
        auto.setText.assert_called_once_with(text)
        assert "已复制" in ctrl.result.meta.text()
        if i == 2 and "--failover" in sys.argv:
            assert "CPU" in ctrl.result.meta.text()
        if i:
            fake = Mock()
            with patch.object(QApplication, "clipboard", return_value=fake):
                QTest.keyClick(ctrl.result.edit, Qt.Key_Return, Qt.ControlModifier)
                fake.setText.assert_called_once_with(text)
        else:
            QTest.keyClick(ctrl.result.edit, Qt.Key_Escape)
        assert not ctrl.result.isVisible()
        assert not ctrl.result.edit.toPlainText()
    print("PASS")
finally:
    clipboard_patch.stop()
    ctrl.stop()
