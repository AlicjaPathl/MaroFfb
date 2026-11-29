$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Candidates = @(
    (Join-Path $Root ".venv\Scripts\python.exe"),
    (Join-Path (Split-Path -Parent $Root) ".venv\Scripts\python.exe")
)

$Py = $Candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Py) { $Py = "python" }

Write-Host "Uruchamianie MaroFFB Studio z: $Py" -ForegroundColor Cyan
& $Py (Join-Path $Root "ffbGui.py") @args

