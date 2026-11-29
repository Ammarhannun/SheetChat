#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"
export PYTHONPATH="$project_dir/src${PYTHONPATH:+:$PYTHONPATH}"
port="${1:-8765}"
[[ "$port" =~ ^[0-9]{1,5}$ ]] && ((10#$port >= 1024 && 10#$port <= 65535)) || {
    echo 'Choose a port between 1024 and 65535.' >&2; exit 1;
}
if [[ ! -x .venv/bin/python ]]; then
    bash scripts/setup.sh
fi
if [[ ! -f interface/dist/client/index.html ]]; then
    command -v npm >/dev/null || { echo 'Install Node.js 22 or newer to build the interface.' >&2; exit 1; }
    npm ci --prefix interface
    npm run build --prefix interface
fi
exec .venv/bin/python desktop_server.py --port "$((10#$port))" --open-browser
