> **New local interface:** open **Start Data Explorer.command** or see [LOCAL_INTERFACE.md](LOCAL_INTERFACE.md). The original Streamlit application is preserved below.

# COMP3110 · AI-Assisted Data Explorer

A local Streamlit research workspace: CSV → proposed method → editable review → explicit confirmation → chart/table → saved evidence → comparison and verified replay.

The shared repository is **G21** on UNSW GitLab. The integration branch is `feat/data-explorer-integration`; `main` is the review target. Work from your own clone at any suitable path. Python environments must be recreated on each machine and after relocating a checkout.

[System guide](docs/SYSTEM_GUIDE.md) · [Architecture](docs/ARCHITECTURE.md) · [Team tasks](docs/TEAM_TASKS.md) · [Task register](docs/PROJECT_TASKS.md) · [Completion gates](docs/COMPLETION_GATES.md) · [Repository onboarding](docs/REPOSITORY_HANDOFF.md)

## Install and run

For a new checkout with G21 repository access:

```sh
git clone --branch feat/data-explorer-integration git@gitlab.cse.unsw.edu.au:coursework/comp3110/26t3/students/groups/G21.git
cd G21
```

For an existing checkout, inspect `git status --short --branch` before switching branches. Preserve existing work. No particular username, home directory or WSL installation is required by the application.

**Linux, Ubuntu WSL or macOS:** install Git and Python 3 with venv support, then run from the repository root:

```bash
bash scripts/setup.sh
bash scripts/check.sh
bash scripts/run.sh 8502
```

**Windows PowerShell:** install Git and Python 3 (available as `python`), then run:

```powershell
.\scripts\setup.ps1
.\scripts\check.ps1
.\scripts\run.ps1 -Port 8502
```

If Windows blocks a script, follow your machine's script policy or use the uv commands below; no machine-wide policy change is needed. Setup downloads project-local uv 0.13.5, Python 3.13 and the dependencies pinned in `uv.lock`, including the optional OpenAI client. Installation needs internet access. Routine tests and the synthetic demo run offline.

**With uv 0.13.5 already installed**, the equivalent portable setup is:

```sh
uv sync --locked --all-extras --python 3.13
uv run --no-sync pytest
uv run --no-sync python evals/run.py --planner demo --suite smoke
uv run --no-sync streamlit run app.py --server.port 8502
```

Open **http://localhost:8502**. Choose an unused port (1024–65535); the default is 8501. Stop your own foreground server with Ctrl+C. The app binds to loopback. The synthetic example works immediately; public data and credentials are optional and are not included in a clone.

The cleanup verification and sharing review are recorded in [repository review](docs/REPOSITORY_REVIEW_2026-10-29.md). Earlier implementation evidence remains in [research workspace verification](docs/VERIFICATION_RESEARCH_WORKSPACE_2026-10-27.md).

## The research workflow

1. Upload a UTF-8 CSV in the sidebar. The prepared public example is `.local-data/datasets/beijing-september-2016.csv`; a **Prepared public dataset** shortcut is also available when that file exists.
2. Enter a question and choose a provider under **Planner & advanced configuration**, or use **Choose settings**. **Dataset-aware starting questions** offer explicit local templates using actual column names and date bounds.
3. Review the statistic, measurement, grouping, chart and up to ten AND-combined filters. Text filters support equality; numbers and ISO dates also support lower and exclusive upper bounds.
4. Click **Prepare preview** (or **Update preview** after editing a provider proposal), then **Confirm and run**. Every relevant edit invalidates confirmation. Previewing, editing, opening and comparing never save a run.
5. Inspect the chart, full result table, recorded row counts and source → filters → calculation → result history. Download the CSV, readable recipe or complete bundle.
6. Select a saved analysis and **Duplicate & edit**. Correct its settings, prepare a new preview and confirm a new run. The earlier run remains unchanged. **Open result** shows saved output without execution.
7. Select **Compare analyses**, choose A and B and inspect changed settings, both saved results and compatible B − A differences.
8. **Replay saved analysis** uses the recorded source and plan, bypasses all planners, and verifies reproduced result bytes before saving a new replay record.

### Public-data demonstration

The prepared UCI subset contains 1,440 hourly observations from Aotizhongxin and Changping, with 47 missing PM2.5 readings. The preparation manifest documents µg/m³ and attribution; the generic saved-run schema does not contain a separate units field.

Use the first-week template (1 September inclusive to 8 September exclusive), then duplicate it and change both dates to 24 September inclusive and 1 October exclusive. Both selections contain 336 rows.

| Station | First-week mean | Final-week mean | First/final valid readings |
| --- | ---: | ---: | ---: |
| Aotizhongxin | 28.5436241610738 | 78.4181818181818 | 149 / 165 |
| Changping | 27.9530201342282 | 61.3292682926829 | 149 / 164 |

Each station has 168 matching rows in each window. Missing measurements are excluded from means. These are calculation references and observed application results, not evidence of AI interpretation accuracy. [Dataset preparation and licence](docs/DATA_PREPARATION.md).

## Comparison rules

Direct comparison requires identical source-byte hashes. Numeric differences additionally require the same statistic, measurement column and grouping. This preserves the same source-column unit semantics without inventing a unit label. Row-count differences are in rows.

Different measures/statistics/groupings can be inspected side by side, but do not get numeric differences. Changed filters and chart choice are shown explicitly. Compatible charts share a vertical scale. Groups present in only one run and all-missing results remain blank in the difference table, never zero-filled. Percentages are not inferred. Numeric overflow disables differences with an explanation.

## Real-model route

The fixed **Demo examples** provider is labelled as fixed output, not AI. The local templates and manual editor also make no inference call.

The existing OpenAI adapter remains available through the provider registry. Setup installs its optional client. Configure your own credentials privately before selecting it. Offline tests use fake clients; live access and model quality still require evaluation.

To configure privately:

```bash
cp -n .env.example .env
# Edit .env locally; never paste credentials into chat or commit them.
# Set OPENAI_API_KEY and choose DATA_EXPLORER_MODEL.
bash scripts/run.sh 8502
```

On Windows, use `Copy-Item .env.example .env` only when `.env` does not already exist, then restart with `.\scripts\run.ps1 -Port 8502`. Restart your app after configuration; do not start a second process on an occupied port. The default model identifier is `gpt-5.6-terra`, which supports Responses and structured outputs in the [official model documentation](https://developers.openai.com/api/docs/models/gpt-5.6-terra). Account access and live behavior remain unverified. There is no silent fallback on failure.

Only the question, dataset hash, column names, inferred types, missing counts and row count go to the model; the filename and raw CSV rows are excluded. Questions and column names may still be sensitive. The adapter has a 30-second timeout and no automatic retries. A provider is called only when explicitly preparing a question preview; editing and revalidating its returned plan does not call it again.

The current synthetic model evaluation command, after configuration, makes up to ten billed calls:

```bash
.bootstrap/bin/uv run --no-sync --env-file .env python evals/run.py --planner openai --suite full
```

Teammate A owns live evaluation, additional providers and extending the runner to the real-data labels. [Evaluation instructions](evals/README.md).

### Course gateway planner

Select **Course gateway** in the planner selector to use the same Chat Completions
connection as the tech exercises. Start it from a terminal with your private setup:

```bash
source ~/setup3110.sh
export COMP3110_MODEL_NAME=scx-gpt-oss-120b
bash scripts/run.sh 8502
```

Alternatively, set `COMP3110_MODEL_BASE_URL`, `COMP3110_API_KEY` and
`COMP3110_MODEL_NAME` in the ignored local `.env`. Never commit the setup script or
credentials. The optional cloud dependency is required for both hosted planners.
The gateway must still grant access to the selected model.

The adapter requests JSON through Chat Completions and validates it against the
existing planning schema; malformed or truncated output fails without execution
or fallback. Only metadata and the question are sent, with a 30-second timeout and
no automatic retries. Review and confirmation still precede execution.
Offline tests use fake responses and do not establish live model quality.
For an explicitly requested live evaluation, the existing runner also accepts
`--planner course_gateway` (uses course quota).

## Checks and evidence

```bash
bash scripts/check.sh
```

The previous source-repository Ubuntu verification passed Ruff, formatting, **99 offline tests**, **4/4 deterministic demo cases**, **15/15 public-data calculation references**, and the independent first/final-week workflow. [G21 migration verification](docs/G21_MIGRATION.md) records the new environment's checks separately; ignored public data is not included in the Git import. Normal checks never call a paid model.

The real browser workflow was also exercised. Screenshots and observed limitations are recorded in [verification](docs/VERIFICATION_RESEARCH_WORKSPACE_2026-10-27.md). Tests alone are not presented as visual evidence.

## Module boundaries

| Area | Responsibility |
| --- | --- |
| `contracts.py` | Shared typed contracts; persisted plan/manifest remain v1 |
| `planners/` | Propose supported plans; no execution or storage |
| `ui/` | Workspace, editor state, templates, chart presentation, history navigation |
| `engine.py` | Validation, predefined execution, setting differences, saved-output comparison |
| `service.py` | Prepare, confirm, verified reopen, compare and replay |
| `storage.py` | Atomic immutable run bundles, verified reads and exports |
| `provenance.py` | Readable recipe and visual steps derived from recorded artifacts |
| `workspace.py` | Local or isolated browser-session storage roots |
| `preparation.py` | Explicit public-data preparation |
| `tests/`, `scripts/`, `evals/` | Offline checks, independent references and deliberate model evaluations |

See [teammate briefs](docs/TEAM_TASKS.md) for independently actionable work.

## Storage, compatibility and limits

Each confirmed run contains `source.csv`, `profile.json`, `plan.json`, `result.csv` and `manifest.json`. ZIP export adds derived `recipe.txt`. Earlier v1 runs remain readable, comparable, exportable and replayable without migration. Settings and processing-step view contracts are additive and are not new persisted fields.

Source data, credentials, local runs, environments, downloaded bundles and evaluation results stay out of Git. Screenshots in this repository show only the prepared public dataset. Hashes detect changes relative to a manifest; they do not authenticate the manifest.

- One UTF-8 comma-separated table, at most 5 MiB, 50,000 rows and 100 columns.
- Mean, sum and row count; optional grouping; equality and range filters. No generated-code execution, joins, forecasting or open-ended conversation.
- Floating-point arithmetic; no exact-decimal accounting claim. Blank fields are missing; literal NA/null text and zero-prefixed IDs are preserved.
- Missing filtered values do not match. Missing grouping keys form retained groups. Mean/sum exclude missing measurements; all-missing groups remain blank. Empty selections produce empty results.
- Charts show at most 50 groups; tables and exports contain all results.
- No per-filter intermediate counts or separate unit metadata in v1. History says what is actually recorded.
- Local trusted storage is the default. `DATA_EXPLORER_STORAGE_MODE=session` separates browser-session histories; it is not authentication, durable remote storage or a cleanup policy.
- `DATA_EXPLORER_DATA_DIR` chooses the storage base. [Deployment considerations](docs/DEPLOYMENT.md) describe future hosting requirements; this task did not deploy.
- Live model accuracy, local-model benchmarking and participant usability observations remain pending.

The shell and PowerShell scripts provide the same setup and offline checks. See the dated review for which operating systems were actually exercised; macOS support is not a claim of a completed macOS test run.
