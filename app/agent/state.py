"""In-memory conversation history for a single chat session."""

from collections.abc import Sequence

from app.llm.base import Message


class Conversation:
    def __init__(self, system_prompt: str) -> None:
        self._messages = [Message("system", system_prompt)]

    def messages_for(self, prompt: str) -> tuple[Message, ...]:
        """Prepare a request with the current input and prior completed turns."""
        return (*self._messages, Message("user", prompt))

    def record_turn(self, prompt: str, reply: str) -> None:
        """Save the user and assistant messages together after a successful reply."""
        self.record_messages(prompt, (Message("assistant", reply),))

    def record_messages(self, prompt: str, messages: Sequence[Message]) -> None:
        """Store a completed turn, including paired tool calls and results."""
        self._messages.extend((Message("user", prompt), *messages))
