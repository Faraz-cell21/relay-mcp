"""Data shared by tool handlers, the executor and model providers."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict


class ToolArguments(BaseModel):
    """Reject unexpected fields and implicit type conversions."""

    model_config = ConfigDict(extra="forbid", strict=True)


class InvalidToolArguments(ValueError):
    """A tool's JSON arguments failed validation."""


class ArgumentSchema(Protocol):
    def model_json_schema(self) -> dict[str, Any]: ...

    def model_validate_json(self, arguments: str) -> Any: ...


@dataclass(frozen=True)
class ToolRequest:
    id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    content: str


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    arguments: ArgumentSchema
    handler: Callable[..., Any]
    approved: bool = False
    ask_by_default: bool = False
