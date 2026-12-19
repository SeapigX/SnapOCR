"""Exercise all policies with real OCR, a temporary config and no system clipboard."""

import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

import preferences
from service import Service
from test_engine import sample

app = QApplication([])
service = Service(app)
results = []
service.finished.connect(lambda *args: results.append(args))
service.status.connect(print)


def until(predicate, seconds=30):
    deadline = time.monotonic() + seconds
    while not predicate():
        if time.monotonic() > deadline:
            raise TimeoutError("Missing OCR or lifecycle event")
        app.processEvents()
        time.sleep(0.01)


def submit():
    pixels = sample()
    frame = QImage(pixels.data, 576, 120, 576 * 3, QImage.Format_BGR888).copy()
    n = len(results)
    service.run(n + 1, frame)
    until(lambda: len(results) > n)
    assert "截图识别测试" in results[-1][1]


with tempfile.TemporaryDirectory() as directory:
    preferences.CONFIG = Path(directory) / "test.json"
    defaults = preferences.DEFAULTS.copy()
    for policy in ("resident", "demand", "idle"):
        settings = dict(defaults, policy=policy, minutes=4, instant="Ctrl+Alt+F7")
        preferences.save(settings)
        assert settings == preferences.load()
    preferences.CONFIG.write_text("{", encoding="utf-8")
    assert preferences.load() == defaults

if len(sys.argv) > 1:
    sys.frozen = True
    sys.executable = str(Path(sys.argv[1]).resolve())
try:
    service.configure("demand", 5)
    assert service.proc is None
    submit()
    assert service.proc is None
    service.configure("resident", 5)
    until(lambda: service.ready)
    first = service.proc
    submit()
    submit()
    assert service.proc is first
    service.configure("idle", 2)
    assert service.idle.interval() == 120000
    service.idle.setInterval(500)
    submit()
    assert service.idle.isActive()
    time.sleep(0.12)
    app.processEvents()
    submit()
    assert service.proc is first
    until(lambda: service.proc is None, 3)
    submit()
    assert service.proc is not first
    service.configure("demand", 1)
    assert service.proc is None
    service.configure("idle", 5)
    assert service.proc is None
    submit()
    assert service.ready
    print("PASS", [r[-1] for r in results])
finally:
    service.stop()
