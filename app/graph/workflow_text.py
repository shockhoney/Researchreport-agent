from __future__ import annotations

from app.graph.state import STAGE_BY_KEY, WorkflowStageDefinition
from app.services.language_service import OutputLanguage, normalize_output_language


ROLE_LABELS: dict[str, dict[OutputLanguage, str]] = {
    "planner": {"zh": "规划 Agent", "en": "Planner Agent"},
    "researcher": {"zh": "研究 Agent", "en": "Researcher Agent"},
    "writer": {"zh": "写作 Agent", "en": "Writer Agent"},
    "reviewer": {"zh": "审核 Agent", "en": "Reviewer Agent"},
}


STAGE_COPY: dict[str, dict[OutputLanguage, tuple[str, str]]] = {
    "intake_normalize": {
        "zh": ("规范化调研输入", "Planner Agent 清洗用户输入，并整理成结构化任务上下文。"),
        "en": (
            "Normalize the research intake",
            "PlannerAgent cleans the user intake and turns it into a structured job context.",
        ),
    },
    "plan_research": {
        "zh": ("规划调研路径", "Planner Agent 生成当前计划版本、检索簇和章节目标。"),
        "en": (
            "Plan the research approach",
            "PlannerAgent creates the current plan version, query clusters, and section objectives.",
        ),
    },
    "run_research": {
        "zh": ("检索候选证据", "Researcher Agent 执行当前检索批次，并收集候选来源。"),
        "en": (
            "Search for candidate evidence",
            "ResearcherAgent executes the current query batch and collects candidate sources.",
        ),
    },
    "build_evidence_set": {
        "zh": ("构建可用证据集", "Researcher Agent 抓取、清洗、排序并批准写作用证据。"),
        "en": (
            "Build the approved evidence set",
            "ResearcherAgent fetches, cleans, ranks, and approves evidence for drafting.",
        ),
    },
    "draft_sections": {
        "zh": ("撰写报告章节", "Writer Agent 只基于已批准证据撰写报告。"),
        "en": ("Draft report sections", "WriterAgent drafts the report from approved evidence only."),
    },
    "review_and_audit": {
        "zh": ("审核证据覆盖", "Reviewer Agent 审核覆盖度、引用支撑，以及是否需要继续补充。"),
        "en": (
            "Review evidence coverage",
            "ReviewerAgent audits coverage, citation support, and whether another pass is required.",
        ),
    },
    "replan_if_needed": {
        "zh": ("按需扩展计划", "Planner Agent 将审核缺口转化为有边界的后续调研轮次。"),
        "en": (
            "Expand the plan if needed",
            "PlannerAgent converts review gaps into a bounded follow-up research pass.",
        ),
    },
    "finalize_report": {
        "zh": ("定稿报告", "Reviewer Agent 关闭有边界的审核循环，并标记报告可读取。"),
        "en": ("Finalize the report", "ReviewerAgent closes the bounded loop and marks the report ready for retrieval."),
    },
}


def get_role_label(role: str, output_language: object) -> str:
    language = normalize_output_language(output_language)
    return ROLE_LABELS.get(role, {}).get(language) or role.replace("_", " ").title()


def get_stage_copy(stage: WorkflowStageDefinition, output_language: object) -> tuple[str, str, str]:
    language = normalize_output_language(output_language)
    label, description = STAGE_COPY.get(stage.key, {}).get(language, (stage.label, stage.description))
    return label, description, get_role_label(stage.active_role, language)


def get_stage_copy_by_key(stage_key: str, output_language: object) -> tuple[str, str, str]:
    stage = STAGE_BY_KEY[stage_key]
    return get_stage_copy(stage, output_language)
