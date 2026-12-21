@echo off
REM SINAPS Map Viewer - Run Application
cd /d "%~dp0"

REM Check if virtual environment exists
if not exist "venv\Scripts\activate.bat" (
    echo [ERROR] Virtual environment not found!
    echo Please run setup_venv.bat first to create and setup the environment.
    pause
    exit /b 1
)

REM Activate virtual environment
echo [ACTIVATING] Virtual environment...
call venv\Scripts\activate.bat

REM Run application
echo [STARTING] SINAPS Map Viewer...
python main.py
