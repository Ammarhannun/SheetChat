#!/usr/bin/env bash
set -euo pipefail
repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_dir"
command -v python3 >/dev/null || { echo 'Install Python 3 and python3-venv first.' >&2; exit 1; }
if [[ ! -x .bootstrap/bin/uv ]]; then
    python3 -m venv .bootstrap || { echo 'Ubuntu may need: sudo apt install python3-venv' >&2; exit 1; }
fi
.bootstrap/bin/python -m pip install --disable-pip-version-check 'uv==0.13.5'
export UV_PYTHON_INSTALL_DIR="$repo_dir/.python"
export UV_CACHE_DIR="$repo_dir/.uv-cache"
.bootstrap/bin/uv python install --no-bin --no-registry 3.13
.bootstrap/bin/uv sync --locked --all-extras --python 3.13
printf '\nReady. Start with: bash scripts/run.sh\n'
