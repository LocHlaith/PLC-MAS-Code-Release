param(
    [string]$BatchId = 'codex-st-compile-v1-tia-specification-visibility',
    [string]$QualificationRoot = 'evaluation/qualification/codex-st-compile-v1/tia-portal',
    [Parameter(Mandatory=$true)][string]$Bridge,
    [Parameter(Mandatory=$true)][string]$CredentialsFile
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
$pythonPath = (& py -3 -c 'import sys; print(sys.executable)').Trim()
$runnerPath = Join-Path $PSScriptRoot 'experiment.py'
& $pythonPath -S -B $runnerPath --check-idle
if ($LASTEXITCODE -ne 0) { throw 'Another TIA batch is active; no output or worker was created' }
$arguments = @('-S', '-B', $runnerPath, '--prepare', '--batch-id', $BatchId,
    '--qualification-root', $QualificationRoot, '--bridge', $Bridge,
    '--credentials-file', $CredentialsFile)
$prepared = & $pythonPath @arguments
if ($LASTEXITCODE -ne 0) { throw 'TIA batch preparation failed; no worker was started' }
$batchPath = Join-Path $projectRoot $prepared.Trim()
$workerArguments = '-S -B "{0}" --batch "{1}"' -f $runnerPath, $batchPath
$process = Start-Process -FilePath $pythonPath -ArgumentList $workerArguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $batchPath 'stdout.log') -RedirectStandardError (Join-Path $batchPath 'stderr.log')
$launch = @{ batch_id = $BatchId; pid = $process.Id; launched_at = (Get-Date).ToUniversalTime().ToString('o'); status_path = "$batchPath/status.json" }
$launch | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $batchPath 'launch.json') -Encoding utf8
$launch | ConvertTo-Json
