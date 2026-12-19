# 拾字 · SnapOCR

在 Windows 11 上按 **Ctrl + Shift + S** 框选屏幕文字，按 **Enter** 识别，再用 **Ctrl + V** 粘贴。支持简体中文、英文和数字，使用 Intel NPU 加速，识别过程在本机完成。

![框选示例，松开鼠标后可以复制图片或识别文字](check1.png)

## 快速开始

**[下载 Windows 11 x64 免安装包](https://github.com/SeapigX/SnapOCR/releases/download/v0.1/SnapOCR-v0.1-windows-x64.zip)** · [发布说明与 SHA-256 校验文件](https://github.com/SeapigX/SnapOCR/releases/tag/v0.1)

退出已运行的旧版本，完整解压 ZIP 到固定目录，双击目录中的 `SnapOCR.exe`。保留同目录下的 `_internal` 文件夹。免安装包包含 Python 运行时和 OCR 模型，无需另装 Python。程序未签名。右键任务栏通知区域中的蓝色 T 图标即可打开设置。

### 从源码运行

准备 Windows 11 x64 和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。下载源码并解压，或使用下面的命令。

```powershell
git clone https://github.com/SeapigX/SnapOCR.git
cd SnapOCR
.\setup.cmd
.\Start.cmd
```

首次安装需要联网，脚本用 uv 创建独立的 Python 3.10 环境，安装固定版本的依赖。PP-OCRv4 模型随 RapidOCR 安装包提供。以后双击 `Start.cmd` 即可使用。程序启动后在任务栏通知区域显示蓝色 T 图标，右键可打开设置、查看识别设备或退出。

使用 Intel AI Boost 需要系统已识别 NPU 且驱动可用。NPU 无法初始化或识别进程异常退出时，拾字会尝试用本机 CPU 识别。结果窗口标明实际设备。使用 CPU 时可在托盘菜单中选择「重新加载 NPU」。

## 截图与识别

| 操作 | 用法 |
| --- | --- |
| 框选 | 按 Ctrl + Shift + S 或单击托盘图标，拖动鼠标，再拖一次可以重新框选 |
| 识别文字 | 按 Enter 或点「识别文字」。默认将非空结果复制到剪贴板 |
| 编辑结果 | 结果默认全选，Ctrl + C 复制选中内容，Ctrl + Enter 复制全部并关闭 |
| 只复制图片 | 框选后按 Ctrl + C 或点「复制图片」 |
| 取消 | 框选时按 Esc 或右键。结果窗口按 Esc 关闭 |
| 跳过工具栏 | 托盘选「框选后直接识别」，松开鼠标即识别 |
| 已有图片 | 托盘选「识别剪贴板图片」，或在设置中启用资源管理器图片右键菜单 |

![可编辑的识别结果和本次识别设备](check2.png)

右键托盘图标，打开 **设置**。三项全局快捷键均可修改或清空。默认只注册 Ctrl + Shift + S，避免占用其他组合键。如果该键已被使用，可在托盘中选择另一个快捷键。Windows 11 的图片右键命令可能位于「显示更多选项」。

## 模型加载

| 模式 | 何时加载 | 何时释放 | 适合场景 |
| --- | --- | --- | --- |
| 常驻内存（默认） | 启动时预热 | 退出拾字 | 高频截图，减少首次等待 |
| 按需加载 | 每次开始识别 | 本次识别完成 | 偶尔使用，优先节省内存 |
| 空闲后释放 | 首次识别或释放后再次识别 | 最后一次识别完成后闲置 1 至 120 分钟，默认 10 分钟 | 集中处理多张图 |

常驻模式在空闲时等待请求。切换模式不会中断正在执行的识别。释放模型后，托盘、快捷键和截图功能仍可使用。窗口中的毫秒数为后台识别耗时，不包括框选、加载和进程间传输。

![拾字的模型、快捷键和 Windows 集成设置](settings.png)

## 构建并安装 Windows 版

要在本地创建可独立运行的 EXE，先退出托盘中的旧版，然后运行以下命令。

```powershell
.\build.cmd
.\install.ps1 -LoginStart -Explorer
```

- `build.cmd` 在 `.buildenv` 中用 PyInstaller 构建目录版。可以直接运行 `dist\SnapOCR\SnapOCR.exe`，请保留同目录的 `_internal` 文件夹。
- `install.ps1` 将文件复制到 `%LOCALAPPDATA%\Programs\SnapOCR`，为当前用户创建开始菜单入口。无需管理员权限。自建 EXE 未签名。
- `-LoginStart` 和 `-Explorer` 都可省略。前者启用登录后静默启动，后者注册图片右键命令。两项也能在设置中关闭。运行中再次启动会打开设置。
- 更新时先退出程序，然后重新构建并安装。卸载时退出程序，执行 `.\install.ps1 -Unregister` 移除安装脚本创建的入口，再删除安装目录。源码运行模式下添加的系统集成请先在对应设置中关闭。

## 数据与显示

偏好保存在 `%LOCALAPPDATA%\SnapOCR\settings.json`。登录启动项使用当前用户的 `Run\SnapOCR`，右键命令使用当前用户的 `SystemFileAssociations\image\shell\SnapOCR`。配置文件不记录图片和识别内容。

截屏发生在进入框选时。选区通过本地管道传给独立 OCR 进程，程序不主动保存截图历史。自动复制会替换剪贴板内容，包括用于识别的原剪贴板图片。Windows 剪贴板历史、同步和系统崩溃转储由系统管理。处理敏感内容时可关闭自动复制。

默认框选层透出实时桌面。截取视频、动画时建议启用「框选时冻结画面」，使预览和截图保持一致。支持的 HDR 桌面使用 DXGI 抓取 FP16 数据，按系统 SDR 白色亮度换算为 sRGB。复制结果为 8 位图片，超出 SDR 范围的高光可能被截断。兼容模式下部分窗口可能偏亮。程序不调整 Windows HDR 设置。

建议在一块屏幕内紧贴文字框选。NPU 检测的最长边为 960 像素。密集小字、复杂表格、竖排文本和超长行可能漏字或错序。英文空格、相似字符及重要数字请人工核对。受保护画面可能无法抓取。

## 开发与测试

`snapocr.py` 负责托盘和框选，`preferences.py` 管理偏好与系统集成，`hdr_capture.py` 负责 HDR 抓取。`service.py` 管理后台进程、加载策略和超时恢复。`ocr_worker.py` 启动 OpenVINO 或 ONNX Runtime 后端，`engine.py` 检查 NPU 实际执行设备。

在项目目录运行以下命令。请先退出托盘应用，避免测试快捷键冲突。界面测试会显示测试窗口，使用模拟剪贴板。设备相关测试需要兼容的 Intel NPU、驱动和微软雅黑字体。

```powershell
.\.venv\Scripts\python.exe test_engine.py
.\.venv\Scripts\python.exe test_modes.py
.\.venv\Scripts\python.exe test_settings.py
.\.venv\Scripts\python.exe test_ui.py --window --failover
.\.venv\Scripts\python.exe test_recovery.py
```

在 HDR 主屏上可以运行 `test_hdr.py --overlay` 验证色块。构建后运行 `test_package.py` 验证 EXE 的两个推理后端，或执行 `test_modes.py dist\SnapOCR\SnapOCR.exe` 验证打包版加载策略。

## 许可

拾字原创代码及素材采用 [0BSD](LICENSE)，允许使用、复制、修改和分发，包括商业用途，无需署名。依赖和模型遵循各自的上游许可，详见 [第三方组件说明](THIRD_PARTY.md)。
