"""Render chat output in a plain terminal."""

import json
import sys
from typing import Any


def show_reply(reply: str) -> None:
    # Drop control characters so model output cannot send terminal commands.
    safe_reply = "".join(
        char for char in reply if char.isprintable() or char in "\n\t"
    )
    print(f"Relay: {safe_reply}", flush=True)


def show_error(message: str) -> None:
    print(f"Error: {message}", file=sys.stderr, flush=True)


def confirm_tool_call(name: str, arguments: dict[str, Any]) -> bool:
    if not sys.stdin.isatty():
        return False

    # ASCII JSON escapes terminal controls and keeps the full arguments visible.
    details = json.dumps(arguments, ensure_ascii=True, indent=2)
    print(f"Approve tool call {json.dumps(name)} with arguments:\n{details}", flush=True)
    return input("Run this tool? [y/N] ").strip().lower() in {"y", "yes"}
