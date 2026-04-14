from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CreatePresentationRequest(BaseModel):
    user_prompt: str = Field(min_length=3, max_length=4000)

    @field_validator("user_prompt")
    @classmethod
    def strip_user_prompt(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field cannot be empty.")
        return cleaned


class PresentationSlideRead(BaseModel):
    title: str
    bullets: list[str] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)
    notes: str | None = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Slide title cannot be empty.")
        return cleaned

    @field_validator("bullets", "citations", mode="before")
    @classmethod
    def normalize_text_lists(cls, value: list[str] | None) -> list[str]:
        if value is None:
            return []
        normalized: list[str] = []
        for item in value:
            cleaned = str(item).strip()
            if cleaned:
                normalized.append(cleaned)
        return normalized[:6]

    @field_validator("notes")
    @classmethod
    def strip_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class PresentationDeckRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str
    subtitle: str | None = None
    slides: list[PresentationSlideRead] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def strip_deck_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Presentation title cannot be empty.")
        return cleaned

    @field_validator("subtitle")
    @classmethod
    def strip_subtitle(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class PresentationExportRead(BaseModel):
    job_id: str
    report_id: str
    status: str
    title: str
    file_name: str
    download_url: str
    slide_count: int
    generation_mode: str
