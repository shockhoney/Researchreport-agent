from datetime import datetime
from enum import Enum
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    COMPLETED_WITH_WARNINGS = "completed_with_warnings"
    FAILED = "failed"


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    topic: Mapped[str] = mapped_column(String(255), nullable=False)
    goal: Mapped[str] = mapped_column(String(2000), nullable=False)
    focus_points: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=JobStatus.QUEUED.value,
    )
    current_stage: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="intake_complete",
    )
    progress_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    workflow_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    template_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    template_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    template_storage_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    sources = relationship(
        "Source",
        back_populates="job",
        cascade="all, delete-orphan",
        order_by="Source.rank",
    )
    reports = relationship(
        "Report",
        back_populates="job",
        cascade="all, delete-orphan",
        order_by="Report.created_at.desc()",
    )
    user = relationship("User", back_populates="jobs")
