param([ValidateRange(1024, 65535)][int]$Port = 8501)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Push-Location $projectRoot
try {
    if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
        throw 'Run .\scripts\setup.ps1 first.'
    }
    if (Test-Path -LiteralPath '.env') {
        if (Test-Path -LiteralPath '.bootstrap\Scripts\uv.exe') {
            $uvCommand = '.\.bootstrap\Scripts\uv.exe'
        } elseif (Get-Command uv -ErrorAction SilentlyContinue) {
            $uvCommand = 'uv'
        } else {
            throw 'Loading .env requires uv. Run .\scripts\setup.ps1 or install uv.'
        }
        & $uvCommand run --no-sync --env-file .env python -m streamlit run app.py --server.port $Port
    } else {
        & .\.venv\Scripts\python.exe -m streamlit run app.py --server.port $Port
    }
    if ($LASTEXITCODE -ne 0) { throw 'The application exited with an error.' }
} finally {
    Pop-Location
}
