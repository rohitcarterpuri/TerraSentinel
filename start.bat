@echo off
set PYTHONUTF8=1
title TerraSentinel - Landslide Risk Intelligence & Monitoring
echo.
echo ============================================
echo   TerraSentinel - Starting Application
echo   Landslide Risk Intelligence & Monitoring
echo   North Eastern Region, India
echo ============================================
echo.

:: Check Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python not found. Please install Python 3.10+
    echo Download: https://www.python.org/downloads/
    pause
    exit /b 1
)

:: Check Node.js
if exist "%~dp0node-v22.14.0-win-x64\node.exe" (
    set "PATH=%~dp0node-v22.14.0-win-x64;%PATH%"
)
node --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Node.js not found. Please install Node.js 18+
    echo Download: https://nodejs.org/
    pause
    exit /b 1
)

echo [1/5] Setting up Python virtual environment...
cd backend
if not exist "venv" (
    python -m venv venv
)
call venv\Scripts\activate.bat

echo [2/5] Installing backend dependencies...
pip install --upgrade pip -q
pip install -r requirements.txt -q
cd ..

echo [3/5] Installing frontend dependencies...
cd frontend
call npm install --silent
cd ..

echo [4/5] Building frontend...
cd frontend
call npm run build
cd ..

echo [5/5] Starting TerraSentinel server...
echo.
echo ============================================
echo   TerraSentinel is running!
echo   Open: http://localhost:8000
echo   Demo credentials are configured in backend/.env
echo   (set ENABLE_DEMO_USERS=true and DEMO_*_PASSWORD to enable demo accounts)
echo   Press Ctrl+C to stop
echo ============================================
echo.

cd backend
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
