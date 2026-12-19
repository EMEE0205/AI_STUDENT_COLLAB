$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $ProjectRoot "backend"
$FrontendDir = Join-Path $ProjectRoot "frontend"
$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($pythonCommand) { $PythonExe = $pythonCommand.Source }
}
$RuntimeDir = Join-Path $env:TEMP "ACE-TeamUp"
$RuntimeFile = Join-Path $RuntimeDir "processes.json"

New-Item -ItemType Directory -Force -Path $RuntimeDir | Out-Null

function Test-HttpUrl {
    param([string]$Url, [int]$TimeoutSeconds = 3)
    try {
        $response = Invoke-WebRequest -Uri $Url -TimeoutSec $TimeoutSeconds -UseBasicParsing
        return $response.StatusCode -ge 200 -and $response.StatusCode -lt 500
    } catch {
        return $false
    }
}

function Wait-HttpUrl {
    param([string]$Url, [int]$TimeoutSeconds = 60)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        if (Test-HttpUrl -Url $Url -TimeoutSeconds 3) { return $true }
        Start-Sleep -Seconds 1
    } while ((Get-Date) -lt $deadline)
    return $false
}

function Test-TcpPort {
    param([int]$Port)
    $tcp = New-Object System.Net.Sockets.TcpClient
    try {
        return $tcp.ConnectAsync("127.0.0.1", $Port).Wait(1000)
    } catch {
        return $false
    } finally {
        $tcp.Dispose()
    }
}

if (Test-TcpPort 5432) {
    Write-Host "Using PostgreSQL on port 5432."
} elseif (Test-TcpPort 5433) {
    Write-Host "Using PostgreSQL on port 5433."
} else {
    $dockerCommand = Get-Command docker.exe -ErrorAction SilentlyContinue
    if (-not $dockerCommand) {
        throw "PostgreSQL is not reachable on ports 5432 or 5433, and Docker is unavailable."
    }
    Write-Host "Starting PostgreSQL db service with Docker..."
    & $dockerCommand.Source compose -f (Join-Path $BackendDir "docker-compose.yml") up -d db
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Compose could not start the db service."
    }

    $deadline = (Get-Date).AddSeconds(60)
    while ((Get-Date) -lt $deadline -and -not (Test-TcpPort 5433)) {
        Start-Sleep -Seconds 1
    }
    if (-not (Test-TcpPort 5433)) {
        throw "PostgreSQL did not become reachable on port 5433."
    }
}

$startedProcesses = @()

if (-not (Test-HttpUrl "http://127.0.0.1:8000/health" 3)) {
    if (-not (Test-Path $PythonExe)) {
        throw "Python is not installed or is not available on PATH."
    }

    $backendOut = Join-Path $RuntimeDir "backend.log"
    $backendErr = Join-Path $RuntimeDir "backend.error.log"
    $backendProcess = Start-Process -FilePath $PythonExe `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--reload", "--host", "0.0.0.0", "--port", "8000" `
        -WorkingDirectory $BackendDir `
        -RedirectStandardOutput $backendOut `
        -RedirectStandardError $backendErr `
        -PassThru
    $startedProcesses += $backendProcess.Id
    Write-Host "Started backend (PID $($backendProcess.Id))."
} else {
    Write-Host "Backend already running; no duplicate start."
}

if (-not (Wait-HttpUrl "http://127.0.0.1:8000/health" 60)) {
    throw "Backend health check failed. See $RuntimeDir\backend.error.log"
}

try {
    $health = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 10
    Write-Host "Backend healthy: status=$($health.status), auth_mode=$($health.auth_mode)"
} catch {
    throw "Backend is reachable but /health returned an error: $($_.Exception.Message)"
}

if (-not (Test-HttpUrl "http://127.0.0.1:5173" 3)) {
    if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
        throw "Frontend dependencies are missing at $FrontendDir\node_modules. Run npm install once."
    }

    $frontendOut = Join-Path $RuntimeDir "frontend.log"
    $frontendErr = Join-Path $RuntimeDir "frontend.error.log"
    $frontendProcess = Start-Process -FilePath "npm.cmd" `
        -ArgumentList "run", "dev", "--", "--host", "0.0.0.0" `
        -WorkingDirectory $FrontendDir `
        -RedirectStandardOutput $frontendOut `
        -RedirectStandardError $frontendErr `
        -PassThru
    $startedProcesses += $frontendProcess.Id
    Write-Host "Started frontend (PID $($frontendProcess.Id))."
} else {
    Write-Host "Frontend already running; no duplicate start."
}

if (-not (Wait-HttpUrl "http://127.0.0.1:5173" 60)) {
    throw "Frontend did not become reachable on port 5173. See $RuntimeDir\frontend.error.log"
}

$startedProcesses | ConvertTo-Json -Compress | Set-Content -Path $RuntimeFile

try {
    $roles = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/catalog/roles" -TimeoutSec 10
    Write-Host "API integration check passed: $(@($roles).Count) roles returned."
} catch {
    Write-Warning "Frontend can be reached, but API catalog request failed: $($_.Exception.Message)"
}

Start-Process "http://localhost:5173/login"
Write-Host "ACE TeamUp is ready."
Write-Host "Frontend: http://localhost:5173"
Write-Host "Backend:  http://localhost:8000"
Write-Host "API docs: http://localhost:8000/docs"
Write-Host "Logs: $RuntimeDir"
