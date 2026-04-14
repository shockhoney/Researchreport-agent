from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class AgentTraceEntryRead(BaseModel):
    role: str
    stage: str
    summary: str
    metadata: dict[str, Any] | None = None
    role_label: str | None = None
    timestamp: str | None = None
