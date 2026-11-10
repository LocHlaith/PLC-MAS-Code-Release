param(
    [string]$BatchId = 'codex-st-intent-v1-codesys-clarification',
    [string]$QualificationRoot = 'evaluation/qualification/codex-st-compile-v1',
    [string]$RunId = 'generation'
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$pythonPath = (& py -3 -c 'import sys; print(sys.executable)').Trim()
$runnerPath = Join-Path $PSScriptRoot 'experiment.py'
$prepared = & $pythonPath -B $runnerPath --prepare --batch-id $BatchId --qualification-root $QualificationRoot --run-id $RunId
if ($LASTEXITCODE -ne 0) { throw 'Batch preparation failed; no worker was started' }
$batchPath = Join-Path $projectRoot $prepared.Trim()
$arguments = '-B "{0}" --batch "{1}"' -f $runnerPath, $batchPath
$process = Start-Process -FilePath $pythonPath -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $batchPath 'stdout.log') -RedirectStandardError (Join-Path $batchPath 'stderr.log')
$launch = @{ batch_id = $BatchId; pid = $process.Id; launched_at = (Get-Date).ToUniversalTime().ToString('o'); status_path = "$batchPath/status.json" }
$launch | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $batchPath 'launch.json') -Encoding utf8
$launch | ConvertTo-Json
