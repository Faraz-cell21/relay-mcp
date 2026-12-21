"""Read user input and handle one chat turn at a time."""

import json
import sys
from collections.abc import Iterable

from app.agent.orchestrator import MAX_TOOL_RESULT_CHARS, Orchestrator
from app.agent.state import Conversation
from app.approvals.manager import ApprovalManager
from app.approvals.policies import ApprovalPolicies
from app.cli.display import confirm_tool_call, show_error, show_reply
from app.llm.base import ProviderError, ToolChatProvider
from app.llm.prompts import SYSTEM_PROMPT
from app.mcp.context_tools import PROMPT_TOOL_PREFIX
from app.tools.executor import ToolExecutor
from app.tools.local_tools import LOCAL_TOOLS
from app.tools.registry import ToolRegistry
from app.tools.schemas import Tool, ToolRequest


def _prompt_command(parts: list[str], executor: ToolExecutor) -> str | None:
    if parts[0] == "/prompts":
        if len(parts) != 2:
            show_error("Usage: /prompts SERVER")
            return None
        tool_name = f"{PROMPT_TOOL_PREFIX}list_{parts[1]}"
        arguments = {}
    else:
        if len(parts) < 3:
            show_error("Usage: /prompt SERVER NAME [JSON arguments]")
            return None
        tool_name = f"{PROMPT_TOOL_PREFIX}get_{parts[1]}"
        arguments = {"name": parts[2]}
        if len(parts) == 4:
            try:
                values = json.loads(parts[3])
                if not isinstance(values, dict):
                    raise ValueError
            except (ValueError, RecursionError):
                show_error("Prompt arguments must be a JSON object of strings.")
                return None
            arguments["arguments"] = values

    result = json.loads(executor.execute(ToolRequest("prompt", tool_name, json.dumps(arguments))).content)
    if "error" in result:
        show_error(result["error"])
        return None
    payload = result["result"]
    if parts[0] == "/prompts":
        show_reply(json.dumps(payload["prompts"], indent=2))
        return None

    template = json.dumps(payload, ensure_ascii=False)
    if len(template) > MAX_TOOL_RESULT_CHARS:
        show_error("The selected MCP prompt is too large to use in chat.")
        return None
    return f"Use the MCP prompt I selected from {parts[1]} ({parts[2]}).\n{template}"


def run_chat(
    provider: ToolChatProvider,
    remote_tools: Iterable[Tool] = (),
    policies: ApprovalPolicies | None = None,
) -> None:
    conversation = Conversation(SYSTEM_PROMPT)
    approvals = ApprovalManager(policies, confirm_tool_call)
    chat_tools = list(LOCAL_TOOLS)
    prompt_tools = ToolRegistry()
    for tool in remote_tools:
        if tool.name.startswith(PROMPT_TOOL_PREFIX):
            prompt_tools.register(tool)
        else:
            chat_tools.append(tool)
    agent = Orchestrator(provider, ToolRegistry(chat_tools), approvals)
    prompt_executor = ToolExecutor(prompt_tools, approvals)
    interactive = sys.stdin.isatty()
    if interactive:
        print("Relay chat. Use /prompts SERVER to list prompts or /exit to leave.")

    while True:
        try:
            prompt = input("You: " if interactive else "").strip()
        except EOFError:
            if interactive:
                print()
            return

        if prompt == "/exit":
            return
        if not prompt:
            continue

        parts = prompt.split(maxsplit=3)
        if parts[0] in ("/prompts", "/prompt"):
            prompt = _prompt_command(parts, prompt_executor)
            if prompt is None:
                continue

        try:
            reply = agent.reply(conversation, prompt)
        except ProviderError as error:
            show_error(str(error))
            continue

        show_reply(reply)
