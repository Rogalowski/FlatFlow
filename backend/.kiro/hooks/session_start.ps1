# SessionStart hook: (1) warns when docs/FlatFlow_Specyfikacja.md is not the copy of the current
# .docx, (2) prints the progress of the first unfinished stage in .kiro/specs/etap-*/tasks.md.
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$docx = Join-Path $root 'FlatFlow_Specyfikacja_Final.docx'
$copy = Join-Path $root 'docs\FlatFlow_Specyfikacja.md'

if (Test-Path $docx) {
  $hash = (Get-FileHash $docx -Algorithm SHA256).Hash.ToLower()
  $head = if (Test-Path $copy) { [IO.File]::ReadAllLines($copy)[0] } else { '' }
  if ($head -notmatch "sha256=$hash") {
    'Specification copy is stale or missing: docs/FlatFlow_Specyfikacja.md does not match FlatFlow_Specyfikacja_Final.docx. Run the skill spec-sync before relying on the specification.'
  }
}

foreach ($tasks in Get-ChildItem (Join-Path $root '.kiro\specs') -Filter 'tasks.md' -Recurse -ErrorAction SilentlyContinue | Sort-Object FullName) {
  $lines = [IO.File]::ReadAllLines($tasks.FullName, [Text.Encoding]::UTF8)
  $done = @($lines | Where-Object { $_ -match '^\s*- \[x\]' }).Count
  $open = @($lines | Where-Object { $_ -match '^\s*- \[ \]' })
  if ($open.Count -gt 0) {
    "Stage in progress: $($tasks.Directory.Name) - $done done, $($open.Count) open. Next: $($open[0].Trim())"
    break
  }
}
exit 0
