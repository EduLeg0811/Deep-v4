# DeepResearch.ps1 — inicializador automático.
#
#   .\DeepResearch.ps1            encerra instâncias antigas, sobe MainServer (8000),
#                                 backend DeepResearch (8020) e frontend (5190), abre o navegador
#   .\DeepResearch.ps1 -Stop      apenas encerra tudo
#   .\DeepResearch.ps1 -NoBrowser não abre o navegador
#   .\DeepResearch.ps1 -MainServerPath D:\outro\MainServer
param(
    [string]$MainServerPath = "",
    [int]$MainServerPort = 8000,
    [int]$BackendPort = 8020,
    [int]$FrontendPort = 5190,
    [switch]$Stop,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$runDir = Join-Path $root ".run"
$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force $runDir, $logDir | Out-Null
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

function Say($msg, $color = "Gray") { Write-Host "  $msg" -ForegroundColor $color }

function Stop-Tree([int]$ProcessId) {
    Get-CimInstance Win32_Process -Filter "ParentProcessId = $ProcessId" -ErrorAction SilentlyContinue |
        ForEach-Object { Stop-Tree $_.ProcessId }
    Stop-Process -Id $ProcessId -Force -ErrorAction SilentlyContinue
}

function Stop-Port([int]$Port, [string]$Name) {
    $owners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique
    foreach ($procId in $owners) {
        if ($procId -le 4) { continue }
        $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
        if ($proc) {
            Say "Encerrando $Name antigo na porta $Port (PID $procId, $($proc.ProcessName))" Yellow
            # Uvicorn --reload mantém um processo pai que reergue o filho: derruba a árvore toda.
            $parent = (Get-CimInstance Win32_Process -Filter "ProcessId = $procId" -ErrorAction SilentlyContinue).ParentProcessId
            if ($parent) {
                $pp = Get-Process -Id $parent -ErrorAction SilentlyContinue
                if ($pp -and $pp.ProcessName -match "python|uvicorn|node") { Stop-Tree $parent }
            }
            Stop-Tree $procId
        }
    }
}

function Stop-All {
    $pidFile = Join-Path $runDir "pids.json"
    if (Test-Path $pidFile) {
        try {
            (Get-Content $pidFile -Raw | ConvertFrom-Json).PSObject.Properties | ForEach-Object {
                if (Get-Process -Id $_.Value -ErrorAction SilentlyContinue) { Stop-Tree ([int]$_.Value) }
            }
        } catch {}
        Remove-Item $pidFile -ErrorAction SilentlyContinue
    }
    Stop-Port $FrontendPort "frontend"
    Stop-Port $BackendPort "backend do Cosmovisão"
    Stop-Port $MainServerPort "MainServer"
}

function Wait-Http([string]$Url, [string]$Name, [int]$TimeoutSec = 90) {
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        try {
            $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
            if ($r.StatusCode -lt 500) { Say "$Name pronto  ->  $Url" Green; return $true }
        } catch {}
        Start-Sleep -Milliseconds 700
    }
    Say "$Name não respondeu em $TimeoutSec s. Veja logs\$($Name.ToLower() -replace '\s','-').log" Red
    return $false
}

Write-Host ""
Write-Host "  Cosmovisão · Corpus Conscienciologicus" -ForegroundColor DarkYellow
Write-Host ""

Stop-All
if ($Stop) { Say "Tudo encerrado." Green; exit 0 }
Start-Sleep -Milliseconds 600

# --- MainServer ---------------------------------------------------------------
if (-not $MainServerPath) {
    foreach ($cand in @((Join-Path (Split-Path $root -Parent) "MainServer"),
                        (Join-Path (Split-Path $root -Parent) "Main-Server"),
                        (Join-Path (Split-Path $root -Parent) "_SERVER\Main-Server"))) {
        if (Test-Path (Join-Path $cand "app\main.py")) { $MainServerPath = (Resolve-Path $cand).Path; break }
    }
}
if (-not $MainServerPath -or -not (Test-Path (Join-Path $MainServerPath "app\main.py"))) {
    Say "MainServer não encontrado. Use -MainServerPath." Red
    exit 1
}

$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) { Say "Python não encontrado no PATH." Red; exit 1 }
$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $npm) { Say "Node/npm não encontrado no PATH." Red; exit 1 }

# --- Dependências (só na primeira vez) ------------------------------------------
& $python -c "import fastapi, uvicorn, docx, requests, matplotlib, numpy" 2>$null
if ($LASTEXITCODE -ne 0) {
    Say "Instalando dependências Python do backend…" Cyan
    & $python -m pip install -q -r (Join-Path $root "backend\requirements.txt")
}
if (-not (Test-Path (Join-Path $root "frontend\node_modules"))) {
    Say "Instalando dependências do frontend (npm install)…" Cyan
    Push-Location (Join-Path $root "frontend"); & $npm install --no-audit --no-fund | Out-Null; Pop-Location
}

# --- Sobe os três serviços ---------------------------------------------------------
$pids = @{}

Say "Iniciando MainServer ($MainServerPath)…" Cyan
# O padrão do MainServer (1) serializa busca semântica, léxica e glossário no servidor inteiro, por causa
# do limite de memória do Render. Aqui há memória de sobra: até 6 consultas pesadas ao mesmo tempo, para
# que uma busca semântica (~10 s) não trave as consultas léxicas das outras etapas.
$env:HEAVY_REQUEST_CONCURRENCY = "6"
$p = Start-Process $python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", $MainServerPort `
    -WorkingDirectory $MainServerPath -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logDir "mainserver.log") -RedirectStandardError (Join-Path $logDir "mainserver.err.log")
$pids.mainserver = $p.Id

Say "Iniciando backend do Cosmovisão…" Cyan
$env:MAINSERVER_URL = "http://127.0.0.1:$MainServerPort"
$p = Start-Process $python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", $BackendPort `
    -WorkingDirectory (Join-Path $root "backend") -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logDir "backend.log") -RedirectStandardError (Join-Path $logDir "backend.err.log")
$pids.backend = $p.Id

Say "Iniciando frontend…" Cyan
$env:DEEPRESEARCH_API = "http://127.0.0.1:$BackendPort"
$p = Start-Process $npm -ArgumentList "run", "dev", "--", "--port", $FrontendPort, "--strictPort" `
    -WorkingDirectory (Join-Path $root "frontend") -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logDir "frontend.log") -RedirectStandardError (Join-Path $logDir "frontend.err.log")
$pids.frontend = $p.Id

$pids | ConvertTo-Json | Set-Content (Join-Path $runDir "pids.json") -Encoding UTF8

$ok = (Wait-Http "http://127.0.0.1:$MainServerPort/api/health" "MainServer") -and
      (Wait-Http "http://127.0.0.1:$BackendPort/api/health" "Backend") -and
      (Wait-Http "http://localhost:$FrontendPort/" "Frontend")

$url = "http://localhost:$FrontendPort/"
if ($ok -and -not $NoBrowser) { Start-Process $url }
Write-Host ""
if ($ok) {
    Say "Cosmovisão rodando em $url" Green
    Say "Logs em $logDir  ·  para encerrar: .\DeepResearch.ps1 -Stop  (ou 'Parar DeepResearch.bat')" DarkGray
} else {
    Say "Algum serviço falhou ao iniciar. Confira os logs em $logDir" Red
    exit 1
}
