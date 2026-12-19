"""Asynchronous local OCR. An engine crash must not close the selection UI."""

import json
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QTimer, Signal
from PySide6.QtGui import QImage


class Service(QObject):
    status = Signal(str)
    progress = Signal(int, str)
    finished = Signal(int, str, int, str)
    failed = Signal(int, str)

    def __init__(self, parent):
        super().__init__(parent)
        self.proc = None
        self.job = None
        self.ready = False
        self.sent = False
        self.mode = "NPU"
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.fault)

        self.policy = "resident"
        self.idle = QTimer(self)
        self.idle.setSingleShot(True)
        self.idle.timeout.connect(self.unload)

    def configure(self, policy, minutes):
        self.policy = policy
        self.idle.stop()
        self.idle.setInterval(minutes * 60000)
        if self.job is not None or self.sent:
            return
        if policy == "resident":
            if self.proc is None:
                self.launch()
        elif policy == "demand" or self.proc is None:
            self.unload()
        elif self.ready:
            self.idle.start()

    def unload(self):
        if self.job is None and not self.sent:
            self.close_process()
            self.status.emit("模型已释放  ·  识别时加载")

    def launch(self, mode="NPU"):
        self.close_process()
        self.mode = mode
        self.status.emit(f"正在加载 {mode}…")
        p = self.proc = QProcess(self)
        p.setStandardErrorFile(QProcess.nullDevice())
        p.readyReadStandardOutput.connect(lambda: self.receive(p))
        p.finished.connect(lambda *_: self.fault() if p is self.proc else None)
        p.errorOccurred.connect(lambda *_: self.fault() if p is self.proc else None)
        self.timer.start(30000)
        if getattr(sys, "frozen", False):
            p.start(sys.executable, ["--worker", mode])
            return
        p.start(
            str(Path(sys.executable).with_name("python.exe")),
            ["-u", str(Path(__file__).with_name("ocr_worker.py")), mode],
        )

    def close_process(self):
        self.timer.stop()
        self.idle.stop()
        p, self.proc = self.proc, None
        self.ready = self.sent = False
        if p is not None:
            if p.state() != QProcess.NotRunning:
                p.kill()
                p.waitForFinished(1500)
            p.deleteLater()

    def stop(self):
        self.job = None
        self.close_process()

    def fault(self):
        self.close_process()
        if self.mode == "NPU":
            if self.job:
                self.progress.emit(self.job[0], "NPU 运行异常，正在用本机 CPU 重试…")
            self.launch("CPU")
        else:
            self.status.emit("识别服务异常，下一次截图将自动重试")
            if self.job:
                job, self.job = self.job[0], None
                self.failed.emit(job, "本地识别失败，请重新截图。剪贴板未更改。")

    def receive(self, p):
        while p is self.proc and p.canReadLine():
            line = bytes(p.readLine())
            if not line.startswith(b"SNAP:"):
                continue
            try:
                data = json.loads(line[5:])
            except ValueError:
                return self.fault()
            self.timer.stop()
            if "ready" in data:
                self.ready = True
                self.status.emit(
                    "NPU 已就绪  ·  Intel AI Boost"
                    if self.mode == "NPU"
                    else "CPU 已就绪  ·  NPU 不可用"
                )
            else:
                self.sent = False
                if self.job and data["job"] == self.job[0]:
                    self.job = None
                    self.finished.emit(data["job"], data["text"], data["ms"], self.mode)
            self.dispatch()
            if self.job is None and p is self.proc and not self.sent:
                if self.policy == "demand":
                    self.unload()
                elif self.policy == "idle":
                    self.idle.start()

    def run(self, job, image):
        self.idle.stop()
        self.job = (job, image)
        if self.proc is None:
            self.launch()
        self.dispatch()

    def dispatch(self):
        if not self.ready or self.sent or self.job is None:
            return
        job, image = self.job
        raw = image.convertToFormat(QImage.Format_BGR888)
        header = json.dumps([job, raw.width(), raw.height(), raw.bytesPerLine()]) + "\n"
        self.sent = True
        self.timer.start(30000)
        self.proc.write(header.encode("ascii"))
        self.proc.write(bytes(raw.constBits()))
