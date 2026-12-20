"""The types shared by the chat loop and model providers."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from app.tools.schemas import Tool, ToolRequest


@dataclass(frozen=True)
class Message:
    role: Literal["system", "user", "assistant", "tool"]
    content: str | None
    tool_calls: tuple[ToolRequest, ...] = ()
    tool_call_id: str | None = None


class ProviderError(Exception):
    """A model request failed. The message is safe to display to the user."""


class ChatProvider(Protocol):
    def complete(self, messages: Sequence[Message]) -> str:
        """Return the assistant's reply or raise ProviderError."""
        ...


class ToolChatProvider(Protocol):
    def complete_with_tools(
        self, messages: Sequence[Message], tools: Sequence[Tool]
    ) -> Message:
        """Return an assistant message with text, tool calls, or both."""
        ...
