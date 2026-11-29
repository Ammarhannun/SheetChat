"""Check real-data calculation references without model calls or network access."""

import argparse
import json
import math
from pathlib import Path

from data_explorer.contracts import AnalysisPlan, Filter
from data_explorer.data import load_csv
from data_explorer.engine import execute
from data_explorer.errors import ExplorerError


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--cases", type=Path, default=Path("evals/air_quality_cases.json"))
    args = parser.parse_args()
    try:
        labels = json.loads(args.cases.read_text(encoding="utf-8"))
        dataset = load_csv(args.dataset.read_bytes(), args.dataset.name)
        if dataset.profile.dataset_id != labels["dataset_sha256"]:
            parser.exit(1, "Dataset hash differs from the independently labelled subset.\n")
        checked = 0
        for case in labels["cases"]:
            if case["status"] != "ready":
                continue
            plan = AnalysisPlan(
                schema_version="1",
                dataset_id=dataset.profile.dataset_id,
                filters=[Filter(column=c, operator=o, value=v) for c, o, v in case["filters"]],
                group_by=case["group_by"],
                metric=case["metric"],
                measure=case["measure"],
                chart="table",
            )
            actual = execute(dataset, plan).table.to_dict("records")
            expected = case["expected"]
            correct = len(actual) == len(expected)
            for found, wanted in zip(actual, expected, strict=False):
                for key in ("group", "row_count", "valid_count"):
                    correct = correct and found.get(key) == wanted.get(key)
                if wanted["value"] is None:
                    correct = correct and math.isnan(float(found["value"]))
                else:
                    correct = correct and math.isclose(
                        found["value"], wanted["value"], rel_tol=1e-12, abs_tol=1e-12
                    )
            if not correct:
                parser.exit(1, f"Reference mismatch: {case['id']}\n")
            checked += 1
        print(f"Calculation references: {checked}/{checked} passed.")
        if checked == 0:
            parser.exit(1, "No executable reference cases were found.\n")
        pending = sum(case["status"] != "ready" for case in labels["cases"])
        print(f"{pending} clarification/unsupported labels require separate planner evaluation.")
        print(
            "No model was called; these results establish calculation agreement, not AI accuracy."
        )
    except (ExplorerError, OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Reference check failed: {exc}\n")


if __name__ == "__main__":
    main()
