from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from data_explorer.contracts import AnalysisPlan, PlanningDecision
from data_explorer.errors import PlannerError
from data_explorer.planners.demo import EXAMPLES, DemoPlanner
from data_explorer.planners.openai_adapter import OpenAIPlanner


def test_demo_is_explicitly_limited(dataset):
    planner = DemoPlanner()
    assert planner.info.provider == "demo"
    for example in EXAMPLES:
        assert planner.propose(example, dataset.profile).status == "ready"
    assert planner.propose("Train a neural network", dataset.profile).status == "unsupported"


def test_plan_contract_rejects_code_and_unknown_operations(dataset, september_mean):
    payload = september_mean.model_dump()
    payload["python_code"] = "print('not executable')"
    with pytest.raises(ValidationError):
        AnalysisPlan.model_validate(payload)
    with pytest.raises(ValidationError):
        AnalysisPlan.model_validate({**september_mean.model_dump(), "metric": "execute_python"})


def test_hosted_adapter_sends_metadata_not_rows_or_filename(dataset, september_mean):
    decision = PlanningDecision(status="ready", message="Review this plan", plan=september_mean)
    parse = Mock(return_value=SimpleNamespace(output_parsed=decision))
    planner = OpenAIPlanner(client=SimpleNamespace(responses=SimpleNamespace(parse=parse)))
    assert planner.propose("September average", dataset.profile) == decision
    kwargs = parse.call_args.kwargs
    assert kwargs["text_format"] is PlanningDecision
    assert kwargs["store"] is False
    payload = kwargs["input"][1]["content"]
    assert "Measurement" in payload
    assert "measurements.csv" not in payload
    assert "2026-09-01" not in payload
    assert "10\n" not in payload


@pytest.mark.parametrize("response", [None, {"status": "ready", "message": "bad", "plan": None}])
def test_missing_or_invalid_model_output_is_not_executed(dataset, response):
    client = SimpleNamespace(
        responses=SimpleNamespace(
            parse=Mock(return_value=SimpleNamespace(output_parsed=response)),
        )
    )
    with pytest.raises(PlannerError):
        OpenAIPlanner(client=client).propose("average", dataset.profile)


def test_provider_failure_does_not_expose_raw_error(dataset):
    client = SimpleNamespace(
        responses=SimpleNamespace(parse=Mock(side_effect=RuntimeError("secret")))
    )
    with pytest.raises(PlannerError) as error:
        OpenAIPlanner(client=client).propose("average", dataset.profile)
    assert "secret" not in str(error.value)


def test_cloud_requires_explicit_credentials(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(PlannerError, match="OPENAI_API_KEY"):
        OpenAIPlanner()
