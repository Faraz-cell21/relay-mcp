"""Run model requests and tool calls for a single user turn."""

import json

from app.agent.planner import TurnPlan
from app.agent.state import Conversation
from app.approvals.manager import ApprovalManager
from app.llm.base import Message, ProviderError, ToolChatProvider
from app.tools.executor import ToolExecutor
from app.tools.registry import ToolRegistry

MAX_TOOL_ROUNDS = 4
MAX_TOOL_CALLS = 8
MAX_TOOL_RESULT_CHARS = 8_000


def tool_result_for_model(content: str) -> str:
    if len(content) <= MAX_TOOL_RESULT_CHARS:
        return content
    preview = content[:MAX_TOOL_RESULT_CHARS]
    while True:
        clipped = json.dumps({"truncated": True, "preview": preview}, ensure_ascii=False)
        if len(clipped) <= MAX_TOOL_RESULT_CHARS:
            return clipped
        preview = preview[:len(preview) // 2]


class Orchestrator:
    def __init__(
        self,
        provider: ToolChatProvider,
        registry: ToolRegistry,
        approvals: ApprovalManager | None = None,
    ) -> None:
        self._provider = provider
        self._registry = registry
        self._approvals = approvals

    def reply(self, conversation: Conversation, prompt: str) -> str:
        history = conversation.messages_for(prompt)
        messages: list[Message] = []
        plan = TurnPlan()
        registry = ToolRegistry((*self._registry.available(), plan.tool()))
        executor = ToolExecutor(registry, self._approvals)
        call_count = 0

        try:
            for round_index in range(MAX_TOOL_ROUNDS + 1):
                assistant = self._provider.complete_with_tools(
                    (*history, *messages), registry.available()
                )

                if not assistant.tool_calls:
                    if not assistant.content:
                        raise ProviderError("The model returned an empty reply.")
                    reply = assistant.content + plan.unfinished()
                    messages.append(Message("assistant", reply))
                    conversation.record_messages(prompt, messages)
                    return reply

                call_count += len(assistant.tool_calls)
                if round_index == MAX_TOOL_ROUNDS or call_count > MAX_TOOL_CALLS:
                    raise ProviderError("The model reached the tool execution limit for this turn.")

                messages.append(assistant)
                for request in assistant.tool_calls:
                    result = executor.execute(request)
                    messages.append(Message(
                        "tool", tool_result_for_model(result.content), tool_call_id=result.call_id
                    ))
        except ProviderError as error:
            if not messages:
                raise
            report = str(error) + plan.unfinished()
            messages.append(Message("assistant", report))
            conversation.record_messages(prompt, messages)
            raise ProviderError(report) from error

        raise AssertionError("The tool loop must return or reach its limit.")
