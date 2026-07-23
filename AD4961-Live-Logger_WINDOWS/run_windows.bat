@echo off
setlocal

title AD-4961 Live Logger Launcher

REM Change to the folder containing this batch file
cd /d "%~dp0"

REM Create the virtual environment if it doesn't exist
if not exist ".venv\Scripts\python.exe" (
    echo Creating Python virtual environment...
    py -3 -m venv .venv

    if errorlevel 1 (
        echo.
        echo ERROR: Failed to create the virtual environment.
        pause
        exit /b 1
    )

    echo.
    echo Installing Python dependencies...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install pymodbus matplotlib pandas

    if errorlevel 1 (
        echo.
        echo ERROR: Failed to install Python dependencies.
        pause
        exit /b 1
    )
)

REM Verify the Python executable exists
if not exist ".venv\Scripts\python.exe" (
    echo.
    echo ERROR: Virtual environment is missing or incomplete.
    pause
    exit /b 1
)

REM Verify the logger script exists
if not exist "ad4961_logger.py" (
    echo.
    echo ERROR: ad4961_logger.py not found.
    pause
    exit /b 1
)

echo.
echo Launching AD-4961 logger...
echo.

".venv\Scripts\python.exe" "ad4961_logger.py"

echo.
echo Logger has exited.
pause
