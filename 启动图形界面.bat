@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem 优先用项目自带的虚拟环境，没有再用系统里的 python
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

"%PY%" gui.py
if errorlevel 1 pause