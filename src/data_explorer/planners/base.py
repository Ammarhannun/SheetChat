from typing import Protocol

from data_explorer.contracts import DatasetProfile, PlannerInfo, PlanningDecision


class Planner(Protocol):
    @property
    def info(self) -> PlannerInfo: ...

    def propose(self, request: str, profile: DatasetProfile) -> PlanningDecision: ...
