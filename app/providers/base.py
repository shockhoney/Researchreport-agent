from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LLMProviderConfig:
    provider: str
    base_url: str
    api_key: str
    model_name: str

    @property
    def is_configured(self) -> bool:
        return bool(self.base_url and self.api_key and self.model_name)


class LLMProviderNotConfiguredError(RuntimeError):
    """Raised when a workflow step needs a provider that the user has not configured yet."""


class LLMProviderRequestError(RuntimeError):
    """Raised when an external LLM provider request fails."""


class LLMProvider(Protocol):
    def generate_markdown(self, *, system_prompt: str, user_prompt: str) -> str:
        """Return markdown content for the supplied prompts."""
