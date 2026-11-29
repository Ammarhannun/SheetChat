import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from data_explorer.contracts import PlanningDecision
from data_explorer.errors import PlannerError
from data_explorer.planners.course_gateway import CourseGatewayPlanner
from data_explorer.planners.registry import create_planner, planner_options


def fake_client(content, finish_reason="stop"):
    create = Mock(
        return_value=SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason=finish_reason, message=SimpleNamespace(content=content)
                )
            ]
        )
    )
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def test_gateway_sends_metadata_and_validates_decision(dataset, september_mean):
    decision = PlanningDecision(status="ready", message="Review", plan=september_mean)
    client = fake_client(decision.model_dump_json())
    planner = CourseGatewayPlanner(client=client, model="course-model")
    assert planner.propose("September average", dataset.profile) == decision
    assert planner.info.provider == "course_gateway"
    kwargs = client.chat.completions.create.call_args.kwargs
    assert kwargs["model"] == "course-model"
    payload = json.loads(kwargs["messages"][1]["content"])
    assert payload["dataset"] == dataset.profile.model_dump(exclude={"filename"})
    assert "measurements.csv" not in kwargs["messages"][1]["content"]
    assert "2026-09-01" not in kwargs["messages"][1]["content"]


@pytest.mark.parametrize(
    "content,finish",
    [
        (None, "stop"),
        ('{"status":"clarification","message":"Which column?","plan":null}', "length"),
        ("not JSON", "stop"),
        ('{"status":"ready","message":"bad","plan":null}', "stop"),
        ('{"status":"unsupported","message":"bad","plan":null,"code":"run"}', "stop"),
    ],
)
def test_bad_gateway_output_fails_closed(dataset, content, finish):
    with pytest.raises(PlannerError):
        CourseGatewayPlanner(client=fake_client(content, finish)).propose(
            "average", dataset.profile
        )


def test_clarification_is_preserved(dataset):
    decision = PlanningDecision(status="clarification", message="Which column?", plan=None)
    planner = CourseGatewayPlanner(client=fake_client(decision.model_dump_json()))
    assert planner.propose("average", dataset.profile) == decision


def test_gateway_error_is_sanitized(dataset):
    client = fake_client(None)
    client.chat.completions.create.side_effect = RuntimeError("private-key-and-payload")
    with pytest.raises(PlannerError) as error:
        CourseGatewayPlanner(client=client).propose("average", dataset.profile)
    assert "private-key-and-payload" not in str(error.value)


@pytest.mark.parametrize("question", [" ", "a" * 2001])
def test_invalid_request_never_calls_gateway(dataset, question):
    client = fake_client(None)
    with pytest.raises(PlannerError):
        CourseGatewayPlanner(client=client).propose(question, dataset.profile)
    client.chat.completions.create.assert_not_called()


def test_gateway_requires_course_credentials(monkeypatch):
    monkeypatch.delenv("COMP3110_API_KEY", raising=False)
    monkeypatch.delenv("COMP3110_MODEL_BASE_URL", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated")
    assert "course_gateway" in [option.key for option in planner_options()]
    with pytest.raises(PlannerError, match="COMP3110"):
        create_planner("course_gateway")


def test_gateway_client_uses_explicit_course_configuration(monkeypatch):
    import openai

    constructor = Mock()
    monkeypatch.setattr(openai, "OpenAI", constructor)
    monkeypatch.setenv("COMP3110_API_KEY", "test-placeholder")
    monkeypatch.setenv("COMP3110_MODEL_BASE_URL", "https://gateway.example/v1")
    monkeypatch.setenv("COMP3110_MODEL_NAME", "course-model")
    planner = CourseGatewayPlanner()
    assert planner.info.model == "course-model"
    constructor.assert_called_once_with(
        base_url="https://gateway.example/v1",
        api_key="test-placeholder",
        timeout=30.0,
        max_retries=0,
    )
