"""Expose server resources and user-selected prompts through tool approvals."""

from collections.abc import Callable, Iterator
from typing import Annotated, Any

from anyio.from_thread import BlockingPortal
from mcp import Client
from mcp.shared.exceptions import MCPError
from mcp.types import METHOD_NOT_FOUND
from pydantic import Field

from app.mcp.config import ServerConfig
from app.mcp.discovery import collect_pages
from app.tools.schemas import Tool, ToolArguments

PROMPT_TOOL_PREFIX = "relay_mcp_prompt_"


class ReadResourceArguments(ToolArguments):
    uri: Annotated[str, Field(min_length=1, description="Resource URI from the server's listing")]


class GetPromptArguments(ToolArguments):
    name: Annotated[str, Field(min_length=1)]
    arguments: dict[str, str] | None = None


def context_tools(server: ServerConfig, client: Client, portal: BlockingPortal) -> Iterator[Tool]:
    def make_tool(
        name: str, description: str, schema: type[ToolArguments], handler: Callable[..., Any]
    ) -> Tool:
        return Tool(
            name=f"relay_mcp_{name}_{server.name}",
            description=f"{description} from the '{server.name}' MCP server.",
            arguments=schema,
            handler=handler,
            approved=server.approved,
            ask_by_default=server.ask_by_default,
        )

    async def resources() -> dict[str, Any]:
        entries = await collect_pages(
            lambda cursor: client.list_resources(cursor=cursor), lambda page: page.resources
        )
        try:
            templates = await collect_pages(
                lambda cursor: client.list_resource_templates(cursor=cursor),
                lambda page: page.resource_templates,
            )
        except MCPError as error:
            if error.code != METHOD_NOT_FOUND:
                raise
            templates = []
        return {
            "resources": [item.model_dump(mode="json", by_alias=True, exclude_none=True) for item in entries],
            "resourceTemplates": [
                item.model_dump(mode="json", by_alias=True, exclude_none=True) for item in templates
            ],
        }

    async def resource(uri: str) -> dict[str, Any]:
        result = await client.read_resource(uri)
        return result.model_dump(mode="json", by_alias=True, exclude_none=True)

    async def prompts() -> dict[str, Any]:
        entries = await collect_pages(
            lambda cursor: client.list_prompts(cursor=cursor), lambda page: page.prompts
        )
        return {"prompts": [
            item.model_dump(mode="json", by_alias=True, exclude_none=True) for item in entries
        ]}

    async def prompt(name: str, arguments: dict[str, str] | None = None) -> dict[str, Any]:
        result = await client.get_prompt(name, arguments)
        return result.model_dump(mode="json", by_alias=True, exclude_none=True)

    capabilities = client.server_capabilities
    if capabilities.resources is not None:
        yield make_tool(
            "resource_list", "List resource URIs and URI templates", ToolArguments,
            lambda: portal.call(resources),
        )
        yield make_tool(
            "resource_read", "Read the contents of a resource URI", ReadResourceArguments,
            lambda uri: portal.call(resource, uri),
        )
    if capabilities.prompts is not None:
        yield make_tool(
            "prompt_list", "List available prompts and their arguments", ToolArguments,
            lambda: portal.call(prompts),
        )
        yield make_tool(
            "prompt_get", "Get a prompt selected by the user", GetPromptArguments,
            lambda name, arguments=None: portal.call(prompt, name, arguments),
        )
