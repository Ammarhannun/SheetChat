#!/usr/bin/env bash
# Explicit, one-time local runtime/model download. Normal launches never download.
set -euo pipefail
runtime_dir="$HOME/.local/share/sheetchat/ollama"
binary="$(command -v ollama || true)"
if [[ -z "$binary" && -x "$runtime_dir/ollama" ]]; then binary="$runtime_dir/ollama"; fi
if [[ -z "$binary" && -x /Applications/Ollama.app/Contents/Resources/ollama ]]; then
    binary=/Applications/Ollama.app/Contents/Resources/ollama
fi
if [[ -z "$binary" ]]; then
    if [[ "$(uname -s)" != Darwin ]]; then
        echo 'Install Ollama from https://ollama.com/download, then run this script again.' >&2
        exit 1
    fi
    mkdir -p "$runtime_dir"
    curl -fL --retry 2 https://github.com/ollama/ollama/releases/download/v0.40.16/ollama-darwin.tgz -o "$runtime_dir/runtime.tgz"
    tar -xzf "$runtime_dir/runtime.tgz" -C "$runtime_dir"
    rm "$runtime_dir/runtime.tgz"
    binary="$runtime_dir/ollama"
fi
export OLLAMA_HOST=127.0.0.1:11434
export OLLAMA_NO_CLOUD=1
mkdir -p "$runtime_dir"
if ! curl --noproxy '*' -fsS "$OLLAMA_HOST/api/tags" >/dev/null; then
    nohup "$binary" serve >"$runtime_dir/server.log" 2>&1 </dev/null &
    for attempt in {1..30}; do
        if curl --noproxy '*' -fsS "$OLLAMA_HOST/api/tags" >/dev/null 2>&1; then break; fi
        sleep 0.2
    done
fi
"$binary" pull qwen2.5:3b
echo 'Local model installed. Open SheetChat; it connects automatically.'
