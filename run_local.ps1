# ==============================================================================
# Local Windows Runner for Hasta Squash Automation API
# ==============================================================================

Write-Host ">>> Setting up local environment for Hasta Bot..." -ForegroundColor Cyan

# 1. Create .venv if it doesn't exist
if (-not (Test-Path ".venv")) {
    Write-Host ">>> Creating virtual environment (.venv)..." -ForegroundColor Yellow
    python -m venv .venv
}

# 2. Activate virtual environment
Write-Host ">>> Activating virtual environment..." -ForegroundColor Yellow
& .\.venv\Scripts\Activate.ps1

# 3. Install dependencies
Write-Host ">>> Installing Python dependencies..." -ForegroundColor Yellow
pip install -r service/requirements.txt

# 4. Install Playwright Chromium browser
Write-Host ">>> Ensuring Playwright Chromium is installed..." -ForegroundColor Yellow
playwright install chromium

# 5. Copy .env if not exists
if (-not (Test-Path ".env")) {
    Write-Host ">>> Creating .env from .env.example..." -ForegroundColor Yellow
    Copy-Item ".env.example" ".env"
    Write-Host ">>> Created .env. Set your credentials if needed." -ForegroundColor Green
}

# 6. Start FastAPI service
Write-Host "`n>>> Starting FastAPI service on http://localhost:8000..." -ForegroundColor Green
Write-Host ">>> Interactive API Docs available at: http://localhost:8000/docs" -ForegroundColor Cyan
Write-Host ">>> Press Ctrl+C to stop.`n" -ForegroundColor DarkGray

$env:PYTHONPATH = "$PSScriptRoot\service"
$env:BROWSER_DATA_DIR = "$PSScriptRoot\browser_data"
$env:PLAYWRIGHT_HEADLESS = "false" # Set to false so you can watch the browser in action!

python -m uvicorn app.main:app --app-dir service --reload --port 8000
