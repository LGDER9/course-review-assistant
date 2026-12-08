@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem 优先用项目自带的虚拟环境，没有再用系统里的 python
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

"%PY%" main.py
if errorlevel 1 (
    echo.
    echo 程序异常退出，请检查是否已安装 Python 并将其加入 PATH。
)
pause