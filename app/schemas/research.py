from __future__ import annotations

from pydantic import BaseModel


class SourceSummaryRead(BaseModel):
    id: str
    title: str
    url: str
    domain: str | None = None
    query: str
    snippet: str | None = None
    status: str
    rank: int
    relevance_score: float | None = None


class ReportSummaryRead(BaseModel):
    id: str
    title: str
    status: str
    outline: list[str]
    source_count: int
    citation_count: int


class WorkflowErrorRead(BaseModel):
    message: str
