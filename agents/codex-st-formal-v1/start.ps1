param([Parameter(Mandatory = $true)][string]$Batch)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$batchPath = (Resolve-Path -LiteralPath $Batch).Path
$manifest = Get-Content -LiteralPath (Join-Path $batchPath 'manifest.json') -Raw | ConvertFrom-Json
$controllerPath = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'recovery.py'))
$liveControllers = @(Get-CimInstance Win32_Process | Where-Object {
    $_.Name -like 'python*' -and $_.CommandLine -and
    $_.CommandLine.Contains($controllerPath) -and $_.CommandLine.Contains($batchPath)
})
if ($liveControllers.Count -gt 0) { throw 'The batch controller is already running' }
$pythonPath = (& python -c 'import sys; print(sys.executable)').Trim()
& $pythonPath -B (Join-Path $PSScriptRoot 'recovery.py') --batch $batchPath --prepare
if ($LASTEXITCODE -ne 0) { throw 'Queue preparation failed' }
$arguments = '-B "{0}" --batch "{1}"' -f (Join-Path $PSScriptRoot 'recovery.py'), $batchPath
$process = Start-Process -FilePath $pythonPath -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $batchPath 'worker.stdout.log') -RedirectStandardError (Join-Path $batchPath 'worker.stderr.log')
$launch = @{ batch_id = $manifest.batch_id; pid = $process.Id; launched_at = (Get-Date).ToUniversalTime().ToString('o'); status_path = Join-Path $batchPath 'status.json' }
$launch | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $batchPath 'launch.json') -Encoding utf8
$launch | ConvertTo-Json
