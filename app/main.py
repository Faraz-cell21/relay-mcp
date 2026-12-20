"""Command-line entry point for Relay MCP."""

import argparse

from app.config import load_settings


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="relay-mcp",
        description="Check local Relay MCP settings or start a Groq chat session.",
    )
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("chat", help="Start a chat session with Groq.")
    args = parser.parse_args()

    try:
        settings = load_settings()
    except ValueError as error:
        parser.error(str(error))

    if args.command != "chat":
        print(f"Groq model: {settings.groq_model}")
        print("Groq API key:", "configured" if settings.groq_api_key else "missing")
        return 0

    if not settings.groq_api_key:
        parser.error("Set GROQ_API_KEY in your environment or .env to start chat.")

    from groq import Groq

    from app.cli.commands import run_chat
    from app.cli.display import show_error
    from app.llm.groq_client import GroqChatProvider

    try:
        with Groq(api_key=settings.groq_api_key, timeout=30.0, max_retries=1) as client:
            run_chat(GroqChatProvider(client, settings.groq_model))
    except KeyboardInterrupt:
        show_error("Chat interrupted.")
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
