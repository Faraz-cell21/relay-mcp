"""Serve the Wikipedia search tool to MCP clients over stdio."""

from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from app.integrations import wikipedia

server = MCPServer("Relay Research")


class SearchResults(BaseModel):
    results: list[wikipedia.SearchHit]


@server.resource("relay://research/report-guide")
def report_guide() -> str:
    """Describe the structure and sourcing of a short research report."""
    return (
        "Start with a short summary, then give the findings and a list of sources. "
        "Link findings to their sources and identify questions the sources leave open."
    )


@server.prompt()
def research_brief(topic: str) -> str:
    """Prepare a short, sourced research brief on a topic."""
    return (
        f"Prepare a research brief on this topic: {topic!r}. "
        "Read relay://research/report-guide for the report structure. "
        "Use the Wikipedia search tool and cite the articles you used."
    )


@server.tool()
async def search_wikipedia(
    query: Annotated[str, Field(min_length=1, description="Text to search for")],
    limit: Annotated[int, Field(ge=1, le=wikipedia.MAX_LIMIT)] = wikipedia.DEFAULT_LIMIT,
) -> SearchResults:
    """Search English Wikipedia for articles and return titles, snippets and links."""
    try:
        hits = await wikipedia.search_wikipedia(query, limit)
    except (ValueError, wikipedia.WikipediaSearchError) as exc:
        raise ToolError(str(exc)) from exc
    return SearchResults(results=hits)


if __name__ == "__main__":
    server.run(transport="stdio")
