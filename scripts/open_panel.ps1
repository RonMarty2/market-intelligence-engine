param(
    [switch]$Update,
    [int]$Port = 8800
)

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
$PanelUrl = "http://127.0.0.1:$Port/inspector"
$HealthUrl = "http://127.0.0.1:$Port/health"
$LogDir = Join-Path $Root ".mie-runtime"
$OutLog = Join-Path $LogDir "uvicorn.out.log"
$ErrLog = Join-Path $LogDir "uvicorn.err.log"
$PidFile = Join-Path $LogDir "uvicorn.pid"

function Write-Step($Message) {
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Test-MieHealth {
    try {
        $response = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 2
        return ($response.service -eq "mie" -and $response.status -eq "ok")
    } catch {
        return $false
    }
}

Set-Location $Root
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

if ($Update) {
    Write-Step "Actualizando desde GitHub"
    git pull --ff-only

    if (Test-Path $PidFile) {
        $storedPid = Get-Content $PidFile -ErrorAction SilentlyContinue | Select-Object -First 1
        $existing = if ($storedPid) { Get-Process -Id $storedPid -ErrorAction SilentlyContinue } else { $null }
        if ($existing) {
            Write-Step "Reiniciando MIE para aplicar la actualizacion"
            Stop-Process -Id $storedPid -Force
            Start-Sleep -Milliseconds 500
        }
        Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
    }
}

if (-not (Test-Path $VenvPython)) {
    Write-Step "Creando entorno local de Python"
    $pythonCommand = Get-Command py -ErrorAction SilentlyContinue
    if ($pythonCommand) {
        py -3 -m venv .venv
    } else {
        python -m venv .venv
    }
}

Write-Step "Instalando/actualizando dependencias locales"
& $VenvPython -m pip install -e .

if (-not (Test-MieHealth)) {
    Write-Step "Iniciando MIE en modo local"
    $process = Start-Process `
        -FilePath $VenvPython `
        -ArgumentList @("-m", "uvicorn", "mie.main:app", "--host", "127.0.0.1", "--port", "$Port") `
        -WorkingDirectory $Root `
        -WindowStyle Hidden `
        -RedirectStandardOutput $OutLog `
        -RedirectStandardError $ErrLog `
        -PassThru
    Set-Content -Path $PidFile -Value $process.Id

    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 500
        if (Test-MieHealth) {
            $ready = $true
            break
        }
    }
    if (-not $ready) {
        Write-Host ""
        Write-Host "No pude iniciar MIE. Revisa estos logs:" -ForegroundColor Red
        Write-Host $OutLog
        Write-Host $ErrLog
        exit 1
    }
} else {
    Write-Step "MIE ya estaba iniciado"
}

Write-Step "Abriendo Panel de Inspeccion"
Start-Process $PanelUrl
Write-Host ""
Write-Host "Listo. Si cierras el navegador, MIE puede seguir corriendo en segundo plano." -ForegroundColor Green
Write-Host "Panel: $PanelUrl"
