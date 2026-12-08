@echo off
chcp 65001 >nul
cd /d "%~dp0"
python main.py
if errorlevel 1 (
    echo.
    echo 程序异常退出，请检查是否已安装 Python 并将其加入 PATH。
)
pause