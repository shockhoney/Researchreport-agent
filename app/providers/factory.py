from app.config import Settings
from app.providers.base import LLMProvider, LLMProviderConfig, LLMProviderNotConfiguredError
from app.providers.openai_compatible import OpenAICompatibleChatProvider


BAILIAN_BASE_URLS = {
    "beijing": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "singapore": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    "virginia": "https://dashscope-us.aliyuncs.com/compatible-mode/v1",
    "hongkong": "https://cn-hongkong.dashscope.aliyuncs.com/compatible-mode/v1",
}


def build_provider_config(settings: Settings) -> LLMProviderConfig:
    base_url = settings.llm_base_url.strip()
    if not base_url and settings.llm_provider == "bailian":
        base_url = BAILIAN_BASE_URLS[settings.llm_bailian_region]

    return LLMProviderConfig(
        provider=settings.llm_provider,
        base_url=base_url,
        api_key=settings.llm_api_key.strip(),
        model_name=settings.llm_model_name.strip(),
        request_timeout_seconds=max(1.0, float(settings.llm_request_timeout_seconds)),
        request_max_retries=max(0, int(settings.llm_request_max_retries)),
        request_retry_backoff_seconds=max(0.0, float(settings.llm_request_retry_backoff_seconds)),
    )


def build_provider(settings: Settings) -> LLMProvider:
    config = build_provider_config(settings)
    if not config.is_configured:
        raise LLMProviderNotConfiguredError(
            "LLM drafting is not configured. For Alibaba Bailian, set RAG_APP_LLM_API_KEY and RAG_APP_LLM_MODEL_NAME, or override RAG_APP_LLM_BASE_URL if you are not using the default regional endpoint."
        )
    return OpenAICompatibleChatProvider(config)
