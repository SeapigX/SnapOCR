@echo off
setlocal
cd /d "%~dp0"
uv venv --allow-existing --python 3.10 .buildenv || exit /b 1
uv pip install --python .buildenv\Scripts\python.exe -r requirements-build.txt || exit /b 1
.buildenv\Scripts\python.exe -m PyInstaller -y SnapOCR.spec || exit /b 1
.buildenv\Scripts\python.exe collect_notices.py || exit /b 1
echo Built dist\SnapOCR\SnapOCR.exe
