"""Offline integration evidence against independently calculated CSV/Decimal answers."""

import csv
import io
import json
import tempfile
import zipfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from data_explorer.contracts import AnalysisPlan, Filter, PlannerInfo
from data_explorer.data import load_csv
from data_explorer.service import AnalysisService, prepare
from data_explorer.storage import FileRunStore


def reference(raw, start, end):
    values, counts = defaultdict(list), defaultdict(int)
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8"))):
        if start <= row["Date"] < end:
            counts[row["Station"]] += 1
            if row["PM25_ug_m3"]:
                values[row["Station"]].append(Decimal(row["PM25_ug_m3"]))
    return {
        group: {
            "mean": float(sum(values[group]) / len(values[group])),
            "row_count": count,
            "valid_count": len(values[group]),
        }
        for group, count in counts.items()
    }


def main():
    root = Path(__file__).resolve().parents[1]
    path = root / ".local-data/datasets/beijing-september-2016.csv"
    dataset = load_csv(path.read_bytes(), path.name)
    windows = [
        ("first_week", "2016-09-01", "2016-09-08"),
        ("final_week", "2016-09-24", "2016-10-01"),
    ]
    report = {"source_sha256": dataset.profile.dataset_id, "model_calls": 0, "windows": {}}
    (root / ".tmp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root / ".tmp", prefix="workflow-") as folder:
        service = AnalysisService(FileRunStore(Path(folder)))
        runs = []
        original = None
        for label, start, end in windows:
            plan = AnalysisPlan(
                schema_version="1",
                dataset_id=dataset.profile.dataset_id,
                filters=[
                    Filter(column="Date", operator="gte", value=start),
                    Filter(column="Date", operator="lt", value=end),
                ],
                group_by="Station",
                metric="mean",
                measure="PM25_ug_m3",
                chart="bar",
            )
            preview = prepare(dataset, plan, label, PlannerInfo(provider="reference", model="none"))
            assert len(service.store.list_runs()) == len(runs)
            run = service.confirm(dataset, preview)
            expected = reference(dataset.raw, start, end)
            result = service.store.result(run.run_id)
            for row in result.to_dict("records"):
                target = expected[row["group"]]
                assert abs(row["value"] - target["mean"]) < 1e-12
                assert row["row_count"] == target["row_count"]
                assert row["valid_count"] == target["valid_count"]
            assert run.rows_after_filter == 336
            if original is None:
                original = service.store.load(run.run_id)[1]
            report["windows"][label] = expected
            runs.append(run)
        comparison = service.compare(runs[0].run_id, runs[1].run_id)
        assert len(comparison.changes) == 2
        for row in comparison.differences.to_dict("records"):
            expected = (
                report["windows"]["final_week"][row["group"]]["mean"]
                - report["windows"]["first_week"][row["group"]]["mean"]
            )
            assert abs(row["difference_B_minus_A"] - expected) < 1e-12
        replay = service.replay(runs[0].run_id)
        assert replay.result_sha256 == runs[0].result_sha256
        assert service.store.load(runs[0].run_id)[1] == original
        with zipfile.ZipFile(io.BytesIO(service.store.export(runs[0].run_id))) as bundle:
            assert bundle.read("source.csv") == dataset.raw
            assert bundle.read("result.csv") == original["result.csv"]
            assert b"Date" in bundle.read("recipe.txt")
        report.update(
            passed=True,
            original_preserved=True,
            replay_verified=True,
            export_verified=True,
            differences=comparison.differences.to_dict("records"),
        )
    output = root / "evals/results/research-workflow.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Research workflow: first/final week references, comparison, export and replay passed.")
    print(f"Evidence: {output}")


if __name__ == "__main__":
    main()
