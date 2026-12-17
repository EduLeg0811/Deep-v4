# DeepResearch.ps1 — inicializador automático.
#
#   .\DeepResearch.ps1                 reabre a instância ativa, se o código não mudou; senão, reinicia o que mudou
#   .\DeepResearch.ps1 -Restart        reinicia os três serviços, inclusive um MainServer que já estava no ar
#   .\DeepResearch.ps1 -Silent         sem saída no console: registro em logs\iniciador.log, falha numa caixa de mensagem
#   .\DeepResearch.ps1 -Stop           encerra só os serviços registrados por este projeto
#   .\DeepResearch.ps1 -NoBrowser      não abre o navegador
#   .\DeepResearch.ps1 -CreateShortcut cria na área de trabalho o atalho «Cosmovisão», que inicia sem janelas
#   .\DeepResearch.ps1 -MainServerPath D:\outro\MainServer
#
# Uma porta padrão ocupada por uma instância antiga deste app (backend, tela ou MainServer, reconhecidos pela
# resposta HTTP) é liberada e reaproveitada; ocupada por outro programa, o serviço vai para a próxima porta livre.
param(
    [string]$MainServerPath = "",
    [int]$MainServerPort = 8000,
    [int]$BackendPort = 8020,
    [int]$FrontendPort = 5190,
    [switch]$Stop,
    [switch]$Restart,
    [switch]$Silent,
    [switch]$CreateShortcut,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$runDir = Join-Path $root ".run"
$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force $runDir, $logDir | Out-Null
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$launcherLog = Join-Path $logDir "iniciador.log"

function Say($msg, $color = "Gray") {
    if ($Silent) {
        Add-Content -LiteralPath $launcherLog -Value ("{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $msg) -Encoding UTF8
    } else {
        Write-Host "  $msg" -ForegroundColor $color
    }
}

function Show-Failure([string]$msg) {
    Say $msg Red
    if ($Silent) {
        Add-Type -AssemblyName System.Windows.Forms
        [void][System.Windows.Forms.MessageBox]::Show("$msg`n`nRegistro em $launcherLog", "Cosmovisão", "OK", "Error")
    }
}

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
        Select-Object -ExpandProperty OwningProcess -Unique | Where-Object { $_ -gt 4 }
}

function Find-AppPort([int]$Port, [string]$Name, [bool]$Explicit, [int[]]$Reserved) {
    $owners = @(Get-PortOwners $Port)
    if (-not $owners.Count) { return $Port }
    if ($Explicit) { throw "Porta $Port de $Name ocupada pelos PIDs $($owners -join ', '). Escolha outra porta." }
    for ($candidate = $Port + 1; $candidate -le [Math]::Min($Port + 20, 65535); $candidate++) {
        if ($candidate -notin $Reserved -and -not (Get-PortOwners $candidate)) {
            Say "Porta $Port de $Name ocupada por outro programa. Usando $candidate." Yellow
            return $candidate
        }
    }
    throw "Nenhuma porta livre encontrada para $Name perto de $Port. Informe outra porta."
}

function Get-Http([string]$Url) {
    try { return Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3 } catch { return $null }
}

# Qual serviço deste app responde na porta: MainServer, backend, frontend ou nenhum (outro programa ou nada).
function Get-ServiceKind([int]$Port) {
    $base = "http://127.0.0.1:$Port"
    $page = Get-Http "$base/"
    if ($page) {
        if ("$($page.Content)".Trim() -in @("DeepServer OK", "Main-Server OK")) { return "MainServer" }
        if ("$($page.Content)" -match "<title>Cosmovis") { return "frontend" }
    }
    $health = Get-Http "$base/api/health"
    if ($health) {
        try {
            $data = "$($health.Content)" | ConvertFrom-Json
            if ($data.version -and $data.mainServer) { return "backend" }
        } catch {}
    }
    return $null
}

function Test-MainServer([string]$Url) {
    $health = $null
    try { $health = Invoke-RestMethod -Uri "$Url/api/health" -TimeoutSec 3 } catch {}
    return (Get-ServiceKind ([Uri]$Url).Port) -eq "MainServer" -and $health.ok -eq $true
}

# O arquivo de código mais novo de cada serviço: o processo iniciado antes dele roda código velho.
function Get-NewestSource([string]$Kind) {
    $files = switch ($Kind) {
        "MainServer" {
            if ($script:MainServerPath) {
                Get-ChildItem -LiteralPath (Join-Path $script:MainServerPath "app") -Recurse -Filter *.py -File -ErrorAction SilentlyContinue
                Get-Item -LiteralPath (Join-Path $script:MainServerPath ".env") -ErrorAction SilentlyContinue
            }
        }
        "backend" { Get-ChildItem -LiteralPath (Join-Path $root "backend\app") -Recurse -Filter *.py -File }
        "frontend" {
            foreach ($name in "package.json", "vite.config.ts") {
                Get-Item -LiteralPath (Join-Path $root "frontend\$name") -ErrorAction SilentlyContinue
            }
        }
    }
    $newest = $files | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
    if ($newest) { return $newest.LastWriteTimeUtc }
}

function Test-Stale([string]$Kind, [int]$ProcessId) {
    $process = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if (-not $process) { return $false }
    try { $started = $process.StartTime.ToUniversalTime() } catch { return $false }
    $newest = Get-NewestSource $Kind
    return [bool]($newest -and $newest -gt $started)
}

function Test-PortStale([string]$Kind, [int]$Port) {
    foreach ($owner in @(Get-PortOwners $Port)) {
        if (Test-Stale $Kind $owner) { return $true }
    }
    return $false
}

# Encerra quem escuta na porta, com os processos filhos, e espera a porta ficar livre.
function Stop-PortOwners([int]$Port, [string]$Name) {
    for ($attempt = 0; $attempt -lt 3; $attempt++) {
        $owners = @(Get-PortOwners $Port)
        if (-not $owners.Count) { return }
        foreach ($owner in $owners) {
            Say "Encerrando $Name antigo na porta $Port (PID $owner)" Yellow
            & taskkill.exe /PID $owner /T /F *> $null
        }
        $deadline = (Get-Date).AddSeconds(5)
        while ((Get-PortOwners $Port) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 300 }
    }
    if (Get-PortOwners $Port) { throw "Não foi possível liberar a porta $Port ($Name)." }
}

function Get-FrontendUrl([int]$Port) {
    return "http://127.0.0.1:$Port/"
}

function Register-Service($process, [string]$Name, [int]$Port) {
    # Logo depois de iniciado, o processo pode ainda não informar o executável: sem ele, o registro não o reconhece.
    $executable = $null
    for ($attempt = 0; $attempt -lt 30 -and -not $executable; $attempt++) {
        $process.Refresh()
        $executable = $process.Path
        if (-not $executable) {
            $executable = (Get-CimInstance Win32_Process -Filter "ProcessId=$($process.Id)" -ErrorAction SilentlyContinue).ExecutablePath
        }
        if (-not $executable) { Start-Sleep -Milliseconds 100 }
    }
    if (-not $executable) { throw "Não foi possível ler o executável de $Name (PID $($process.Id))." }
    $script:services.services += @{
        name = $Name
        port = $Port
        pid = $process.Id
        started = $process.StartTime.ToUniversalTime().Ticks.ToString()
        executable = $executable
    }
    if ($Name -eq "MainServer") {
        $script:services.services[-1].workingDirectory = $MainServerPath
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

if ($CreateShortcut) {
    $desktop = [Environment]::GetFolderPath("Desktop")
    $link = Join-Path $desktop "Cosmovisão.lnk"
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($link)
    $shortcut.TargetPath = Join-Path $env:WINDIR "System32\wscript.exe"
    $shortcut.Arguments = '"' + (Join-Path $root "Iniciar DeepResearch (silencioso).vbs") + '"'
    $shortcut.WorkingDirectory = $root
    $shortcut.Description = "Inicia o Cosmovisão sem janelas"
    $shortcut.Save()
    Say "Atalho criado: $link" Green
    exit 0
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

if (-not $Silent) {
    Write-Host ""
    Write-Host "  Cosmovisão · Corpus Conscienciologicus" -ForegroundColor DarkYellow
    Write-Host ""
}

if ($Stop) { Stop-OwnedServices; Say "Serviços registrados do Cosmovisão encerrados." Green; exit 0 }
if (@($MainServerPort, $BackendPort, $FrontendPort | Select-Object -Unique).Count -ne 3) {
    throw "Informe portas distintas para os três serviços."
}

$explicitMainServer = [bool]$MainServerPath
if (-not $MainServerPath) {
    $sibling = Split-Path $root -Parent
    $MainServerPath = Join-Path $sibling "DeepServer"
    if (-not (Test-Path -LiteralPath $MainServerPath -PathType Container)) {
        $MainServerPath = Join-Path $sibling "MainServer-NEW"
    }
}
if (-not (Test-Path -LiteralPath (Join-Path $MainServerPath "app\main.py") -PathType Leaf)) {
    throw "MainServer ausente em '$MainServerPath'. Confira a pasta ou use -MainServerPath."
}
$MainServerPath = (Resolve-Path -LiteralPath $MainServerPath).Path
$mainServerUrl = "http://127.0.0.1:$MainServerPort"

# --- Instância ativa: reabre se nada mudou -----------------------------------------
$registered = Get-RegisteredServices
if (-not $Restart -and $registered.version -eq 2 -and -not $explicitMainServer) {
    $oldFrontend = $registered.services | Where-Object name -eq 'frontend'
    $oldBackend = $registered.services | Where-Object name -eq 'backend'
    $oldMainServer = $registered.services | Where-Object name -eq 'MainServer'
    if ($oldMainServer -and $oldMainServer.port -eq $MainServerPort -and
        $oldMainServer.workingDirectory -eq $MainServerPath -and (Get-OwnedProcess $oldMainServer) -and
        $oldMainServer.pid -in @(Get-PortOwners $MainServerPort) -and
        $oldFrontend -and $oldBackend -and (Get-OwnedProcess $oldFrontend) -and (Get-OwnedProcess $oldBackend) -and
        (-not $PSBoundParameters.ContainsKey('FrontendPort') -or $FrontendPort -eq $oldFrontend.port) -and
        (-not $PSBoundParameters.ContainsKey('BackendPort') -or $BackendPort -eq $oldBackend.port)) {
        $url = Get-FrontendUrl $oldFrontend.port
        $health = $null
        try { $health = Invoke-RestMethod -Uri "${url}api/health" -TimeoutSec 3 } catch {}
        $stale = @()
        if (Test-Stale "backend" $oldBackend.pid) { $stale += "backend" }
        if (Test-Stale "frontend" $oldFrontend.pid) { $stale += "frontend" }
        if (Test-PortStale "MainServer" $MainServerPort) { $stale += "MainServer" }
        if ($health.mainServer.ok -and $health.mainServer.url -eq $mainServerUrl -and -not $stale) {
            Say "Cosmovisão já está rodando em $url" Green
            if (-not $NoBrowser) { Start-Process $url }
            exit 0
        }
        if ($stale) { Say "Código novo desde o início de: $($stale -join ', '). Reiniciando." Cyan }
    }
}

Stop-OwnedServices

# --- A porta precisa servir o checkout selecionado ---------------------------------
$mainOwners = @(Get-PortOwners $MainServerPort)
if ($mainOwners.Count) {
    if (-not (Test-MainServer $mainServerUrl)) {
        throw "Porta $MainServerPort ocupada pelos PIDs $($mainOwners -join ', '), que não respondem como MainServer. Use -MainServerPort para iniciar um MainServer em outra porta."
    }
    if (-not ($Restart -or $explicitMainServer)) {
        throw "Já existe um MainServer na porta $MainServerPort fora do registro desta inicialização. Use -Restart para substituí-lo por '$MainServerPath' ou -MainServerPort para manter os dois."
    }
    Stop-PortOwners $MainServerPort "MainServer"
}

# --- Portas do app: uma instância antiga deste app cede a porta padrão ----------------------
foreach ($pair in @(@("backend", $BackendPort), @("frontend", $FrontendPort))) {
    if ((Get-PortOwners $pair[1]) -and (Get-ServiceKind $pair[1]) -eq $pair[0]) {
        Stop-PortOwners $pair[1] $pair[0]
    }
}
$BackendPort = Find-AppPort $BackendPort "backend" ($PSBoundParameters.ContainsKey('BackendPort')) @($MainServerPort, $FrontendPort)
$FrontendPort = Find-AppPort $FrontendPort "frontend" ($PSBoundParameters.ContainsKey('FrontendPort')) @($MainServerPort, $BackendPort)

$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) { throw "Python não encontrado no PATH." }
$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $npm) { throw "Node/npm não encontrado no PATH." }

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

Say "Iniciando DeepServer ($MainServerPath)…" Cyan
# O padrão do MainServer (1) serializa busca semântica, léxica e glossário no servidor inteiro, por causa
# do limite de memória do Render. Aqui há memória de sobra: até 6 consultas pesadas ao mesmo tempo, para
# que uma busca semântica (~10 s) não trave as consultas léxicas das outras etapas.
$env:HEAVY_REQUEST_CONCURRENCY = "6"
$p = Start-Process $python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", $MainServerPort `
    -WorkingDirectory $MainServerPath -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logDir "mainserver.log") -RedirectStandardError (Join-Path $logDir "mainserver.err.log")
Register-Service $p "MainServer" $MainServerPort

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
$ok = (Wait-Http "$mainServerUrl/api/health" "MainServer") -and
      (Wait-Http "http://127.0.0.1:$BackendPort/api/health" "Backend") -and
      (Wait-Http $url "Frontend")

if (-not $ok) {
    Stop-OwnedServices
    throw "Algum serviço falhou ao iniciar. Confira os logs em $logDir"
}
if (-not $NoBrowser) { Start-Process $url }
if (-not $Silent) { Write-Host "" }
Say "Cosmovisão rodando em $url" Green
Say "Logs em $logDir  ·  para encerrar: .\DeepResearch.ps1 -Stop  (ou 'Parar DeepResearch.bat')" DarkGray

} catch {
    Show-Failure $_.Exception.Message
    exit 1
} finally {
    if ($ownsMutex) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
