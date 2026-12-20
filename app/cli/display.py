"""Render chat output in a plain terminal."""

import sys


def show_reply(reply: str) -> None:
    # Drop control characters so model output cannot send terminal commands.
    safe_reply = "".join(
        char for char in reply if char.isprintable() or char in "\n\t"
    )
    print(f"Relay: {safe_reply}", flush=True)


def show_error(message: str) -> None:
    print(f"Error: {message}", file=sys.stderr, flush=True)
