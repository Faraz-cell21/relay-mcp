"""Read paginated capability listings from an MCP session."""

from collections.abc import Awaitable, Callable
from typing import TypeVar

from mcp import Client
from mcp.types import PaginatedResult, Tool

Page = TypeVar("Page", bound=PaginatedResult)
Item = TypeVar("Item")


async def collect_pages(
    fetch: Callable[[str | None], Awaitable[Page]],
    items_from: Callable[[Page], list[Item]],
) -> list[Item]:
    items: list[Item] = []
    cursors: set[str] = set()
    cursor = None
    while True:
        page = await fetch(cursor)
        items.extend(items_from(page))
        cursor = page.next_cursor
        if cursor is None:
            return items
        if cursor in cursors:
            raise ValueError("MCP server repeated a listing cursor.")
        cursors.add(cursor)


async def list_tools(client: Client) -> list[Tool]:
    tools = await collect_pages(lambda cursor: client.list_tools(cursor=cursor), lambda page: page.tools)
    names: set[str] = set()
    for tool in tools:
        if tool.name in names:
            raise ValueError(f"MCP server repeated tool '{tool.name}'.")
        names.add(tool.name)
    return tools
