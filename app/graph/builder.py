from dataclasses import dataclass
from typing import TYPE_CHECKING

from langgraph.graph import END, StateGraph

from app.graph.state import ResearchGraphState

if TYPE_CHECKING:
    from app.graph.runtime import AgentWorkflowRuntime


@dataclass(frozen=True)
class WorkflowNodeDefinition:
    key: str
    purpose: str
    depends_on: tuple[str, ...]


@dataclass(frozen=True)
class WorkflowBlueprint:
    orchestration: str
    graph_runtime: str
    agent_runtime: str
    state_strategy: str
    nodes: tuple[WorkflowNodeDefinition, ...]
    notes: tuple[str, ...]


def build_research_workflow_blueprint() -> WorkflowBlueprint:
    return WorkflowBlueprint(
        orchestration="langchain",
        graph_runtime="langgraph",
        agent_runtime="deepagent",
        state_strategy="sqlite-persisted job progress, plan state, review state, and trace metadata",
        nodes=(
            WorkflowNodeDefinition(
                key="intake_normalize",
                purpose="Normalize user intake into structured agent state.",
                depends_on=(),
            ),
            WorkflowNodeDefinition(
                key="plan_research",
                purpose="Create or revise the current research plan.",
                depends_on=("intake_normalize",),
            ),
            WorkflowNodeDefinition(
                key="run_research",
                purpose="Collect candidate sources for the active query batch.",
                depends_on=("plan_research", "replan_if_needed"),
            ),
            WorkflowNodeDefinition(
                key="build_evidence_set",
                purpose="Fetch, clean, rank, and approve evidence.",
                depends_on=("run_research",),
            ),
            WorkflowNodeDefinition(
                key="draft_sections",
                purpose="Draft report sections from approved evidence only.",
                depends_on=("build_evidence_set",),
            ),
            WorkflowNodeDefinition(
                key="review_and_audit",
                purpose="Audit coverage quality and decide approve versus replan.",
                depends_on=("draft_sections",),
            ),
            WorkflowNodeDefinition(
                key="replan_if_needed",
                purpose="Expand the bounded plan when review finds coverage gaps.",
                depends_on=("review_and_audit",),
            ),
            WorkflowNodeDefinition(
                key="finalize_report",
                purpose="Finalize the report and publish the review outcome.",
                depends_on=("review_and_audit",),
            ),
        ),
        notes=(
            "This slice now uses a real LangGraph state graph inside the FastAPI monolith.",
            "Roles stay graph-controlled and exchange only structured state, not open-ended chat.",
            "Redis and ChromaDB remain future execution and memory layers; SQLite stays authoritative for now.",
        ),
    )


def build_research_agent_graph(runtime: "AgentWorkflowRuntime"):
    graph = StateGraph(ResearchGraphState)
    graph.add_node("intake_normalize", runtime.intake_normalize)
    graph.add_node("plan_research", runtime.plan_research)
    graph.add_node("run_research", runtime.run_research)
    graph.add_node("build_evidence_set", runtime.build_evidence_set)
    graph.add_node("draft_sections", runtime.draft_sections)
    graph.add_node("review_and_audit", runtime.review_and_audit)
    graph.add_node("replan_if_needed", runtime.replan_if_needed)
    graph.add_node("finalize_report", runtime.finalize_report)

    graph.set_entry_point("intake_normalize")
    graph.add_edge("intake_normalize", "plan_research")
    graph.add_edge("plan_research", "run_research")
    graph.add_edge("run_research", "build_evidence_set")
    graph.add_edge("build_evidence_set", "draft_sections")
    graph.add_edge("draft_sections", "review_and_audit")
    graph.add_conditional_edges(
        "review_and_audit",
        runtime.route_after_review,
        {
            "replan": "replan_if_needed",
            "finalize": "finalize_report",
        },
    )
    graph.add_edge("replan_if_needed", "run_research")
    graph.add_edge("finalize_report", END)
    return graph.compile()
