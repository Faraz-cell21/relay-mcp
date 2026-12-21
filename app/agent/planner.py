"""Track the model's plan for one user turn."""

from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints

from app.tools.schemas import Tool, ToolArguments


class PlanStep(ToolArguments):
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
    status: Literal["pending", "completed", "blocked"]


class PlanArguments(ToolArguments):
    steps: Annotated[list[PlanStep], Field(min_length=1, max_length=8)]


class TurnPlan:
    def __init__(self) -> None:
        self._steps: list[PlanStep] = []

    def tool(self) -> Tool:
        return Tool(
            name="update_plan",
            description=(
                "Record or replace the ordered plan for the current task. "
                "Include completed work and any still-required steps. "
                "Use blocked when a step cannot proceed and completed after verifying it."
            ),
            arguments=PlanArguments,
            handler=self._update,
            approved=True,
        )

    def _update(self, steps: list[PlanStep]) -> dict[str, Any]:
        self._steps = steps
        return {"steps": [step.model_dump() for step in steps]}

    def unfinished(self) -> str:
        steps = [
            f"- {step.description} ({step.status})"
            for step in self._steps
            if step.status != "completed"
        ]
        return "\n".join(["", "", "Unfinished steps", *steps]) if steps else ""
