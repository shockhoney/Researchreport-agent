from __future__ import annotations

import time
from typing import Any

import httpx

from app.providers.base import LLMProvider, LLMProviderConfig, LLMProviderRequestError


class OpenAICompatibleChatProvider(LLMProvider):
    def __init__(self, config: LLMProviderConfig) -> None:
        self.config = config

    def generate_markdown(self, *, system_prompt: str, user_prompt: str) -> str:
        endpoint = f"{self.config.base_url.rstrip('/')}/chat/completions"
        payload = {
            "model": self.config.model_name,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
            "User-Agent": "research-worker/0.1",
        }
        timeout = httpx.Timeout(timeout=self.config.request_timeout_seconds, connect=20.0)
        attempts = self.config.request_max_retries + 1

        for attempt in range(attempts):
            try:
                with httpx.Client(timeout=timeout, headers=headers) as client:
                    response = client.post(endpoint, json=payload)
                    response.raise_for_status()
                break
            except httpx.HTTPStatusError as exc:
                detail = self._extract_error_detail(exc.response)
                raise LLMProviderRequestError(detail) from exc
            except httpx.TimeoutException as exc:
                if attempt < attempts - 1:
                    self._sleep_before_retry(attempt)
                    continue
                raise LLMProviderRequestError(
                    f"LLM provider request timed out after {self.config.request_timeout_seconds:g}s: {exc}"
                ) from exc
            except httpx.TransportError as exc:
                if attempt < attempts - 1:
                    self._sleep_before_retry(attempt)
                    continue
                raise LLMProviderRequestError(f"LLM provider request failed: {exc}") from exc

        try:
            body = response.json()
        except ValueError as exc:
            raise LLMProviderRequestError(self._build_non_json_error(response, endpoint)) from exc

        content = self._extract_content(body)
        if not content:
            raise LLMProviderRequestError("LLM provider returned an empty completion.")

        return content

    def _sleep_before_retry(self, attempt: int) -> None:
        delay = self.config.request_retry_backoff_seconds * (attempt + 1)
        if delay > 0:
            time.sleep(delay)

    @staticmethod
    def _extract_content(body: dict[str, Any]) -> str:
        choices = body.get("choices")
        if not isinstance(choices, list) or not choices:
            return ""

        message = choices[0].get("message")
        if not isinstance(message, dict):
            return ""

        content = message.get("content")
        if isinstance(content, str):
            return content.strip()

        if isinstance(content, list):
            parts: list[str] = []
            for item in content:
                if isinstance(item, dict):
                    text = item.get("text")
                    if isinstance(text, str) and text.strip():
                        parts.append(text.strip())
            return "\n".join(parts).strip()

        return ""

    @staticmethod
    def _extract_error_detail(response: httpx.Response) -> str:
        prefix = f"LLM provider request failed with status {response.status_code}"
        try:
            body = response.json()
        except ValueError:
            preview = response.text[:200].strip()
            if preview:
                return f"{prefix}. Response preview: {preview}"
            return f"{prefix}."

        if isinstance(body, dict):
            error = body.get("error")
            if isinstance(error, dict):
                code = error.get("code")
                message = error.get("message")
                if code and message:
                    return f"{prefix}: {code} - {message}"
                if message:
                    return f"{prefix}: {message}"

            message = body.get("message")
            if isinstance(message, str) and message.strip():
                return f"{prefix}: {message.strip()}"

        return f"{prefix}."

    @staticmethod
    def _build_non_json_error(response: httpx.Response, endpoint: str) -> str:
        content_type = response.headers.get("content-type", "unknown")
        preview = response.text[:200].strip()
        detail = (
            "LLM provider returned a non-JSON response. "
            f"Expected an OpenAI-compatible chat completions payload from {endpoint}. "
            f"Content-Type: {content_type}."
        )
        if preview:
            detail = f"{detail} Response preview: {preview}"
        return detail
