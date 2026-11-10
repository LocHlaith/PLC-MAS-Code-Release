param(
    [Parameter(Mandatory=$true)][string]$BatchId,
    [Parameter(Mandatory=$true)][string]$CompilerQualification,
    [Parameter(Mandatory=$true)][string]$FunctionalQualification,
    [ValidateSet('codesys', 'tia-portal')][string]$Platform = 'codesys',
    [string]$Bridge,
    [string]$CredentialsFile
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = (& py -3 -c 'import sys; print(sys.executable)').Trim()
$runnerPath = Join-Path $PSScriptRoot 'batch.py'
$prepareArguments = @('-B', $runnerPath, '--prepare', '--batch-id', $BatchId,
    '--compiler-qualification', $CompilerQualification, '--functional-qualification', $FunctionalQualification,
    '--platform', $Platform)
if ($Bridge) { $prepareArguments += @('--bridge', $Bridge) }
if ($CredentialsFile) { $prepareArguments += @('--credentials-file', $CredentialsFile) }
$prepared = & $pythonPath @prepareArguments
if ($LASTEXITCODE -ne 0) { throw 'Batch preparation failed; no worker was started' }
$batchPath = Join-Path $projectRoot $prepared.Trim()
$arguments = '-B "{0}" --batch "{1}"' -f $runnerPath, $batchPath
$process = Start-Process -FilePath $pythonPath -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $batchPath 'stdout.log') -RedirectStandardError (Join-Path $batchPath 'stderr.log')
$launch = @{ batch_id = $BatchId; pid = $process.Id; launched_at = (Get-Date).ToUniversalTime().ToString('o'); status_path = "$batchPath/status.json" }
$launch | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $batchPath 'launch.json') -Encoding utf8
$launch | ConvertTo-Json
