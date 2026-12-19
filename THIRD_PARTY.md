# 第三方组件

0BSD 仅适用于本项目的原创代码和素材。依赖和模型按上游许可提供，未随 Git 源码提交。下表列出主要组件，实际版本见 requirements.txt。

| 组件 | 来源与许可 |
| --- | --- |
| CPython | [Python Software Foundation](https://docs.python.org/3/license.html) |
| PySide6 Essentials、Shiboken6、Qt | [Qt for Python](https://doc.qt.io/qtforpython-6/licenses.html)，本项目使用 LGPLv3 选项，Qt 动态库保持独立。可从 [Qt 6.8.3 源码](https://download.qt.io/archive/qt/6.8/6.8.3/single/) 和 [PySide 6.8.3 源码](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.8.3-src/) 获取对应源码。 |
| OpenVINO | [Apache-2.0](https://github.com/openvinotoolkit/openvino/blob/master/LICENSE) |
| RapidOCR | [Apache-2.0](https://github.com/RapidAI/RapidOCR)，提供 ONNX 模型、配置及后处理 |
| PP-OCRv4 | [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)，模型来自 RapidOCR 安装包 |
| ONNX Runtime | [MIT](https://github.com/microsoft/onnxruntime/blob/main/LICENSE) |
| NumPy | [BSD-3-Clause 及捆绑组件声明](https://numpy.org/doc/stable/license.html) |
| OpenCV Python | [打包脚本 MIT，OpenCV Apache-2.0，另含第三方组件](https://github.com/opencv/opencv-python#licensing) |
| PyInstaller | [GPL 及打包例外](https://pyinstaller.org/en/stable/license.html) |

本机构建脚本会将已安装软件包附带的许可文件收集到 licenses 目录，方便核对。它不会自动取得所有第三方源代码。对外分发二进制包时还需核对实际打包的库和权重，保留所需的声明和许可，提供适用许可要求的对应源代码及替换动态库的方式。请参阅 [Qt 的 LGPL 说明](https://www.qt.io/development/open-source-lgpl-obligations)。
