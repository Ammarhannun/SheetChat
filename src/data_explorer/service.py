"""Application use cases, independent of Streamlit and model providers."""

from time import perf_counter

from data_explorer.contracts import (
    AnalysisPlan,
    DatasetProfile,
    PlannerInfo,
    PreparedAnalysis,
    RunRecord,
)
from data_explorer.data import Dataset, digest, load_csv
from data_explorer.engine import (
    Comparison,
    compare_results,
    describe_plan,
    execute,
    result_bytes,
    validate_plan,
)
from data_explorer.errors import StorageError
from data_explorer.storage import FileRunStore


def prepare(
    dataset: Dataset, plan: AnalysisPlan, request: str, planner: PlannerInfo
) -> PreparedAnalysis:
    validate_plan(dataset, plan)
    return PreparedAnalysis(
        request=request,
        plan=plan.model_copy(deep=True),
        planner=planner,
        summary=describe_plan(plan),
    )


class AnalysisService:
    def __init__(self, store: FileRunStore):
        self.store = store

    def confirm(self, dataset: Dataset, prepared: PreparedAnalysis) -> RunRecord:
        started = perf_counter()
        # Reparse original bytes so mutable display DataFrames cannot change provenance.
        source = load_csv(dataset.raw, dataset.profile.filename)
        execution = execute(source, prepared.plan)
        prepared = prepared.model_copy(update={"summary": describe_plan(prepared.plan)})
        return self.store.save(source, prepared, execution, (perf_counter() - started) * 1000)

    def replay(self, run_id: str) -> RunRecord:
        started = perf_counter()
        original, files = self.store.load(run_id)
        profile = DatasetProfile.model_validate_json(files["profile.json"])
        source = load_csv(files["source.csv"], original.source_filename)
        if source.profile != profile:
            raise StorageError("The current parser disagrees with the saved profile.")
        plan = AnalysisPlan.model_validate_json(files["plan.json"])
        execution = execute(source, plan)
        if digest(result_bytes(execution.table)) != original.result_sha256:
            raise StorageError(
                "Replay produced a different result; no successful replay was saved."
            )
        prepared = prepare(
            source, plan, original.request, PlannerInfo(provider="replay", model="none")
        )
        return self.store.save(
            source, prepared, execution, (perf_counter() - started) * 1000, replay_of=run_id
        )

    def reopen(self, run_id: str) -> tuple[Dataset, PreparedAnalysis]:
        """Return an independent draft from verified saved inputs; save nothing."""
        record, files = self.store.load(run_id)
        source = load_csv(files["source.csv"], record.source_filename)
        profile = DatasetProfile.model_validate_json(files["profile.json"])
        if source.profile != profile:
            raise StorageError("The current parser disagrees with the saved profile.")
        plan = AnalysisPlan.model_validate_json(files["plan.json"])
        return source, prepare(source, plan, record.request, record.planner)

    def compare(self, left_id: str, right_id: str) -> Comparison:
        _, left = self.reopen(left_id)
        _, right = self.reopen(right_id)
        return compare_results(
            left.plan, right.plan, self.store.result(left_id), self.store.result(right_id)
        )
