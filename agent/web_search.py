"""Web search: Tavily or Serper when a key is set, otherwise DuckDuckGo."""
from typing import Dict, List

import httpx
from ddgs import DDGS
from ddgs.exceptions import DDGSException

from config import settings


def search(query: str, limit: int = 5) -> List[Dict[str, str]]:
    if settings.tavily_api_key:
        r = httpx.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {settings.tavily_api_key}"},
            json={"query": query, "max_results": limit},
            timeout=20.0,
        )
        r.raise_for_status()
        return [
            {"title": i["title"], "url": i["url"], "text": i["content"]}
            for i in r.json().get("results", [])
        ]
    if settings.serper_api_key:
        r = httpx.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": settings.serper_api_key},
            json={"q": query, "num": limit},
            timeout=20.0,
        )
        r.raise_for_status()
        return [
            {"title": i["title"], "url": i["link"], "text": i.get("snippet", "")}
            for i in r.json().get("organic", [])[:limit]
        ]
    try:
        results = DDGS(timeout=15).text(query, max_results=limit)
    except DDGSException as exc:
        if "no results" in str(exc).lower():
            return []
        raise
    return [{"title": i["title"], "url": i["href"], "text": i["body"]} for i in results]
