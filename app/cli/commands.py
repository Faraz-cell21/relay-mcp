"""Read user input and handle one chat turn at a time."""

import sys
from collections.abc import Iterable

from app.agent.orchestrator import Orchestrator
from app.agent.state import Conversation
from app.cli.display import show_error, show_reply
from app.llm.base import ProviderError, ToolChatProvider
from app.llm.prompts import SYSTEM_PROMPT
from app.tools.local_tools import LOCAL_TOOLS
from app.tools.registry import ToolRegistry
from app.tools.schemas import Tool


def run_chat(provider: ToolChatProvider, remote_tools: Iterable[Tool] = ()) -> None:
    conversation = Conversation(SYSTEM_PROMPT)
    agent = Orchestrator(provider, ToolRegistry((*LOCAL_TOOLS, *remote_tools)))
    interactive = sys.stdin.isatty()
    if interactive:
        print("Relay chat. Type /exit or press Ctrl+D to leave.")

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

        try:
            reply = agent.reply(conversation, prompt)
        except ProviderError as error:
            show_error(str(error))
            continue

        show_reply(reply)
