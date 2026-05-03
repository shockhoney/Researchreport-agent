from dataclasses import dataclass
from typing import Any, Literal, TypedDict


WorkflowStepState = Literal["completed", "current", "pending", "failed"]


@dataclass(frozen=True)
class WorkflowStageDefinition:
    key: str
    label: str
    description: str
    progress_percent: int
    active_role: str
    active_role_label: str


class WorkflowStepSnapshot(TypedDict):
    key: str
    label: str
    description: str
    progress_percent: int
    state: WorkflowStepState


class SourcePreviewState(TypedDict, total=False):
    id: str
    url: str
    title: str | None
    domain: str | None
    status: str
    search_query: str | None
    search_score: float | None
    word_count: int


class ReportPreviewState(TypedDict, total=False):
    id: str
    status: str
    title: str
    summary: str | None
    outline_sections: list[str]
    review_summary: str | None
    coverage_gaps: list[str]
    report_quality_status: str | None


class AgentTraceEntryState(TypedDict, total=False):
    role: str
    role_label: str
    stage: str
    summary: str
    metadata: dict[str, Any]
    timestamp: str


class ResearchGraphState(TypedDict, total=False):
    job_id: str
    topic: str
    goal: str
    focus_points: list[str]
    output_language: str
    normalized_topic: str
    normalized_goal: str
    normalized_focus_points: list[str]
    status: str
    current_stage: str
    progress_percent: int
    error_message: str | None
    active_role: str | None
    active_role_label: str | None
    plan_version: int
    review_iteration: int
    decision_summary: str | None
    pending_action: str | None
    last_review_outcome: str | None
    queries: list[str]
    latest_queries: list[str]
    query_history: list[str]
    query_clusters: list[dict[str, Any]]
    information_gaps: list[str]
    section_plan: list[str]
    source_count: int
    fetched_source_count: int
    failed_source_count: int
    candidate_source_ids: list[str]
    approved_source_ids: list[str]
    source_preview: list[SourcePreviewState]
    report: ReportPreviewState | None
    review_summary: str | None
    coverage_gaps: list[str]
    report_quality_status: str | None
    agent_trace: list[AgentTraceEntryState]
    metadata: dict[str, Any]


MAX_REVIEW_REPLANS = 2


RESEARCH_WORKFLOW_STAGES: tuple[WorkflowStageDefinition, ...] = (
    WorkflowStageDefinition(
        key="intake_normalize",
        label="Normalize the research intake",
        description="PlannerAgent cleans the user intake and turns it into a structured job context.",
        progress_percent=8,
        active_role="planner",
        active_role_label="Planner Agent",
    ),
    WorkflowStageDefinition(
        key="plan_research",
        label="Plan the research approach",
        description="PlannerAgent creates the current plan version, query clusters, and section objectives.",
        progress_percent=18,
        active_role="planner",
        active_role_label="Planner Agent",
    ),
    WorkflowStageDefinition(
        key="run_research",
        label="Search for candidate evidence",
        description="ResearcherAgent executes the current query batch and collects candidate sources.",
        progress_percent=34,
        active_role="researcher",
        active_role_label="Researcher Agent",
    ),
    WorkflowStageDefinition(
        key="build_evidence_set",
        label="Build the approved evidence set",
        description="ResearcherAgent fetches, cleans, ranks, and approves evidence for drafting.",
        progress_percent=52,
        active_role="researcher",
        active_role_label="Researcher Agent",
    ),
    WorkflowStageDefinition(
        key="draft_sections",
        label="Draft report sections",
        description="WriterAgent drafts the report from approved evidence only.",
        progress_percent=72,
        active_role="writer",
        active_role_label="Writer Agent",
    ),
    WorkflowStageDefinition(
        key="review_and_audit",
        label="Review evidence coverage",
        description="ReviewerAgent audits coverage, citation support, and whether another pass is required.",
        progress_percent=86,
        active_role="reviewer",
        active_role_label="Reviewer Agent",
    ),
    WorkflowStageDefinition(
        key="replan_if_needed",
        label="Expand the plan if needed",
        description="PlannerAgent converts review gaps into a bounded follow-up research pass.",
        progress_percent=92,
        active_role="planner",
        active_role_label="Planner Agent",
    ),
    WorkflowStageDefinition(
        key="finalize_report",
        label="Finalize the report",
        description="ReviewerAgent closes the bounded loop and marks the report ready for retrieval.",
        progress_percent=100,
        active_role="reviewer",
        active_role_label="Reviewer Agent",
    ),
)

STAGE_BY_KEY = {stage.key: stage for stage in RESEARCH_WORKFLOW_STAGES}
FINAL_STAGE_KEY = RESEARCH_WORKFLOW_STAGES[-1].key
