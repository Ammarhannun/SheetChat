"""Small manually labelled planning evaluation; no live calls unless explicitly selected."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from data_explorer.data import load_csv
from data_explorer.engine import execute
from data_explorer.errors import ExplorerError
from data_explorer.planners.registry import create_planner, planner_options
from data_explorer.samples import SAMPLE_CSV


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--planner", choices=[option.key for option in planner_options()], default="demo"
    )
    parser.add_argument("--suite", choices=["smoke", "full"], default="smoke")
    args = parser.parse_args()
    planner = create_planner(args.planner)
    dataset = load_csv(SAMPLE_CSV, "measurements.csv")
    directory = Path(__file__).resolve().parent
    cases = json.loads((directory / "cases.json").read_text(encoding="utf-8"))
    results = []
    for case in cases:
        if args.suite == "smoke" and not case["smoke"]:
            continue
        started = perf_counter()
        row = {"id": case["id"], "request": case["request"], "passed": False}
        try:
            decision = planner.propose(case["request"], dataset.profile)
            row["decision"] = decision.model_dump()
            correct = decision.status == case["status"]
            if correct and decision.status == "ready":
                plan = decision.plan
                actual_filters = sorted((f.column, f.operator, f.value) for f in plan.filters)
                expected_filters = sorted(tuple(f) for f in case["filters"])
                correct = (
                    plan.metric == case["metric"]
                    and plan.measure == case["measure"]
                    and plan.group_by == case["group_by"]
                    and actual_filters == expected_filters
                )
                result = execute(dataset, plan)
                row["values"] = result.table["value"].tolist()
                correct = correct and row["values"] == case["values"]
            row["passed"] = correct
        except ExplorerError as exc:
            row["error"] = str(exc)
        row["latency_ms"] = round((perf_counter() - started) * 1000, 2)
        results.append(row)
    report = {
        "created_at": datetime.now(UTC).isoformat(),
        "planner": planner.info.model_dump(),
        "suite": args.suite,
        "note": (
            "Demo fixtures check wiring and arithmetic, not AI quality. "
            "The ten-case full suite is a development set, not a held-out benchmark."
        ),
        "passed": sum(row["passed"] for row in results),
        "total": len(results),
        "results": results,
    }
    output = directory / "results"
    output.mkdir(exist_ok=True)
    (output / "latest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"{args.planner} / {args.suite}: {report['passed']}/{report['total']} cases passed")
    print(report["note"])
    print(f"Detailed report: {output / 'latest.json'}")
    raise SystemExit(0 if report["passed"] == report["total"] else 1)


if __name__ == "__main__":
    main()
