from app.config import Settings
from app.providers.factory import build_provider_config


def test_bailian_provider_uses_default_beijing_endpoint_when_base_url_is_empty():
    settings = Settings(
        llm_provider="bailian",
        llm_bailian_region="beijing",
        llm_base_url="",
        llm_api_key="test-key",
        llm_model_name="qwen-plus",
    )

    config = build_provider_config(settings)

    assert config.provider == "bailian"
    assert config.base_url == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    assert config.is_configured is True


def test_custom_openai_compatible_base_url_is_preserved():
    settings = Settings(
        llm_provider="openai_compatible",
        llm_base_url="https://example.com/v1",
        llm_api_key="test-key",
        llm_model_name="custom-model",
        llm_request_timeout_seconds=300,
        llm_request_max_retries=2,
        llm_request_retry_backoff_seconds=0,
    )

    config = build_provider_config(settings)

    assert config.provider == "openai_compatible"
    assert config.base_url == "https://example.com/v1"
    assert config.model_name == "custom-model"
    assert config.request_timeout_seconds == 300
    assert config.request_max_retries == 2
    assert config.request_retry_backoff_seconds == 0
