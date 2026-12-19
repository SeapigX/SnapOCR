@echo off
cd /d "%~dp0"
uv venv --allow-existing --python 3.10 .venv || goto fail
uv pip install --python .venv\Scripts\python.exe -r requirements.txt || goto fail
echo SnapOCR is ready. Run Start.cmd.
pause
exit /b 0
:fail
echo Setup failed. Please check uv and your internet connection.
pause
exit /b 1
