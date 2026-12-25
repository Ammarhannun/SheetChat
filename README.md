# SheetChat

[Project walkthrough and demo video](https://ammarhannun.github.io/projects/sheetchat.html#demo) · [Portfolio](https://ammarhannun.github.io/)

A local CSV analysis application with a React interface, multi-file sessions and conversational exploration using Qwen 2.5 through Ollama.

## Features

- Overview statistics, missing-value summaries, group comparisons and date trends.
- Simple and Advanced exploration with interactive charts and filters.
- Saved sessions containing multiple CSVs and one shared conversation.
- AI-proposed calculation plans checked against a structured schema, reviewed by the user, then executed by pandas. Generated code is never executed.
- Saved results, CSV exports, source details and verified replay.

## Run locally

Requirements: Python 3.13, Node.js 22.12 or newer, and Ollama for local AI. Internet is needed for initial dependency and model downloads.

```bash
bash scripts/run-desktop.sh
```

The launcher sets up the Python environment and builds the interface when needed, then opens http://127.0.0.1:8765. For AI chat, install Ollama and run `ollama pull qwen2.5:3b`, or use `bash scripts/setup-local-model.sh` on macOS.

See [local interface documentation](LOCAL_INTERFACE.md) for architecture, limits and detailed setup. CSV inputs are limited to 5 MiB, 50,000 rows and 100 columns. Calculations support totals, averages and row counts; this is not a general-purpose forecasting tool. Local storage is not encrypted.

## Development and checks

```bash
bash scripts/check.sh
cd interface
npm ci
npm run build
npm run test:sites
```

## Contributions and provenance

This is a portfolio snapshot of a collaborative COMP3110 G21 project. Ammar Hannun contributed to the analysis pipeline and built the React interface, session experience, local AI integration and automatic Overview features. Team ownership is recorded in [TEAM_TASKS](docs/TEAM_TASKS.md). The [original README](README-original.md) is retained for historical context; some instructions there describe the earlier Streamlit interface.

Only source code, tests and synthetic examples are included. Personal uploads, saved conversations, credentials, model weights and original Git history are excluded.
