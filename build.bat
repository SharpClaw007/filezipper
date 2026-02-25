@echo off
echo =============================================
echo  FileZipper - Build single .exe
echo =============================================
echo.

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found on PATH.
    pause
    exit /b 1
)

REM Install/verify dependencies
echo Installing dependencies...
pip install customtkinter tkinterdnd2 Pillow ffmpeg-python brotli pyinstaller --quiet

REM Generate icon first
echo Generating icon...
python -c "import sys; sys.path.insert(0,'.'); from utils.icon_gen import generate_icon; generate_icon('assets/icon.ico')"

REM Check for FFmpeg (warn if missing)
if not exist "bin\ffmpeg.exe" (
    echo.
    echo WARNING: bin\ffmpeg.exe not found!
    echo   Video compression will require FFmpeg on system PATH at runtime.
    echo   For best results: download ffmpeg-master-latest-win64-gpl.zip from
    echo   https://github.com/BtbN/FFmpeg-Builds/releases
    echo   and place ffmpeg.exe + ffprobe.exe in the bin\ folder.
    echo.
)

REM Build
echo.
echo Building FileZipper.exe ...
pyinstaller filezipper.spec --clean --noconfirm

if errorlevel 1 (
    echo.
    echo BUILD FAILED. Check output above.
    pause
    exit /b 1
)

REM FFmpeg is now bundled inside the .exe via datas in the spec.
REM No need to copy separately — but if bin\ffmpeg.exe is missing, warn.
if not exist "bin\ffmpeg.exe" (
    echo.
    echo NOTE: bin\ffmpeg.exe was not found, so video compression is not bundled.
    echo   Video compression will still work if ffmpeg.exe is placed next to FileZipper.exe.
)

echo.
echo =============================================
echo  BUILD COMPLETE: dist\FileZipper.exe
echo  FFmpeg is bundled inside — single file, no extras needed.
echo =============================================
echo.
echo To pin to taskbar: right-click dist\FileZipper.exe ^> Pin to taskbar
echo.
pause
