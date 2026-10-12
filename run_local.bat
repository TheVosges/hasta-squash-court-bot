@echo off
title Hasta Bot - Local Windows Runner
echo ==============================================================================
echo  Starting Hasta Bot Locally on Windows
echo ==============================================================================

if not exist ".venv" (
    echo Creating virtual environment (.venv)...
    python -m venv .venv
)

call .venv\Scripts\activate.bat

echo Installing dependencies...
pip install -r service/requirements.txt

echo Ensuring Playwright Chromium is installed...
playwright install chromium

if not exist ".env" (
    copy .env.example .env
    echo Created .env from .env.example
)

set PYTHONPATH=%CD%\service
set BROWSER_DATA_DIR=%CD%\browser_data
set PLAYWRIGHT_HEADLESS=false

echo.
echo ==============================================================================
echo  FastAPI running at: http://localhost:8000
echo  Interactive Swagger UI: http://localhost:8000/docs
echo ==============================================================================
echo.

python -m uvicorn app.main:app --app-dir service --reload --port 8000
pause
