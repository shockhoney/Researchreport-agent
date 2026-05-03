from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class CitationEvidenceItemRead(BaseModel):
    label: str
    source_id: str
    source_title: str
    source_url: str
    source_domain: str | None = None
    search_query: str | None = None
    snippet: str | None = None


class CitationMapEntryRead(BaseModel):
    section: str
    evidence_items: list[CitationEvidenceItemRead] = Field(default_factory=list)


class ReportRead(BaseModel):
    id: str
    job_id: str
    status: str
    title: str
    summary: str | None = None
    outline_sections: list[str] = Field(default_factory=list)
    review_summary: str | None = None
    coverage_gaps: list[str] = Field(default_factory=list)
    report_quality_status: str | None = None
    markdown_content: str
    citation_map: list[CitationMapEntryRead] = Field(default_factory=list)
    source_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None


class DocumentExportRequest(BaseModel):
    template_filename: str | None = Field(default=None, max_length=255)
    template_content_base64: str | None = Field(default=None, max_length=8_000_000)
