"""Shared v1 contracts. Coordinate changes here across all three team members."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ColumnProfile(Contract):
    name: str
    kind: Literal["number", "text", "date"]
    missing: int


class DatasetProfile(Contract):
    dataset_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    filename: str
    rows: int
    columns: list[ColumnProfile]
    parser_version: Literal["csv-v1"] = "csv-v1"


class Filter(Contract):
    column: str
    operator: Literal["eq", "gte", "lt"]
    # Text here is converted according to the actual column kind, never evaluated.
    value: str


class AnalysisPlan(Contract):
    schema_version: Literal["1"]
    dataset_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    filters: list[Filter]
    group_by: str | None
    metric: Literal["mean", "sum", "count_rows"]
    measure: str | None
    chart: Literal["bar", "table"]


class PlanningDecision(Contract):
    status: Literal["ready", "clarification", "unsupported"]
    message: str
    plan: AnalysisPlan | None

    @model_validator(mode="after")
    def require_matching_plan(self) -> Self:
        if (self.status == "ready") != (self.plan is not None):
            raise ValueError("Only a ready decision must contain an analysis plan.")
        return self


class PlannerInfo(Contract):
    provider: str
    model: str


class ConversationDecision(Contract):
    """Local chat can explain the session or propose one reviewable calculation."""

    kind: Literal["message", "plan"]
    message: str = Field(min_length=1, max_length=4000)
    plan: AnalysisPlan | None

    @model_validator(mode="after")
    def matching_plan(self) -> Self:
        if (self.kind == "plan") != (self.plan is not None):
            raise ValueError("Only a plan response may contain a calculation.")
        return self


class FindingExplanation(Contract):
    id: Literal["group", "time"]
    reading: str = Field(min_length=1, max_length=320)
    question: str = Field(min_length=1, max_length=200)


class FindingExplanations(Contract):
    findings: list[FindingExplanation] = Field(max_length=2)


class PreparedAnalysis(Contract):
    request: str
    plan: AnalysisPlan
    planner: PlannerInfo
    summary: str


class RunRecord(Contract):
    manifest_version: Literal["1"] = "1"
    run_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    created_at: str
    request: str
    summary: str
    source_filename: str
    source_sha256: str
    plan_sha256: str
    profile_sha256: str
    result_sha256: str
    planner: PlannerInfo
    rows_before: int
    rows_after_filter: int
    warnings: list[str]
    elapsed_ms: float
    app_version: str
    python_version: str
    pandas_version: str
    replay_of: str | None


class PlanChange(Contract):
    setting: str
    before: str
    after: str


class ProcessingStep(Contract):
    title: str
    value: str
    detail: str
