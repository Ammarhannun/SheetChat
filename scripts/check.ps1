$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Push-Location $projectRoot
try {
    if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
        throw 'Run .\scripts\setup.ps1 first.'
    }
    & .\.venv\Scripts\ruff.exe check app.py desktop_server.py src tests evals scripts
    if ($LASTEXITCODE -ne 0) { throw 'Lint checks failed.' }
    & .\.venv\Scripts\ruff.exe format --check app.py desktop_server.py src tests evals scripts
    if ($LASTEXITCODE -ne 0) { throw 'Formatting checks failed.' }
    New-Item -ItemType Directory -Path '.tmp' -Force | Out-Null
    $testDirectory = Join-Path '.tmp' ('t-' + [guid]::NewGuid().ToString('N').Substring(0,8))
    & .\.venv\Scripts\python.exe -m pytest --basetemp=$testDirectory
    if ($LASTEXITCODE -ne 0) { throw 'Tests failed.' }
    & .\.venv\Scripts\python.exe evals\run.py --planner demo --suite smoke
    if ($LASTEXITCODE -ne 0) { throw 'Demo evaluation failed.' }
    if (Test-Path -LiteralPath '.local-data\datasets\beijing-september-2016.csv') {
        & .\.venv\Scripts\python.exe scripts\check_air_quality_reference.py --dataset .local-data\datasets\beijing-september-2016.csv
        if ($LASTEXITCODE -ne 0) { throw 'Public-data references failed.' }
        & .\.venv\Scripts\python.exe scripts\check_research_workflow.py
        if ($LASTEXITCODE -ne 0) { throw 'Research workflow failed.' }
    } else {
        Write-Host 'SKIPPED: optional public-data references and research workflow (dataset absent).'
    }
} finally {
    Pop-Location
}
