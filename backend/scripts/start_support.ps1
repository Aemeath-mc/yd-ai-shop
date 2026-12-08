param([string]$PythonPath = (Join-Path $env:USERPROFILE '.conda\envs\FastAPI_env\python.exe'))
$backendRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$supportLogs = Join-Path $backendRoot '..\data\customer-service\logs'
New-Item -ItemType Directory -Path $supportLogs -Force | Out-Null
foreach ($workerName in @('support_kb_worker', 'support_ai_worker')) {
    $moduleName = "app.workers.$workerName"
    $runningWorker = Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -like "*-m $moduleName*" }
    if (-not $runningWorker) {
        Start-Process -FilePath $PythonPath -ArgumentList @('-m', $moduleName) -WorkingDirectory $backendRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $supportLogs "$workerName.out.log") -RedirectStandardError (Join-Path $supportLogs "$workerName.err.log")
    }
}
Write-Output '客服知识和对话 Worker 已启动，已有进程不会重复启动。'
