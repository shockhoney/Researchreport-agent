from __future__ import annotations

import httpx
import pytest

from app.providers.base import LLMProviderConfig, LLMProviderRequestError
from app.providers.openai_compatible import OpenAICompatibleChatProvider


def test_openai_compatible_provider_reports_non_json_responses(monkeypatch: pytest.MonkeyPatch):
    request = httpx.Request("POST", "https://example.com/v1/chat/completions")
    response = httpx.Response(
        200,
        headers={"content-type": "text/html"},
        text="<html><body>gateway page</body></html>",
        request=request,
    )

    class FakeClient:
        def __init__(self, *args, **kwargs):  # noqa: D401, ANN002, ANN003
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url: str, json: dict):  # noqa: ANN001
            return response

    monkeypatch.setattr(httpx, "Client", FakeClient)

    provider = OpenAICompatibleChatProvider(
        LLMProviderConfig(
            provider="bailian",
            base_url="https://example.com/v1",
            api_key="test-key",
            model_name="qwen-plus",
        )
    )

    with pytest.raises(LLMProviderRequestError) as exc_info:
        provider.generate_markdown(system_prompt="system", user_prompt="user")

    message = str(exc_info.value)
    assert "non-JSON response" in message
    assert "https://example.com/v1/chat/completions" in message
    assert "Content-Type: text/html" in message


def test_openai_compatible_provider_retries_timeout_once(monkeypatch: pytest.MonkeyPatch):
    request = httpx.Request("POST", "https://example.com/v1/chat/completions")
    response = httpx.Response(
        200,
        json={"choices": [{"message": {"content": "# Draft\n\nRecovered after retry."}}]},
        request=request,
    )

    class FakeClient:
        calls = 0

        def __init__(self, *args, **kwargs):  # noqa: D401, ANN002, ANN003
            self.timeout = kwargs.get("timeout")

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url: str, json: dict):  # noqa: ANN001
            FakeClient.calls += 1
            if FakeClient.calls == 1:
                raise httpx.ReadTimeout("read timed out", request=request)
            return response

    monkeypatch.setattr(httpx, "Client", FakeClient)

    provider = OpenAICompatibleChatProvider(
        LLMProviderConfig(
            provider="bailian",
            base_url="https://example.com/v1",
            api_key="test-key",
            model_name="qwen-plus",
            request_timeout_seconds=300,
            request_max_retries=1,
            request_retry_backoff_seconds=0,
        )
    )

    markdown = provider.generate_markdown(system_prompt="system", user_prompt="user")

    assert FakeClient.calls == 2
    assert "Recovered after retry" in markdown


def test_openai_compatible_provider_reports_timeout_after_retries(monkeypatch: pytest.MonkeyPatch):
    request = httpx.Request("POST", "https://example.com/v1/chat/completions")

    class FakeClient:
        def __init__(self, *args, **kwargs):  # noqa: D401, ANN002, ANN003
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url: str, json: dict):  # noqa: ANN001
            raise httpx.ReadTimeout("read timed out", request=request)

    monkeypatch.setattr(httpx, "Client", FakeClient)

    provider = OpenAICompatibleChatProvider(
        LLMProviderConfig(
            provider="bailian",
            base_url="https://example.com/v1",
            api_key="test-key",
            model_name="qwen-plus",
            request_timeout_seconds=123,
            request_max_retries=1,
            request_retry_backoff_seconds=0,
        )
    )

    with pytest.raises(LLMProviderRequestError) as exc_info:
        provider.generate_markdown(system_prompt="system", user_prompt="user")

    assert "timed out after 123s" in str(exc_info.value)
