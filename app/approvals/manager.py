"""Resolve tool approvals and request confirmation when required."""

from collections.abc import Callable
from typing import Any

from app.approvals.policies import ApprovalDecision, ApprovalPolicies
from app.tools.schemas import Tool

Confirmation = Callable[[str, dict[str, Any]], bool]


class ApprovalManager:
    def __init__(
        self,
        policies: ApprovalPolicies | None = None,
        confirm: Confirmation | None = None,
    ) -> None:
        self._policies = policies if policies is not None else ApprovalPolicies()
        self._confirm = confirm

    def decision_for(self, tool: Tool) -> ApprovalDecision:
        return self._policies.decision_for(tool)

    def confirm(self, tool: Tool, arguments: dict[str, Any]) -> bool:
        if self._confirm is None:
            return False
        try:
            return self._confirm(tool.name, arguments) is True
        except EOFError:
            return False
