import sys
import unittest
from pathlib import Path

from mcp import Client, StdioServerParameters

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SERVER_MODULE = "app.mcp.servers.research_server"

# Patch only outbound Wikipedia HTTP calls in the subprocess. The client
# still discovers and invokes the real tool over the MCP stdio transport.
SERVER_WITH_MOCK_WIKIPEDIA = """
import runpy
from unittest.mock import patch

import httpx


def wikipedia_response(request):
    assert request.method == "GET"
    assert request.url.host == "en.wikipedia.org"
    assert request.url.path == "/w/api.php"
    assert request.url.params["action"] == "query"
    assert request.url.params["list"] == "search"
    assert request.headers["User-Agent"].startswith("RelayMCP/")
    query = request.url.params["srsearch"]
    if query == "offline":
        return httpx.Response(503)
    if query == "no matches":
        assert request.url.params["srlimit"] == "5"
        return httpx.Response(200, json={"query": {"search": []}})
    assert query == "Python & programming"
    assert request.url.params["srlimit"] == "1"
    return httpx.Response(200, json={"query": {"search": [{
        "pageid": 23862,
        "title": "Python (programming language)",
        "snippet": '<span class="searchmatch">Python</span> &amp; other languages',
    }]}})


async_client = httpx.AsyncClient


def mock_client(**kwargs):
    return async_client(transport=httpx.MockTransport(wikipedia_response), **kwargs)


with patch("app.integrations.wikipedia.httpx.AsyncClient", side_effect=mock_client):
    runpy.run_module("app.mcp.servers.research_server", run_name="__main__")
"""


class ResearchServerTests(unittest.IsolatedAsyncioTestCase):
    def connect(self, *args):
        server = StdioServerParameters(
            command=sys.executable, args=list(args), cwd=str(PROJECT_ROOT)
        )
        return Client(server, mode="legacy", read_timeout_seconds=10)

    async def test_module_exposes_search_tool_with_input_schema(self):
        async with self.connect("-m", SERVER_MODULE) as client:
            tools = await client.list_tools()

        self.assertEqual([tool.name for tool in tools.tools], ["search_wikipedia"])
        schema = tools.tools[0].input_schema
        self.assertEqual(schema["required"], ["query"])
        self.assertEqual(schema["properties"]["limit"]["default"], 5)
        self.assertEqual(schema["properties"]["limit"]["maximum"], 20)

    async def test_call_search_tool_returns_structured_results(self):
        async with self.connect("-c", SERVER_WITH_MOCK_WIKIPEDIA) as client:
            result = await client.call_tool(
                "search_wikipedia", {"query": "  Python & programming  ", "limit": 1}
            )

        self.assertFalse(result.is_error, result.content)
        self.assertEqual(result.structured_content, {"results": [{
            "title": "Python (programming language)",
            "snippet": "Python & other languages",
            "url": "https://en.wikipedia.org/?curid=23862",
        }]})

    async def test_call_search_tool_returns_empty_results(self):
        async with self.connect("-c", SERVER_WITH_MOCK_WIKIPEDIA) as client:
            result = await client.call_tool("search_wikipedia", {"query": "no matches"})

        self.assertFalse(result.is_error, result.content)
        self.assertEqual(result.structured_content, {"results": []})

    async def test_call_search_tool_reports_invalid_input_and_http_failure(self):
        async with self.connect("-c", SERVER_WITH_MOCK_WIKIPEDIA) as client:
            for arguments, error_message in [
                ({"query": "   "}, "Search query must not be blank."),
                ({"query": "offline"}, "Wikipedia search request failed."),
            ]:
                with self.subTest(arguments=arguments):
                    result = await client.call_tool("search_wikipedia", arguments)
                    self.assertTrue(result.is_error)
                    self.assertIn(error_message, result.content[0].text)
