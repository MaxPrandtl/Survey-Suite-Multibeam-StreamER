@echo off
echo ============================================================
echo SINAPS Map Viewer - Virtual Environment Setup
echo ============================================================
echo.

REM Check if venv exists
if exist "venv\" (
    echo [OK] Virtual environment found
) else (
    echo [CREATING] Creating virtual environment...
    python -m venv venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment
        pause
        exit /b 1
    )
    echo [OK] Virtual environment created
)

echo.
echo [ACTIVATING] Activating virtual environment...
call venv\Scripts\activate.bat

echo.
echo [UPGRADING] Upgrading pip...
python -m pip install --upgrade pip

echo.
echo [INSTALLING] Installing requirements...
pip install -r requirements.txt

if errorlevel 1 (
    echo.
    echo [ERROR] Installation failed!
    pause
    exit /b 1
)

echo.
echo ============================================================
echo [SUCCESS] Setup complete!
echo ============================================================
echo.
echo To activate the virtual environment, run:
echo   venv\Scripts\activate.bat
echo.
echo To run the application:
echo   python main.py
echo.
pause
