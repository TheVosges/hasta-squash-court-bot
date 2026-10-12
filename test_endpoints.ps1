# ==============================================================================
# Local Endpoint Smoke Tests for Hasta Bot API
# Run while run_local.ps1 is running in another terminal
# ==============================================================================

$baseUrl = "http://localhost:8000"

Write-Host ">>> Testing GET /health..." -ForegroundColor Cyan
try {
    $res = Invoke-RestMethod -Uri "$baseUrl/health" -Method Get
    $res | ConvertTo-Json
    Write-Host "[OK] Healthcheck passed.`n" -ForegroundColor Green
} catch {
    Write-Host "[FAIL] Service not reachable at $baseUrl. Is run_local running?" -ForegroundColor Red
    exit 1
}

Write-Host ">>> Testing POST /scrape-reactions..." -ForegroundColor Cyan
$bodyReactions = @{
    target_date = (Get-Date).ToString("yyyy-MM-dd")
    group_chat_id = "123456789"
} | ConvertTo-Json
$resReactions = Invoke-RestMethod -Uri "$baseUrl/scrape-reactions" -Method Post -Body $bodyReactions -ContentType "application/json"
$resReactions | ConvertTo-Json
Write-Host "[OK] Scrape reactions endpoint responded.`n" -ForegroundColor Green

Write-Host ">>> Testing POST /sync-courts (Book 2 courts)..." -ForegroundColor Cyan
$bodyCourts = @{
    target_date = (Get-Date).ToString("yyyy-MM-dd")
    required_courts = 2
    time_slot = "19:00-20:00"
} | ConvertTo-Json
$resCourts = Invoke-RestMethod -Uri "$baseUrl/sync-courts" -Method Post -Body $bodyCourts -ContentType "application/json"
$resCourts | ConvertTo-Json
Write-Host "[OK] Sync courts endpoint responded.`n" -ForegroundColor Green

Write-Host ">>> Testing POST /sync-courts (Read-only query for Wednesday Settlement)..." -ForegroundColor Cyan
$bodyCourtsQuery = @{
    target_date = (Get-Date).ToString("yyyy-MM-dd")
    required_courts = -1
    dry_run = $true
} | ConvertTo-Json
$resCourtsQuery = Invoke-RestMethod -Uri "$baseUrl/sync-courts" -Method Post -Body $bodyCourtsQuery -ContentType "application/json"
$resCourtsQuery | ConvertTo-Json
Write-Host "[OK] Settlement query responded with Total Cost: $($resCourtsQuery.total_cost) PLN and Cashback: $($resCourtsQuery.cashback_balance) PLN.`n" -ForegroundColor Green

Write-Host ">>> Testing GET /session-status..." -ForegroundColor Cyan
$resSession = Invoke-RestMethod -Uri "$baseUrl/session-status" -Method Get
$resSession | ConvertTo-Json
Write-Host "[OK] Session status check completed.`n" -ForegroundColor Green

Write-Host "==============================================================================" -ForegroundColor Yellow
Write-Host "All local microservice endpoints are functioning correctly!" -ForegroundColor Green
Write-Host "To test browser messaging or automated login interactively, visit:" -ForegroundColor Yellow
Write-Host "http://localhost:8000/docs" -ForegroundColor Cyan
Write-Host "==============================================================================" -ForegroundColor Yellow
