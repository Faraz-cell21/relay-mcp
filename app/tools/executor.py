"""Check approval and validate arguments before invoking a tool."""

import json

from pydantic import ValidationError

from app.tools.registry import ToolRegistry
from app.tools.schemas import InvalidToolArguments, ToolRequest, ToolResult


class ToolExecutor:
    def __init__(self, registry: ToolRegistry) -> None:
        self._registry = registry

    def execute(self, request: ToolRequest) -> ToolResult:
        tool = self._registry.get(request.name)
        if tool is None:
            return ToolResult(request.id, '{"error": "Unknown tool."}')
        if not tool.approved:
            return ToolResult(request.id, '{"error": "Tool execution denied."}')

        try:
            arguments = tool.arguments.model_validate_json(request.arguments)
        except (InvalidToolArguments, ValidationError):
            return ToolResult(request.id, '{"error": "Invalid tool arguments."}')

        try:
            result = tool.handler(**dict(arguments))
            content = json.dumps({"result": result}, allow_nan=False)
        except Exception:
            content = '{"error": "Tool execution failed."}'
        return ToolResult(request.id, content)
