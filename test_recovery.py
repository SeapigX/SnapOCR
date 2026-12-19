"""Run in a private offscreen Qt session with a real event loop and clipboard."""

import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QRect, QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from snapocr import STYLE, Controller, make_icon

app = QApplication([])
app.setQuitOnLastWindowClosed(False)
app.setStyleSheet(STYLE)
app.setWindowIcon(make_icon())
ctrl = Controller(app, testing=True)
ctrl.hotkey.release()
idx = 0


def check(ok):
    if not ok:
        app.exit(2)
        raise AssertionError(idx)


def capture():
    # Exercise padded and unpadded images, including the first shot during model startup.
    from test_engine import sample

    sample_data = sample(18 + idx % 12, idx % 2)
    h, w, _ = sample_data.shape
    image = QImage(sample_data.data, w, h, w * 3, QImage.Format_BGR888).copy(
        0, 0, w - (idx % 4), h
    )
    ctrl.job += 1
    app.clipboard().setText("pending")
    ctrl.read(image, QRect(0, 0, w, h), app.primaryScreen().availableGeometry())
    if idx == 20:
        check(ctrl.service.sent)
        ctrl.service.proc.kill()


def verify(job, text, ms, mode):
    global idx
    check("截图识别测试" in text)
    check(ctrl.result.isVisible() and ctrl.result.edit.toPlainText() == text)
    check(app.clipboard().text() == text and "已复制" in ctrl.result.meta.text())
    check(mode == ("CPU" if idx == 20 else "NPU"))
    ctrl.result.reject()
    idx += 1
    if idx == 21:
        ctrl.retry_npu()
    if idx == 22:
        app.exit(0)
    else:
        QTimer.singleShot(10, capture)


ctrl.service.finished.connect(verify)
QTimer.singleShot(0, capture)
QTimer.singleShot(45000, lambda: app.exit(3))
sys.exit(app.exec())
