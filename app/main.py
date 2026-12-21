"""Command-line entry point for Relay MCP."""

import argparse
from pathlib import Path

from app.approvals.policies import load_approval_policies
from app.config import load_settings
from app.mcp.client_manager import MCPStartupError, connected_tools
from app.mcp.config import load_mcp_config


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="relay-mcp",
        description="Check local Relay MCP settings or start a Groq chat session.",
    )
    commands = parser.add_subparsers(dest="command")
    chat = commands.add_parser("chat", help="Start a chat session with Groq.")
    chat.add_argument("--mcp-config", type=Path, help="Path to an MCP server config.")
    chat.add_argument("--approval-policies", type=Path, help="Path to a tool approval policy file.")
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
        servers = load_mcp_config(args.mcp_config)
        policies = load_approval_policies(args.approval_policies)
    except ValueError as error:
        chat.error(str(error))

    try:
        with (
            connected_tools(servers) as tools,
            Groq(api_key=settings.groq_api_key, timeout=30.0, max_retries=1) as client,
        ):
            run_chat(GroqChatProvider(client, settings.groq_model), tools, policies)
    except MCPStartupError as error:
        show_error(str(error))
        return 1
    except KeyboardInterrupt:
        show_error("Chat interrupted.")
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
