param(
    [Parameter(Mandatory = $true)][string]$Batch,
    [ValidateRange(1, 10)][int]$Workers = 8,
    [ValidateRange(1, 2)][int]$CompilerWorkers = 2,
    [switch]$Continue,
    [int]$AdoptPid = 0
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$batchPath = (Resolve-Path -LiteralPath $Batch).Path
$manifest = Get-Content -LiteralPath (Join-Path $batchPath 'manifest.json') -Raw | ConvertFrom-Json
$pythonPath = (& py -3 -c 'import sys; print(sys.executable)').Trim()
$runnerPath = Join-Path $PSScriptRoot 'parallel.py'
$arguments = '-B "{0}" --batch "{1}" --workers {2} --compiler-workers {3}' -f $runnerPath, $batchPath, $Workers, $CompilerWorkers
if ($Continue) { $arguments += ' --continue' }
if ($AdoptPid) { $arguments += ' --adopt-pid ' + $AdoptPid }
$logName = 'worker-' + (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssfffZ')
$process = Start-Process -FilePath $pythonPath -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $batchPath ($logName + '.stdout.log')) -RedirectStandardError (Join-Path $batchPath ($logName + '.stderr.log'))
$launch = @{ batch_id = $manifest.batch_id; pid = $process.Id; launched_at = (Get-Date).ToUniversalTime().ToString('o'); status_path = Join-Path $batchPath 'status.json' }
$launch | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $batchPath 'launch.json') -Encoding utf8
$launch | ConvertTo-Json
