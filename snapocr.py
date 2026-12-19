"""SnapOCR for Windows. The UI sends only the selection to a local OCR worker."""

import ctypes
import json
import os
import sys
import threading
from ctypes import wintypes

from PySide6.QtCore import (
    QObject,
    QRect,
    Qt,
    QThread,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import (
    QColor,
    QCursor,
    QIcon,
    QImageReader,
    QPainter,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

import preferences as prefs
from hdr_capture import capture as capture_hdr
from hdr_capture import white_levels
from service import Service

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.RegisterHotKey.argtypes = [
    wintypes.HWND,
    ctypes.c_int,
    wintypes.UINT,
    wintypes.UINT,
]
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
HOTKEY = 0x5419
STYLE = """
QWidget {font-family: "Microsoft YaHei UI"; font-size: 14px; color: #19273d;}
QDialog, QMenu {background: #f7f9fc;}
QMenu {padding: 5px; border: 1px solid #dadfe7;}
QMenu::item {padding: 8px 18px; border-radius: 4px;}
QMenu::item:selected {background: #dceaff;}
QMenu::item:disabled {color: #5b6c83;}
QMenu::separator {height: 1px; background: #dfe5ec; margin: 4px;}
QPlainTextEdit {background: white; font-size: 16px; border: 1px solid #d7e0eb;
                padding: 10px; border-radius: 8px; selection-background-color: #2264db;}
QPushButton {background: #e6ebf3; border-radius: 6px; padding: 7px 14px; font-weight: 500;}
QPushButton:hover {background: #d5e1f3;}
QPushButton:pressed {background: #c4d6f1;}
QFrame#bar {background: #182234; border: 1px solid #40506a; border-radius: 10px;}
QFrame#bar QPushButton {background: transparent; color: #eef3ff;}
QFrame#bar QPushButton:hover {background: #34435a;}
QPushButton#primary, QFrame#bar QPushButton#primary {background: #2160d9; color: white;}
QPushButton#primary:hover, QFrame#bar QPushButton#primary:hover {background: #3274f0;}
QPushButton#primary:disabled {background: #b5bfd1;}
QLabel#meta {color: #50647d; font-size: 13px;}
QLabel#title {font-size: 18px; font-weight: 600;}
"""


def make_icon():
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#205dde"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(1, 1, 62, 62, 14, 14)
    p.setPen(QPen(QColor("white"), 5, Qt.SolidLine, Qt.RoundCap))
    for x, dx in [(13, 10), (51, -10)]:
        for y, dy in [(14, 9), (50, -9)]:
            p.drawLine(x, y, x + dx, y)
            p.drawLine(x, y, x, y + dy)
    p.drawLine(23, 26, 41, 26)
    p.drawLine(32, 26, 32, 42)
    p.end()
    return QIcon(pix)


def button(text, callback, primary=False):
    b = QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.NoFocus)
    b.setAutoDefault(False)
    if primary:
        b.setObjectName("primary")
    b.clicked.connect(callback)
    return b


class Result(QDialog):
    def __init__(self, controller):
        super().__init__(None, Qt.Window | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("拾字 · SnapOCR")
        self.setMinimumSize(390, 230)
        self.resize(510, 345)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(13)
        header = QHBoxLayout()
        title = QLabel("识别结果")
        title.setObjectName("title")
        header.addWidget(title)
        self.meta = QLabel()
        self.meta.setObjectName("meta")
        header.addStretch()
        header.addWidget(self.meta)
        layout.addLayout(header)
        self.edit = QPlainTextEdit()
        self.edit.textChanged.connect(self.changed)
        layout.addWidget(self.edit)
        footer = QHBoxLayout()
        self.length = QLabel()
        self.length.setObjectName("meta")
        footer.addWidget(self.length)
        footer.addStretch()
        footer.addWidget(button("重新截图", controller.start))
        self.copy = button("复制并关闭", self.copy_text, True)
        self.copy.setToolTip("Ctrl + Enter")
        footer.addWidget(self.copy)
        layout.addLayout(footer)
        QShortcut("Ctrl+Return", self, activated=self.copy_text)
        QShortcut("Ctrl+Enter", self, activated=self.copy_text)

    def changed(self):
        text = self.edit.toPlainText()
        self.length.setText(f"{len(text)} 字符" if text else "")
        self.copy.setEnabled(bool(text))

    def copy_text(self):
        text = self.edit.toPlainText()
        if text:
            QApplication.clipboard().setText(text)
            self.accept()

    def pending(self, rect, available):
        self.edit.clear()
        self.edit.setReadOnly(True)
        self.changed()
        self.edit.setPlaceholderText("正在识别，请稍候…")
        self.meta.setText("本地 NPU")
        x = rect.right() + 14
        y = rect.top()
        if x + self.width() > available.right():
            x = rect.left() - self.width() - 14
        if x < available.left():
            x = rect.left()
            y = rect.bottom() + 14
        self.move(
            max(available.left() + 8, min(x, available.right() - self.width() - 12)),
            max(available.top() + 8, min(y, available.bottom() - self.height() - 48)),
        )
        self.show()
        self.raise_()
        self.activateWindow()

    def display_text(self, text, ms, device):
        self.meta.setText(f"{device}  ·  {ms} ms")
        self.edit.setPlaceholderText("没有找到文字，请重新框选清晰的文字区域。")
        self.edit.setReadOnly(False)
        self.edit.setPlainText(text)
        self.edit.setFocus()
        self.edit.selectAll()

    def done_error(self, message):
        self.meta.setText("识别失败")
        self.edit.setPlaceholderText(message)

    def done_cleanup(self):
        self.edit.clear()
        self.edit.document().clearUndoRedoStacks()


class Overlay(QWidget):
    def __init__(self, controller, screen, pix, live=False):
        super().__init__(
            None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.ctrl = controller
        self.pix = pix
        self.scale = pix.devicePixelRatio()
        self.live = live
        if live:
            self.setAttribute(Qt.WA_TranslucentBackground)
        # Position by desktop geometry. The QScreen is owned by the application.
        self.setGeometry(screen.geometry())
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.start_pos = None
        self.rect_sel = QRect()
        self.bar = QFrame(self)
        self.bar.setObjectName("bar")
        self.bar.setCursor(Qt.ArrowCursor)
        layout = QHBoxLayout(self.bar)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(3)
        self.cancel = button("取消", controller.cancel)
        self.copy = button("复制图片", self.copy_image)
        self.ocr = button("识别文字", self.recognize, True)
        for b in [self.cancel, self.copy, self.ocr]:
            layout.addWidget(b)
        self.ocr.setToolTip("Enter")
        self.copy.setToolTip("Ctrl + C")
        self.bar.adjustSize()
        self.bar.hide()

    def paintEvent(self, event):
        p = QPainter(self)
        if self.live:
            p.setCompositionMode(QPainter.CompositionMode_Source)
            p.fillRect(self.rect(), QColor(0, 0, 0, 64))
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        else:
            p.drawPixmap(0, 0, self.pix)
            p.fillRect(self.rect(), QColor(6, 14, 28, 80))
        r = self.rect_sel
        if r.isValid():
            p.save()
            if self.live:
                # Alpha 1 keeps the area mouse-interactive on layered Windows windows.
                p.setCompositionMode(QPainter.CompositionMode_Source)
                p.fillRect(r, QColor(0, 0, 0, 1))
            else:
                p.setClipRect(r)
                p.drawPixmap(0, 0, self.pix)
            p.restore()
            p.setPen(QPen(QColor("#458aff"), 2))
            p.drawRect(r.adjusted(-1, -1, 0, 0))
            info = f"{round(r.width() * self.scale)} × {round(r.height() * self.scale)}"
            self.tag(p, info, r.x(), r.y() - 32 if r.y() > 32 else r.bottom() + 6)
        elif self.screen() == QApplication.screenAt(QCursor.pos()):
            self.tag(p, "拖动框选区域    ·    Esc 取消", self.width() // 2 - 107, 35)
        p.end()

    def tag(self, painter, text, x, y):
        w = painter.fontMetrics().horizontalAdvance(text) + 24
        area = QRect(
            max(0, min(self.width() - w, x)), max(0, min(self.height() - 28, y)), w, 28
        )
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#182234"))
        painter.drawRoundedRect(area, 6, 6)
        painter.setPen(Qt.white)
        painter.drawText(area, Qt.AlignCenter, text)

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self.ctrl.cancel()
        elif event.button() == Qt.LeftButton:
            self.activateWindow()
            self.setFocus()
            for window in self.ctrl.windows:
                window.reset()
            self.start_pos = event.position().toPoint()

    def reset(self):
        self.start_pos = None
        self.rect_sel = QRect()
        self.bar.hide()
        self.update()

    def mouseMoveEvent(self, event):
        if self.start_pos is not None:
            a, b = self.start_pos, event.position().toPoint()
            self.rect_sel = QRect(
                min(a.x(), b.x()),
                min(a.y(), b.y()),
                abs(a.x() - b.x()) + 1,
                abs(a.y() - b.y()) + 1,
            ).intersected(self.rect())
            self.update()

    def mouseReleaseEvent(self, event):
        if self.start_pos is None or event.button() != Qt.LeftButton:
            return
        self.mouseMoveEvent(event)
        self.start_pos = None
        r = self.rect_sel
        if min(r.width(), r.height()) < 4:
            return self.reset()
        self.bar.adjustSize()
        w, h = self.bar.width(), self.bar.height()
        x = min(self.width() - w - 6, max(6, r.right() - w + 1))
        y = r.bottom() + 10
        if y + h + 6 > self.height():
            y = max(6, r.top() - h - 10)
        if self.ctrl.instant:
            self.recognize()
            return
        self.bar.move(x, y)
        self.bar.show()

    def cropped(self):
        r = self.rect_sel
        s = self.scale
        x, y = round(r.x() * s), round(r.y() * s)
        img = self.pix.copy(
            x,
            y,
            round((r.x() + r.width()) * s) - x,
            round((r.y() + r.height()) * s) - y,
        ).toImage()
        img.setDevicePixelRatio(1)
        return img

    def copy_image(self):
        QApplication.clipboard().setImage(self.cropped())
        self.ctrl.cancel()

    def recognize(self):
        rect = self.rect_sel.translated(self.geometry().topLeft())
        self.ctrl.read(self.cropped(), rect, self.screen().availableGeometry())

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.ctrl.cancel()
        elif self.bar.isVisible():
            if event.key() in (Qt.Key_Enter, Qt.Key_Return):
                self.recognize()
            elif event.key() == Qt.Key_C and event.modifiers() & Qt.ControlModifier:
                self.copy_image()

    def closeEvent(self, event):
        event.accept()
        self.ctrl.cancel()


class Hotkeys(QThread):
    """Use a dedicated Win32 message queue, isolated from the Qt dispatcher."""

    triggered = Signal(str)

    def __init__(self, callback, settings):
        super().__init__()
        self.triggered.connect(callback, Qt.QueuedConnection)
        self.keys = {
            HOTKEY + i: (key, prefs.key_spec(settings[key]))
            for i, key in enumerate(prefs.LABELS)
            if settings[key]
        }
        self.errors = []
        self.initialized = threading.Event()
        self.registered = False
        self.start()
        self.initialized.wait(2)

    def run(self):
        self.tid = ctypes.windll.kernel32.GetCurrentThreadId()

        # Reserve space for the private trailing field missing in some wintypes versions.
        class NativeMSG(wintypes.MSG):
            _fields_ = (("private", wintypes.DWORD),)

        msg = NativeMSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        active = {}
        for code, (name, (mod, vk)) in self.keys.items():
            if user32.RegisterHotKey(None, code, 0x4000 | mod, vk):
                active[code] = name
            else:
                self.errors.append(name)
        self.registered = not self.errors
        self.initialized.set()
        if not active:
            return
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312 and msg.wParam in active:
                    self.triggered.emit(active[msg.wParam])
        finally:
            for code in active:
                user32.UnregisterHotKey(None, code)
            self.registered = False

    def release(self):
        if self.isRunning():
            user32.PostThreadMessageW(self.tid, 0x0012, 0, 0)
            self.wait()


class Controller(QObject):
    def __init__(self, app, testing=False, silent=False):
        super().__init__()
        self.app = app
        self.testing = testing
        self.prefs = prefs.load() if not testing else dict(prefs.DEFAULTS, freeze=True)
        self.instant = False
        self.dialog = None
        self.windows = []
        self.capturing = False
        self.job = 0
        self.result = Result(self)
        self.result.finished.connect(self.result.done_cleanup)
        self.menu = QMenu()
        self.status = self.menu.addAction("正在加载 Intel NPU…")
        self.status.setEnabled(False)
        self.menu.addSeparator()
        self.shot = self.menu.addAction("截图识别    Ctrl + Shift + S", self.start)
        self.direct = self.menu.addAction("框选后直接识别", lambda: self.start(True))
        self.paste = self.menu.addAction("识别剪贴板图片", self.from_clipboard)
        self.menu.addSeparator()
        self.quick = self.menu.addAction("识别后自动复制文字")
        self.quick.setCheckable(True)
        self.quick.setChecked(True)
        self.freeze = self.menu.addAction("框选时冻结画面")
        self.freeze.setCheckable(True)
        self.freeze.setChecked(testing)
        self.capture_status = self.menu.addAction("截图模式 · 自动")
        self.capture_status.setEnabled(False)
        self.retry = self.menu.addAction("重新加载 NPU", self.retry_npu)
        self.menu.addSeparator()
        self.menu.addAction("设置…", self.settings)
        self.menu.addAction("退出拾字", app.quit)
        self.tray = QSystemTrayIcon(app.windowIcon(), self)
        self.tray.setToolTip("拾字 · Ctrl + Shift + S")
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.tray_click)
        self.hotkey = Hotkeys(self.on_hotkey, self.prefs)
        self.sync_menu()
        self.quick.triggered.connect(self.save_toggle)
        self.freeze.triggered.connect(self.save_toggle)
        app.aboutToQuit.connect(self.stop)
        app.screenRemoved.connect(self.cancel)
        if not testing:
            self.tray.show()
            if self.hotkey.errors:
                self.tray.showMessage(
                    "快捷键被占用", "请右键托盘图标打开设置，更换冲突的快捷键。"
                )
            elif not silent:
                self.tray.showMessage("拾字已启动", self.tray.toolTip())
        self.service = Service(self)
        self.service.status.connect(self.status.setText)
        self.service.finished.connect(self.finished)
        self.service.failed.connect(self.failed)
        self.service.progress.connect(self.progress)
        self.service.configure(self.prefs["policy"], self.prefs["minutes"])

    def sync_menu(self):
        for key, action in zip(prefs.LABELS, (self.shot, self.direct, self.paste)):
            label = self.prefs[key]
            if key in self.hotkey.errors:
                label += " (已占用)"
            action.setText(prefs.LABELS[key] + "    " + label)
        self.quick.setChecked(self.prefs["copy"])
        self.freeze.setChecked(self.prefs["freeze"])
        self.tray.setToolTip(
            "拾字 · " + (self.prefs["shortcut"] or "单击截图") + " · 右键设置"
        )

    def save_toggle(self):
        updated = dict(
            self.prefs, copy=self.quick.isChecked(), freeze=self.freeze.isChecked()
        )
        try:
            if not self.testing:
                prefs.save(updated)
            self.prefs = updated
        except OSError as error:
            self.sync_menu()
            self.tray.showMessage("无法保存设置", str(error))

    def apply_preferences(self, data, login, explorer):
        self.hotkey.release()
        replacement = Hotkeys(self.on_hotkey, data)
        try:
            if replacement.errors:
                raise ValueError(
                    "快捷键已被占用，请更换 "
                    + ", ".join(data[k] for k in replacement.errors)
                )
            if not self.testing:
                prefs.integrate(login, explorer)
                prefs.save(data)
        except (OSError, ValueError):
            replacement.release()
            self.hotkey = Hotkeys(self.on_hotkey, self.prefs)
            self.sync_menu()
            raise
        self.hotkey = replacement
        self.prefs = data
        self.sync_menu()
        self.service.configure(data["policy"], data["minutes"])

    def settings(self):
        if not self.dialog or not self.dialog.isVisible():
            self.dialog = prefs.Preferences(self)
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

    @Slot(str)
    def on_hotkey(self, action):
        if self.dialog and self.dialog.isVisible():
            return
        if action == "clipboard":
            self.from_clipboard()
        else:
            self.start(action == "instant")

    def from_clipboard(self):
        self.external(self.app.clipboard().image())

    def external(self, image):
        if image.isNull():
            self.tray.showMessage("未找到图片", "请先复制图片，或选择支持的图片文件。")
            return
        if max(image.width(), image.height()) > 4096:
            image = image.scaled(
                4096, 4096, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        self.job += 1
        screen = self.app.screenAt(QCursor.pos()) or self.app.primaryScreen()
        area = screen.availableGeometry()
        middle = area.center()
        self.read(image, QRect(middle.x() - 270, middle.y() - 160, 1, 1), area)

    def handle_command(self, args):
        if len(args) == 2 and args[0] == "--image":
            reader = QImageReader(args[1])
            reader.setAutoTransform(True)
            self.external(reader.read())
        elif args != ["--startup"]:
            self.settings()

    def retry_npu(self):
        self.service.launch()

    def progress(self, job, message):
        if job == self.job and self.result.isVisible():
            self.result.meta.setText("本地 CPU")
            self.result.edit.setPlaceholderText(message)

    def tray_click(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.start()

    @Slot()
    def start(self, instant=False):
        if self.windows or self.capturing:
            return
        self.instant = instant
        self.capturing = True
        self.job += 1
        if self.result.isVisible():
            self.result.reject()
        self.menu.hide()
        QTimer.singleShot(110, self.capture)

    def capture(self):
        self.capturing = False
        levels = white_levels()
        shots = []
        modes = set()
        for screen in self.app.screens():
            geo = screen.geometry()
            white = levels.get((geo.x(), geo.y()))
            if white:
                try:
                    pix = capture_hdr(screen, white)
                    modes.add("HDR 转 sRGB")
                except (OSError, ValueError, MemoryError):
                    pix = screen.grabWindow(0)
                    modes.add("HDR 兼容模式")
            else:
                pix = screen.grabWindow(0)
                modes.add("SDR")
            shots.append((screen, pix))
        self.capture_status.setText("截图模式 · " + " / ".join(sorted(modes)))
        self.show_shots(shots)

    def show_shots(self, shots):
        for screen, pix in shots:
            if pix.isNull():
                continue
            window = Overlay(self, screen, pix, live=not self.freeze.isChecked())
            self.windows.append(window)
            window.show()
        if not self.windows:
            self.tray.showMessage("无法截图", "请检查当前桌面是否允许截屏。")
            return
        active = next(
            (w for w in self.windows if w.geometry().contains(QCursor.pos())),
            self.windows[0],
        )
        active.raise_()
        active.activateWindow()
        user32.SetForegroundWindow(int(active.winId()))
        active.setFocus()

    def cancel(self):
        old, self.windows = self.windows, []
        for window in old:
            window.hide()
            window.pix = QPixmap()
            window.deleteLater()

    def read(self, image, rect, available):
        self.cancel()
        self.result.pending(rect, available)
        self.result.meta.setText("本地 " + self.service.mode)
        self.service.run(self.job, image)

    @Slot(int, str, int, str)
    def finished(self, job, text, ms, mode):
        if self.job != job or not self.result.isVisible():
            return
        device = "Intel NPU" if mode == "NPU" else "CPU"
        self.result.display_text(text, ms, device)
        if self.quick.isChecked() and text:
            clipboard = self.app.clipboard()
            clipboard.setText(text)
            copied = clipboard.text().replace("\r\n", "\n") == text
            prefix = "已复制" if copied else "复制失败，请重试"
            self.result.meta.setText(f"{prefix}  ·  {device}  ·  {ms} ms")

    @Slot(int, str)
    def failed(self, job, error):
        if job == self.job and self.result.isVisible():
            self.result.done_error(error)

    @Slot()
    def stop(self):
        self.hotkey.release()
        self.cancel()
        self.tray.hide()
        self.service.stop()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("SnapOCR")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(make_icon())
    app.setStyleSheet(STYLE)
    # A local pipe is restricted to the current user. Never send screenshot data.
    session = ctypes.c_uint()
    ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(session))
    pipe = f"SnapOCR.{session.value}"
    server = QLocalServer(app)
    server.setSocketOptions(QLocalServer.UserAccessOption)
    args = sys.argv[1:]
    socket = QLocalSocket()
    socket.connectToServer(pipe)
    if socket.waitForConnected(250):
        socket.write(json.dumps(args).encode("ascii") + b"\n")
        socket.waitForBytesWritten(1000)
        socket.disconnectFromServer()
        return
    if not server.listen(pipe):
        user32.MessageBoxW(None, "无法打开本地通信通道。", "拾字", 16)
        return
    app.controller = Controller(app, silent=bool(args))

    def accept():
        client = server.nextPendingConnection()

        def receive():
            if client.canReadLine():
                line = bytes(client.readLine(65536))
                client.disconnectFromServer()
                try:
                    data = json.loads(line)
                    if isinstance(data, list) and all(isinstance(x, str) for x in data):
                        app.controller.handle_command(data)
                except ValueError:
                    pass

        client.readyRead.connect(receive)
        client.disconnected.connect(client.deleteLater)
        receive()

    server.newConnection.connect(accept)
    if args:
        QTimer.singleShot(0, lambda: app.controller.handle_command(args))
    app.exec()


if __name__ == "__main__":
    if (
        len(sys.argv) == 3
        and sys.argv[1] == "--worker"
        and sys.argv[2] in ("CPU", "NPU")
    ):
        import ocr_worker

        try:
            ocr_worker.main(sys.argv[2])
        except Exception:  # The parent handles worker failure and CPU fallback.
            if not getattr(sys, "frozen", False):
                raise
            sys.exit(1)
    else:
        main()
