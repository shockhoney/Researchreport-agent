from __future__ import annotations

from dataclasses import dataclass

from app.services.language_service import normalize_output_language


@dataclass(frozen=True)
class ResearchPlan:
    normalized_topic: str
    normalized_goal: str
    normalized_focus_points: list[str]
    queries: list[str]


class ResearchPlanningService:
    def build_plan(self, *, topic: str, goal: str, focus_points: list[str], output_language: object = None) -> ResearchPlan:
        language = normalize_output_language(output_language)
        normalized_topic = self._normalize_text(topic)
        normalized_goal = self._normalize_text(goal)
        normalized_focus_points = [self._normalize_text(item) for item in focus_points if item.strip()]

        if language == "zh":
            query_candidates = [
                f"{normalized_topic} 市场概览",
                f"{normalized_topic} 行业趋势",
            ]
        else:
            query_candidates = [
                f"{normalized_topic} market overview",
                f"{normalized_topic} industry trends",
            ]

        for point in normalized_focus_points[:3]:
            query_candidates.append(f"{normalized_topic} {point}")

        if normalized_goal:
            query_candidates.append(f"{normalized_topic} {normalized_goal}")

        queries = self._dedupe(query_candidates)[:5]
        return ResearchPlan(
            normalized_topic=normalized_topic,
            normalized_goal=normalized_goal,
            normalized_focus_points=normalized_focus_points,
            queries=queries,
        )

    @staticmethod
    def _normalize_text(value: str) -> str:
        return " ".join(value.split())

    @staticmethod
    def _dedupe(values: list[str]) -> list[str]:
        seen: set[str] = set()
        ordered: list[str] = []
        for value in values:
            if value not in seen:
                seen.add(value)
                ordered.append(value)
        return ordered
