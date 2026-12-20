"""Built-in tools that run locally without network or filesystem access."""

from datetime import datetime, timezone

from app.tools.schemas import Tool, ToolArguments


class WordCountArguments(ToolArguments):
    text: str


def count_words(text: str) -> int:
    """Count groups of non-whitespace characters."""
    return len(text.split())


def utc_time() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


LOCAL_TOOLS = (
    Tool(
        "count_words",
        "Count whitespace-separated words in text.",
        WordCountArguments,
        count_words,
        approved=True,
    ),
    Tool(
        "utc_time",
        "Get the current UTC date and time in ISO 8601 format.",
        ToolArguments,
        utc_time,
        approved=True,
    ),
)
