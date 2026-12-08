@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem 优先用项目自带的虚拟环境，没有再用系统里的 python
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

"%PY%" -m unittest discover -s tests -t tests
if errorlevel 1 (
    echo.
    echo 有用例没通过，看上面的 FAIL / ERROR 段落。
) else (
    echo.
    echo 全部用例通过。
)
pause