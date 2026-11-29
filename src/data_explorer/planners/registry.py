"""Provider registration lives with Teammate A, so adding one needs no UI edit."""

from dataclasses import dataclass

from data_explorer.errors import PlannerError
from data_explorer.planners.base import Planner
from data_explorer.planners.course_gateway import CourseGatewayPlanner
from data_explorer.planners.demo import DemoPlanner
from data_explorer.planners.openai_adapter import OpenAIPlanner


@dataclass(frozen=True)
class PlannerOption:
    key: str
    label: str
    notice: str


def planner_options() -> list[PlannerOption]:
    return [
        PlannerOption(
            "demo", "Demo examples", "Demo planner: fixed examples, no AI model connected."
        ),
        PlannerOption(
            "course_gateway",
            "Course gateway",
            "The course gateway receives your question, column names, types and summary "
            "counts. Raw CSV rows are not sent. Usage uses your course credentials and quota.",
        ),
        PlannerOption(
            "openai",
            "OpenAI",
            "OpenAI receives your question, column names, types and summary counts. "
            "Raw CSV rows are not sent. API usage is billed to your configured account.",
        ),
    ]


def create_planner(key: str) -> Planner:
    factories = {
        "demo": DemoPlanner,
        "openai": OpenAIPlanner,
        "course_gateway": CourseGatewayPlanner,
    }
    if key not in factories:
        raise PlannerError("That planner is not registered.")
    return factories[key]()
