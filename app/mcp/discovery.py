"""Read all advertised tool definitions from an MCP session."""

from mcp import Client
from mcp.types import Tool


async def list_tools(client: Client) -> list[Tool]:
    tools: list[Tool] = []
    cursors: set[str] = set()
    names: set[str] = set()
    cursor = None
    while True:
        page = await client.list_tools(cursor=cursor)
        for tool in page.tools:
            if tool.name in names:
                raise ValueError(f"MCP server repeated tool '{tool.name}'.")
            names.add(tool.name)
            tools.append(tool)
        cursor = page.next_cursor
        if cursor is None:
            return tools
        if cursor in cursors:
            raise ValueError("MCP server repeated a tool listing cursor.")
        cursors.add(cursor)
