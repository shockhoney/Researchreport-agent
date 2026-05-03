from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import session_scope
from app.graph.builder import build_research_workflow_blueprint
from app.graph.runtime import AgentWorkflowRuntime
from app.graph.state import FINAL_STAGE_KEY, RESEARCH_WORKFLOW_STAGES, STAGE_BY_KEY, ResearchGraphState
from app.graph.workflow_text import get_role_label, get_stage_copy
from app.models.job import Job, JobStatus
from app.models.report import Report
from app.models.source import Source, SourceStatus
from app.providers.base import LLMProviderRequestError
from app.providers.factory import build_provider_config
from app.schemas.job import ReportSummaryRead, SourcePreviewRead
from app.schemas.trace import AgentTraceEntryRead
from app.schemas.workflow import JobStatusResponse, WorkflowStepRead
from app.services.evidence_memory_service import EvidenceMemoryService
from app.services.language_service import OutputLanguage, normalize_output_language
from app.services.page_fetch_service import PageFetchService
from app.services.report_service import ReportService
from app.services.research_planning_service import ResearchPlanningService
from app.services.status_cache_service import StatusCacheService
from app.services.template_service import TemplateService
from app.services.tavily_service import TavilySearchConfigurationError, TavilySearchRequestError, TavilySearchService


class WorkflowService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.blueprint = build_research_workflow_blueprint()
        self.research_planning_service = ResearchPlanningService()
        self.tavily_search_service = TavilySearchService(settings=settings)
        self.page_fetch_service = PageFetchService()
        self.report_service = ReportService()
        self.evidence_memory_service = EvidenceMemoryService(settings=settings)
        self.status_cache_service = StatusCacheService(settings=settings)
        self.provider_config = build_provider_config(settings)
        self.runtime = AgentWorkflowRuntime(self)

    def bootstrap_research_workflow(self, job: Job, *, output_language: object = None) -> Job:
        initial_stage = RESEARCH_WORKFLOW_STAGES[0]
        language = normalize_output_language(output_language)
        _label, _description, initial_role_label = get_stage_copy(initial_stage, language)
        payload = self._workflow_payload(job)
        payload.update(
            {
                "output_language": language,
                "notes": list(self.blueprint.notes),
                "normalized_topic": "",
                "normalized_goal": "",
                "normalized_focus_points": [],
                "plan_version": 0,
                "review_iteration": 0,
                "queries": [],
                "latest_queries": [],
                "query_history": [],
                "query_clusters": [],
                "information_gaps": [],
                "section_plan": [],
                "candidate_source_ids": [],
                "approved_source_ids": [],
                "report_id": None,
                "drafting_mode": None,
                "evidence_memory": None,
                "evidence_retrieval": None,
                "runtime_cache": None,
                "active_role": initial_stage.active_role,
                "active_role_label": initial_role_label,
                "decision_summary": (
                    "Planner Agent 会把输入整理成结构化调研上下文。"
                    if language == "zh"
                    else "PlannerAgent will normalize the intake into a structured job context."
                ),
                "pending_action": (
                    "规范化输入，并准备第一版调研计划。"
                    if language == "zh"
                    else "Normalize the intake and prepare the first research plan."
                ),
                "last_review_outcome": None,
                "review_summary": None,
                "coverage_gaps": [],
                "report_quality_status": None,
                "agent_trace": [],
            }
        )
        job.status = JobStatus.RUNNING.value
        job.current_stage = initial_stage.key
        job.progress_percent = initial_stage.progress_percent
        job.error_message = None
        job.workflow_payload = payload
        self.session.add(job)
        self.session.commit()
        self.session.refresh(job)
        self.build_agent_graph_state(job, publish_runtime_event=True)
        return job

    def launch_job(self, job_id: str, *, resume: bool = False) -> None:
        owner_token = f"run-{uuid4()}"
        if self.settings.workflow_run_mode == "inline":
            self.run_job(job_id, owner_token=owner_token, resume=resume)
            return

        worker = threading.Thread(
            target=self.run_job_in_new_session,
            args=(job_id, self.settings, owner_token, resume),
            daemon=True,
            name=f"research-job-{job_id[:8]}",
        )
        worker.start()

    @classmethod
    def run_job_in_new_session(cls, job_id: str, settings: Settings, owner_token: str, resume: bool = False) -> None:
        with session_scope(settings) as session:
            cls(session=session, settings=settings).run_job(job_id, owner_token=owner_token, resume=resume)

    def run_job(self, job_id: str, *, owner_token: str, resume: bool = False) -> None:
        job = self.session.get(Job, job_id)
        if job is None or self._is_completed_status(job.status):
            return
        if not self.status_cache_service.acquire_run_lock(job_id, owner_token):
            return

        try:
            state = self.build_agent_graph_state(job)
            if resume:
                self.runtime.resume(state)
            else:
                self.runtime.run(state)
        except Exception as exc:
            failed_job = self.require_job(job_id)
            self._transition_job(
                failed_job,
                current_stage=failed_job.current_stage or RESEARCH_WORKFLOW_STAGES[0].key,
                progress_percent=failed_job.progress_percent or RESEARCH_WORKFLOW_STAGES[0].progress_percent,
                status=JobStatus.FAILED.value,
                error_message=self._build_error_message(exc, failed_job),
            )
            language = self.get_output_language(failed_job)
            self.update_workflow_payload(
                failed_job,
                decision_summary=(
                    f"工作流在 {failed_job.current_stage} 阶段失败。"
                    if language == "zh"
                    else f"Workflow failed during {failed_job.current_stage}."
                ),
                pending_action=(
                    "查看错误信息，修复配置或运行时问题后再重试。"
                    if language == "zh"
                    else "Review the error message, fix the configuration or runtime issue, and retry."
                ),
            )
            self.build_agent_graph_state(failed_job, publish_runtime_event=True)
        finally:
            self.status_cache_service.release_run_lock(job_id, owner_token)

    def resume_job(self, job: Job) -> Job:
        language = self.get_output_language(job)
        self._transition_job(
            job,
            current_stage=job.current_stage or RESEARCH_WORKFLOW_STAGES[0].key,
            progress_percent=job.progress_percent or STAGE_BY_KEY.get(job.current_stage, RESEARCH_WORKFLOW_STAGES[0]).progress_percent,
            status=JobStatus.RUNNING.value,
            error_message=None,
        )
        self.update_workflow_payload(
            job,
            decision_summary=(
                f"正在从 {job.current_stage} 阶段继续执行。"
                if language == "zh"
                else f"Resuming execution from the {job.current_stage} stage."
            ),
            pending_action=(
                "复用已保存的调研计划、证据和报告草稿，只重跑中断阶段及其后续步骤。"
                if language == "zh"
                else "Reusing saved plan, evidence, and report draft state; rerunning only the interrupted stage and later steps."
            ),
        )
        self.build_agent_graph_state(job, publish_runtime_event=True)
        self.launch_job(job.id, resume=True)
        if self.settings.workflow_run_mode == "inline":
            self.session.refresh(job)
        return job

    def can_resume_job(self, job: Job) -> tuple[bool, str | None]:
        if self._is_completed_status(job.status):
            return False, "completed"
        if job.status == JobStatus.RUNNING.value and not self._is_stale_running_job(job):
            return False, "running"
        return True, None

    def get_status_response(self, job: Job) -> JobStatusResponse:
        self.session.refresh(job)
        snapshot = self._load_cached_state(job) or self.build_state_snapshot(job)
        return self._build_status_response_from_snapshot(job, snapshot)

    def build_state_snapshot(self, job: Job) -> ResearchGraphState:
        return self.build_agent_graph_state(job)

    def build_agent_graph_state(self, job: Job, *, publish_runtime_event: bool = False) -> ResearchGraphState:
        payload = self._workflow_payload(job)
        all_sources = self.load_sources(job.id)
        preview = [self._to_source_preview(source) for source in all_sources[:5]]
        fetched_count = sum(
            1 for source in all_sources if source.status in {SourceStatus.CLEANED.value, SourceStatus.RANKED.value}
        )
        failed_count = sum(1 for source in all_sources if source.status == SourceStatus.FAILED.value)
        stage = STAGE_BY_KEY.get(job.current_stage, RESEARCH_WORKFLOW_STAGES[0])
        language = self.get_output_language(job)
        active_role = str(payload.get("active_role") or stage.active_role)
        _stage_label, _stage_description, stage_role_label = get_stage_copy(stage, language)
        active_role_label = get_role_label(active_role, language) or stage_role_label

        snapshot = ResearchGraphState(
            job_id=job.id,
            topic=job.topic,
            goal=job.goal,
            focus_points=list(job.focus_points or []),
            output_language=language,
            normalized_topic=str(payload.get("normalized_topic") or ""),
            normalized_goal=str(payload.get("normalized_goal") or ""),
            normalized_focus_points=[str(item) for item in payload.get("normalized_focus_points", [])],
            status=job.status,
            current_stage=job.current_stage,
            progress_percent=job.progress_percent,
            error_message=job.error_message,
            active_role=active_role,
            active_role_label=active_role_label,
            plan_version=int(payload.get("plan_version", 0) or 0),
            review_iteration=int(payload.get("review_iteration", 0) or 0),
            decision_summary=self._optional_string(payload.get("decision_summary")),
            pending_action=self._optional_string(payload.get("pending_action")),
            last_review_outcome=self._optional_string(payload.get("last_review_outcome")),
            queries=self._string_list(payload.get("latest_queries") or payload.get("queries") or []),
            latest_queries=self._string_list(payload.get("latest_queries", [])),
            query_history=self._string_list(payload.get("query_history", [])),
            query_clusters=self._dict_list(payload.get("query_clusters", [])),
            information_gaps=self._string_list(payload.get("information_gaps", [])),
            section_plan=self._string_list(payload.get("section_plan", [])),
            source_count=len(all_sources),
            fetched_source_count=fetched_count,
            failed_source_count=failed_count,
            candidate_source_ids=self._string_list(payload.get("candidate_source_ids", [])),
            approved_source_ids=self._string_list(payload.get("approved_source_ids", [])),
            source_preview=preview,
            report=self._load_report_summary(job.id, payload),
            review_summary=self._optional_string(payload.get("review_summary")),
            coverage_gaps=self._string_list(payload.get("coverage_gaps", [])),
            report_quality_status=self._optional_string(payload.get("report_quality_status")),
            agent_trace=self._trace_payload(payload.get("agent_trace", [])),
            metadata={
                "notes": self._string_list(payload.get("notes", [])),
                "drafting_mode": payload.get("drafting_mode"),
                "top_domains": self._string_list(payload.get("top_domains", [])),
                "evidence_memory": payload.get("evidence_memory"),
                "evidence_retrieval": payload.get("evidence_retrieval"),
                "runtime_cache": payload.get("runtime_cache"),
            },
        )
        self._cache_state(job, snapshot, publish_runtime_event=publish_runtime_event)
        return snapshot

    def require_job(self, job_id: str) -> Job:
        job = self.session.get(Job, job_id)
        if job is None:
            raise RuntimeError("Job not found.")
        return job

    def set_stage_context(
        self,
        job: Job,
        stage_key: str,
        *,
        active_role: str,
        active_role_label: str,
        decision_summary: str,
        pending_action: str,
    ) -> Job:
        self._transition_job(
            job,
            current_stage=stage_key,
            progress_percent=STAGE_BY_KEY[stage_key].progress_percent,
            status=JobStatus.RUNNING.value,
            error_message=None,
        )
        self.update_workflow_payload(
            job,
            active_role=active_role,
            active_role_label=active_role_label,
            decision_summary=decision_summary,
            pending_action=pending_action,
        )
        return job

    def complete_job(
        self,
        job: Job,
        *,
        status: str,
        stage_key: str = FINAL_STAGE_KEY,
        error_message: str | None,
    ) -> Job:
        return self._transition_job(
            job,
            current_stage=stage_key,
            progress_percent=STAGE_BY_KEY[stage_key].progress_percent,
            status=status,
            error_message=error_message,
        )

    def update_workflow_payload(self, job: Job, **updates: Any) -> Job:
        payload = self._workflow_payload(job)
        payload.update(updates)
        job.workflow_payload = payload
        self.session.add(job)
        self.session.commit()
        self.session.refresh(job)
        return job

    def append_agent_trace(
        self,
        job: Job,
        *,
        role: str,
        role_label: str,
        stage: str,
        summary: str,
        metadata: dict[str, Any] | None = None,
    ) -> Job:
        payload = self._workflow_payload(job)
        trace = self._trace_payload(payload.get("agent_trace", []))
        trace.append(
            {
                "role": role,
                "role_label": role_label,
                "stage": stage,
                "summary": summary,
                "metadata": metadata or {},
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
        payload["agent_trace"] = trace[-50:]
        job.workflow_payload = payload
        self.session.add(job)
        self.session.commit()
        self.session.refresh(job)
        return job

    def get_workflow_payload(self, job: Job) -> dict[str, Any]:
        return self._workflow_payload(job)

    def get_output_language(self, job: Job) -> OutputLanguage:
        payload = self._workflow_payload(job)
        return normalize_output_language(payload.get("output_language"))

    def get_template_requirements(self, job: Job) -> str | None:
        payload = self._workflow_payload(job)
        cached_requirements = self._optional_string(payload.get("template_requirements"))
        if cached_requirements:
            return cached_requirements
        if not job.template_type or not job.template_storage_path:
            return None

        requirements = TemplateService(self.settings).extract_template_requirements(
            filename=job.template_filename,
            template_type=job.template_type,
            path=Path(job.template_storage_path),
        )
        if requirements:
            self.update_workflow_payload(job, template_requirements=requirements)
        return requirements

    def build_trace_response(self, job: Job) -> list[AgentTraceEntryRead]:
        payload = self._workflow_payload(job)
        return [
            AgentTraceEntryRead(
                role=str(item.get("role") or "unknown"),
                role_label=self._optional_string(item.get("role_label")),
                stage=str(item.get("stage") or "unknown"),
                summary=str(item.get("summary") or ""),
                metadata=item.get("metadata") if isinstance(item.get("metadata"), dict) else None,
                timestamp=self._optional_string(item.get("timestamp")),
            )
            for item in self._trace_payload(payload.get("agent_trace", []))
            if str(item.get("summary") or "").strip()
        ]

    def load_sources(self, job_id: str) -> list[Source]:
        statement = select(Source).where(Source.job_id == job_id).order_by(Source.rank.asc(), Source.created_at.asc())
        return list(self.session.scalars(statement).all())

    def load_latest_report(self, job_id: str) -> Report | None:
        statement = select(Report).where(Report.job_id == job_id).order_by(Report.created_at.desc())
        return self.session.scalars(statement).first()

    @staticmethod
    def dedupe_strings(values: list[Any]) -> list[str]:
        seen: set[str] = set()
        ordered: list[str] = []
        for value in values:
            cleaned = str(value).strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                ordered.append(cleaned)
        return ordered

    @staticmethod
    def word_count(value: str | None) -> int:
        if not value:
            return 0
        return len(value.split())

    def _transition_job(
        self,
        job: Job,
        *,
        current_stage: str,
        progress_percent: int,
        status: str,
        error_message: str | None,
    ) -> Job:
        job.current_stage = current_stage
        job.progress_percent = progress_percent
        job.status = status
        job.error_message = error_message
        self.session.add(job)
        self.session.commit()
        self.session.refresh(job)
        return job

    def _build_error_message(self, exc: Exception, job: Job | None = None) -> str:
        language = self.get_output_language(job) if job is not None else normalize_output_language(None)
        if language == "zh":
            if isinstance(exc, TavilySearchConfigurationError):
                return "Tavily 搜索尚未配置。请先设置 RAG_APP_TAVILY_API_KEY，再启动真实检索任务。"
            if isinstance(exc, TavilySearchRequestError):
                return str(exc).replace("Tavily search failed with status", "Tavily 搜索失败，状态码")
            if isinstance(exc, LLMProviderRequestError):
                provider = self.provider_config.provider.replace("_", " ")
                model = self.provider_config.model_name or "未知模型"
                detail = str(exc).strip()
                hint = self._build_provider_error_hint(detail, language)
                return (
                    f'使用 provider "{provider}" 和模型 "{model}" 撰写报告章节失败。'
                    f"{detail} {hint}"
                ).strip()

            return str(exc)

        if isinstance(exc, LLMProviderRequestError):
            provider = self.provider_config.provider.replace("_", " ")
            model = self.provider_config.model_name or "unknown model"
            detail = str(exc).strip()
            hint = self._build_provider_error_hint(detail, language)
            return (
                f'Draft report sections failed for provider "{provider}" using model "{model}". '
                f"{detail} {hint}"
            ).strip()

        return str(exc)

    @staticmethod
    def _build_provider_error_hint(detail: str, output_language: object = None) -> str:
        language = normalize_output_language(output_language)
        lowered = detail.lower()
        if language == "zh":
            if "non-json response" in lowered:
                return "请检查 RAG_APP_LLM_BASE_URL，并确认上游端点兼容 OpenAI 格式。"
            if "401" in lowered or "invalid_api_key" in lowered or "api-key" in lowered:
                return "请检查 RAG_APP_LLM_API_KEY。"
            if "model_not_found" in lowered or "no available channel" in lowered:
                return "请检查 RAG_APP_LLM_MODEL_NAME 以及上游模型/通道是否可用。"
            if "403" in lowered:
                return "请检查 provider 权限和 token scope。"
            if "404" in lowered:
                return "请检查 RAG_APP_LLM_BASE_URL 和 provider 路由兼容性。"
            if "429" in lowered:
                return "provider 正在限流，请稍后重试或降低请求负载。"
            if "500" in lowered or "502" in lowered or "503" in lowered or "504" in lowered:
                return "provider 当前不可用，请稍后重试或切换 provider。"
            return "请检查 provider base URL、API key、模型名和上游服务可用性。"

        if "non-json response" in lowered:
            return "Check RAG_APP_LLM_BASE_URL and confirm the upstream endpoint is OpenAI-compatible."
        if "401" in lowered or "invalid_api_key" in lowered or "api-key" in lowered:
            return "Check RAG_APP_LLM_API_KEY."
        if "model_not_found" in lowered or "no available channel" in lowered:
            return "Check RAG_APP_LLM_MODEL_NAME and upstream model/channel availability."
        if "403" in lowered:
            return "Check provider permissions and token scope."
        if "404" in lowered:
            return "Check RAG_APP_LLM_BASE_URL and provider route compatibility."
        if "429" in lowered:
            return "The provider is rate limiting this request. Retry later or lower load."
        if "500" in lowered or "502" in lowered or "503" in lowered or "504" in lowered:
            return "The provider is currently unavailable. Retry later or switch providers."
        return "Check the provider base URL, API key, model name, and upstream availability."

    def _build_step_snapshots(
        self,
        job: Job,
        stage_index: int,
        trace: list[dict[str, Any]],
        output_language: object,
    ) -> list[WorkflowStepRead]:
        snapshots: list[WorkflowStepRead] = []
        terminal_success = self._is_completed_status(job.status)
        visited_stages = {
            str(item.get("stage")).strip()
            for item in trace
            if isinstance(item, dict) and str(item.get("stage") or "").strip()
        }
        for index, stage in enumerate(RESEARCH_WORKFLOW_STAGES):
            label, description, _role_label = get_stage_copy(stage, output_language)
            if job.status == JobStatus.FAILED.value and index == stage_index:
                state = "failed"
            elif index == stage_index:
                state = "completed" if terminal_success else "current"
            elif stage.key in visited_stages:
                state = "completed"
            else:
                state = "pending"

            snapshots.append(
                WorkflowStepRead(
                    key=stage.key,
                    label=label,
                    description=description,
                    progress_percent=stage.progress_percent,
                    state=state,
                )
            )
        return snapshots

    def _load_cached_state(self, job: Job) -> ResearchGraphState | None:
        cached = self.status_cache_service.read_snapshot(job.id)
        if not cached:
            return None
        if cached.get("status") != job.status:
            return None
        if cached.get("current_stage") != job.current_stage:
            return None
        if int(cached.get("progress_percent", -1)) != job.progress_percent:
            return None
        return cached

    def _cache_state(
        self,
        job: Job,
        snapshot: ResearchGraphState,
        *,
        publish_runtime_event: bool,
    ) -> None:
        payload = self._to_jsonable(snapshot)
        metadata = payload.get("metadata", {})
        if isinstance(metadata, dict):
            metadata["runtime_cache"] = {
                "backend": "redis",
                "status": "attempted",
            }
        self.status_cache_service.write_snapshot(job.id, payload)
        if publish_runtime_event:
            response = self._build_status_response_from_snapshot(job, snapshot)
            self.status_cache_service.append_event(
                job.id,
                event_name="job_status",
                payload=response.model_dump(mode="json"),
            )

    def _build_status_response_from_snapshot(
        self,
        job: Job,
        snapshot: ResearchGraphState,
    ) -> JobStatusResponse:
        stage_index = self._resolve_stage_index(job.current_stage)
        stage = STAGE_BY_KEY.get(job.current_stage, RESEARCH_WORKFLOW_STAGES[0])
        output_language = normalize_output_language(snapshot.get("output_language") or self.get_output_language(job))
        stage_label, stage_description, _role_label = get_stage_copy(stage, output_language)
        return JobStatusResponse(
            job_id=job.id,
            status=job.status,
            current_stage=job.current_stage,
            output_language=output_language,
            current_stage_label=stage_label,
            current_stage_description=stage_description,
            current_stage_order=stage_index + 1,
            total_stages=len(RESEARCH_WORKFLOW_STAGES),
            progress_percent=job.progress_percent,
            error_message=job.error_message,
            active_role=snapshot.get("active_role"),
            active_role_label=snapshot.get("active_role_label"),
            plan_version=snapshot.get("plan_version", 0),
            review_iteration=snapshot.get("review_iteration", 0),
            decision_summary=snapshot.get("decision_summary"),
            pending_action=snapshot.get("pending_action"),
            last_review_outcome=snapshot.get("last_review_outcome"),
            queries=snapshot.get("queries", []),
            source_count=snapshot.get("source_count", 0),
            fetched_source_count=snapshot.get("fetched_source_count", 0),
            failed_source_count=snapshot.get("failed_source_count", 0),
            sources=snapshot.get("source_preview", []),
            report=snapshot.get("report"),
            steps=self._build_step_snapshots(job, stage_index, snapshot.get("agent_trace", []), output_language),
        )

    @staticmethod
    def _resolve_stage_index(stage_key: str) -> int:
        for index, stage in enumerate(RESEARCH_WORKFLOW_STAGES):
            if stage.key == stage_key:
                return index
        return 0

    def _load_report_summary(self, job_id: str, payload: dict[str, Any]) -> ReportSummaryRead | None:
        report = self.load_latest_report(job_id)
        if report is None:
            return None

        return ReportSummaryRead(
            id=report.id,
            status=report.status,
            title=report.title,
            summary=self.report_service.extract_summary(report.content_md),
            outline_sections=list(report.outline or []),
            review_summary=self._optional_string(payload.get("review_summary")),
            coverage_gaps=self._string_list(payload.get("coverage_gaps", [])),
            report_quality_status=self._optional_string(payload.get("report_quality_status")),
        )

    def _to_source_preview(self, source: Source) -> SourcePreviewRead:
        return SourcePreviewRead(
            id=source.id,
            url=source.url,
            title=source.title,
            domain=source.domain,
            status=source.status,
            search_query=source.query,
            search_score=source.relevance_score,
            word_count=self.word_count(source.cleaned_text),
        )

    @staticmethod
    def _is_completed_status(status: str) -> bool:
        return status in {
            JobStatus.SUCCEEDED.value,
            JobStatus.COMPLETED_WITH_WARNINGS.value,
        }

    def _is_stale_running_job(self, job: Job) -> bool:
        if job.status != JobStatus.RUNNING.value:
            return False
        if job.updated_at is None:
            return True
        updated_at = job.updated_at
        if updated_at.tzinfo is None:
            updated_at = updated_at.replace(tzinfo=timezone.utc)
        elapsed = datetime.now(timezone.utc) - updated_at
        return elapsed.total_seconds() >= max(1, self.settings.workflow_resume_stale_after_seconds)

    @staticmethod
    def _optional_string(value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

    @staticmethod
    def _string_list(value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        items: list[str] = []
        for entry in value:
            cleaned = str(entry).strip()
            if cleaned:
                items.append(cleaned)
        return items

    @staticmethod
    def _dict_list(value: Any) -> list[dict[str, Any]]:
        if not isinstance(value, list):
            return []
        return [item for item in value if isinstance(item, dict)]

    @staticmethod
    def _trace_payload(value: Any) -> list[dict[str, Any]]:
        if not isinstance(value, list):
            return []
        return [item for item in value if isinstance(item, dict)]

    @classmethod
    def _to_jsonable(cls, value: Any) -> Any:
        if hasattr(value, "model_dump"):
            return cls._to_jsonable(value.model_dump(mode="json"))
        if isinstance(value, dict):
            return {str(key): cls._to_jsonable(item) for key, item in value.items()}
        if isinstance(value, list):
            return [cls._to_jsonable(item) for item in value]
        return value

    @staticmethod
    def _workflow_payload(job: Job) -> dict[str, Any]:
        payload = job.workflow_payload or {}
        return dict(payload)
