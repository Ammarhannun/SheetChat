param([ValidateRange(1024, 65535)][int]$Port = 8765)
$ErrorActionPreference = 'Stop'
$previousPythonPath = $env:PYTHONPATH
$env:PYTHONPATH = Join-Path $PSScriptRoot 'src'
Push-Location $PSScriptRoot
try {
    if (-not (Test-Path '.venv\Scripts\python.exe')) { & .\scripts\setup.ps1 }
    if (-not (Test-Path 'interface\dist\client\index.html')) {
        if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw 'Install Node.js 22 or newer to build the interface.' }
        & npm ci --prefix interface
        if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
        & npm run build --prefix interface
        if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
    }
    & .\.venv\Scripts\python.exe desktop_server.py --port $Port --open-browser
    if ($LASTEXITCODE -ne 0) { throw 'Data Explorer exited with an error.' }
} finally { $env:PYTHONPATH = $previousPythonPath; Pop-Location }
