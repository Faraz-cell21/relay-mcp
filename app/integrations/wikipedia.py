"""Search English Wikipedia through the MediaWiki Action API."""

import re
from html import unescape

import httpx
from pydantic import BaseModel

API_URL = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "RelayMCP/0.1 (https://github.com/Faraz-cell21/relay-mcp)"
DEFAULT_LIMIT = 5
MAX_LIMIT = 20


class SearchHit(BaseModel):
    title: str
    snippet: str
    url: str


class WikipediaSearchError(RuntimeError):
    """A request to Wikipedia failed or returned an unusable response."""


async def search_wikipedia(query: str, limit: int = DEFAULT_LIMIT) -> list[SearchHit]:
    """Return article titles, plain-text snippets and links."""
    query = query.strip()
    if not query:
        raise ValueError("Search query must not be blank.")
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"Result limit must be between 1 and {MAX_LIMIT}.")

    params = {
        "action": "query",
        "list": "search",
        "format": "json",
        "srsearch": query,
        "srlimit": limit,
    }
    try:
        async with httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT}, timeout=10.0
        ) as client:
            response = await client.get(API_URL, params=params)
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise WikipediaSearchError("Wikipedia search request failed.") from exc

    try:
        hits = response.json()["query"]["search"]
        if not isinstance(hits, list):
            raise TypeError("Expected a list of search hits.")
        return [
            SearchHit(
                title=hit["title"],
                snippet=unescape(re.sub(r"<[^>]*>", "", hit["snippet"])),
                url=f"https://en.wikipedia.org/?curid={int(hit['pageid'])}",
            )
            for hit in hits
        ]
    except (KeyError, TypeError, ValueError) as exc:
        raise WikipediaSearchError("Wikipedia returned an invalid search response.") from exc
