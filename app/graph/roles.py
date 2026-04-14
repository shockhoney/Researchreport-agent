from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.graph.state import MAX_REVIEW_REPLANS, ResearchGraphState
from app.models.job import Job
from app.models.report import Report, ReportStatus
from app.models.source import Source, SourceStatus

if TYPE_CHECKING:
    from app.services.workflow_service import WorkflowService


def _normalize_text(value: str) -> str:
    return " ".join(value.split())


@dataclass
class PlannerAgent:
    workflow_service: "WorkflowService"
    role: str = "planner"
    role_label: str = "Planner Agent"

    def intake_normalize(self, state: ResearchGraphState) -> ResearchGraphState:
        job = self.workflow_service.require_job(state["job_id"])
        self.workflow_service.set_stage_context(
            job,
            "intake_normalize",
            active_role=self.role,
            active_role_label=self.role_label,
            decision_summary="Normalize the intake into structured job context.",
            pending_action="Prepare the first research plan.",
        )

        normalized_topic = _normalize_text(job.topic)
        normalized_goal = _normalize_text(job.goal)
        normalized_focus_points = [_normalize_text(point) for point in job.focus_points if point.strip()]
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
            decision_summary="PlannerAgent normalized the intake and prepared the section objectives.",
            pending_action="Generate the first research plan.",
        )
        self.workflow_service.append_agent_trace(
            job,
            role=self.role,
            role_label=self.role_label,
            stage="intake_normalize",
            summary="Normalized the topic, goal, and focus points into a structured job context.",
            metadata={
                "normalized_topic": normalized_topic,
                "focus_point_count": len(normalized_focus_points),
                "section_count": len(section_plan),
            },
        )
        return self.workflow_service.build_agent_graph_state(job, publish_runtime_event=True)

    def plan_research(self, state: ResearchGraphState) -> ResearchGraphState:
        job = self.workflow_service.require_job(state["job_id"])
        self.workflow_service.set_stage_context(
            job,
            "plan_research",
            active_role=self.role,
            active_role_label=self.role_label,
            decision_summary="PlannerAgent is building the active research plan.",
            pending_action="Hand the current query batch to ResearcherAgent.",
        )

        payload = self.workflow_service.get_workflow_payload(job)
        plan_version = int(payload.get("plan_version", 0)) + 1
        plan = self.workflow_service.research_planning_service.build_plan(
            topic=job.topic,
            goal=job.goal,
            focus_points=job.focus_points,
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
            decision_summary=f"Plan v{plan_version} created with {len(queries)} queries.",
            pending_action="ResearcherAgent will collect candidate evidence.",
        )
        self.workflow_service.append_agent_trace(
            job,
            role=self.role,
            role_label=self.role_label,
            stage="plan_research",
            summary=f"Created research plan v{plan_version} with {len(queries)} search queries.",
            metadata={
                "plan_version": plan_version,
                "queries": queries,
            },
        )
        return self.workflow_service.build_agent_graph_state(job, publish_runtime_event=True)

    def replan_if_needed(self, state: ResearchGraphState) -> ResearchGraphState:
        job = self.workflow_service.require_job(state["job_id"])
        self.workflow_service.set_stage_context(
            job,
            "replan_if_needed",
            active_role=self.role,
            active_role_label=self.role_label,
            decision_summary="PlannerAgent is converting review gaps into a bounded follow-up plan.",
            pending_action="Prepare another bounded research pass.",
        )

        payload = self.workflow_service.get_workflow_payload(job)
        coverage_gaps = [str(item) for item in payload.get("coverage_gaps", []) if str(item).strip()]
        query_history = list(payload.get("query_history", []))
        candidate_queries = self._build_follow_up_queries(job, coverage_gaps)
        latest_queries = [query for query in candidate_queries if query not in query_history][:4]
        if not latest_queries:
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
            decision_summary=f"Plan v{plan_version} adds {len(latest_queries)} follow-up queries from review gaps.",
            pending_action="ResearcherAgent will run the follow-up research pass.",
        )
        self.workflow_service.append_agent_trace(
            job,
            role=self.role,
            role_label=self.role_label,
            stage="replan_if_needed",
            summary=f"Expanded the plan to version {plan_version} after review feedback.",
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
    def _build_follow_up_queries(job: Job, coverage_gaps: list[str]) -> list[str]:
        normalized_topic = _normalize_text(job.topic)
        candidate_queries = [f"{normalized_topic} {gap}" for gap in coverage_gaps[:3]]
        candidate_queries.extend(f"{normalized_topic} {point} evidence" for point in job.focus_points[:2])
        return list(dict.fromkeys(candidate_queries))


@dataclass
class ResearcherAgent:
    workflow_service: "WorkflowService"
    role: str = "researcher"
    role_label: str = "Researcher Agent"

    def run_research(self, state: ResearchGraphState) -> ResearchGraphState:
        job = self.workflow_service.require_job(state["job_id"])
        self.workflow_service.set_stage_context(
            job,
            "run_research",
            active_role=self.role,
            active_role_label=self.role_label,
            decision_summary="ResearcherAgent is collecting candidate sources for the active query batch.",
            pending_action="Search the web and stage candidate sources for evidence review.",
        )

        payload = self.workflow_service.get_workflow_payload(job)
        queries = [str(item) for item in payload.get("latest_queries") or payload.get("queries", []) if str(item).strip()]
        hits = self.workflow_service.tavily_search_service.search_queries(queries)
        if not hits:
            raise RuntimeError("Tavily returned no search results for this job.")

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
            decision_summary=f"ResearcherAgent collected {len(candidate_source_ids)} candidate sources.",
            pending_action="Build the approved evidence set from fetched source content.",
        )
        self.workflow_service.append_agent_trace(
            refreshed_job,
            role=self.role,
            role_label=self.role_label,
            stage="run_research",
            summary=f"Collected {len(candidate_source_ids)} candidate sources from the current query batch.",
            metadata={"queries": queries, "candidate_count": len(candidate_source_ids)},
        )
        return self.workflow_service.build_agent_graph_state(refreshed_job, publish_runtime_event=True)

    def build_evidence_set(self, state: ResearchGraphState) -> ResearchGraphState:
        job = self.workflow_service.require_job(state["job_id"])
        self.workflow_service.set_stage_context(
            job,
            "build_evidence_set",
            active_role=self.role,
            active_role_label=self.role_label,
            decision_summary="ResearcherAgent is fetching, cleaning, and approving evidence.",
            pending_action="Rank the evidence set for WriterAgent.",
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
            raise RuntimeError("The fetch pipeline could not extract readable text from the discovered sources.")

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
                f"Approved {len(approved_sources)} evidence items for drafting and indexed {indexed_chunks} chunks "
                f"into evidence memory."
            ),
            pending_action="WriterAgent can now draft sections from approved evidence.",
        )
        self.workflow_service.append_agent_trace(
            refreshed_job,
            role=self.role,
            role_label=self.role_label,
            stage="build_evidence_set",
            summary=f"Built an approved evidence set with {len(approved_sources)} ranked sources.",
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
        self.workflow_service.set_stage_context(
            job,
            "draft_sections",
            active_role=self.role,
            active_role_label=self.role_label,
            decision_summary="WriterAgent is drafting sections from approved evidence.",
            pending_action="Draft the report and bind sections to evidence.",
        )

        payload = self.workflow_service.get_workflow_payload(job)
        approved_source_ids = {str(item) for item in payload.get("approved_source_ids", [])}
        approved_sources = [source for source in self.workflow_service.load_sources(job.id) if source.id in approved_source_ids]
        if not approved_sources:
            raise RuntimeError("WriterAgent cannot draft without approved evidence.")

        report = self.workflow_service.load_latest_report(job.id)
        outline_plan = self.workflow_service.report_service.build_outline(
            job,
            approved_sources,
            list(payload.get("query_history", []) or payload.get("latest_queries", []) or payload.get("queries", [])),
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
            evidence_memory_retrieved_chunks=retrieved_packet_count,
            decision_summary=f"WriterAgent drafted {len(report.outline or [])} sections from approved evidence.",
            pending_action="ReviewerAgent will audit the draft and the evidence bindings.",
        )
        self.workflow_service.append_agent_trace(
            refreshed_job,
            role=self.role,
            role_label=self.role_label,
            stage="draft_sections",
            summary=f"Drafted the report from {len(approved_sources)} approved evidence sources.",
            metadata={
                "drafting_mode": "llm" if self.workflow_service.provider_config.is_configured else "deterministic",
                "report_id": report.id,
                "section_count": len(report.outline or []),
                "retrieved_packets": retrieved_packet_count,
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
        self.workflow_service.set_stage_context(
            job,
            "review_and_audit",
            active_role=self.role,
            active_role_label=self.role_label,
            decision_summary="ReviewerAgent is auditing evidence coverage and report quality.",
            pending_action="Decide approve, warn, or replan.",
        )

        payload = self.workflow_service.get_workflow_payload(job)
        report = self.workflow_service.load_latest_report(job.id)
        approved_sources = [
            source
            for source in self.workflow_service.load_sources(job.id)
            if source.id in {str(item) for item in payload.get("approved_source_ids", [])}
        ]
        review_iteration = int(payload.get("review_iteration", 0)) + 1
        coverage_gaps = self._build_coverage_gaps(report, approved_sources)
        if coverage_gaps and review_iteration <= MAX_REVIEW_REPLANS:
            last_review_outcome = "replan"
            report_quality_status = "needs_revision"
            review_summary = "ReviewerAgent found evidence coverage gaps and requested another research pass."
            pending_action = "PlannerAgent will expand the plan from the latest review gaps."
        elif coverage_gaps:
            last_review_outcome = "approved_with_warnings"
            report_quality_status = "warning"
            review_summary = "ReviewerAgent accepted the report with warnings after exhausting the bounded review loop."
            pending_action = "Finalize the report with explicit warnings."
        else:
            last_review_outcome = "approved"
            report_quality_status = "approved"
            review_summary = "ReviewerAgent approved the draft with sufficient evidence coverage."
            pending_action = "Finalize the report for retrieval and export."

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
            role_label=self.role_label,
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
        self.workflow_service.set_stage_context(
            job,
            "finalize_report",
            active_role=self.role,
            active_role_label=self.role_label,
            decision_summary="ReviewerAgent is finalizing the report outcome.",
            pending_action="Publish the final report state and allow retrieval.",
        )

        payload = self.workflow_service.get_workflow_payload(job)
        report = self.workflow_service.load_latest_report(job.id)
        if report is None or not report.content_md:
            raise RuntimeError("Report not found during finalization.")

        report.status = ReportStatus.READY.value
        self.workflow_service.session.add(report)
        self.workflow_service.session.commit()
        self.workflow_service.session.refresh(report)

        outcome = str(payload.get("last_review_outcome") or "approved")
        final_status = "completed_with_warnings" if outcome == "approved_with_warnings" else "succeeded"
        final_summary = (
            "Report finalized with warnings after exhausting the bounded review loop."
            if final_status == "completed_with_warnings"
            else "Report finalized after reviewer approval."
        )
        refreshed_job = self.workflow_service.require_job(job.id)
        self.workflow_service.update_workflow_payload(
            refreshed_job,
            decision_summary=final_summary,
            pending_action="Review the trace or download the final markdown report.",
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
            role_label=self.role_label,
            stage="finalize_report",
            summary=final_summary,
            metadata={
                "job_status": final_status,
                "report_quality_status": payload.get("report_quality_status"),
            },
        )
        return self.workflow_service.build_agent_graph_state(refreshed_job, publish_runtime_event=True)

    @staticmethod
    def _build_coverage_gaps(report: Report | None, approved_sources: list[Source]) -> list[str]:
        gaps: list[str] = []
        unique_domains = {source.domain for source in approved_sources if source.domain}
        if len(approved_sources) < 2:
            gaps.append("Increase the approved evidence set to at least two readable sources.")
        if len(unique_domains) < 2:
            gaps.append("Increase domain diversity so the report is not supported by a single domain.")
        if report is None:
            gaps.append("A draft report was not created.")
            return gaps

        citation_map = report.citation_map or []
        if not citation_map:
            gaps.append("The draft has no citation map entries.")
            return gaps

        for entry in citation_map:
            if not isinstance(entry, dict):
                continue
            evidence_items = entry.get("evidence_items") or []
            if not evidence_items:
                section = str(entry.get("section") or "Unnamed section")
                gaps.append(f'Add evidence coverage for section "{section}".')

        return list(dict.fromkeys(gaps))
