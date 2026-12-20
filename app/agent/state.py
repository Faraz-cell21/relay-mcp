"""In-memory conversation history for a single chat session."""

from app.llm.base import Message


class Conversation:
    def __init__(self, system_prompt: str) -> None:
        self._messages = [Message("system", system_prompt)]

    def messages_for(self, prompt: str) -> tuple[Message, ...]:
        """Prepare a request with the current input and prior completed turns."""
        return (*self._messages, Message("user", prompt))

    def record_turn(self, prompt: str, reply: str) -> None:
        """Save the user and assistant messages together after a successful reply."""
        self._messages.extend((Message("user", prompt), Message("assistant", reply)))
