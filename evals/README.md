# Planning evaluation

Run these commands from the Ubuntu repository root after [common setup](../docs/REPOSITORY_HANDOFF.md#common-ubuntu-onboarding). Existing flags are only --planner and --suite; dataset/case selection and separate timing/scores are [A02](../docs/PROJECT_TASKS.md) work.

`cases.json` contains ten manually specified development cases for the synthetic measurement dataset. Four fixed demo requests form the smoke suite; the other cases test paraphrasing, a single-site filter, another month, ambiguity, an absent column and an unsupported operation. Expected answers are independent arithmetic references.

```sh
.venv/bin/python evals/run.py --planner demo --suite smoke
```

This checks the deterministic fixtures and execution pipeline. It is not evidence of AI performance.

The Ubuntu setup installs the cloud extra. Only after authorized private credentials, actual model compatibility and a deliberate call budget are established (A03), the following makes up to ten billed model calls:

```sh
.bootstrap/bin/uv run --no-sync --env-file .env python evals/run.py --planner openai --suite full
```

Reports go into ignored `evals/results/latest.json`, including actual plans, expected-case identities, timings and errors. The runner checks decision status, measure, metric, grouping, normalized filters and output values. It does not assess preview comprehension, hidden reasoning, cost, all semantically equivalent plans, or general statistical validity.

Model errors remain failed cases. Do not edit expected labels merely to match a model response. Keep prompt-development cases separate from a held-out evaluation set. A ten-case pass rate has substantial uncertainty and does not establish general reliability. Teammate A owns expanding and documenting this evaluation.

To evaluate another registered provider, extend the runner's planner selection using the existing registry. Keep automated CI offline; real model runs must be explicitly selected.

## Public-data reference material

`air_quality_cases.json` adds twenty candidate real-data labels: fifteen executable tasks and five clarification/unsupported cases. The numeric answers were independently computed from the original station CSVs with stdlib CSV/Decimal arithmetic. These cases have not been run against a live model. Reserve them from prompt tuning if using them as held-out evaluation. See docs/DATA_PREPARATION.md.

Run `.venv/bin/python scripts/check_air_quality_reference.py --dataset .local-data/datasets/beijing-september-2016.csv` from the repository root for offline calculation agreement. This is not AI evaluation. The existing model runner still uses the synthetic dataset; Teammate A should extend dataset/case selection before evaluating these labels with a provider.
