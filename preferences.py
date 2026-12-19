"""Per-user preferences and reversible Windows shell integration."""

import json
import os
import sys
import winreg
from pathlib import Path

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

CONFIG = Path(os.environ["LOCALAPPDATA"]) / "SnapOCR" / "settings.json"
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
VERB = r"Software\Classes\SystemFileAssociations\image\shell\SnapOCR"
DEFAULTS = {
    "policy": "resident",
    "minutes": 10,
    "copy": True,
    "freeze": False,
    "shortcut": "Ctrl+Shift+S",
    "instant": "",
    "clipboard": "",
}
LABELS = {
    "shortcut": "截图并框选",
    "instant": "框选后直接识别",
    "clipboard": "识别剪贴板图片",
}
MODS = {"Ctrl": 2, "Alt": 1, "Shift": 4}


def key_spec(text):
    *mods, key = text.split("+")
    if (
        not mods
        or not set(mods).issubset(MODS)
        or not {"Ctrl", "Alt"}.intersection(mods)
    ):
        raise ValueError("组合键需包含 Ctrl 或 Alt，可搭配 Shift。")
    if len(key) == 1 and key in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789":
        vk = ord(key)
    elif key in [f"F{i}" for i in range(1, 12)]:
        vk = 111 + int(key[1:])
    else:
        raise ValueError("请使用字母、数字或 F1 至 F11。")
    return sum(MODS[m] for m in set(mods)), vk


def load():
    settings = DEFAULTS.copy()
    try:
        data = json.loads(CONFIG.read_text(encoding="utf-8"))
        for key, value in settings.items():
            if type(data.get(key)) is type(value):
                settings[key] = data[key]
        if settings["policy"] not in {"resident", "idle", "demand"}:
            settings["policy"] = "resident"
        settings["minutes"] = max(1, min(120, settings["minutes"]))
        for key in LABELS:
            if settings[key]:
                key_spec(settings[key])
        return settings
    except (OSError, ValueError, AttributeError):
        return DEFAULTS.copy()


def save(data):
    CONFIG.parent.mkdir(exist_ok=True, parents=True)
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(CONFIG)


def command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    interpreter = Path(sys.executable).with_name("pythonw.exe")
    return f'"{interpreter}" "{Path(__file__).with_name("snapocr.py")}"'


def read_value(path, name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except FileNotFoundError:
        return ""


def set_value(path, name, value):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)


def integrate(login, explorer):
    if login:
        set_value(RUN, "SnapOCR", command() + " --startup")
    elif read_value(RUN, "SnapOCR") == command() + " --startup":
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE
        ) as k:
            winreg.DeleteValue(k, "SnapOCR")
    if explorer:
        set_value(VERB, "", "用拾字识别文字")
        set_value(VERB, "Icon", f'"{sys.executable}",0')
        set_value(VERB + r"\command", "", command() + ' --image "%1"')
    elif read_value(VERB + r"\command", "") == command() + ' --image "%1"':
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, VERB + r"\command")
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, VERB)


class Preferences(QDialog):
    def __init__(self, controller):
        super().__init__()
        self.ctrl = controller
        self.setWindowTitle("拾字设置")
        self.setMinimumWidth(485)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        def section(title):
            label = QLabel(title)
            label.setObjectName("title")
            layout.addWidget(label)

        section("模型加载")
        self.policy = QComboBox()
        for label, key in [
            ("常驻内存", "resident"),
            ("按需加载", "demand"),
            ("空闲后释放", "idle"),
        ]:
            self.policy.addItem(label, key)
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 120)
        self.minutes.setSuffix(" 分钟")
        row = QHBoxLayout()
        row.addWidget(self.policy, 1)
        row.addWidget(self.minutes)
        layout.addLayout(row)
        self.hint = QLabel()
        self.hint.setObjectName("meta")
        layout.addWidget(self.hint)
        self.policy.currentIndexChanged.connect(self.describe)
        section("全局快捷键")
        form = QFormLayout()
        form.setHorizontalSpacing(24)
        self.keys = {}
        for name, label in LABELS.items():
            edit = QKeySequenceEdit()
            edit.setMaximumSequenceLength(1)
            edit.setClearButtonEnabled(True)
            field = edit.findChild(QLineEdit)
            if field is not None:
                field.setPlaceholderText("未设置")
            self.keys[name] = edit
            form.addRow(label, edit)
        layout.addLayout(form)
        tip = QLabel("点击输入框后按组合键。清空可停用该快捷键。")
        tip.setObjectName("meta")
        layout.addWidget(tip)
        section("Windows 与截图")
        self.login = QCheckBox("登录 Windows 后静默启动")
        self.explorer = QCheckBox("在图片右键菜单中添加「用拾字识别文字」")
        self.auto = QCheckBox("识别后自动复制文字")
        self.freeze = QCheckBox("框选时冻结画面")
        for control in (self.login, self.explorer, self.auto, self.freeze):
            layout.addWidget(control)
        row = QHBoxLayout()
        layout.addLayout(row)
        reset = QPushButton("恢复默认")
        reset.clicked.connect(lambda: self.fill(DEFAULTS, False, False))
        row.addWidget(reset)
        row.addStretch()
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        apply = QPushButton("保存设置")
        apply.setObjectName("primary")
        apply.clicked.connect(self.commit)
        row.addWidget(apply)
        self.setStyleSheet(
            "QComboBox,QSpinBox,QKeySequenceEdit QLineEdit {background:white; border:1px solid #ccd7e6; border-radius:5px; padding:6px;} QCheckBox{spacing:8px;}"
        )
        self.fill(
            controller.prefs,
            read_value(RUN, "SnapOCR") == command() + " --startup",
            read_value(VERB + r"\command", "") == command() + ' --image "%1"',
        )

    def describe(self):
        policy = self.policy.currentData()
        self.minutes.setVisible(policy == "idle")
        self.hint.setText(
            {
                "resident": "启动时预热模型，适合频繁截图。",
                "demand": "开始识别时加载，完成后立即释放。",
                "idle": "首次识别时加载，最后一次识别结束后开始计时。",
            }[policy]
        )

    def fill(self, data, login, explorer):
        self.policy.setCurrentIndex(self.policy.findData(data["policy"]))
        self.minutes.setValue(data["minutes"])
        self.auto.setChecked(data["copy"])
        self.freeze.setChecked(data["freeze"])
        self.login.setChecked(login)
        self.explorer.setChecked(explorer)
        for key, widget in self.keys.items():
            widget.setKeySequence(QKeySequence(data[key]))
        self.describe()

    def commit(self):
        data = {
            "policy": self.policy.currentData(),
            "minutes": self.minutes.value(),
            "copy": self.auto.isChecked(),
            "freeze": self.freeze.isChecked(),
        }
        try:
            used = set()
            for key, widget in self.keys.items():
                value = widget.keySequence().toString(QKeySequence.PortableText)
                if value:
                    code = key_spec(value)
                    if code in used:
                        raise ValueError("两个操作不能使用相同的快捷键。")
                    used.add(code)
                data[key] = value
            self.ctrl.apply_preferences(
                data, self.login.isChecked(), self.explorer.isChecked()
            )
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "无法保存设置", str(exc))
            return
        self.accept()
