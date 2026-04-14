from __future__ import annotations

from app.graph.builder import build_research_agent_graph
from app.graph.roles import PlannerAgent, ResearcherAgent, ReviewerAgent, WriterAgent
from app.graph.state import ResearchGraphState


class AgentWorkflowRuntime:
    def __init__(self, workflow_service) -> None:
        self.workflow_service = workflow_service
        self.planner = PlannerAgent(workflow_service)
        self.researcher = ResearcherAgent(workflow_service)
        self.writer = WriterAgent(workflow_service)
        self.reviewer = ReviewerAgent(workflow_service)
        self.graph = build_research_agent_graph(self)

    def run(self, state: ResearchGraphState) -> ResearchGraphState:
        return self.graph.invoke(state)

    def intake_normalize(self, state: ResearchGraphState) -> ResearchGraphState:
        return self.planner.intake_normalize(state)

    def plan_research(self, state: ResearchGraphState) -> ResearchGraphState:
        return self.planner.plan_research(state)

    def run_research(self, state: ResearchGraphState) -> ResearchGraphState:
        return self.researcher.run_research(state)

    def build_evidence_set(self, state: ResearchGraphState) -> ResearchGraphState:
        return self.researcher.build_evidence_set(state)

    def draft_sections(self, state: ResearchGraphState) -> ResearchGraphState:
        return self.writer.draft_sections(state)

    def review_and_audit(self, state: ResearchGraphState) -> ResearchGraphState:
        return self.reviewer.review_and_audit(state)

    def replan_if_needed(self, state: ResearchGraphState) -> ResearchGraphState:
        return self.planner.replan_if_needed(state)

    def finalize_report(self, state: ResearchGraphState) -> ResearchGraphState:
        return self.reviewer.finalize_report(state)

    @staticmethod
    def route_after_review(state: ResearchGraphState) -> str:
        if str(state.get("last_review_outcome") or "") == "replan":
            return "replan"
        return "finalize"
