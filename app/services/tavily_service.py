from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

from app.config import Settings


class TavilySearchConfigurationError(RuntimeError):
    """Raised when Tavily search is requested without an API key."""


class TavilySearchRequestError(RuntimeError):
    """Raised when Tavily returns an unsuccessful response."""


@dataclass(frozen=True)
class TavilySearchHit:
    query: str
    rank: int
    title: str
    url: str
    domain: str | None
    snippet: str | None
    score: float | None


class TavilySearchService:
    endpoint = "https://api.tavily.com/search"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def search_queries(self, queries: list[str], *, max_results_per_query: int = 3) -> list[TavilySearchHit]:
        api_key = self.settings.tavily_api_key.strip()
        if not api_key:
            raise TavilySearchConfigurationError(
                "Tavily search is not configured. Set RAG_APP_TAVILY_API_KEY before running jobs."
            )

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "research-worker/0.1",
        }
        seen_urls: set[str] = set()
        hits: list[TavilySearchHit] = []

        with httpx.Client(timeout=20.0, headers=headers) as client:
            for query in queries:
                payload = {
                    "query": query,
                    "search_depth": "basic",
                    "topic": "general",
                    "include_answer": False,
                    "include_raw_content": False,
                    "include_usage": True,
                    "max_results": max_results_per_query,
                }
                response = client.post(self.endpoint, json=payload)
                try:
                    response.raise_for_status()
                except httpx.HTTPStatusError as exc:
                    raise TavilySearchRequestError(
                        f"Tavily search failed with status {exc.response.status_code}."
                    ) from exc

                body = response.json()
                for rank, result in enumerate(body.get("results", []), start=1):
                    url = str(result.get("url", "")).strip()
                    title = str(result.get("title", "")).strip()
                    if not url or not title or url in seen_urls:
                        continue

                    seen_urls.add(url)
                    hits.append(
                        TavilySearchHit(
                            query=query,
                            rank=rank,
                            title=title,
                            url=url,
                            domain=self._resolve_domain(url),
                            snippet=self._normalize_snippet(result.get("content")),
                            score=self._coerce_score(result.get("score")),
                        )
                    )

        return hits

    @staticmethod
    def _resolve_domain(url: str) -> str | None:
        hostname = urlparse(url).hostname
        return hostname.lower() if hostname else None

    @staticmethod
    def _normalize_snippet(value: object) -> str | None:
        if value is None:
            return None
        text = " ".join(str(value).split())
        return text or None

    @staticmethod
    def _coerce_score(value: object) -> float | None:
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None
