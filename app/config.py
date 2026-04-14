from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    app_name: str = "Research Worker"
    app_env: str = "development"
    debug: bool = True
    database_url: str | None = None
    redis_url: str = "redis://127.0.0.1:6379/0"
    redis_status_ttl_seconds: int = 86400
    redis_event_buffer_size: int = 50
    redis_run_lock_ttl_seconds: int = 900
    data_dir: Path = BASE_DIR / "data"
    upload_dir: Path = BASE_DIR / "data" / "uploads"
    export_dir: Path = BASE_DIR / "data" / "exports"
    chroma_persist_dir: Path = BASE_DIR / "data" / "chroma"
    chroma_chunk_size_words: int = 180
    chroma_chunk_overlap_words: int = 40
    frontend_dir: Path = BASE_DIR / "frontend"
    frontend_dev_url: str = "http://127.0.0.1:5173"
    frontend_public_url: str | None = None
    frontend_allowed_origins: tuple[str, ...] = (
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    )
    workflow_run_mode: Literal["background", "inline"] = "background"
    llm_provider: Literal["bailian", "openai_compatible"] = "bailian"
    llm_bailian_region: Literal["beijing", "singapore", "virginia", "hongkong"] = "beijing"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model_name: str = ""
    tavily_api_key: str = ""
    allowed_template_extensions: tuple[str, ...] = Field(default=(".md", ".txt", ".docx"))

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="RAG_APP_",
        extra="ignore",
    )

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url

        db_path = self.data_dir / "app.db"
        return f"sqlite:///{db_path}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
