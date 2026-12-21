"""Check approval and validate arguments before invoking a tool."""

import json

from pydantic import ValidationError

from app.approvals.manager import ApprovalManager
from app.approvals.policies import ApprovalDecision
from app.tools.registry import ToolRegistry
from app.tools.schemas import InvalidToolArguments, ToolRequest, ToolResult


class ToolExecutor:
    def __init__(
        self, registry: ToolRegistry, approvals: ApprovalManager | None = None
    ) -> None:
        self._registry = registry
        self._approvals = approvals if approvals is not None else ApprovalManager()

    def execute(self, request: ToolRequest) -> ToolResult:
        tool = self._registry.get(request.name)
        if tool is None:
            return ToolResult(request.id, '{"error": "Unknown tool."}')
        decision = self._approvals.decision_for(tool)
        if decision is ApprovalDecision.DENY:
            return ToolResult(request.id, '{"error": "Tool execution denied."}')

        try:
            arguments = dict(tool.arguments.model_validate_json(request.arguments))
        except (InvalidToolArguments, ValidationError):
            return ToolResult(request.id, '{"error": "Invalid tool arguments."}')

        if decision is ApprovalDecision.ASK and not self._approvals.confirm(tool, arguments):
            return ToolResult(request.id, '{"error": "Tool execution denied."}')

        try:
            result = tool.handler(**arguments)
            content = json.dumps({"result": result}, allow_nan=False)
        except Exception:
            content = '{"error": "Tool execution failed."}'
        return ToolResult(request.id, content)
