from __future__ import annotations

from app.graph.builder import build_research_agent_graph
from app.graph.roles import PlannerAgent, ResearcherAgent, ReviewerAgent, WriterAgent
from app.graph.state import RESEARCH_WORKFLOW_STAGES, ResearchGraphState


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

    def resume(self, state: ResearchGraphState) -> ResearchGraphState:
        current_stage = str(state.get("current_stage") or "").strip()
        stage_order = [stage.key for stage in RESEARCH_WORKFLOW_STAGES]
        if current_stage not in stage_order:
            current_stage = stage_order[0]

        current_state = state
        stage_index = stage_order.index(current_stage)
        while stage_index < len(stage_order):
            stage_key = stage_order[stage_index]
            current_state = self._run_stage(stage_key, current_state)

            if stage_key == "review_and_audit":
                if self.route_after_review(current_state) == "replan":
                    current_state = self.replan_if_needed(current_state)
                    stage_index = stage_order.index("run_research")
                    continue
                stage_index = stage_order.index("finalize_report")
                continue

            if stage_key == "replan_if_needed":
                stage_index = stage_order.index("run_research")
                continue

            if stage_key == "finalize_report":
                return current_state

            stage_index += 1

        return current_state

    def _run_stage(self, stage_key: str, state: ResearchGraphState) -> ResearchGraphState:
        if stage_key == "intake_normalize":
            return self.intake_normalize(state)
        if stage_key == "plan_research":
            return self.plan_research(state)
        if stage_key == "run_research":
            return self.run_research(state)
        if stage_key == "build_evidence_set":
            return self.build_evidence_set(state)
        if stage_key == "draft_sections":
            return self.draft_sections(state)
        if stage_key == "review_and_audit":
            return self.review_and_audit(state)
        if stage_key == "replan_if_needed":
            return self.replan_if_needed(state)
        if stage_key == "finalize_report":
            return self.finalize_report(state)
        return state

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
