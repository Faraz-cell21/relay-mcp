"""Translate MCP definitions and replies into Relay tools."""

import json
import re
from collections.abc import Callable
from hashlib import sha256
from typing import Any

from jsonschema import Draft202012Validator
from mcp.types import CallToolResult
from mcp.types import Tool as MCPTool
from referencing import Registry
from referencing.exceptions import Unresolvable

from app.mcp.config import ServerConfig
from app.tools.schemas import InvalidToolArguments, Tool


class MCPArguments:
    def __init__(self, schema: dict[str, Any]) -> None:
        Draft202012Validator.check_schema(schema)
        self._validator = Draft202012Validator(schema, registry=Registry())
        self._schema = schema

    def model_json_schema(self) -> dict[str, Any]:
        return self._schema

    def model_validate_json(self, arguments: str) -> dict[str, Any]:
        try:
            values = json.loads(arguments)
            json.dumps(values, allow_nan=False)
            if isinstance(values, dict) and self._validator.is_valid(values):
                return values
        except (ValueError, RecursionError, Unresolvable) as error:
            raise InvalidToolArguments from error
        raise InvalidToolArguments


def adapt_tool(
    server: ServerConfig,
    definition: MCPTool,
    call: Callable[[dict[str, Any]], CallToolResult],
) -> Tool:
    prefix = f"mcp_{server.name}_"
    name = prefix + definition.name
    if (
        len(name) > 64
        or not re.fullmatch(r"[a-zA-Z0-9_-]+", definition.name)
        or re.fullmatch(r"-[0-9a-f]{32}", definition.name)
    ):
        name = prefix + "-" + sha256(definition.name.encode()).hexdigest()[:32]

    def invoke(**arguments: Any) -> Any:
        result = call(arguments)
        if result.is_error or result.result_type != "complete":
            raise RuntimeError("MCP tool did not complete successfully.")
        if result.structured_content is not None:
            return result.structured_content
        return {"content": [
            block.model_dump(mode="json", by_alias=True, exclude_none=True)
            for block in result.content
        ]}

    return Tool(
        name=name,
        description=definition.description or definition.name,
        arguments=MCPArguments(definition.input_schema),
        handler=invoke,
        approved=server.approved,
        ask_by_default=server.ask_by_default,
    )
