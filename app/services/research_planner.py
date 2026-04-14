from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re

from app.models.job import Job


QUERY_LIMIT = 5
TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]{2,}")
STOPWORDS = {
    "about",
    "after",
    "against",
    "build",
    "focused",
    "for",
    "from",
    "interviews",
    "market",
    "prepare",
    "ready",
    "report",
    "research",
    "snapshot",
    "team",
    "the",
    "with",
}


@dataclass(frozen=True)
class SearchPlan:
    primary_query: str
    queries: list[str]


class ResearchPlanner:
    def build_search_plan(self, job: Job) -> SearchPlan:
        topic = self._normalize(job.topic)
        focus_points = [self._normalize(point) for point in job.focus_points if self._normalize(point)]
        goal_terms = self._extract_goal_terms(job.goal)
        year = str(datetime.now().year)

        candidate_queries = [
            f"{topic} market landscape",
            f"{topic} industry trends {year}",
        ]
        candidate_queries.extend(f"{topic} {point}" for point in focus_points[:3])
        if goal_terms:
            candidate_queries.append(f"{topic} {' '.join(goal_terms[:3])}")

        queries = self._dedupe_queries(candidate_queries)
        primary_query = queries[0] if queries else topic
        return SearchPlan(primary_query=primary_query, queries=queries or [topic])

    @staticmethod
    def _normalize(value: str) -> str:
        return " ".join(value.strip().split())

    def _extract_goal_terms(self, goal: str) -> list[str]:
        tokens = []
        for match in TOKEN_RE.findall(goal.lower()):
            if match not in STOPWORDS:
                tokens.append(match)

        deduped: list[str] = []
        seen: set[str] = set()
        for token in tokens:
            if token not in seen:
                deduped.append(token)
                seen.add(token)
        return deduped[:4]

    def _dedupe_queries(self, values: list[str]) -> list[str]:
        deduped: list[str] = []
        seen: set[str] = set()
        for value in values:
            normalized = self._normalize(value)
            if not normalized:
                continue
            lowered = normalized.lower()
            if lowered in seen:
                continue
            deduped.append(normalized)
            seen.add(lowered)
            if len(deduped) >= QUERY_LIMIT:
                break
        return deduped
