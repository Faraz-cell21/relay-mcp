"""Read user input and handle one chat turn at a time."""

import sys

from app.agent.state import Conversation
from app.cli.display import show_error, show_reply
from app.llm.base import ChatProvider, ProviderError
from app.llm.prompts import SYSTEM_PROMPT


def run_chat(provider: ChatProvider) -> None:
    conversation = Conversation(SYSTEM_PROMPT)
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
            reply = provider.complete(conversation.messages_for(prompt))
        except ProviderError as error:
            show_error(str(error))
            continue

        conversation.record_turn(prompt, reply)
        show_reply(reply)
