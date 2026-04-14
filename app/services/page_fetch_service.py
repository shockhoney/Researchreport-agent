from __future__ import annotations

from dataclasses import dataclass
from html import unescape
import re

import httpx


SCRIPT_RE = re.compile(r"<(script|style|noscript)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
TAG_RE = re.compile(r"<[^>]+>")
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
SPACE_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class PageFetchResult:
    url: str
    title: str | None
    cleaned_text: str | None
    http_status: int | None
    error_message: str | None

    @property
    def status(self) -> str:
        return "cleaned" if self.cleaned_text else "failed"


class PageFetchService:
    def fetch(self, url: str) -> PageFetchResult:
        headers = {"User-Agent": "research-worker/0.1"}

        try:
            with httpx.Client(timeout=20.0, follow_redirects=True, headers=headers) as client:
                response = client.get(url)
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            return PageFetchResult(
                url=url,
                title=None,
                cleaned_text=None,
                http_status=exc.response.status_code,
                error_message=f"Fetch failed with status {exc.response.status_code}.",
            )
        except httpx.HTTPError as exc:
            return PageFetchResult(
                url=url,
                title=None,
                cleaned_text=None,
                http_status=None,
                error_message=f"Fetch failed: {exc.__class__.__name__}.",
            )

        content_type = response.headers.get("content-type", "").lower()
        if "html" not in content_type and "text/plain" not in content_type:
            return PageFetchResult(
                url=url,
                title=None,
                cleaned_text=None,
                http_status=response.status_code,
                error_message=f"Unsupported content type: {content_type or 'unknown'}.",
            )

        body = response.text
        cleaned_text = self._clean_document(body)
        title = self._extract_title(body)
        if not cleaned_text:
            return PageFetchResult(
                url=url,
                title=title,
                cleaned_text=None,
                http_status=response.status_code,
                error_message="No readable text extracted from the page.",
            )

        return PageFetchResult(
            url=url,
            title=title,
            cleaned_text=cleaned_text[:12000],
            http_status=response.status_code,
            error_message=None,
        )

    @classmethod
    def _clean_document(cls, document: str) -> str | None:
        without_scripts = SCRIPT_RE.sub(" ", document)
        without_tags = TAG_RE.sub(" ", without_scripts)
        normalized = SPACE_RE.sub(" ", unescape(without_tags)).strip()
        return normalized or None

    @staticmethod
    def _extract_title(document: str) -> str | None:
        match = TITLE_RE.search(document)
        if not match:
            return None
        title = SPACE_RE.sub(" ", unescape(match.group(1))).strip()
        return title or None
