# Prepares the environment and opens the compiler GUI on Windows.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
Write-Host "[INFO] Project detected at: $Root"
Write-Host "[INFO] Operating system detected: Windows"

$Py = $null
foreach ($candidate in @("py -3", "python", "python3")) {
    $parts = $candidate.Split(" ")
    $exe = $parts[0]
    $extra = @($parts | Select-Object -Skip 1)
    if (Get-Command $exe -ErrorAction SilentlyContinue) {
        & $exe @extra -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) { $Py = $candidate; break }
    }
}
if (-not $Py) {
    Write-Host "[ERROR] Python 3.10 or later was not found."
    Write-Host "        Install it with: winget install -e --id Python.Python.3.12"
    Write-Host "        (if winget asks for permissions, open PowerShell as administrator)"
    exit 1
}
$parts = $Py.Split(" ")
$exe = $parts[0]
$extra = @($parts | Select-Object -Skip 1)
Write-Host "[OK] Python detected: $(& $exe @extra --version)"

if (Get-Command dot -ErrorAction SilentlyContinue) {
    Write-Host "[OK] Graphviz detected: $(dot -V 2>&1)"
} else {
    Write-Host "[WARN] Graphviz not found (optional). Install it with: winget install -e --id Graphviz.Graphviz"
}

if (Test-Path ".venv") {
    Write-Host "[OK] Virtual environment .venv already exists."
} else {
    & $exe @extra -m venv .venv
    if ($LASTEXITCODE -eq 0) { Write-Host "[OK] Virtual environment .venv created." }
}
$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (Test-Path $VenvPy) { $exe = $VenvPy; $extra = @() }

Write-Host "[INFO] Installing Python dependencies..."
& $exe @extra -m pip install -q -r requirements.txt 2>$null | Out-Null
Write-Host "[INFO] Running environment checker..."
& $exe @extra tools\check_environment.py
if ($LASTEXITCODE -ne 0) { exit 1 }
Write-Host "[OK] Environment ready. Launching the compiler..."
& $exe @extra gui.py
