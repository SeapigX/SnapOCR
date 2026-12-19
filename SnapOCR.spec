# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, copy_metadata

datas = collect_data_files("rapidocr_onnxruntime") + copy_metadata("openvino")
binaries = collect_dynamic_libs("openvino") + collect_dynamic_libs("onnxruntime")
a = Analysis(["snapocr.py"], binaries=binaries, datas=datas, hiddenimports=["openvino.frontend.onnx"], excludes=["tkinter","matplotlib","IPython","pytest"])
# SnapOCR reads still images only. Leave out the unused FFmpeg video backend.
a.binaries = [item for item in a.binaries if "opencv_videoio_ffmpeg" not in item[0].lower()]
a.datas = [item for item in a.datas if "opencv_videoio_ffmpeg" not in item[0].lower()]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="SnapOCR", console=False,
          icon="SnapOCR.ico", version="version_info.txt", upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="SnapOCR", upx=False)
