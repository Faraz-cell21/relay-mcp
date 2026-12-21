"""In-memory conversation history for a single chat session."""

from collections import deque
from collections.abc import Sequence

from app.llm.base import Message

MAX_HISTORY_TURNS = 12
MAX_HISTORY_CHARS = 24_000


class Conversation:
    def __init__(self, system_prompt: str) -> None:
        self._system = Message("system", system_prompt)
        self._turns: deque[tuple[int, tuple[Message, ...]]] = deque()
        self._history_chars = 0

    def messages_for(self, prompt: str) -> tuple[Message, ...]:
        """Prepare a request with the current input and retained turns."""
        history = [message for _, turn in self._turns for message in turn]
        return (self._system, *history, Message("user", prompt))

    def record_turn(self, prompt: str, reply: str) -> None:
        """Save the user and assistant messages together after a successful reply."""
        self.record_messages(prompt, (Message("assistant", reply),))

    def record_messages(self, prompt: str, messages: Sequence[Message]) -> None:
        """Store a turn, including paired tool calls and results."""
        turn = (Message("user", prompt), *messages)
        size = sum(
            len(message.content or "") + len(message.tool_call_id or "")
            + sum(len(call.id) + len(call.name) + len(call.arguments) for call in message.tool_calls)
            for message in turn
        )
        self._turns.append((size, turn))
        self._history_chars += size
        while len(self._turns) > MAX_HISTORY_TURNS or self._history_chars > MAX_HISTORY_CHARS:
            removed_size, _ = self._turns.popleft()
            self._history_chars -= removed_size
