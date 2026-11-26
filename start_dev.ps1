# ==============================================================================
# start_dev.ps1 - Start Hermes Orchestrator (:8000) & Cockpit-SIN (:3000)
# ==============================================================================
$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$LogsDir = Join-Path $RootDir "logs"
if (-not (Test-Path $LogsDir)) {
    New-Item -ItemType Directory -Path $LogsDir | Out-Null
}

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host " Starting Hermes Orchestrator (:8000) & Cockpit-SIN (:3000)" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Start Backend
Write-Host "[1/3] Starting backend (FastAPI / Uvicorn)..." -ForegroundColor Yellow
$BackendDir = Join-Path $RootDir "hermes-orchestrator"
$BackendLog = Join-Path $LogsDir "backend.log"

$BackendProcess = Start-Process -FilePath "uv" -ArgumentList "run uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload" -WorkingDirectory $BackendDir -RedirectStandardOutput $BackendLog -RedirectStandardError (Join-Path $LogsDir "backend_err.log") -PassThru -NoNewWindow
Write-Host "Backend Process ID: $($BackendProcess.Id) (logs: logs/backend.log)" -ForegroundColor Green

# 2. Start Frontend
Write-Host "[2/3] Starting frontend (React / Vite)..." -ForegroundColor Yellow
$FrontendDir = Join-Path $RootDir "cockpit-sin"
$FrontendLog = Join-Path $LogsDir "frontend.log"

$FrontendProcess = Start-Process -FilePath "cmd.exe" -ArgumentList "/c npm run dev -- --port 3000 --host 0.0.0.0" -WorkingDirectory $FrontendDir -RedirectStandardOutput $FrontendLog -RedirectStandardError (Join-Path $LogsDir "frontend_err.log") -PassThru -NoNewWindow
Write-Host "Frontend Process ID: $($FrontendProcess.Id) (logs: logs/frontend.log)" -ForegroundColor Green

# 3. Wait for services to be ready
Write-Host "[3/3] Waiting for services to come online..." -ForegroundColor Yellow
Start-Sleep -Seconds 5

$Attempts = 0
$MaxAttempts = 35
$ServicesUp = $false

while ($Attempts -lt $MaxAttempts) {
    $Attempts++
    try {
        $bResp = Invoke-WebRequest -Uri "http://localhost:8000/health" -TimeoutSec 2 -UseBasicParsing -ErrorAction SilentlyContinue
        $fResp = Invoke-WebRequest -Uri "http://localhost:3000" -TimeoutSec 2 -UseBasicParsing -ErrorAction SilentlyContinue
        if ($bResp.StatusCode -eq 200 -and $fResp.StatusCode -eq 200) {
            $ServicesUp = $true
            break
        }
    } catch {}
    Write-Host "Waiting for services... ($Attempts/$MaxAttempts)"
    Start-Sleep -Seconds 2
}

# Run standardized health check
python (Join-Path $RootDir "scripts\health_check.py")

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host " Dashboard: http://localhost:3000" -ForegroundColor Green
Write-Host " API Docs:  http://localhost:8000/docs" -ForegroundColor Green
Write-Host " Health:    http://localhost:8000/health" -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Cyan
