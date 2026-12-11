@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
    py -3.12 -c "import tkinter,hashlib" >nul 2>nul
    if not errorlevel 1 (
        py -3.12 setup_mod.py %*
        goto finish
    )
)
python -c "import sys,tkinter,hashlib; assert sys.version_info >= (3,12)" >nul 2>nul
if not errorlevel 1 (
    python setup_mod.py %*
    goto finish
)
echo Python 3.12 or newer with Tkinter is required.
echo Install from https://www.python.org/downloads/windows/
echo Enable Add Python to PATH during installation.
echo You can also use: winget install --id Python.Python.3.12 -e
pause
exit /b 1
:finish
set result=%errorlevel%
pause
exit /b %result%
