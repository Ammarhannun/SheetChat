This historical team-ownership note is retained for attribution. Referenced planning documents belong to the original project and are not included in this portfolio snapshot.

# Team entry point

Updated 27 October 2026. Start with the system guide (`SYSTEM_GUIDE.md`, original project documentation), then architecture (`ARCHITECTURE.md`, original project documentation), completion gates (`COMPLETION_GATES.md`, original project documentation), single task register (`PROJECT_TASKS.md`, original project documentation) and repository/onboarding package (`REPOSITORY_HANDOFF.md`, original project documentation).

Team members use their own G21 clone on feat/data-explorer-integration, connected to the existing UNSW GitLab G21 origin. The source checkpoint dec05ef preserves the completed team package and its earlier implementation history. Read G21 migration (`G21_MIGRATION.md`, original project documentation) before sharing; recheck Git and preserve existing changes.

## Choose your package

| Role | Responsibility boundary | Guide | Independent starting tasks |
| --- | --- | --- | --- |
| Yousef | Core, contracts, independent references, storage/provenance, integration and delivery | Core/integration (`team/CORE_INTEGRATION.md`, original project documentation) | I01 onboarding, I02 requirements, I03 label review |
| Teammate A | Planners, prompts, evaluation runner/cases and model findings | Model/evaluation (`team/MODEL_EVALUATION.md`, original project documentation) | A01 cases, A02 runner, A04 feasibility inventory |
| Teammate B | UI, confirmation/navigation tests, participant review and resulting improvements | Interface/user review (`team/INTERFACE_USER_REVIEW.md`, original project documentation) | B01 kit, B02 regression review |

Task states, dependencies, acceptance checks and evidence live only in PROJECT_TASKS.md. Each package uses the complete shared repository and the same contracts/lockfile. No separate partial codebases.

A/B are role labels, not confirmed named allocations. Earlier ACC3 notes assigned initial model trials to Yousef and walkthroughs to Ammar and Muhanned; I02 records the agreed mapping/reassignment. Existing implemented features are a shared baseline, not completed individual contributions.

## Working agreement

Providers propose; UI displays/edits; core validates/calculates/saves. Coordinate contracts.py, dependency and persistence changes through Yousef with affected owners. Persisted plans/manifests stay v1. Preserve original bytes, immutable runs, confirmation invalidation and the current-plan/request equality guard.

A can use fixed profiles/fake providers. B can use demo/manual plans. Yousef can audit references without inference. Missing credentials or participants block only dependent tasks. Keep substantive A/B implementation and findings with their human owners.

Run relevant tests then bash scripts/check.sh for integrated code changes; inspect the actual browser for UI changes. For documentation-only changes check local links, commands against scripts and git diff --check. Historical verification (`VERIFICATION_RESEARCH_WORKSPACE_2026-10-27.md`, original project documentation) is separate from new evidence.

Commit reviewed source/tests/manifests/guides and sanitized findings. Keep credentials, environments, downloaded data, local runs, raw evaluations and identifiable notes excluded. The repository handoff (`REPOSITORY_HANDOFF.md`, original project documentation) gives exact packages and the later sharing procedure. The integration branch is shared on origin; commit and review subsequent changes before uploading them.
