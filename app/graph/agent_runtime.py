from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
from typing import Any


AGENT_ROLES = {
    "planner": "PlannerAgent",
    "researcher": "ResearcherAgent",
    "writer": "WriterAgent",
    "reviewer": "ReviewerAgent",
}

AGENT_ROLE_LABELS = {
    "planner": "Planner",
    "researcher": "Researcher",
    "writer": "Writer",
    "reviewer": "Reviewer",
}


def ensure_agent_state(payload: dict[str, Any] | None) -> dict[str, Any]:
    state = deepcopy(payload or {})
    state.setdefault("agent_trace", [])
    state.setdefault("active_role", AGENT_ROLES["planner"])
    state.setdefault("active_role_label", AGENT_ROLE_LABELS["planner"])
    state.setdefault("plan_version", 1)
    state.setdefault("review_iteration", 0)
    state.setdefault("decision_summary", "Preparing the research plan.")
    state.setdefault("pending_action", "Normalize the intake and create the first research plan.")
    state.setdefault("last_review_outcome", "not_reviewed")
    state.setdefault("review_summary", None)
    state.setdefault("coverage_gaps", [])
    state.setdefault("report_quality_status", "drafting")
    return state


def set_agent_context(
    payload: dict[str, Any] | None,
    *,
    role: str,
    label: str,
    decision_summary: str,
    pending_action: str,
    plan_version: int | None = None,
    review_iteration: int | None = None,
    last_review_outcome: str | None = None,
    review_summary: str | None = None,
    coverage_gaps: list[str] | None = None,
    report_quality_status: str | None = None,
) -> dict[str, Any]:
    state = ensure_agent_state(payload)
    state["active_role"] = role
    state["active_role_label"] = label
    state["decision_summary"] = decision_summary
    state["pending_action"] = pending_action
    if plan_version is not None:
        state["plan_version"] = plan_version
    if review_iteration is not None:
        state["review_iteration"] = review_iteration
    if last_review_outcome is not None:
        state["last_review_outcome"] = last_review_outcome
    if review_summary is not None:
        state["review_summary"] = review_summary
    if coverage_gaps is not None:
        state["coverage_gaps"] = coverage_gaps
    if report_quality_status is not None:
        state["report_quality_status"] = report_quality_status
    return state


def append_agent_trace(
    payload: dict[str, Any] | None,
    *,
    role: str,
    stage: str,
    summary: str,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    state = ensure_agent_state(payload)
    trace = list(state.get("agent_trace", []))
    trace.append(
        {
            "role": role,
            "role_label": _label_for_role(role),
            "stage": stage,
            "summary": summary,
            "timestamp": datetime.now(UTC).isoformat(),
            "metadata": metadata or {},
        }
    )
    state["agent_trace"] = trace
    return state


def _label_for_role(role: str) -> str:
    return AGENT_ROLE_LABELS.get(role, role.replace("_", " ").title())
