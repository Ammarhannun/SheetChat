"""Explicit dataset-aware templates, never represented as model inference."""

from dataclasses import dataclass
from datetime import timedelta

from data_explorer.contracts import AnalysisPlan, Filter
from data_explorer.data import Dataset


@dataclass
class StartingQuestion:
    question: str
    plan: AnalysisPlan


def starting_questions(dataset: Dataset) -> list[StartingQuestion]:
    numbers = [c.name for c in dataset.profile.columns if c.kind == "number"]
    groups = [c.name for c in dataset.profile.columns if c.kind == "text"]
    dates = [c.name for c in dataset.profile.columns if c.kind == "date"]
    group = groups[0] if groups else None
    # Recognise a declared measurement column; otherwise use the first numeric column.
    measure = "PM25_ug_m3" if "PM25_ug_m3" in numbers else (numbers[0] if numbers else None)
    metric = "mean" if measure else "count_rows"
    target = f"Mean {measure}" if measure else "Row count"
    suffix = f" by {group}" if group else " across all rows"

    def suggestion(label, filters):
        return StartingQuestion(
            question=label,
            plan=AnalysisPlan(
                schema_version="1",
                dataset_id=dataset.profile.dataset_id,
                filters=filters,
                group_by=group,
                metric=metric,
                measure=measure,
                chart="bar" if group else "table",
            ),
        )

    questions = [suggestion(target + suffix, [])]
    if dates:
        # Suggestions inspect local date bounds, never raw rows sent to a provider.
        import pandas as pd

        column = dates[0]
        start, end = (
            pd.Timestamp(dataset.frame[column].min()),
            pd.Timestamp(dataset.frame[column].max()),
        )
        if pd.notna(start) and pd.notna(end):
            start, end = start.date(), end.date()
            for label, a, b in (
                (
                    "first week",
                    start,
                    min(start + timedelta(days=7), end + timedelta(days=1)),
                ),
                ("final week", max(start, end - timedelta(days=6)), end + timedelta(days=1)),
            ):
                a_text, b_text = a.strftime("%Y-%m-%d"), b.strftime("%Y-%m-%d")
                questions.append(
                    suggestion(
                        f"{target}{suffix} · {label} ({a_text} to before {b_text})",
                        [
                            Filter(column=column, operator="gte", value=a_text),
                            Filter(column=column, operator="lt", value=b_text),
                        ],
                    )
                )
    return questions
