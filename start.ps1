<#
.SYNOPSIS
  One-command launcher for GPS Fleet Monitor (SQLite + FastAPI + React/Vite).
.EXAMPLE
  .\start.ps1
  .\start.ps1 -NoSeed
#>
param(
    [switch]$NoSeed
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $RootDir "backend"
$FrontendDir = Join-Path $RootDir "frontend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$VenvPip = Join-Path $BackendDir ".venv\Scripts\pip.exe"
$VenvAlembic = Join-Path $BackendDir ".venv\Scripts\alembic.exe"
$VenvUvicorn = Join-Path $BackendDir ".venv\Scripts\uvicorn.exe"

Write-Host "==> Preparing backend environment..." -ForegroundColor Cyan
if (-not (Test-Path $VenvPython)) {
    python -m venv (Join-Path $BackendDir ".venv")
    & $VenvPip install -e "$BackendDir[dev]"
}

Push-Location $BackendDir
try {
    Write-Host "==> Running database migrations (SQLite)..." -ForegroundColor Cyan
    & $VenvAlembic upgrade head
}
finally {
    Pop-Location
}

if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Host "==> Installing frontend dependencies..." -ForegroundColor Cyan
    Push-Location $FrontendDir
    try {
        npm install
    }
    finally {
        Pop-Location
    }
}

Write-Host "==> Starting FastAPI backend on http://localhost:8000 ..." -ForegroundColor Green
$BackendProc = Start-Process -FilePath $VenvUvicorn `
    -ArgumentList "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory $BackendDir `
    -PassThru -NoNewWindow

$FrontendProc = $null
$SimulatorProc = $null
try {
    $Ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 2
            if ($resp.status -eq "ok") {
                $Ready = $true
                break
            }
        }
        catch {
            Start-Sleep -Milliseconds 500
        }
    }

    if (-not $Ready) {
        throw "Backend failed to become healthy on http://127.0.0.1:8000/health"
    }

    if (-not $NoSeed) {
        $devResp = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/devices"
        if ($devResp.stats.total -eq 0) {
            Write-Host "==> Seeding realistic historical GPS data..." -ForegroundColor Cyan
            & $VenvPython (Join-Path $BackendDir "scripts\seed_demo.py") --once
        }
        Write-Host "==> Starting live 1-second GPS simulator..." -ForegroundColor Cyan
        $SimulatorProc = Start-Process -FilePath $VenvPython `
            -ArgumentList (Join-Path $BackendDir "scripts\seed_demo.py"), "--stream-only" `
            -WorkingDirectory $RootDir `
            -PassThru -NoNewWindow
    }

    Write-Host "==> Starting Vite frontend on http://localhost:5173 ..." -ForegroundColor Green
    $FrontendProc = Start-Process -FilePath "npm.cmd" `
        -ArgumentList "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173" `
        -WorkingDirectory $FrontendDir `
        -PassThru -NoNewWindow

    Start-Sleep -Seconds 2
    Write-Host ""
    Write-Host "GPS Fleet Monitor is LIVE!" -ForegroundColor Green
    Write-Host "  Dashboard : http://localhost:5173"
    Write-Host "  API Docs  : http://localhost:8000/docs"
    Write-Host "  Health    : http://localhost:8000/health"
    Write-Host ""
    Write-Host "Press Ctrl+C to stop servers and GPS simulator." -ForegroundColor Yellow

    Start-Process "http://localhost:5173" | Out-Null

    while (-not $BackendProc.HasExited -and -not $FrontendProc.HasExited) {
        Start-Sleep -Seconds 1
    }
}
finally {
    Write-Host "`n==> Stopping servers..." -ForegroundColor Yellow
    if ($SimulatorProc -and -not $SimulatorProc.HasExited) {
        Stop-Process -Id $SimulatorProc.Id -Force -ErrorAction SilentlyContinue
    }
    if ($FrontendProc -and -not $FrontendProc.HasExited) {
        Stop-Process -Id $FrontendProc.Id -Force -ErrorAction SilentlyContinue
    }
    if ($BackendProc -and -not $BackendProc.HasExited) {
        Stop-Process -Id $BackendProc.Id -Force -ErrorAction SilentlyContinue
    }
}
