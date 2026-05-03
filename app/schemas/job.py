from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.language_service import DEFAULT_OUTPUT_LANGUAGE, OutputLanguage


class SourcePreviewRead(BaseModel):
    id: str
    url: str
    title: str | None = None
    domain: str | None = None
    status: str
    search_query: str | None = None
    search_score: float | None = None
    word_count: int = 0


class ReportSummaryRead(BaseModel):
    id: str
    status: str
    title: str
    summary: str | None = None
    outline_sections: list[str] = Field(default_factory=list)
    review_summary: str | None = None
    coverage_gaps: list[str] = Field(default_factory=list)
    report_quality_status: str | None = None


class CreateJobRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=255)
    goal: str = Field(min_length=10, max_length=2000)
    focus_points: list[str] = Field(min_length=1, max_length=12)
    output_language: OutputLanguage = DEFAULT_OUTPUT_LANGUAGE
    template_filename: str | None = Field(default=None, max_length=255)
    template_content_base64: str | None = Field(default=None, max_length=8_000_000, exclude=True)

    @field_validator("topic", "goal")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field cannot be empty.")
        return cleaned

    @field_validator("focus_points", mode="before")
    @classmethod
    def normalize_focus_points(cls, value: list[str] | str) -> list[str]:
        if isinstance(value, str):
            raw_items = value.splitlines()
        else:
            raw_items = value

        normalized = []
        for item in raw_items:
            cleaned = str(item).strip().lstrip("-").strip()
            if cleaned:
                normalized.append(cleaned)

        if not normalized:
            raise ValueError("Please provide at least one focus point.")

        return normalized


class CreateJobResponse(BaseModel):
    job_id: str
    status: str
    current_stage: str
    progress_percent: int
    output_language: OutputLanguage = DEFAULT_OUTPUT_LANGUAGE
    template_type: str | None = None
    template_filename: str | None = None
    api_url: str
    status_url: str
    frontend_path: str


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    topic: str
    goal: str
    focus_points: list[str]
    status: str
    current_stage: str
    progress_percent: int
    output_language: OutputLanguage = DEFAULT_OUTPUT_LANGUAGE
    error_message: str | None = None
    active_role: str | None = None
    active_role_label: str | None = None
    plan_version: int | None = None
    review_iteration: int | None = None
    decision_summary: str | None = None
    pending_action: str | None = None
    last_review_outcome: str | None = None
    template_type: str | None = None
    template_filename: str | None = None
    template_storage_path: str | None = None
    query_plan: list[str] = Field(default_factory=list)
    source_count: int = 0
    fetched_source_count: int = 0
    failed_source_count: int = 0
    sources: list[SourcePreviewRead] = Field(default_factory=list)
    report: ReportSummaryRead | None = None


class JobDetailResponse(JobRead):
    api_url: str
    status_url: str
    frontend_path: str


class JobHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    topic: str
    goal: str
    focus_points: list[str]
    status: str
    current_stage: str
    progress_percent: int
    output_language: OutputLanguage = DEFAULT_OUTPUT_LANGUAGE
    error_message: str | None = None
    report_title: str | None = None
    report_status: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
