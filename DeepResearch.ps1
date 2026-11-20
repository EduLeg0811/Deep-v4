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

$pidFile = Join-Path $runDir "pids.json"

function Save-Services($services) {
    $tmp = "$pidFile.$PID.tmp"
    $services | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $tmp -Encoding UTF8
    try {
        if (Test-Path -LiteralPath $pidFile) {
            [IO.File]::Replace($tmp, $pidFile, "$tmp.bak")
        } else {
            [IO.File]::Move($tmp, $pidFile)
        }
    } finally {
        Remove-Item -LiteralPath @($tmp, "$tmp.bak") -ErrorAction SilentlyContinue
    }
}

function Stop-OwnedServices {
    if (-not (Test-Path -LiteralPath $pidFile)) { return }
    try { $services = Get-Content -LiteralPath $pidFile -Raw | ConvertFrom-Json }
    catch { throw "O registro de serviços está ilegível. Confira $pidFile." }
    if ($services.version -ne 2) {
        Say "Registro antigo sem identidade dos serviços. Nenhum processo deste registro foi encerrado." Yellow
        return
    }
    foreach ($service in $services.services) {
        $process = Get-Process -Id $service.pid -ErrorAction SilentlyContinue
        if (-not $process) { continue }
        try {
            if ($process.StartTime.ToUniversalTime().Ticks.ToString() -ne $service.started -or
                $process.Path -ne $service.executable) { continue }
            Say "Encerrando $($service.name) (PID $($service.pid))" Yellow
            $process.Kill()
            if (-not $process.WaitForExit(5000)) { throw "O processo não encerrou a tempo." }
        } catch {
            if (-not $process.HasExited) { throw }
        }
    }
    Remove-Item -LiteralPath $pidFile
}

function Assert-FreePort([int]$Port, [string]$Name) {
    $owners = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique)
    if ($owners.Count) { throw "Porta $Port de $Name ocupada pelos PIDs $($owners -join ', '). Libere a porta ou escolha outra." }
}

function Register-Service($process, [string]$Name, [int]$Port) {
    $script:services.services += @{
        name = $Name
        port = $Port
        pid = $process.Id
        started = $process.StartTime.ToUniversalTime().Ticks.ToString()
        executable = $process.Path
    }
    try { Save-Services $script:services }
    catch {
        if (-not $process.HasExited) { $process.Kill() }
        throw
    }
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

$hasher = [Security.Cryptography.SHA256]::Create()
try {
    $key = [BitConverter]::ToString($hasher.ComputeHash([Text.Encoding]::UTF8.GetBytes($root.ToLowerInvariant())))
} finally { $hasher.Dispose() }
$mutex = [Threading.Mutex]::new($false, "Local\DeepResearch-$key")
$ownsMutex = $false
try {
    try { $ownsMutex = $mutex.WaitOne(0) }
    catch [Threading.AbandonedMutexException] { $ownsMutex = $true }
    if (-not $ownsMutex) { throw "O inicializador já está em execução neste projeto." }

Write-Host ""
Write-Host "  Cosmovisão · Corpus Conscienciologicus" -ForegroundColor DarkYellow
Write-Host ""

Stop-OwnedServices
if ($Stop) { Say "Serviços registrados do Cosmovisão encerrados." Green; exit 0 }
if (@($MainServerPort, $BackendPort, $FrontendPort | Select-Object -Unique).Count -ne 3) {
    throw "Informe portas distintas para os três serviços."
}
Assert-FreePort $MainServerPort "MainServer"
Assert-FreePort $BackendPort "backend"
Assert-FreePort $FrontendPort "frontend"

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
$services = @{version = 2; services = @()}
try {

Say "Iniciando MainServer ($MainServerPath)…" Cyan
# O padrão do MainServer (1) serializa busca semântica, léxica e glossário no servidor inteiro, por causa
# do limite de memória do Render. Aqui há memória de sobra: até 6 consultas pesadas ao mesmo tempo, para
# que uma busca semântica (~10 s) não trave as consultas léxicas das outras etapas.
$env:HEAVY_REQUEST_CONCURRENCY = "6"
$p = Start-Process $python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", $MainServerPort `
    -WorkingDirectory $MainServerPath -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logDir "mainserver.log") -RedirectStandardError (Join-Path $logDir "mainserver.err.log")
Register-Service $p "MainServer" $MainServerPort

Say "Iniciando backend do Cosmovisão…" Cyan
$env:MAINSERVER_URL = "http://127.0.0.1:$MainServerPort"
$p = Start-Process $python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", $BackendPort `
    -WorkingDirectory (Join-Path $root "backend") -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logDir "backend.log") -RedirectStandardError (Join-Path $logDir "backend.err.log")
Register-Service $p "backend" $BackendPort

Say "Iniciando frontend…" Cyan
$env:DEEPRESEARCH_API = "http://127.0.0.1:$BackendPort"
$node = (Get-Command node -ErrorAction Stop).Source
$p = Start-Process $node -ArgumentList "node_modules/vite/bin/vite.js", "--port", $FrontendPort, "--strictPort" `
    -WorkingDirectory (Join-Path $root "frontend") -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logDir "frontend.log") -RedirectStandardError (Join-Path $logDir "frontend.err.log")
Register-Service $p "frontend" $FrontendPort

} catch {
    Stop-OwnedServices
    throw
}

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
    Stop-OwnedServices
    exit 1
}

} finally {
    if ($ownsMutex) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
