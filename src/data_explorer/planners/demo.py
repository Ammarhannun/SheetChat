"""Deterministic demonstration fixtures. This is explicitly NOT an AI model."""

from data_explorer.contracts import (
    AnalysisPlan,
    DatasetProfile,
    Filter,
    PlannerInfo,
    PlanningDecision,
)

EXAMPLES = (
    "Compare the average measurement at each site during September 2026.",
    "Show the total measurement for each site during September 2026.",
    "Count the readings for each site during September 2026.",
    "Compare the average measurement at each site across all dates.",
)


class DemoPlanner:
    info = PlannerInfo(provider="demo", model="fixed-examples-v1")

    def propose(self, request: str, profile: DatasetProfile) -> PlanningDecision:
        normalized = request.strip().lower().rstrip(".")
        supported = [item.lower().rstrip(".") for item in EXAMPLES]
        if normalized not in supported:
            return PlanningDecision(
                status="unsupported",
                message="Demo mode only understands the four displayed examples. "
                "Choose an example, use the analysis builder, or connect a model.",
                plan=None,
            )
        columns = {column.name for column in profile.columns}
        if not {"Date", "Site", "Measurement"}.issubset(columns):
            return PlanningDecision(
                status="unsupported",
                message="These demo examples require Date, Site and Measurement columns. "
                "Use the analysis builder for this CSV.",
                plan=None,
            )
        index = supported.index(normalized)
        metric = ["mean", "sum", "count_rows", "mean"][index]
        filters = (
            []
            if index == 3
            else [
                Filter(column="Date", operator="gte", value="2026-09-01"),
                Filter(column="Date", operator="lt", value="2026-10-01"),
            ]
        )
        return PlanningDecision(
            status="ready",
            message="Fixed example prepared. Review its settings before running it.",
            plan=AnalysisPlan(
                schema_version="1",
                dataset_id=profile.dataset_id,
                filters=filters,
                group_by="Site",
                metric=metric,
                measure=None if metric == "count_rows" else "Measurement",
                chart="bar",
            ),
        )
