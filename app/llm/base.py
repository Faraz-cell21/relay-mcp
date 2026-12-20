"""The types shared by the chat loop and model providers."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class Message:
    role: Literal["system", "user", "assistant"]
    content: str


class ProviderError(Exception):
    """A model request failed. The message is safe to display to the user."""


class ChatProvider(Protocol):
    def complete(self, messages: Sequence[Message]) -> str:
        """Return the assistant's reply or raise ProviderError."""
        ...
