from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import httpx

from app.config import Settings


TAVILY_SEARCH_URL = "https://api.tavily.com/search"


@dataclass(frozen=True)
class TavilySearchHit:
    query: str
    title: str
    url: str
    snippet: str | None = None


class TavilySearchClient:
    def __init__(
        self,
        settings: Settings,
        *,
        http_client_factory: Callable[[], httpx.Client] | None = None,
    ) -> None:
        self.settings = settings
        self.http_client_factory = http_client_factory or self._default_http_client_factory

    def search(self, queries: list[str], *, max_results: int = 3) -> tuple[list[TavilySearchHit], list[str]]:
        api_key = self.settings.tavily_api_key.strip()
        if not api_key:
            return [], ["Tavily API key is not configured, so live web discovery is skipped."]

        hits: list[TavilySearchHit] = []
        with self.http_client_factory() as client:
            for query in queries:
                response = client.post(
                    TAVILY_SEARCH_URL,
                    json={
                        "api_key": api_key,
                        "query": query,
                        "topic": "general",
                        "search_depth": "basic",
                        "max_results": max_results,
                        "include_answer": False,
                        "include_images": False,
                        "include_raw_content": False,
                    },
                )
                try:
                    response.raise_for_status()
                except httpx.HTTPError as exc:  # pragma: no cover - depends on external network.
                    raise RuntimeError(f"Tavily search failed: {exc}") from exc

                payload = response.json()
                for item in payload.get("results", []):
                    url = str(item.get("url") or "").strip()
                    title = str(item.get("title") or url or "Untitled source").strip()
                    if not url:
                        continue
                    snippet = str(item.get("content") or "").strip() or None
                    hits.append(
                        TavilySearchHit(
                            query=query,
                            title=title,
                            url=url,
                            snippet=snippet,
                        )
                    )

        return hits, []

    @staticmethod
    def _default_http_client_factory() -> httpx.Client:
        return httpx.Client(
            follow_redirects=True,
            timeout=20.0,
            headers={
                "Accept": "application/json",
                "User-Agent": "research-worker/0.1",
            },
        )
