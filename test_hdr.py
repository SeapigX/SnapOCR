"""Measure only the centre of known test swatches. No desktop images are saved."""

import sys
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

values = [0, 16, 32, 64, 96, 128, 144, 160, 192, 220, 235, 245, 250, 255]
colors = [(v, v, v) for v in values] + [(39, 96, 221), (236, 40, 90), (78, 196, 90)]


class Patch(QWidget):
    def paintEvent(self, event):
        p = QPainter(self)
        for i, c in enumerate(colors):
            p.fillRect(i * 38, 0, 38, 80, QColor(*c))
        p.end()


app = QApplication([])
screen = app.primaryScreen()
print(screen.name(), screen.geometry(), screen.devicePixelRatio())
w = Patch(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
w.setGeometry(
    screen.geometry().x() + 60, screen.geometry().y() + 90, len(colors) * 38, 80
)
w.show()
QTest.qWait(260)


def measure(pix):
    im = pix.toImage()
    d = pix.devicePixelRatio()
    return [
        im.pixelColor(round((79 + i * 38) * d), round(130 * d)).getRgb()[:3]
        for i in range(len(colors))
    ]


print("reference", values, colors[-3:])
old = measure(app.primaryScreen().grabWindow(0))
print("original", [c[0] for c in old[:-3]], old[-3:])
if "--overlay" in sys.argv:
    from unittest.mock import Mock

    from PySide6.QtCore import QRect

    from snapocr import STYLE, Overlay

    app.setStyleSheet(STYLE)
    for k in range(2):
        overlay = Overlay(
            Mock(), app.primaryScreen(), app.primaryScreen().grabWindow(0), live=bool(k)
        )
        overlay.show()
        overlay.activateWindow()
        QTest.qWait(200)
        dim = measure(app.primaryScreen().grabWindow(0))
        print("dim", [c[0] for c in dim[:-3]], dim[-3:])
        overlay.rect_sel = QRect(52, 82, 680, 108)
        overlay.update()
        QTest.qWait(250)
        selected = measure(app.primaryScreen().grabWindow(0))
        print("selected", [c[0] for c in selected[:-3]], selected[-3:])
        assert all(
            abs(a - b) <= 1
            for src, dst in zip(colors, selected)
            for a, b in zip(src, dst)
        )
        overlay.hide()
        QTest.qWait(200)
if "--legacy" not in sys.argv:
    from hdr_capture import capture, white_levels

    levels = white_levels()
    print("HDR white", levels)
    for i in range(3):
        start = time.perf_counter()
        pix = capture(app.primaryScreen(), levels[(0, 0)])
        elapsed = (time.perf_counter() - start) * 1000
        new = measure(pix)
        print("updated", [c[0] for c in new[:-3]], new[-3:], round(elapsed), "ms")
    print(
        "max error",
        max(abs(a - b) for src, dst in zip(colors, new) for a, b in zip(src, dst)),
    )
    assert (
        max(abs(a - b) for src, dst in zip(colors, new) for a, b in zip(src, dst)) <= 2
    )
w.close()
