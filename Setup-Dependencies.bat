@echo off
setlocal
echo This optional helper installs Python 3.12 and FFmpeg using Windows Package Manager.
echo It does not download or install any BioShock game or DLC files.
echo.
choice /C YN /M "Install these two dependencies"
if errorlevel 2 exit /b 0
where winget >nul 2>nul
if errorlevel 1 (
    echo Windows Package Manager is not available. See README.md for manual setup.
    pause
    exit /b 1
)
winget install --id Python.Python.3.12 -e --source winget
if errorlevel 1 (
    echo Python installation did not complete. If already installed, follow the manual setup instructions.
    pause
    exit /b 1
)
winget install --id Gyan.FFmpeg -e --source winget
if errorlevel 1 (
    echo FFmpeg installation did not complete. If already installed, verify it is on PATH.
    pause
    exit /b 1
)
echo.
echo Dependencies installed. Reopen File Explorer or sign out and back in if PATH is not refreshed.
echo Run Install-Mod.bat next.
pause
