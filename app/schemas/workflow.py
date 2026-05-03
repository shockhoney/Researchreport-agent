from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.job import ReportSummaryRead, SourcePreviewRead
from app.services.language_service import DEFAULT_OUTPUT_LANGUAGE, OutputLanguage


class WorkflowStepRead(BaseModel):
    key: str
    label: str
    description: str
    progress_percent: int
    state: Literal["completed", "current", "pending", "failed"]


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    current_stage: str
    output_language: OutputLanguage = DEFAULT_OUTPUT_LANGUAGE
    current_stage_label: str
    current_stage_description: str
    current_stage_order: int
    total_stages: int
    progress_percent: int
    error_message: str | None = None
    active_role: str | None = None
    active_role_label: str | None = None
    plan_version: int | None = None
    review_iteration: int | None = None
    decision_summary: str | None = None
    pending_action: str | None = None
    last_review_outcome: str | None = None
    queries: list[str] = Field(default_factory=list)
    source_count: int = 0
    fetched_source_count: int = 0
    failed_source_count: int = 0
    sources: list[SourcePreviewRead] = Field(default_factory=list)
    report: ReportSummaryRead | None = None
    steps: list[WorkflowStepRead]
    status_url: str | None = None
    api_url: str | None = None
    frontend_path: str | None = None
