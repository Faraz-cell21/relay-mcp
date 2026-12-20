"""Keep async MCP sessions available to Relay's synchronous chat."""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from functools import partial

from anyio.from_thread import start_blocking_portal
from mcp import Client, StdioServerParameters

from app.mcp.config import ServerConfig
from app.mcp.discovery import list_tools
from app.mcp.tool_adapter import adapt_tool
from app.tools.schemas import Tool

MCP_TIMEOUT_SECONDS = 15.0


class MCPStartupError(RuntimeError):
    """A configured MCP server could not be prepared for chat."""


@contextmanager
def connected_tools(servers: list[ServerConfig]) -> Iterator[list[Tool]]:
    if not servers:
        yield []
        return

    with start_blocking_portal() as portal, ExitStack() as connections:
        tools = []
        for server in servers:
            try:
                transport = StdioServerParameters(
                    command=server.executable, args=server.args
                )
                client = connections.enter_context(portal.wrap_async_context_manager(
                    Client(transport, mode="legacy", read_timeout_seconds=MCP_TIMEOUT_SECONDS)
                ))
                for definition in portal.call(list_tools, client):
                    call = partial(portal.call, client.call_tool, definition.name)
                    tools.append(adapt_tool(server, definition, call))
            except Exception as error:
                raise MCPStartupError(
                    f"Could not connect to or discover tools from MCP server '{server.name}'. "
                    "Check its command and tool definitions."
                ) from error
        yield tools
