# -Cloud is retained for older instructions; both setups install all extras.
param([switch]$Cloud)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$previousPythonDir = $env:UV_PYTHON_INSTALL_DIR
$previousCacheDir = $env:UV_CACHE_DIR
Push-Location $projectRoot
try {
    if (-not (Test-Path -LiteralPath '.bootstrap\Scripts\uv.exe')) {
        python -m venv .bootstrap
        if ($LASTEXITCODE -ne 0) { throw 'Install Python 3 with venv support first.' }
    }
    & .\.bootstrap\Scripts\python.exe -m pip install --disable-pip-version-check 'uv==0.13.5'
    if ($LASTEXITCODE -ne 0) { throw 'Could not install uv.' }
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $projectRoot '.python'
    $env:UV_CACHE_DIR = Join-Path $projectRoot '.uv-cache'
    & .\.bootstrap\Scripts\uv.exe --system-certs python install --no-bin --no-registry 3.13
    if ($LASTEXITCODE -ne 0) { throw 'Could not install Python 3.13.' }
    & .\.bootstrap\Scripts\uv.exe --system-certs sync --locked --all-extras --python 3.13
    if ($LASTEXITCODE -ne 0) { throw 'Dependency setup failed.' }
    Write-Host 'Ready. Start the app with .\scripts\run.ps1'
} finally {
    $env:UV_PYTHON_INSTALL_DIR = $previousPythonDir
    $env:UV_CACHE_DIR = $previousCacheDir
    Pop-Location
}
