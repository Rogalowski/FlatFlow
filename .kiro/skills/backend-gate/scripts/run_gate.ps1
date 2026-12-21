# FlatFlow gate: ruff check, ruff format --check, mypy, pytest (backend), pnpm check + pnpm build
# (frontend: vue-tsc, eslint, vitest, api:check, vite build) and e2e (Playwright on that build,
# pytest -m e2e) - with the real exit code.
# Usage (from the repo root):
#   run_gate.ps1                                   all six steps
#   run_gate.ps1 -Steps pytest -PytestArgs apps/accounts
#   run_gate.ps1 -Steps ruff,format,mypy
#   run_gate.ps1 -Steps frontend,e2e               the frontend and the browser test
#   run_gate.ps1 -Sqlite                           interim run on SQLite (no local PostgreSQL)
# Full log (UTF-8): %TEMP%\flatflow-gate.log. Exits with the first failing step's code (0 = green).
# (powershell -File passes "a,b" as one string, so both lists are plain strings split here.)
param(
  [string]$Steps = 'ruff,format,mypy,pytest,frontend,e2e',
  [string]$PytestArgs = '',
  [switch]$Sqlite
)

$stepList = @($Steps -split '[,\s]+' | Where-Object { $_ })
foreach ($step in $stepList) {
  if ($step -notin 'ruff', 'format', 'mypy', 'pytest', 'frontend', 'e2e') { "Unknown step: $step"; exit 2 }
}
$pytestList = @($PytestArgs -split '\s+' | Where-Object { $_ })
foreach ($arg in $pytestList) {
  if ($arg -notmatch '^[A-Za-z0-9_./:\[\]=-]+$') { "Not a pytest argument: $arg"; exit 2 }
}
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
$backend = Join-Path $root 'backend'
$log = Join-Path $env:TEMP 'flatflow-gate.log'
$env:PYTHONUTF8 = '1'
# Test profile (config/test_profile.py) for every step, so mypy's Django plugin does not need .env
$env:FLATFLOW_TEST_PROFILE = '1'
if ($Sqlite) { $env:DATABASE_URL = 'sqlite:///' + (Join-Path $env:TEMP 'flatflow-gate.sqlite3').Replace('\', '/') }
[IO.File]::WriteAllText($log, '')

# step = (directory, command line for cmd)
$commands = [ordered]@{
  ruff     = @($backend, '.venv\Scripts\python.exe -m ruff check .')
  format   = @($backend, '.venv\Scripts\python.exe -m ruff format --check .')
  mypy     = @($backend, '.venv\Scripts\python.exe -m mypy .')
  pytest   = @($backend, ('.venv\Scripts\python.exe -m pytest -q ' + ($pytestList -join ' ')).Trim())
  frontend = @((Join-Path $root 'frontend'), 'pnpm check && pnpm build')
  # After frontend: it tests that build (frontend/dist); the browser: python -m playwright install chromium
  e2e      = @($backend, '.venv\Scripts\python.exe -m pytest -q -m e2e e2e')
}
$failed = 0
foreach ($step in $commands.Keys) {
  if ($stepList -notcontains $step) { continue }
  $dir, $command = $commands[$step]
  $stepLog = Join-Path $env:TEMP "flatflow-gate-$step.log"
  # cmd keeps the native exit code and the UTF-8 bytes, without PowerShell 5.1 turning
  # stderr lines into error records
  Push-Location $dir
  try {
    cmd /c "($command) > `"$stepLog`" 2>&1"
    $code = $LASTEXITCODE
  } finally {
    Pop-Location
  }
  $out = [IO.File]::ReadAllText($stepLog)
  [IO.File]::AppendAllText($log, "===== $step (exit $code) =====`r`n$out`r`n")
  # Without the terminal colour codes of vitest / vite
  $lines = ($out -replace '\x1b\[[0-9;]*m', '') -split "`r?`n" | Where-Object { $_.Trim() }
  $tail = if ($code -ne 0) { $lines | Select-Object -Last 25 }
          elseif ($step -eq 'frontend') { $lines | Where-Object { $_ -match 'Tests\s+\d|built in' } }
          else { $lines | Select-Object -Last 1 }
  "== $step : exit $code"
  $tail | ForEach-Object { "   $($_.Trim())" }
  if ($code -ne 0 -and $failed -eq 0) { $failed = $code }
}
$db = if ($Sqlite) { 'SQLite (interim)' } elseif ($env:DATABASE_URL) { 'DATABASE_URL from the environment' } else { 'DATABASE_URL from backend/.env' }
"gate exit $failed | db: $db | full log: $log"
exit $failed
