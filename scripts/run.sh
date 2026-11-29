#!/usr/bin/env bash
set -euo pipefail
repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_dir"
port="${1:-8501}"
[[ "$port" =~ ^[0-9]{1,5}$ ]] && (( 10#$port >= 1024 && 10#$port <= 65535 )) || {
    echo 'Choose a port between 1024 and 65535.' >&2; exit 1;
}
port="$((10#$port))"
[[ -x .venv/bin/python ]] || { echo 'Run bash scripts/setup.sh first.' >&2; exit 1; }
export UV_PYTHON_INSTALL_DIR="$repo_dir/.python"
export UV_CACHE_DIR="$repo_dir/.uv-cache"
if [[ -f .env ]]; then
    if [[ -x .bootstrap/bin/uv ]]; then
        uv_cmd=.bootstrap/bin/uv
    elif command -v uv >/dev/null; then
        uv_cmd=uv
    else
        echo 'Loading .env requires uv. Run bash scripts/setup.sh or install uv.' >&2
        exit 1
    fi
    exec "$uv_cmd" run --no-sync --env-file .env python -m streamlit run app.py --server.port "$port"
else
    exec .venv/bin/python -m streamlit run app.py --server.port "$port"
fi
