@echo off
setlocal
cd /d "%~dp0"

echo Installing build dependencies...
python -m pip install -r requirements.txt pyinstaller --quiet

echo.
echo Building GameChronicles.exe...
python -m PyInstaller GameChronicles.spec --noconfirm --clean

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Build failed.
    exit /b 1
)

echo.
echo Done! Your app is here:
echo   %~dp0dist\GameChronicles.exe
echo.
echo Double-click dist\GameChronicles.exe to run — no Python needed.
