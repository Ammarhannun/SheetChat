#!/usr/bin/env bash
set -euo pipefail
repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_dir"
export PYTHONPATH="$repo_dir/src${PYTHONPATH:+:$PYTHONPATH}"
[[ -x .venv/bin/python ]] || { echo 'Run bash scripts/setup.sh first.' >&2; exit 1; }
.venv/bin/ruff check app.py desktop_server.py local_rules.py session_workspace.py src tests evals scripts
.venv/bin/ruff format --check app.py desktop_server.py local_rules.py session_workspace.py src tests evals scripts
mkdir -p .tmp
.venv/bin/python -m pytest
.venv/bin/python evals/run.py --planner demo --suite smoke
if [[ -f .local-data/datasets/beijing-september-2016.csv ]]; then
    .venv/bin/python scripts/check_air_quality_reference.py --dataset .local-data/datasets/beijing-september-2016.csv
    .venv/bin/python scripts/check_research_workflow.py
else
    echo "SKIPPED: optional public-data references and research workflow (dataset absent)."
fi
