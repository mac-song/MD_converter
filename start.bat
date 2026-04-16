@echo off
chcp 65001 >nul 2>&1
echo MarkItDown Batch Converter
echo ===========================
echo.
echo Starting...

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found. Please install Python 3.10+.
    pause
    exit /b 1
)

REM Check markitdown
python -c "import markitdown" >nul 2>&1
if errorlevel 1 (
    echo Installing markitdown...
    pip install markitdown
    if errorlevel 1 (
        echo Installation failed. Please run manually: pip install markitdown
        pause
        exit /b 1
    )
)

REM Check PyQt6
python -c "import PyQt6" >nul 2>&1
if errorlevel 1 (
    echo Installing PyQt6...
    pip install PyQt6
    if errorlevel 1 (
        echo Installation failed. Please run manually: pip install PyQt6
        pause
        exit /b 1
    )
)

REM Run the application
python main.py

if errorlevel 1 (
    echo.
    echo Application failed to run.
    pause
)
