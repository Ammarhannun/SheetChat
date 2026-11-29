# Data Explorer repository

This is the COMP3110 accelerator repository. The surrounding chat may belong to another project; use this repository's README and contracts as the coding context.

- Keep shared schemas in `src/data_explorer/contracts.py`; coordinate changes with all module owners.
- Providers propose plans. Only `engine.py` executes calculations. Never execute generated Python/SQL or expression strings.
- The UI must show the actual proposed plan and require confirmation before execution. Invalidate pending previews when relevant input changes.
- Preserve original input bytes, operation semantics and actual execution records. Do not present simulated output as a model result.
- Keep source data, credentials, local run bundles, environments and evaluation output out of Git.
- Maintain offline tests. Do not call a paid model during routine checks.
- Run the relevant tests and then `scripts/check.ps1` (or the README's cross-platform equivalents) for integrated changes.
- See `docs/TEAM_TASKS.md` for human teammate ownership. Do not change another owner's contract silently.

## User-approved automatic Overview (15 November 2026)

The user explicitly requested automatic statistics on file addition and interactive
Advanced views that update when controls change. These read-only Overview and
exploration calculations are authorised without a separate confirmation click.
They must use engine.py, show their method/source/filters, preserve source bytes,
and create no saved run. Custom Conversation answers still require a fresh plan
preview and explicit confirmation before calculation/save. Do not execute generated
programs or change v1 run/plan formats for this feature.
