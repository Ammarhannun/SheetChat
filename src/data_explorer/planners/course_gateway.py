"""COMP3110 gateway planner using the tech exercises' Chat Completions transport."""

import json
import os

from data_explorer.contracts import DatasetProfile, PlannerInfo, PlanningDecision
from data_explorer.errors import PlannerError
from data_explorer.planners.openai_adapter import SYSTEM_PROMPT


class CourseGatewayPlanner:
    def __init__(self, model: str | None = None, client=None):
        self.model = model or os.getenv("COMP3110_MODEL_NAME", "scx-gpt-oss-120b")
        self.info = PlannerInfo(provider="course_gateway", model=self.model)
        if client is not None:
            self.client = client
            return
        base_url = os.getenv("COMP3110_MODEL_BASE_URL", "").strip()
        api_key = os.getenv("COMP3110_API_KEY", "").strip()
        if not base_url or not api_key:
            raise PlannerError("Set COMP3110_MODEL_BASE_URL and COMP3110_API_KEY locally.")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise PlannerError("Install the cloud extra first: uv sync --extra cloud") from exc
        self.client = OpenAI(base_url=base_url, api_key=api_key, timeout=30.0, max_retries=0)

    def propose(self, request: str, profile: DatasetProfile) -> PlanningDecision:
        if not request.strip() or len(request) > 2000:
            raise PlannerError("Enter a question of 1–2,000 characters.")
        context = profile.model_dump(exclude={"filename"})
        schema = json.dumps(PlanningDecision.model_json_schema())
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": SYSTEM_PROMPT
                        + "\nReturn only a JSON object matching this schema, without Markdown:\n"
                        + schema,
                    },
                    {
                        "role": "user",
                        "content": json.dumps({"request": request, "dataset": context}),
                    },
                ],
                temperature=0,
                max_tokens=2000,
                stream=False,
            )
            choice = response.choices[0]
            if choice.finish_reason != "stop" or not choice.message.content:
                raise PlannerError("The course model did not return a complete plan. Try again.")
            return PlanningDecision.model_validate_json(choice.message.content)
        except PlannerError:
            raise
        except Exception as exc:
            raise PlannerError(
                "The course model request failed or returned an invalid plan. "
                "Check gateway access, model settings, or try a clearer question."
            ) from exc
