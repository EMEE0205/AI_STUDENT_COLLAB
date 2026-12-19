$ErrorActionPreference = "Continue"

$RuntimeDir = Join-Path $env:TEMP "ACE-TeamUp"
$RuntimeFile = Join-Path $RuntimeDir "processes.json"

if (-not (Test-Path $RuntimeFile)) {
    Write-Host "No setup-owned processes are recorded. Database will not be stopped."
    exit 0
}

try {
    $rootIds = @(Get-Content $RuntimeFile -Raw | ConvertFrom-Json)
} catch {
    Write-Warning "Could not read setup process tracking file."
    exit 1
}

$idsToStop = @()
foreach ($rootId in $rootIds) {
    $rootId = [int]$rootId
    if ($rootId -gt 0) {
        $idsToStop += $rootId
        $queue = @($rootId)
        while ($queue.Count -gt 0) {
            $parentId = $queue[0]
            $queue = @($queue | Select-Object -Skip 1)
            $children = Get-CimInstance Win32_Process -Filter "ParentProcessId=$parentId" -ErrorAction SilentlyContinue
            foreach ($child in $children) {
                $idsToStop += [int]$child.ProcessId
                $queue += [int]$child.ProcessId
            }
        }
    }
}

$uniqueIds = $idsToStop | Sort-Object -Unique
foreach ($id in $uniqueIds) {
    Stop-Process -Id $id -Force -ErrorAction SilentlyContinue
}

Remove-Item -Force -ErrorAction SilentlyContinue $RuntimeFile
Write-Host "Stopped processes started by Run ACE TeamUp. PostgreSQL and its volume were left running."
