param(
    [int]$Port = 8800
)

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$LogDir = Join-Path $Root ".mie-runtime"
$PidFile = Join-Path $LogDir "uvicorn.pid"

function Write-Step($Message) {
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Stop-MieProcess($ProcessId) {
    $process = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if (-not $process) {
        return $false
    }

    Stop-Process -Id $ProcessId -Force
    return $true
}

Set-Location $Root

if (Test-Path $PidFile) {
    $storedPid = Get-Content $PidFile -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($storedPid -and (Stop-MieProcess $storedPid)) {
        Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
        Write-Step "MIE detenido"
        exit 0
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}

$connection = Get-NetTCPConnection -LocalAddress "127.0.0.1" -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($connection) {
    $candidate = Get-CimInstance Win32_Process -Filter "ProcessId = $($connection.OwningProcess)" -ErrorAction SilentlyContinue
    if ($candidate -and $candidate.CommandLine -like "*uvicorn*" -and $candidate.CommandLine -like "*mie.main:app*") {
        Stop-MieProcess $connection.OwningProcess | Out-Null
        Write-Step "MIE detenido"
        exit 0
    }
}

Write-Step "MIE no estaba iniciado por este lanzador"
