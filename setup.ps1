# One-command setup for Windows PowerShell.  Usage: .\setup.ps1 [--skip-ingest] [--model qwen2.5:3b]
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = if ($env:PYTHON) { $env:PYTHON } else { "python" }
& $py -c "import sys; assert sys.version_info >= (3, 11), 'Python 3.11+ required'"
if (-not (Test-Path .venv)) { & $py -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install -q --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -q -r requirements.txt
& .\.venv\Scripts\python.exe -m ayurvaidya.bootstrap @args
Write-Host "Activate later with:  .\.venv\Scripts\Activate.ps1"
