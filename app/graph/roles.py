from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.graph.workflow_text import get_role_label
from app.graph.state import MAX_REVIEW_REPLANS, ResearchGraphState
from app.models.job import Job
from app.models.report import Report, ReportStatus
from app.models.source import Source, SourceStatus
from app.services.language_service import OutputLanguage

if TYPE_CHECKING:
    from app.services.workflow_service import WorkflowService


def _normalize_text(value: str) -> str:
    return " ".join(value.split())


def _job_language(workflow_service: "WorkflowService", job: Job) -> OutputLanguage:
    return workflow_service.get_output_language(job)


def _choose(language: object, zh: str, en: str) -> str:
    return zh if language == "zh" else en


@dataclass
class PlannerAgent:
    workflow_service: "WorkflowService"
    role: str = "planner"
    role_label: str = "Planner Agent"

    def intake_normalize(self, state: ResearchGraphState) -> ResearchGraphState:
        job = self.workflow_service.require_job(state["job_id"])
        language = _job_language(self.workflow_service, job)
        role_label = get_role_label(self.role, language)
        self.workflow_service.set_stage_context(
            job,
            "intake_normalize",
            active_role=self.role,
            active_role_label=role_label,
            decision_summary=_choose(language, "正在把输入整理成结构化调研上下文。", "Normalize the intake into structured job context."),
            pending_action=_choose(language, "准备第一版调研计划。", "Prepare the first research plan."),
        )

        normalized_topic = _normalize_text(job.topic)
        normalized_goal = _normalize_text(job.goal)
        normalized_focus_points = [_normalize_text(point) for point in job.focus_points if point.strip()]
        if language == "zh":
            section_plan = [
                "执行摘要",
                "市场定义与范围",
                *[f"重点问题：{point}" for point in normalized_focus_points[:4]],
                "可执行访谈提示",
            ]
            information_gaps = [f"需要补充关于「{point}」的证据" for point in normalized_focus_points[:3]]
        else:
            section_plan = [
                "Executive summary",
                "Market definition and scope",
                *[f"Focus area: {point}" for point in normalized_focus_points[:4]],
                "Actionable interview talking points",
            ]
            information_gaps = [f"Need evidence covering {point}" for point in normalized_focus_points[:3]]

        self.workflow_service.update_workflow_payload(
            job,
            normalized_topic=normalized_topic,
            normalized_goal=normalized_goal,
            normalized_focus_points=normalized_focus_points,
            section_plan=section_plan,
            information_gaps=information_gaps,
            decision_summary=_choose(
                language,
                "Planner Agent 已规范化输入并准备好章节目标。",
                "PlannerAgent normalized the intake and prepared the section objectives.",
            ),
            pending_action=_choose(language, "生成第一版调研计划。", "Generate the first research plan."),
        )
        self.workflow_service.append_agent_trace(
            job,
            role=self.role,
            role_label=role_label,
            stage="intake_normalize",
            summary=_choose(
                language,
                "已将主题、目标和重点问题整理成结构化任务上下文。",
                "Normalized the topic, goal, and focus points into a structured job context.",
            ),
            metadata={
                "normalized_topic": normalized_topic,
                "focus_point_count": len(normalized_focus_points),
                "section_count": len(section_plan),
            },
        )
        return self.workflow_service.build_agent_graph_state(job, publish_runtime_event=True)

    def plan_research(self, state: ResearchGraphState) -> ResearchGraphState:
        job = self.workflow_service.require_job(state["job_id"])
        language = _job_language(self.workflow_service, job)
        role_label = get_role_label(self.role, language)
        self.workflow_service.set_stage_context(
            job,
            "plan_research",
            active_role=self.role,
            active_role_label=role_label,
            decision_summary=_choose(
                language,
                "Planner Agent 正在生成当前调研计划。",
                "PlannerAgent is building the active research plan.",
            ),
            pending_action=_choose(
                language,
                "把当前检索批次交给 Researcher Agent。",
                "Hand the current query batch to ResearcherAgent.",
            ),
        )

        payload = self.workflow_service.get_workflow_payload(job)
        plan_version = int(payload.get("plan_version", 0)) + 1
        plan = self.workflow_service.research_planning_service.build_plan(
            topic=job.topic,
            goal=job.goal,
            focus_points=job.focus_points,
            output_language=language,
        )
        queries = list(plan.queries)
        query_clusters = self._build_query_clusters(queries)
        query_history = self.workflow_service.dedupe_strings(payload.get("query_history", []) + queries)

        self.workflow_service.update_workflow_payload(
            job,
            plan_version=plan_version,
            queries=queries,
            latest_queries=queries,
            query_history=query_history,
            query_clusters=query_clusters,
            normalized_topic=plan.normalized_topic,
            normalized_goal=plan.normalized_goal,
            normalized_focus_points=plan.normalized_focus_points,
            decision_summary=_choose(
                language,
                f"计划 v{plan_version} 已生成，包含 {len(queries)} 条检索式。",
                f"Plan v{plan_version} created with {len(queries)} queries.",
            ),
            pending_action=_choose(
                language,
                "Researcher Agent 将收集候选证据。",
                "ResearcherAgent will collect candidate evidence.",
            ),
        )
        self.workflow_service.append_agent_trace(
            job,
            role=self.role,
            role_label=role_label,
            stage="plan_research",
            summary=_choose(
                language,
                f"已创建调研计划 v{plan_version}，包含 {len(queries)} 条检索式。",
                f"Created research plan v{plan_version} with {len(queries)} search queries.",
            ),
            metadata={
                "plan_version": plan_version,
                "queries": queries,
            },
        )
        return self.workflow_service.build_agent_graph_state(job, publish_runtime_event=True)

    def replan_if_needed(self, state: ResearchGraphState) -> ResearchGraphState:
        job = self.workflow_service.require_job(state["job_id"])
        language = _job_language(self.workflow_service, job)
        role_label = get_role_label(self.role, language)
        self.workflow_service.set_stage_context(
            job,
            "replan_if_needed",
            active_role=self.role,
            active_role_label=role_label,
            decision_summary=_choose(
                language,
                "Planner Agent 正在把审核缺口转换成有边界的补充计划。",
                "PlannerAgent is converting review gaps into a bounded follow-up plan.",
            ),
            pending_action=_choose(language, "准备下一轮有限补充调研。", "Prepare another bounded research pass."),
        )

        payload = self.workflow_service.get_workflow_payload(job)
        coverage_gaps = [str(item) for item in payload.get("coverage_gaps", []) if str(item).strip()]
        query_history = list(payload.get("query_history", []))
        candidate_queries = self._build_follow_up_queries(job, coverage_gaps, output_language=language)
        latest_queries = [query for query in candidate_queries if query not in query_history][:4]
        if not latest_queries:
            if language == "zh":
                latest_queries = [f"{_normalize_text(job.topic)} 专家分析", f"{_normalize_text(job.topic)} 案例研究"]
            else:
                latest_queries = [f"{_normalize_text(job.topic)} expert analysis", f"{_normalize_text(job.topic)} case studies"]

        plan_version = int(payload.get("plan_version", 1)) + 1
        query_history = self.workflow_service.dedupe_strings(query_history + latest_queries)
        query_clusters = self._build_query_clusters(latest_queries)

        self.workflow_service.update_workflow_payload(
            job,
            plan_version=plan_version,
            queries=latest_queries,
            latest_queries=latest_queries,
            query_history=query_history,
            query_clusters=query_clusters,
            information_gaps=coverage_gaps,
            decision_summary=_choose(
                language,
                f"计划 v{plan_version} 基于审核缺口新增 {len(latest_queries)} 条补充检索式。",
                f"Plan v{plan_version} adds {len(latest_queries)} follow-up queries from review gaps.",
            ),
            pending_action=_choose(
                language,
                "Researcher Agent 将执行补充调研轮次。",
                "ResearcherAgent will run the follow-up research pass.",
            ),
        )
        self.workflow_service.append_agent_trace(
            job,
            role=self.role,
            role_label=role_label,
            stage="replan_if_needed",
            summary=_choose(
                language,
                f"已根据审核反馈将计划扩展到 v{plan_version}。",
                f"Expanded the plan to version {plan_version} after review feedback.",
            ),
            metadata={
                "plan_version": plan_version,
                "coverage_gaps": coverage_gaps,
                "new_queries": latest_queries,
            },
        )
        return self.workflow_service.build_agent_graph_state(job, publish_runtime_event=True)

    @staticmethod
    def _build_query_clusters(queries: list[str]) -> list[dict[str, str]]:
        if not queries:
            return []

        clusters: list[dict[str, str]] = []
        for index, query in enumerate(queries, start=1):
            if index == 1:
                cluster = "overview"
            elif index == 2:
                cluster = "industry-trends"
            else:
                cluster = f"focus-{index - 2}"
            clusters.append({"cluster": cluster, "query": query})
        return clusters

    @staticmethod
    def _build_follow_up_queries(job: Job, coverage_gaps: list[str], *, output_language: object = "en") -> list[str]:
        normalized_topic = _normalize_text(job.topic)
        candidate_queries = [f"{normalized_topic} {gap}" for gap in coverage_gaps[:3]]
        if output_language == "zh":
            candidate_queries.extend(f"{normalized_topic} {point} 证据" for point in job.focus_points[:2])
        else:
            candidate_queries.extend(f"{normalized_topic} {point} evidence" for point in job.focus_points[:2])
        return list(dict.fromkeys(candidate_queries))


@dataclass
class ResearcherAgent:
    workflow_service: "WorkflowService"
    role: str = "researcher"
    role_label: str = "Researcher Agent"

    def run_research(self, state: ResearchGraphState) -> ResearchGraphState:
        job = self.workflow_service.require_job(state["job_id"])
        language = _job_language(self.workflow_service, job)
        role_label = get_role_label(self.role, language)
        self.workflow_service.set_stage_context(
            job,
            "run_research",
            active_role=self.role,
            active_role_label=role_label,
            decision_summary=_choose(
                language,
                "Researcher Agent 正在为当前检索批次收集候选来源。",
                "ResearcherAgent is collecting candidate sources for the active query batch.",
            ),
            pending_action=_choose(
                language,
                "检索网页，并把候选来源暂存给证据审核。",
                "Search the web and stage candidate sources for evidence review.",
            ),
        )

        payload = self.workflow_service.get_workflow_payload(job)
        queries = [str(item) for item in payload.get("latest_queries") or payload.get("queries", []) if str(item).strip()]
        hits = self.workflow_service.tavily_search_service.search_queries(queries)
        if not hits:
            raise RuntimeError(
                _choose(
                    language,
                    "Tavily 没有为本任务返回搜索结果。",
                    "Tavily returned no search results for this job.",
                )
            )

        existing_sources = {source.url: source for source in self.workflow_service.load_sources(job.id)}
        candidate_source_ids: list[str] = []

        for hit in hits:
            source = existing_sources.get(hit.url)
            if source is None:
                source = Source(
                    job_id=job.id,
                    query=hit.query,
                    title=hit.title,
                    url=hit.url,
                    domain=hit.domain,
                    snippet=hit.snippet,
                    status=SourceStatus.DISCOVERED.value,
                    rank=hit.rank,
                    relevance_score=hit.score,
                )
                self.workflow_service.session.add(source)
                self.workflow_service.session.flush()
                existing_sources[source.url] = source
            else:
                source.query = hit.query
                source.title = hit.title
                source.domain = hit.domain
                source.snippet = source.snippet or hit.snippet
                source.rank = min(source.rank or hit.rank, hit.rank)
                source.relevance_score = max(source.relevance_score or 0.0, hit.score or 0.0)
                if source.status == SourceStatus.FAILED.value:
                    source.status = SourceStatus.DISCOVERED.value

            candidate_source_ids.append(source.id)
            self.workflow_service.session.add(source)

        self.workflow_service.session.commit()
        refreshed_job = self.workflow_service.require_job(job.id)
        self.workflow_service.update_workflow_payload(
            refreshed_job,
            candidate_source_ids=self.workflow_service.dedupe_strings(candidate_source_ids),
            decision_summary=_choose(
                language,
                f"Researcher Agent 已收集 {len(candidate_source_ids)} 个候选来源。",
                f"ResearcherAgent collected {len(candidate_source_ids)} candidate sources.",
            ),
            pending_action=_choose(
                language,
                "从抓取内容中构建可批准证据集。",
                "Build the approved evidence set from fetched source content.",
            ),
        )
        self.workflow_service.append_agent_trace(
            refreshed_job,
            role=self.role,
            role_label=role_label,
            stage="run_research",
            summary=_choose(
                language,
                f"已从当前检索批次收集 {len(candidate_source_ids)} 个候选来源。",
                f"Collected {len(candidate_source_ids)} candidate sources from the current query batch.",
            ),
            metadata={"queries": queries, "candidate_count": len(candidate_source_ids)},
        )
        return self.workflow_service.build_agent_graph_state(refreshed_job, publish_runtime_event=True)

    def build_evidence_set(self, state: ResearchGraphState) -> ResearchGraphState:
        job = self.workflow_service.require_job(state["job_id"])
        language = _job_language(self.workflow_service, job)
        role_label = get_role_label(self.role, language)
        self.workflow_service.set_stage_context(
            job,
            "build_evidence_set",
            active_role=self.role,
            active_role_label=role_label,
            decision_summary=_choose(
                language,
                "Researcher Agent 正在抓取、清洗并批准证据。",
                "ResearcherAgent is fetching, cleaning, and approving evidence.",
            ),
            pending_action=_choose(language, "为 Writer Agent 排序证据集。", "Rank the evidence set for WriterAgent."),
        )

        payload = self.workflow_service.get_workflow_payload(job)
        candidate_source_ids = payload.get("candidate_source_ids", [])
        candidate_ids = {str(item) for item in candidate_source_ids}
        all_sources = self.workflow_service.load_sources(job.id)
        candidate_sources = [source for source in all_sources if not candidate_ids or source.id in candidate_ids]

        for source in candidate_sources:
            if source.status in {SourceStatus.CLEANED.value, SourceStatus.RANKED.value}:
                continue

            result = self.workflow_service.page_fetch_service.fetch(source.url)
            source.http_status = result.http_status
            source.error_message = result.error_message

            if result.cleaned_text:
                source.title = result.title or source.title
                source.cleaned_text = result.cleaned_text
                source.raw_content = None
                source.status = SourceStatus.CLEANED.value
                if not source.snippet:
                    source.snippet = result.cleaned_text[:500]
            else:
                source.status = SourceStatus.FAILED.value

            self.workflow_service.session.add(source)

        self.workflow_service.session.commit()
        refreshed_sources = self.workflow_service.load_sources(job.id)
        ranked_sources = sorted(
            [source for source in refreshed_sources if source.cleaned_text],
            key=lambda source: (
                -(source.relevance_score or 0.0),
                -self.workflow_service.word_count(source.cleaned_text),
                source.rank,
            ),
        )
        if not ranked_sources:
            raise RuntimeError(
                _choose(
                    language,
                    "抓取管线无法从已发现来源中提取可读文本。",
                    "The fetch pipeline could not extract readable text from the discovered sources.",
                )
            )

        for index, source in enumerate(ranked_sources, start=1):
            source.rank = index
            source.status = SourceStatus.RANKED.value
            self.workflow_service.session.add(source)

        self.workflow_service.session.commit()
        approved_sources = ranked_sources[:6]
        memory_summary = self.workflow_service.evidence_memory_service.index_sources(job, approved_sources)
        indexed_chunks = int(memory_summary.get("indexed_chunks", 0) or 0)
        refreshed_job = self.workflow_service.require_job(job.id)
        self.workflow_service.update_workflow_payload(
            refreshed_job,
            approved_source_ids=[source.id for source in approved_sources],
            top_domains=self.workflow_service.report_service._top_domains(ranked_sources),
            evidence_memory=memory_summary,
            evidence_memory_backend=memory_summary.get("backend"),
            evidence_memory_indexed_sources=int(memory_summary.get("indexed_sources", 0) or 0),
            evidence_memory_indexed_chunks=indexed_chunks,
            decision_summary=(
                f"已批准 {len(approved_sources)} 条写作用证据，并向证据记忆索引 {indexed_chunks} 个片段。"
                if language == "zh"
                else (
                    f"Approved {len(approved_sources)} evidence items for drafting and indexed {indexed_chunks} chunks "
                    f"into evidence memory."
                )
            ),
            pending_action=_choose(
                language,
                "Writer Agent 现在可以基于已批准证据撰写章节。",
                "WriterAgent can now draft sections from approved evidence.",
            ),
        )
        self.workflow_service.append_agent_trace(
            refreshed_job,
            role=self.role,
            role_label=role_label,
            stage="build_evidence_set",
            summary=_choose(
                language,
                f"已构建可用证据集，包含 {len(approved_sources)} 个排序来源。",
                f"Built an approved evidence set with {len(approved_sources)} ranked sources.",
            ),
            metadata={
                "approved_source_ids": [source.id for source in approved_sources],
                "ranked_source_count": len(ranked_sources),
                "memory_backend": memory_summary.get("backend"),
                "indexed_chunks": indexed_chunks,
            },
        )
        return self.workflow_service.build_agent_graph_state(refreshed_job, publish_runtime_event=True)


@dataclass
class WriterAgent:
    workflow_service: "WorkflowService"
    role: str = "writer"
    role_label: str = "Writer Agent"

    def draft_sections(self, state: ResearchGraphState) -> ResearchGraphState:
        job = self.workflow_service.require_job(state["job_id"])
        language = _job_language(self.workflow_service, job)
        role_label = get_role_label(self.role, language)
        self.workflow_service.set_stage_context(
            job,
            "draft_sections",
            active_role=self.role,
            active_role_label=role_label,
            decision_summary=_choose(
                language,
                "Writer Agent 正在基于已批准证据撰写章节。",
                "WriterAgent is drafting sections from approved evidence.",
            ),
            pending_action=_choose(language, "撰写报告，并把章节绑定到证据。", "Draft the report and bind sections to evidence."),
        )

        payload = self.workflow_service.get_workflow_payload(job)
        approved_source_ids = {str(item) for item in payload.get("approved_source_ids", [])}
        approved_sources = [source for source in self.workflow_service.load_sources(job.id) if source.id in approved_source_ids]
        if not approved_sources:
            raise RuntimeError(
                _choose(
                    language,
                    "Writer Agent 无法在没有已批准证据的情况下撰写报告。",
                    "WriterAgent cannot draft without approved evidence.",
                )
            )

        report = self.workflow_service.load_latest_report(job.id)
        template_requirements = self.workflow_service.get_template_requirements(job)
        outline_plan = self.workflow_service.report_service.build_outline(
            job,
            approved_sources,
            list(payload.get("query_history", []) or payload.get("latest_queries", []) or payload.get("queries", [])),
            output_language=language,
            template_requirements=template_requirements,
        )
        if report is None:
            report = Report(job_id=job.id, title=outline_plan.title)

        report.title = outline_plan.title
        report.outline = outline_plan.outline
        report.source_count = len(approved_sources)
        report.content_md = outline_plan.markdown_content
        report.status = ReportStatus.OUTLINE_READY.value
        self.workflow_service.session.add(report)
        self.workflow_service.session.commit()
        self.workflow_service.session.refresh(report)
        section_packets = self.workflow_service.evidence_memory_service.retrieve_section_packets(
            job_id=job.id,
            sections=list(report.outline or []),
            source_ids=[source.id for source in approved_sources],
            topic=job.topic,
            focus_points=list(job.focus_points or []),
        )

        drafted_report = self.workflow_service.report_service.build_draft(
            job=job,
            outline=list(report.outline or []),
            outline_summary=self.workflow_service.report_service.extract_summary(report.content_md) or report.title,
            sources=approved_sources,
            queries=list(payload.get("query_history", []) or payload.get("latest_queries", []) or payload.get("queries", [])),
            provider_config=self.workflow_service.provider_config,
            section_evidence_packets=section_packets,
            output_language=language,
            template_requirements=template_requirements,
        )
        report.content_md = drafted_report.markdown_content
        report.citation_map = drafted_report.citation_map
        report.status = ReportStatus.DRAFT_READY.value
        report.source_count = len(approved_sources)
        self.workflow_service.session.add(report)
        self.workflow_service.session.commit()
        self.workflow_service.session.refresh(report)

        refreshed_job = self.workflow_service.require_job(job.id)
        retrieved_packet_count = sum(len(items) for items in section_packets.values())
        self.workflow_service.update_workflow_payload(
            refreshed_job,
            report_id=report.id,
            drafting_mode="llm" if self.workflow_service.provider_config.is_configured else "deterministic",
            evidence_retrieval={
                "backend": "chromadb" if retrieved_packet_count else "fallback",
                "section_count": len(section_packets),
                "packet_count": retrieved_packet_count,
            },
            template_requirements_applied=bool(template_requirements),
            evidence_memory_retrieved_chunks=retrieved_packet_count,
            decision_summary=_choose(
                language,
                f"Writer Agent 已基于批准证据撰写 {len(report.outline or [])} 个章节。",
                f"WriterAgent drafted {len(report.outline or [])} sections from approved evidence.",
            ),
            pending_action=_choose(
                language,
                "Reviewer Agent 将审核草稿和证据绑定。",
                "ReviewerAgent will audit the draft and the evidence bindings.",
            ),
        )
        self.workflow_service.append_agent_trace(
            refreshed_job,
            role=self.role,
            role_label=role_label,
            stage="draft_sections",
            summary=_choose(
                language,
                f"已从 {len(approved_sources)} 个已批准证据来源撰写报告。",
                f"Drafted the report from {len(approved_sources)} approved evidence sources.",
            ),
            metadata={
                "drafting_mode": "llm" if self.workflow_service.provider_config.is_configured else "deterministic",
                "report_id": report.id,
                "section_count": len(report.outline or []),
                "retrieved_packets": retrieved_packet_count,
                "template_requirements_applied": bool(template_requirements),
            },
        )
        return self.workflow_service.build_agent_graph_state(refreshed_job, publish_runtime_event=True)


@dataclass
class ReviewerAgent:
    workflow_service: "WorkflowService"
    role: str = "reviewer"
    role_label: str = "Reviewer Agent"

    def review_and_audit(self, state: ResearchGraphState) -> ResearchGraphState:
        job = self.workflow_service.require_job(state["job_id"])
        language = _job_language(self.workflow_service, job)
        role_label = get_role_label(self.role, language)
        self.workflow_service.set_stage_context(
            job,
            "review_and_audit",
            active_role=self.role,
            active_role_label=role_label,
            decision_summary=_choose(
                language,
                "Reviewer Agent 正在审核证据覆盖和报告质量。",
                "ReviewerAgent is auditing evidence coverage and report quality.",
            ),
            pending_action=_choose(language, "决定批准、警告完成或重新规划。", "Decide approve, warn, or replan."),
        )

        payload = self.workflow_service.get_workflow_payload(job)
        report = self.workflow_service.load_latest_report(job.id)
        approved_sources = [
            source
            for source in self.workflow_service.load_sources(job.id)
            if source.id in {str(item) for item in payload.get("approved_source_ids", [])}
        ]
        review_iteration = int(payload.get("review_iteration", 0)) + 1
        coverage_gaps = self._build_coverage_gaps(report, approved_sources, output_language=language)
        if coverage_gaps and review_iteration <= MAX_REVIEW_REPLANS:
            last_review_outcome = "replan"
            report_quality_status = "needs_revision"
            review_summary = _choose(
                language,
                "Reviewer Agent 发现证据覆盖缺口，并请求再进行一轮调研。",
                "ReviewerAgent found evidence coverage gaps and requested another research pass.",
            )
            pending_action = _choose(
                language,
                "Planner Agent 将根据最新审核缺口扩展计划。",
                "PlannerAgent will expand the plan from the latest review gaps.",
            )
        elif coverage_gaps:
            last_review_outcome = "approved_with_warnings"
            report_quality_status = "warning"
            review_summary = _choose(
                language,
                "Reviewer Agent 在有边界审核轮次用尽后，带警告接受报告。",
                "ReviewerAgent accepted the report with warnings after exhausting the bounded review loop.",
            )
            pending_action = _choose(language, "带明确警告定稿报告。", "Finalize the report with explicit warnings.")
        else:
            last_review_outcome = "approved"
            report_quality_status = "approved"
            review_summary = _choose(
                language,
                "Reviewer Agent 确认草稿证据覆盖充分，已批准。",
                "ReviewerAgent approved the draft with sufficient evidence coverage.",
            )
            pending_action = _choose(language, "定稿报告，允许预览和导出。", "Finalize the report for retrieval and export.")

        refreshed_job = self.workflow_service.require_job(job.id)
        self.workflow_service.update_workflow_payload(
            refreshed_job,
            review_iteration=review_iteration,
            coverage_gaps=coverage_gaps,
            review_summary=review_summary,
            report_quality_status=report_quality_status,
            last_review_outcome=last_review_outcome,
            decision_summary=review_summary,
            pending_action=pending_action,
        )
        self.workflow_service.append_agent_trace(
            refreshed_job,
            role=self.role,
            role_label=role_label,
            stage="review_and_audit",
            summary=review_summary,
            metadata={
                "review_iteration": review_iteration,
                "coverage_gaps": coverage_gaps,
                "report_quality_status": report_quality_status,
            },
        )
        return self.workflow_service.build_agent_graph_state(refreshed_job, publish_runtime_event=True)

    def finalize_report(self, state: ResearchGraphState) -> ResearchGraphState:
        job = self.workflow_service.require_job(state["job_id"])
        language = _job_language(self.workflow_service, job)
        role_label = get_role_label(self.role, language)
        self.workflow_service.set_stage_context(
            job,
            "finalize_report",
            active_role=self.role,
            active_role_label=role_label,
            decision_summary=_choose(
                language,
                "Reviewer Agent 正在确认报告最终状态。",
                "ReviewerAgent is finalizing the report outcome.",
            ),
            pending_action=_choose(
                language,
                "发布最终报告状态，并允许读取。",
                "Publish the final report state and allow retrieval.",
            ),
        )

        payload = self.workflow_service.get_workflow_payload(job)
        report = self.workflow_service.load_latest_report(job.id)
        if report is None or not report.content_md:
            raise RuntimeError(
                _choose(language, "定稿时没有找到报告正文。", "Report not found during finalization.")
            )

        report.status = ReportStatus.READY.value
        self.workflow_service.session.add(report)
        self.workflow_service.session.commit()
        self.workflow_service.session.refresh(report)

        outcome = str(payload.get("last_review_outcome") or "approved")
        final_status = "completed_with_warnings" if outcome == "approved_with_warnings" else "succeeded"
        if language == "zh":
            final_summary = "有边界审核轮次用尽，报告已带警告定稿。" if final_status == "completed_with_warnings" else "报告已通过审核并定稿。"
        else:
            final_summary = (
                "Report finalized with warnings after exhausting the bounded review loop."
                if final_status == "completed_with_warnings"
                else "Report finalized after reviewer approval."
            )
        refreshed_job = self.workflow_service.require_job(job.id)
        self.workflow_service.update_workflow_payload(
            refreshed_job,
            decision_summary=final_summary,
            pending_action=_choose(
                language,
                "预览报告、查看 trace，或按需下载 Markdown/Word 文档。",
                "Review the trace or download the final markdown report.",
            ),
        )
        self.workflow_service.complete_job(
            refreshed_job,
            status=final_status,
            stage_key="finalize_report",
            error_message=None,
        )
        self.workflow_service.append_agent_trace(
            refreshed_job,
            role=self.role,
            role_label=role_label,
            stage="finalize_report",
            summary=final_summary,
            metadata={
                "job_status": final_status,
                "report_quality_status": payload.get("report_quality_status"),
            },
        )
        return self.workflow_service.build_agent_graph_state(refreshed_job, publish_runtime_event=True)

    @staticmethod
    def _build_coverage_gaps(
        report: Report | None,
        approved_sources: list[Source],
        *,
        output_language: object = "en",
    ) -> list[str]:
        language = output_language
        gaps: list[str] = []
        unique_domains = {source.domain for source in approved_sources if source.domain}
        if len(approved_sources) < 2:
            gaps.append(
                _choose(
                    language,
                    "将已批准证据集增加到至少两个可读来源。",
                    "Increase the approved evidence set to at least two readable sources.",
                )
            )
        if len(unique_domains) < 2:
            gaps.append(
                _choose(
                    language,
                    "增加来源域名多样性，避免报告只由单一域名支撑。",
                    "Increase domain diversity so the report is not supported by a single domain.",
                )
            )
        if report is None:
            gaps.append(_choose(language, "尚未创建报告草稿。", "A draft report was not created."))
            return gaps

        citation_map = report.citation_map or []
        if not citation_map:
            gaps.append(_choose(language, "报告草稿没有引用映射条目。", "The draft has no citation map entries."))
            return gaps

        for entry in citation_map:
            if not isinstance(entry, dict):
                continue
            evidence_items = entry.get("evidence_items") or []
            if not evidence_items:
                section = str(entry.get("section") or _choose(language, "未命名章节", "Unnamed section"))
                gaps.append(
                    _choose(
                        language,
                        f"为「{section}」章节补充证据覆盖。",
                        f'Add evidence coverage for section "{section}".',
                    )
                )

        return list(dict.fromkeys(gaps))
