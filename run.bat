@echo off
setlocal
set "ROOT=%~dp0"

if exist "%ROOT%.venv\Scripts\python.exe" (
    set "PY=%ROOT%.venv\Scripts\python.exe"
) else if exist "%ROOT%..\.venv\Scripts\python.exe" (
    set "PY=%ROOT%..\.venv\Scripts\python.exe"
) else (
    set "PY=python"
)

echo Uruchamianie MaroFFB Studio z: %PY%
"%PY%" "%ROOT%ffbGui.py" %*

