# Local Data Explorer interface

This local interface started from the UNSW GitLab G21 branch snapshot `706558f4`.
It has been integrated on top of `b57dc41`, preserving the newer course gateway
planner. This feature branch contains the local sessions, Overview and Ollama chat.
No deployment is included.

## Open the app

On this Mac the installed environment and compiled interface are ready. Open
**Start Data Explorer.command**, or run `bash scripts/run-desktop.sh`.
The launcher opens the loopback-only interface at http://127.0.0.1:8765.
Keep its terminal open; Ctrl+C stops that server. If that port is occupied, use
`bash scripts/run-desktop.sh 8766`.

For a fresh machine, the launcher uses the original setup script when `.venv` is
absent and builds the interface with `npm ci`/`npm run build` if needed (Node.js 22+).
Initial installation requires internet. Subsequent use of the compiled
interface and calculation engine needs no network service. Windows users can run
`Start Data Explorer.ps1` after installing Python, following their existing script policy.
Windows launcher execution was not tested in this build.

## What works

- Guided question selection, a readable editable calculation, and explicit confirmation.
- Advanced mode using the same draft, with up to ten AND-combined conditions.
- Actual UTF-8 CSV uploads using the original bounds and parser.
- Original mean, sum and row-count calculations; dates, grouping and missing-value rules.
- Real saved results, bar charts, paginated tables and CSV/recipe/ZIP downloads.
- Verified reopening, independent duplication, comparison, and replay without a model.
- Responsive layout and visible keyboard focus.

The displayed sales example is synthetic: 240 rows, 5 columns and 2 missing Sales
values. Its answers are calculated by the original engine; they are not hardcoded.
No analysis is saved until the user confirms. Replaying explicitly saves a new record.

## Boundaries

This interface opens **CSV**, not Excel workbooks. Export an Excel sheet as UTF-8
CSV first. The original 5 MiB, 50,000-row and 100-column limits remain.

**Conversation uses a real local Ollama model (`qwen2.5:3b`).** The sidebar checks
the actual connection. Messages and follow-ups are saved per session, independently
of calculated answers. The model sees bounded session schemas, verified overview
statistics and recent saved results/history; large sessions may require selecting
a file for full details. It can explain these findings or propose a validated v1
plan for review. Python still calculates and saves answers only after confirmation.
There is no cloud fallback, API key or remote font. Suggested questions and manual
controls work without the model. XLSX and native signed installers remain separate work.

Run `bash scripts/setup-local-model.sh` once to download the official Ollama runtime
(macOS) and the approximately 1.9 GB model. Other systems need Ollama installed first.
Normal launches start an installed runtime with cloud features disabled and connect
only to `127.0.0.1:11434`; they do not download anything. Model files live outside the
repository in Ollama's local cache and must never be committed. See the official
[chat API](https://docs.ollama.com/api/chat) and
[local-only configuration](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features).

The original v1 result format can round numeric group labels. This adapter refuses
numeric-group comparisons rather than display potentially false differences. It does
not change persisted schemas or replay semantics. Text grouping and ungrouped
comparison remain available.

Runs live in `.local-data/desktop` for one trusted local workspace. This is not a
multi-user server, authentication system or encrypted storage. The service binds
only to `127.0.0.1` and rejects external Host headers and cross-origin mutations.

## Source and development

The original `src/data_explorer` package and Streamlit UI are preserved. The new
React interface lives under `interface/src`; `desktop_server.py` is a small HTTP
adapter calling the original parser, contracts, service, engine and file store.
It never executes generated Python or SQL. Preview tickets snapshot validated
plans; successful confirmation consumes a ticket exactly once.

Frontend development needs Node 20.19+ or 22.12+. From `interface`, run `npm ci`
then `npm run dev -- --port 4173` while the Python service runs on 8765. Build with
`npm run build`. The compiled files are served by the Python service, so Node is
not required to run a supplied prebuilt interface.

Run `bash scripts/check.sh` plus `.venv/bin/ruff check desktop_server.py` for Python
checks. The inherited check script exercises the original offline suite and demo
cases; the added desktop tests exercise confirmation, source identity, uploads,
exports, replay and local HTTP boundaries. Optional public data is not included.

The original application remains launchable using `bash scripts/run.sh`.

## Guided experience update (9 November 2026)

Local changes only; nothing pushed or deployed. Core `src/data_explorer` files unchanged.

- Question step lists each column with its kind (words, numbers, dates) and empty-cell
  count, offers "Open a different file", and accepts a CSV dropped anywhere on the page.
- Suggestions now include an overall total and a second text column (for example
  "Total sales by store"). The first three suggestions are unchanged.
- A typed question the build cannot read shows an explanation and "Set it up myself",
  which keeps the user's wording and opens the review with a starting calculation.
- Guided review can add "Only where <column> is <value>" conditions using values from
  the file (text columns with up to 200 distinct values; `values` in the dataset payload).
  These are ordinary plan filters, so Advanced shows and edits the same conditions.
  Conditions Guided cannot edit are described in words with a pointer to Advanced.
- Guided hides number columns from "for each" and explains calculation rules in plain
  words; the raw plan JSON appears only in Advanced.
- Titles chosen from a suggestion follow the settings when they change; typed questions
  keep the user's words.
- Results open at the top and lead with a sentence computed from the saved result
  (highest and lowest group, or the single value), followed by what was included.
  Guided button labels: "Change and ask again", "Double-check this answer",
  "Download everything".

## Interface redesign (9 November 2026, later)

Local only; nothing pushed or deployed. Python core unchanged; the earlier
`desktop_server.py` additions (extra suggestions, `values`) remain.

The interface was split into `interface/src/lib.js` (wording/formatting helpers),
`components.jsx` (table, chart, pill select), `Guided.jsx`, `Advanced.jsx`,
`History.jsx` and a slimmer `App.jsx` that holds the shared state. `styles.css`
was rewritten as one consistent set of buttons, cards and callouts in the same teal
palette.

- **Guided** is three steps: Ask → Check → Answer. Ask shows suggestion cards in a
  grid, an optional typed question, and a collapsed "Peek at your data". Check is one
  card: the editable sentence, "Only include some rows", a date picker, a plain
  missing-value note and "Yes, calculate". Answer leads with a sentence computed from
  the saved result, then a chart/table, "Ask another question", "Change this question",
  "Double-check" and "Download table"; recipe and bundle sit under "How did we get this?".
  Empty results explain what to try. Engine warnings are reworded in plain English.
- **Advanced** is one workspace: analysis name, template picker, a builder (statistic,
  column, any group-by, output, up to ten conditions with =/≥/< and date inputs), a
  live "Will run" summary with Run (Ctrl/⌘+Enter), and tabs for Result (chart, table,
  downloads, replay, run record with hashes and versions, recipe), Data, Columns and
  an editable Plan JSON. A stale result is flagged when settings change.
- **Saved** page: simple list in Guided; run IDs, duplicate and comparison in Advanced.
- Switching modes keeps the same file, settings and result.

## Chat-style layout (9 November 2026, evening)

- Welcome screen with one "Open a CSV file" action, an example file and recent files.
- Sidebar lists one entry per file (grouped by the file's SHA-256), with a "New file" button. Files from earlier sessions reopen from the copy saved with their latest answer.
- Each file has its own page: a summary card, suggested-question chips and a thread of saved answers, with a question box at the bottom.
- Typed questions go to `/api/question`, which now tries `local_rules.py` after the fixed templates and demo planner. These are fixed word rules, **not AI**: they map words to metric, number column, split column, values from the file and month/year date ranges. Anything outside plan schema v1 (predictions, medians, percentages, trends…) is refused with a plain message. The proposal is always shown back as a sentence to confirm or edit.
- Simple/Advanced switch lives in the file header. Advanced keeps the builder, raw data, columns, plan JSON and compare, limited to that file. The plan in progress carries across both ways.

## Saved sessions (15 November 2026)

The current interface is organised around sessions, replacing the older one-file
conversation layout described above. Each named session has multiple original CSVs,
one conversation, a shared Simple/Advanced draft, a goal and a report. Uploads,
unfinished questions and empty sessions persist without requiring a calculation.

- The summary uses that session's actual source profiles: source-file count, input
  rows, empty cells and saved answers. Derived views are excluded from source totals
  so combining data does not double-count the summary.
- Suggestions use the actual columns and types. Identifier-like columns are avoided
  as default measures/groups. Ambiguous questions ask which files to use. The local
  model proposes plans; saved calculation operations remain total, average and row count.
- Files offers previews and recoverable removal/restoration. Earlier saved answers
  are wrapped into sessions once; existing run bundles are not rewritten.
- Use files together supports putting matching column/type tables one after another,
  adding a Source file column, or linking exactly two files by a unique, non-empty
  shared column. Linking matches original CSV text exactly and retains only matched
  rows; the preview discloses unmatched row counts. No many-to-many joins are allowed.
  A readable review and explicit confirmation are required. Originals are preserved.
- Combined datasets still pass through the checked v1 engine, review and confirmation.
  Their ZIP downloads include the combination recipe and original CSV copies.
  Existing v1 calculation plans, manifests, result formatting and replay are unchanged.
  The additive composition helper is in `src/data_explorer/engine.py`.
- Add to report pins real saved results. Reports support order, user notes, an
  introduction and next questions. Download produces a self-contained offline HTML
  report with evidence, tables and charts for non-negative grouped results. Browser
  Print can save it as PDF. Report tables show at most 100 rows per finding, stated
  in the export; full CSV downloads remain available in the conversation.
- Session metadata and verified original bytes live under `.local-data/desktop/.sessions`.
  Writes use atomic replacement. The content hash is checked before reopening sources.
  This remains a single-user local workspace, not encrypted storage or a cloud service.
- Limits: 30 retained sources/views per session, 2–10 sources per combination, 20
  findings per report. Original 5 MiB/50,000-row/100-column dataset limits also apply
  to combined views. Same-byte files are deduplicated within a session.

No SCX integration, mentor booking, remote model, publishing or pushing was added.
New code: `session_workspace.py`, `interface/src/Sessions.jsx`, session routes in
`desktop_server.py`, and the shared-session coordinator in `interface/src/App.jsx`.
Verification for this change is recorded in `SESSION_VERIFICATION.md` and `design-qa.md`.

## Overview → Conversation → Files (latest update)

The latest local interface replaces the Report page with Overview. Existing saved
report metadata is retained on disk for compatibility, but Report and report-pinning
controls are removed from the interface. Earlier sections describe historical builds.

Overview automatically computes statistics for every original file when it is added
or reopened: useful measurement averages/ranges, distributions, category counts,
date coverage, distinct values, missing cells and exactly repeated rows. Counts use
the full CSV; the 100-row preview is not used as the calculation input. Numeric IDs,
grade levels and years are excluded from default averages using visible name-based
role inferences. Advanced can explicitly choose other numeric columns. Values are
not assumed to be good/bad and no cause of a difference is inferred.

Simple shows all files independently. Advanced adds a source selector, statistics,
grouping, up to ten conditions, clickable signed bar charts, a second number-column
comparison, result tables, and a bounded preview of matching source rows. Views
update automatically without saving an answer. Missing-measurement counts are
visible for both comparison columns. Reset restores that file's default view.

“Ask about this selection” transfers a snapshot of the file, measurement and row
conditions to Conversation. Typed follow-up questions and suggested questions keep
those row conditions until cleared. Conversation still displays the proposed plan
and requires confirmation before calculating/saving a custom answer. The existing
manual calculation controls, history, replay and downloads remain available there.

For comparisons across compatible files, use Conversation's whole-session scope.
Choose “Use files together” when asked, review and confirm the combination, then
compare by the generated Source file column. Filenames in a comparison request are
kept as comparison groups rather than turned into a filter that drops a source.
Combining mismatched schemas still requires an explicit compatible composition or
unique-key link; the app never silently merges unrelated sources or infers units.

Overview uses new read-only functions in `engine.py` and `/api/session/explore`.
It creates no saved bundles and does not change original input bytes or v1 results.
Automatic full-file profiles are bounded and cached by source hash. Advanced view
settings, chat context and unfinished work persist independently per session.

No external AI is connected. CSV limits, v1 comparison restrictions, local-only
processing and the no-push boundary remain. See `OVERVIEW_VERIFICATION.md` for checks.
