# DeepResearch.ps1 — inicializador automático.
#
#   .\DeepResearch.ps1            reabre a instância ativa ou inicia os serviços locais
#   .\DeepResearch.ps1 -Stop      encerra só os serviços registrados por este projeto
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

function Get-RegisteredServices {
    if (-not (Test-Path -LiteralPath $pidFile)) { return }
    try { Get-Content -LiteralPath $pidFile -Raw | ConvertFrom-Json }
    catch { throw "O registro de serviços está ilegível. Confira $pidFile." }
}

function Get-OwnedProcess($service) {
    $process = Get-Process -Id $service.pid -ErrorAction SilentlyContinue
    try {
        if ($process -and $process.StartTime.ToUniversalTime().Ticks.ToString() -eq $service.started -and
            $process.Path -eq $service.executable) { return $process }
    } catch {
        if (-not $process.HasExited) { throw }
    }
}

function Stop-OwnedServices {
    $services = Get-RegisteredServices
    if (-not $services) { return }
    if ($services.version -ne 2) {
        Say "Registro antigo sem identidade dos serviços. Nenhum processo deste registro foi encerrado." Yellow
        return
    }
    foreach ($service in $services.services) {
        $process = Get-OwnedProcess $service
        if (-not $process) { continue }
        try {
            Say "Encerrando $($service.name) (PID $($service.pid))" Yellow
            $process.Kill()
            if (-not $process.WaitForExit(5000)) { throw "O processo não encerrou a tempo." }
        } catch {
            if (-not $process.HasExited) { throw }
        }
    }
    Remove-Item -LiteralPath $pidFile
}

function Get-PortOwners([int]$Port) {
    Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique
}

function Find-AppPort([int]$Port, [string]$Name, [bool]$Explicit, [int[]]$Reserved) {
    $owners = @(Get-PortOwners $Port)
    if (-not $owners.Count) { return $Port }
    if ($Explicit) { throw "Porta $Port de $Name ocupada pelos PIDs $($owners -join ', '). Escolha outra porta." }
    for ($candidate = $Port + 1; $candidate -le [Math]::Min($Port + 20, 65535); $candidate++) {
        if ($candidate -notin $Reserved -and -not (Get-PortOwners $candidate)) {
            Say "Porta $Port de $Name ocupada. Usando $candidate." Yellow
            return $candidate
        }
    }
    throw "Nenhuma porta livre encontrada para $Name perto de $Port. Informe outra porta."
}

function Test-MainServer([string]$Url) {
    try {
        $response = Invoke-WebRequest -Uri "$Url/" -UseBasicParsing -TimeoutSec 3
        $health = Invoke-RestMethod -Uri "$Url/api/health" -TimeoutSec 3
        return $response.Content.Trim() -eq "Main-Server OK" -and $health.ok -eq $true
    } catch { return $false }
}

function Get-FrontendUrl([int]$Port) {
    if ($Port -eq 5190) { return "http://localhost:$Port/" }
    return "http://127.0.0.1:$Port/"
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

if ($Stop) { Stop-OwnedServices; Say "Serviços registrados do Cosmovisão encerrados." Green; exit 0 }
if (@($MainServerPort, $BackendPort, $FrontendPort | Select-Object -Unique).Count -ne 3) {
    throw "Informe portas distintas para os três serviços."
}

$registered = Get-RegisteredServices
if ($registered.version -eq 2 -and -not $MainServerPath) {
    $oldFrontend = $registered.services | Where-Object name -eq 'frontend'
    $oldBackend = $registered.services | Where-Object name -eq 'backend'
    if ($oldFrontend -and $oldBackend -and (Get-OwnedProcess $oldFrontend) -and (Get-OwnedProcess $oldBackend) -and
        (-not $PSBoundParameters.ContainsKey('FrontendPort') -or $FrontendPort -eq $oldFrontend.port) -and
        (-not $PSBoundParameters.ContainsKey('BackendPort') -or $BackendPort -eq $oldBackend.port)) {
        $url = Get-FrontendUrl $oldFrontend.port
        $health = $null
        try { $health = Invoke-RestMethod -Uri "${url}api/health" -TimeoutSec 3 } catch {}
        if ($health.mainServer.ok -and $health.mainServer.url -eq "http://127.0.0.1:$MainServerPort") {
            Say "Cosmovisão já está rodando em $url" Green
            if (-not $NoBrowser) { Start-Process $url }
            exit 0
        }
    }
}

Stop-OwnedServices
$mainServerUrl = "http://127.0.0.1:$MainServerPort"
$reuseMainServer = $false
$mainOwners = @(Get-PortOwners $MainServerPort)
if ($mainOwners.Count) {
    if ($MainServerPath -or -not (Test-MainServer $mainServerUrl)) {
        throw "Porta $MainServerPort ocupada pelos PIDs $($mainOwners -join ', '). Use -MainServerPort para iniciar um MainServer em outra porta."
    }
    $reuseMainServer = $true
    Say "Reaproveitando o MainServer em $mainServerUrl" Green
}
$BackendPort = Find-AppPort $BackendPort "backend" ($PSBoundParameters.ContainsKey('BackendPort')) @($MainServerPort, $FrontendPort)
$FrontendPort = Find-AppPort $FrontendPort "frontend" ($PSBoundParameters.ContainsKey('FrontendPort')) @($MainServerPort, $BackendPort)

# --- MainServer ---------------------------------------------------------------
if (-not $reuseMainServer -and -not $MainServerPath) {
    foreach ($cand in @((Join-Path (Split-Path $root -Parent) "MainServer"),
                        (Join-Path (Split-Path $root -Parent) "Main-Server"),
                        (Join-Path (Split-Path $root -Parent) "_SERVER\Main-Server"))) {
        if (Test-Path (Join-Path $cand "app\main.py")) { $MainServerPath = (Resolve-Path $cand).Path; break }
    }
}
if (-not $reuseMainServer -and (-not $MainServerPath -or -not (Test-Path (Join-Path $MainServerPath "app\main.py")))) {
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

if (-not $reuseMainServer) {
Say "Iniciando MainServer ($MainServerPath)…" Cyan
# O padrão do MainServer (1) serializa busca semântica, léxica e glossário no servidor inteiro, por causa
# do limite de memória do Render. Aqui há memória de sobra: até 6 consultas pesadas ao mesmo tempo, para
# que uma busca semântica (~10 s) não trave as consultas léxicas das outras etapas.
$env:HEAVY_REQUEST_CONCURRENCY = "6"
$p = Start-Process $python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", $MainServerPort `
    -WorkingDirectory $MainServerPath -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logDir "mainserver.log") -RedirectStandardError (Join-Path $logDir "mainserver.err.log")
Register-Service $p "MainServer" $MainServerPort
}

Say "Iniciando backend do Cosmovisão…" Cyan
$env:MAINSERVER_URL = $mainServerUrl
$p = Start-Process $python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", $BackendPort `
    -WorkingDirectory (Join-Path $root "backend") -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logDir "backend.log") -RedirectStandardError (Join-Path $logDir "backend.err.log")
Register-Service $p "backend" $BackendPort

Say "Iniciando frontend…" Cyan
$env:DEEPRESEARCH_API = "http://127.0.0.1:$BackendPort"
$node = (Get-Command node -ErrorAction Stop).Source
$p = Start-Process $node -ArgumentList "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", $FrontendPort, "--strictPort" `
    -WorkingDirectory (Join-Path $root "frontend") -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logDir "frontend.log") -RedirectStandardError (Join-Path $logDir "frontend.err.log")
Register-Service $p "frontend" $FrontendPort

} catch {
    Stop-OwnedServices
    throw
}

$url = Get-FrontendUrl $FrontendPort
$ok = ($reuseMainServer -or (Wait-Http "$mainServerUrl/api/health" "MainServer")) -and
      (Wait-Http "http://127.0.0.1:$BackendPort/api/health" "Backend") -and
      (Wait-Http $url "Frontend")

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
