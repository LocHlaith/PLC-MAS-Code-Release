param(
    [string]$RunId = 'agent-repeat-02',
    [string]$Tasks = '',
    [string]$Config = 'evaluation/config.codesys.deepseek-v4-pro.json'
)
$ErrorActionPreference = 'Stop'
if ($RunId -notmatch '^[A-Za-z0-9_-]+$') { throw 'Use letters, digits, underscores, or hyphens for RunId' }
$projectRoot = Split-Path -Parent $PSScriptRoot
$settings = Get-Content -LiteralPath (Join-Path $projectRoot $Config) -Raw | ConvertFrom-Json
$platform = if ($settings.platform -eq 'tia') { 'tia-portal' } else { 'codesys' }
$resultsDirectory = if ($settings.results_directory) { $settings.results_directory } else { 'evaluation/results/codex-0.166.0-deepseek-v4-pro' }
$conditionRoot = Join-Path (Join-Path $projectRoot $resultsDirectory) $platform
$runPath = Join-Path $conditionRoot $RunId
$launchDirectory = Join-Path $conditionRoot "$RunId-launch"
if ((Test-Path -LiteralPath $runPath) -or (Test-Path -LiteralPath $launchDirectory)) { throw 'Choose an unused RunId' }
$pythonPath = (& py -3 -c 'import sys; print(sys.executable)').Trim()
$runnerPath = Join-Path $PSScriptRoot 'run.py'
& $pythonPath $runnerPath --config $Config --preflight
if ($LASTEXITCODE -ne 0) { throw 'Evaluation preflight failed; no background process was started' }
New-Item -ItemType Directory -Path $launchDirectory -Force | Out-Null
$arguments = @('"' + $runnerPath + '"', '--run-id', $RunId, '--config', '"' + $Config + '"')
if ($Tasks) { $arguments += @('--tasks', $Tasks) }
$process = Start-Process -FilePath $pythonPath -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $launchDirectory 'stdout.log') -RedirectStandardError (Join-Path $launchDirectory 'stderr.log')
$launch = @{ run_id = $RunId; config = $Config; pid = $process.Id; launched_at = (Get-Date).ToUniversalTime().ToString('o'); status_path = "$runPath/status.json" }
$launch | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $launchDirectory 'launch.json') -Encoding utf8
$launch | ConvertTo-Json
