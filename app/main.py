"""Command-line entry point for Relay MCP."""

import argparse

from app.config import load_settings


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="relay-mcp",
        description="Show local Relay MCP settings without connecting to Groq.",
    )
    parser.parse_args()

    try:
        settings = load_settings()
    except ValueError as error:
        parser.error(str(error))

    print(f"Groq model: {settings.groq_model}")
    print("Groq API key:", "configured" if settings.groq_api_key else "missing")


if __name__ == "__main__":
    main()
