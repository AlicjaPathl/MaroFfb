$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Candidates = @(
    (Join-Path $Root ".venv\Scripts\python.exe")
)

$Py = $Candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Py) { $Py = "python" }

Write-Host "Uruchamianie MaroFFB Studio z: $Py" -ForegroundColor Cyan
& $Py (Join-Path $Root "ffbGui.py") @args

