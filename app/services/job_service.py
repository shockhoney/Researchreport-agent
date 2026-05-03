import re
from uuid import uuid4

from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from sqlalchemy.orm import selectinload

from app.config import Settings
from app.models.job import Job, JobStatus
from app.models.report import Report
from app.schemas.job import CreateJobRequest, JobDetailResponse, JobHistoryRead
from app.schemas.report import ReportRead
from app.schemas.trace import AgentTraceEntryRead
from app.services.language_service import normalize_output_language
from app.services.status_cache_service import StatusCacheService
from app.services.template_service import TemplateService
from app.services.workflow_service import WorkflowService


class JobService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def create_job(
        self,
        payload: CreateJobRequest,
        *,
        user_id: str | None = None,
    ) -> Job:
        job_id = str(uuid4())
        stored_template = TemplateService(self.settings).save_template(
            job_id=job_id,
            filename=payload.template_filename,
            content_base64=payload.template_content_base64,
        )
        template_filename = stored_template.filename if stored_template else payload.template_filename
        template_type = stored_template.template_type if stored_template else None
        template_storage_path = str(stored_template.storage_path) if stored_template else None

        job = Job(
            id=job_id,
            topic=payload.topic,
            goal=payload.goal,
            focus_points=payload.focus_points,
            user_id=user_id,
            status=JobStatus.QUEUED.value,
            current_stage="intake_complete",
            progress_percent=0,
            workflow_payload={},
            template_filename=template_filename,
            template_type=template_type,
            template_storage_path=template_storage_path,
        )
        self.session.add(job)
        self.session.commit()
        self.session.refresh(job)

        workflow_service = WorkflowService(session=self.session, settings=self.settings)
        job = workflow_service.bootstrap_research_workflow(job, output_language=payload.output_language)
        workflow_service.launch_job(job.id)
        if self.settings.workflow_run_mode == "inline":
            self.session.refresh(job)
        return job

    def get_job(self, job_id: str, *, user_id: str | None = None) -> Job | None:
        job = self.session.get(Job, job_id)
        if job is None or user_id is None:
            return job
        return job if job.user_id in {user_id, None} else None

    def delete_job(self, job_id: str, *, user_id: str | None = None) -> bool | None:
        job = self.get_job(job_id, user_id=user_id)
        if job is None:
            return False
        if job.status == JobStatus.RUNNING.value:
            return None

        self.session.delete(job)
        self.session.commit()
        StatusCacheService(settings=self.settings).clear(job_id)
        return True

    def resume_job(self, job_id: str, *, user_id: str | None = None) -> tuple[Job | None, str | None]:
        job = self.get_job(job_id, user_id=user_id)
        if job is None:
            return None, "not_found"

        workflow_service = WorkflowService(session=self.session, settings=self.settings)
        can_resume, reason = workflow_service.can_resume_job(job)
        if not can_resume:
            return job, reason

        return workflow_service.resume_job(job), None

    def list_recent_jobs(self, limit: int = 20, *, user_id: str | None = None) -> list[JobHistoryRead]:
        statement = select(Job).options(selectinload(Job.reports))
        if user_id is not None:
            statement = statement.where(or_(Job.user_id == user_id, Job.user_id.is_(None)))
        statement = statement.order_by(Job.created_at.desc(), Job.id.desc()).limit(limit)
        jobs = self.session.scalars(statement).all()
        return [self._build_job_history_item(job) for job in jobs]

    def get_latest_report(self, job_id: str) -> Report | None:
        job = self.get_job(job_id)
        if job is None or not job.reports:
            return None
        return job.reports[0]

    @staticmethod
    def build_report_export_filename(report: Report) -> str:
        base_name = report.title.strip() or "research-report"
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", base_name).strip("-").lower()
        slug = slug or "research-report"
        return f"{slug}.md"

    def build_job_detail_response(
        self,
        job: Job,
        *,
        api_url: str,
        status_url: str,
        frontend_path: str,
    ) -> JobDetailResponse:
        workflow_service = WorkflowService(session=self.session, settings=self.settings)
        snapshot = workflow_service.build_state_snapshot(job)
        output_language = normalize_output_language(snapshot.get("output_language"))
        return JobDetailResponse(
            id=job.id,
            topic=job.topic,
            goal=job.goal,
            focus_points=job.focus_points,
            status=job.status,
            current_stage=job.current_stage,
            progress_percent=job.progress_percent,
            output_language=output_language,
            error_message=job.error_message,
            active_role=snapshot.get("active_role"),
            active_role_label=snapshot.get("active_role_label"),
            plan_version=snapshot.get("plan_version"),
            review_iteration=snapshot.get("review_iteration"),
            decision_summary=snapshot.get("decision_summary"),
            pending_action=snapshot.get("pending_action"),
            last_review_outcome=snapshot.get("last_review_outcome"),
            template_type=job.template_type,
            template_filename=job.template_filename,
            template_storage_path=job.template_storage_path,
            query_plan=snapshot.get("queries", []),
            source_count=snapshot.get("source_count", 0),
            fetched_source_count=snapshot.get("fetched_source_count", 0),
            failed_source_count=snapshot.get("failed_source_count", 0),
            sources=snapshot.get("source_preview", []),
            report=snapshot.get("report"),
            api_url=api_url,
            status_url=status_url,
            frontend_path=frontend_path,
        )

    def build_report_response(self, job: Job, report: Report) -> ReportRead:
        workflow_service = WorkflowService(session=self.session, settings=self.settings)
        payload = workflow_service.get_workflow_payload(job)
        coverage_gaps = payload.get("coverage_gaps")
        return workflow_service.report_service.to_report_read(
            report,
            review_summary=payload.get("review_summary"),
            coverage_gaps=[str(item) for item in coverage_gaps] if isinstance(coverage_gaps, list) else [],
            report_quality_status=payload.get("report_quality_status"),
        )

    def build_trace_response(self, job: Job) -> list[AgentTraceEntryRead]:
        workflow_service = WorkflowService(session=self.session, settings=self.settings)
        return workflow_service.build_trace_response(job)

    def build_report_markdown_filename(self, job: Job) -> str:
        workflow_service = WorkflowService(session=self.session, settings=self.settings)
        return workflow_service.report_service.build_markdown_export_filename(job)

    def build_markdown_report_content(self, report: Report) -> str:
        workflow_service = WorkflowService(session=self.session, settings=self.settings)
        return workflow_service.report_service.strip_sources_appendix(report.content_md or "")

    @staticmethod
    def _build_job_history_item(job: Job) -> JobHistoryRead:
        latest_report = job.reports[0] if job.reports else None
        output_language = normalize_output_language((job.workflow_payload or {}).get("output_language"))
        return JobHistoryRead(
            id=job.id,
            topic=job.topic,
            goal=job.goal,
            focus_points=job.focus_points,
            status=job.status,
            current_stage=job.current_stage,
            progress_percent=job.progress_percent,
            output_language=output_language,
            error_message=job.error_message,
            report_title=latest_report.title if latest_report else None,
            report_status=latest_report.status if latest_report else None,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )
