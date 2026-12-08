param(
    [switch]$SeedDemo,
    [switch]$Stop,
    [switch]$RestartBackend,
    [string]$PythonPath = (Join-Path $env:USERPROFILE '.conda\envs\FastAPI_env\python.exe')
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$settings = Join-Path $backend '.env.local'
$run = Join-Path $root '.local-run'
$compose = @('--context', 'desktop-linux', 'compose', '-p', 'yd-ai-shop-local', '--env-file', $settings, '-f', (Join-Path $root 'compose.yaml'))
if (!(Test-Path -LiteralPath $settings)) { throw 'Create backend/.env.local as described in README.md first.' }

function Get-OwnedProcess($name) {
    $record = Join-Path $run "$name.pid.json"
    if (!(Test-Path -LiteralPath $record)) { return }
    $saved = Get-Content -LiteralPath $record -Raw | ConvertFrom-Json
    $proc = Get-Process -Id $saved.id -ErrorAction SilentlyContinue
    if ($proc -and ($proc.StartTime.ToUniversalTime().Ticks -eq $saved.started)) { return $proc }
}
function Stop-OwnedApp($name) {
    $proc = Get-OwnedProcess $name
    if ($proc) {
        Stop-Process -Id $proc.Id
        if (!$proc.WaitForExit(15000)) { throw "Could not stop $name (pid $($proc.Id))." }
    }
}
function Start-App($name, $file, $arguments, $dir, $port, $path) {
    $proc = Get-OwnedProcess $name
    if (!$proc) {
        if ($port -and (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue)) {
            throw "Port $port is already in use; no existing processes were stopped."
        }
        $proc = Start-Process -FilePath $file -ArgumentList $arguments -WorkingDirectory $dir -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput (Join-Path $run "$name.out.log") -RedirectStandardError (Join-Path $run "$name.err.log")
        @{id=$proc.Id; started=$proc.StartTime.ToUniversalTime().Ticks} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $run "$name.pid.json")
    }
    if (!$port) {
        Start-Sleep -Seconds 2
        $proc.Refresh()
        if ($proc.HasExited) { throw "$name exited. See $run\$name.err.log" }
        Write-Host "$name running (pid $($proc.Id))"
        return
    }
    $url = "http://127.0.0.1:$port$path"
    $until = (Get-Date).AddSeconds(90)
    do {
        $proc.Refresh()
        if ($proc.HasExited) { throw "$name exited. See $run\$name.err.log" }
        try { if ((Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 2).StatusCode -eq 200) { Write-Host "$name ready: $url"; return } } catch {}
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $until)
    throw "$name did not respond at $url. See $run\$name.err.log"
}
if ($Stop) {
    foreach ($name in 'web','admin','support-ai','support-kb','api') { Stop-OwnedApp $name }
    docker @compose stop milvus postgres
    exit $LASTEXITCODE
}
if (!(Test-Path -LiteralPath $PythonPath)) { throw 'Pass -PythonPath pointing to the project Python environment.' }
$preflight = @"
import os, sys
from dotenv import dotenv_values
c = dotenv_values(sys.argv[1])
if c.get('DB_HOST') != '127.0.0.1' or c.get('DB_NAME') != 'yd_ai_shop_local':
    sys.exit('The local launcher requires DB_HOST=127.0.0.1 and DB_NAME=yd_ai_shop_local.')
for key in ('DB_HOST', 'DB_PORT', 'DB_NAME', 'DB_USER', 'DB_PASSWORD', 'JWT_SECRET'):
    if not c.get(key) or (key in os.environ and os.environ[key] != c[key]):
        sys.exit('Missing or conflicting local setting: ' + key)
enabled = c.get('SUPPORT_ENABLED', '').lower()
if enabled not in ('1', 'true', 'yes', '0', 'false', 'no'):
    sys.exit('Set SUPPORT_ENABLED explicitly in backend/.env.local.')
for key in ('SUPPORT_ENABLED', 'SUPPORT_MILVUS_URI', 'SUPPORT_UPLOAD_DIR'):
    if key in os.environ and os.environ[key] != c.get(key):
        sys.exit('Conflicting local setting: ' + key)
if enabled in ('1', 'true', 'yes'):
    if c.get('SUPPORT_MILVUS_URI') != 'http://127.0.0.1:19530' or not c.get('SUPPORT_UPLOAD_DIR'):
        sys.exit('Set a local SUPPORT_UPLOAD_DIR and SUPPORT_MILVUS_URI=http://127.0.0.1:19530.')
    print('enabled')
"@
$supportMode = $preflight | & $PythonPath - $settings
if ($LASTEXITCODE -ne 0) { throw 'Check backend/.env.local and the current shell environment.' }
$supportEnabled = $supportMode -eq 'enabled'
$node = (Get-Command node.exe).Source
$env:Path = (Join-Path (Split-Path $PythonPath) 'Library\bin') + ';' + $env:Path
$env:PYTHONUTF8 = '1'
$env:PGCONNECT_TIMEOUT = '6'
New-Item -ItemType Directory -Force -Path $run | Out-Null
try { docker --context desktop-linux info --format '{{.ServerVersion}}' *> $null; $dockerReady = $LASTEXITCODE -eq 0 } catch { $dockerReady = $false }
if (!$dockerReady) { docker desktop start --timeout 120; if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop and retry.' } }
docker @compose up -d --wait postgres
if ($LASTEXITCODE -ne 0) { throw 'Local PostgreSQL did not start.' }
$seed = Join-Path $backend 'scripts\seed_local_demo.py'
if ($SeedDemo) { & $PythonPath $seed catalog; if ($LASTEXITCODE -ne 0) { throw 'Catalog initialization failed.' } }
$api = Get-OwnedProcess 'api'
if ($api -and !$RestartBackend) {
    $active = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/support/config' -TimeoutSec 5
    if ($active.enabled -ne [bool]$supportEnabled) { $RestartBackend = $true }
}
if ($RestartBackend -or !$supportEnabled) { foreach ($name in 'support-ai','support-kb') { Stop-OwnedApp $name } }
if ($RestartBackend) { Stop-OwnedApp 'api' }
Start-App 'api' $PythonPath @('-m','uvicorn','main:app','--host','127.0.0.1','--port','8000') $backend 8000 '/support/config'
if ($SeedDemo) {
    & $PythonPath (Join-Path $backend 'scripts\init_assistant.py'); if ($LASTEXITCODE -ne 0) { throw 'Local guide table initialization failed.' }
    & $PythonPath $seed orders; if ($LASTEXITCODE -ne 0) { throw 'Demo order initialization failed.' }
}
Start-App 'web' $node @('node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5174','--strictPort') (Join-Path $root 'frontend-web') 5174 '/'
Start-App 'admin' $node @('node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5173','--strictPort') (Join-Path $root 'frontend-admin') 5173 '/'
if ($supportEnabled) {
    docker @compose up -d --wait --wait-timeout 180 milvus
    if ($LASTEXITCODE -ne 0) { throw 'Shop is running, but local Milvus is unavailable.' }
    & $PythonPath (Join-Path $backend 'scripts\init_support_milvus.py') --create-if-missing
    if ($LASTEXITCODE -ne 0) { throw 'Check the local support collection. No data was reset.' }
    Start-App 'support-kb' $PythonPath @('-m','app.workers.support_kb_worker') $backend 0 ''
    Start-App 'support-ai' $PythonPath @('-m','app.workers.support_ai_worker') $backend 0 ''
}
