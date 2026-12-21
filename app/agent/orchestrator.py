"""Run model requests and tool calls for a single user turn."""

from app.agent.state import Conversation
from app.approvals.manager import ApprovalManager
from app.llm.base import Message, ProviderError, ToolChatProvider
from app.tools.executor import ToolExecutor
from app.tools.registry import ToolRegistry

MAX_TOOL_ROUNDS = 4
MAX_TOOL_CALLS = 8


class Orchestrator:
    def __init__(
        self,
        provider: ToolChatProvider,
        registry: ToolRegistry,
        approvals: ApprovalManager | None = None,
    ) -> None:
        self._provider = provider
        self._registry = registry
        self._executor = ToolExecutor(registry, approvals)

    def reply(self, conversation: Conversation, prompt: str) -> str:
        history = conversation.messages_for(prompt)
        messages: list[Message] = []
        call_count = 0

        for round_index in range(MAX_TOOL_ROUNDS + 1):
            assistant = self._provider.complete_with_tools(
                (*history, *messages), self._registry.available()
            )
            messages.append(assistant)

            if not assistant.tool_calls:
                if not assistant.content:
                    raise ProviderError("The model returned an empty reply.")
                conversation.record_messages(prompt, messages)
                return assistant.content

            call_count += len(assistant.tool_calls)
            if round_index == MAX_TOOL_ROUNDS or call_count > MAX_TOOL_CALLS:
                raise ProviderError("The model reached the tool execution limit for this turn.")

            for request in assistant.tool_calls:
                result = self._executor.execute(request)
                messages.append(Message("tool", result.content, tool_call_id=result.call_id))

        raise AssertionError("The tool loop must return or reach its limit.")
