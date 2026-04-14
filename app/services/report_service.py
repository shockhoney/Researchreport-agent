from __future__ import annotations

from dataclasses import dataclass

from app.models.job import Job
from app.models.report import Report
from app.models.source import Source
from app.providers.base import LLMProviderConfig
from app.providers.openai_compatible import OpenAICompatibleChatProvider
from app.schemas.report import CitationEvidenceItemRead, CitationMapEntryRead, ReportRead


@dataclass(frozen=True)
class ReportPlan:
    title: str
    outline: list[str]
    summary: str
    markdown_content: str


@dataclass(frozen=True)
class SourceReference:
    label: str
    source_id: str
    title: str
    url: str
    domain: str | None
    query: str
    snippet: str | None


@dataclass(frozen=True)
class DraftedReport:
    summary: str | None
    markdown_content: str
    citation_map: list[dict[str, object]]


class ReportService:
    @staticmethod
    def build_markdown_export_filename(job: Job) -> str:
        return f"research-worker-{job.id}.md"

    def build_outline(self, job: Job, sources: list[Source], queries: list[str]) -> ReportPlan:
        dominant_domains = self._top_domains(sources)
        outline = [
            "Executive summary",
            "Market definition and scope",
            *[f"Focus area: {point}" for point in job.focus_points[:4]],
            "Actionable interview talking points",
        ]
        summary = (
            f"Prepared research coverage from {len(sources)} sources across "
            f"{len(dominant_domains)} domains, ready for drafting and citation mapping."
        )
        top_domain_lines = [f"- {domain}" for domain in dominant_domains] or ["- No fetched domains yet"]
        markdown_lines = [
            f"# {job.topic} research plan",
            "",
            summary,
            "",
            "## Search queries",
            *[f"- {query}" for query in queries],
            "",
            "## Outline",
            *[f"- {section}" for section in outline],
            "",
            "## Top domains",
            *top_domain_lines,
        ]
        return ReportPlan(
            title=f"{job.topic} research report",
            outline=outline,
            summary=summary,
            markdown_content="\n".join(markdown_lines),
        )

    def build_draft(
        self,
        *,
        job: Job,
        outline: list[str],
        outline_summary: str,
        sources: list[Source],
        queries: list[str],
        provider_config: LLMProviderConfig,
        section_evidence_packets: dict[str, list[dict[str, object]]] | None = None,
    ) -> DraftedReport:
        references = self._build_source_references(sources)
        citation_map = self.build_citation_map(outline, references, section_evidence_packets or {})
        if provider_config.is_configured:
            markdown = self._build_provider_backed_markdown(
                job=job,
                outline=outline,
                outline_summary=outline_summary,
                references=references,
                queries=queries,
                provider_config=provider_config,
                section_evidence_packets=section_evidence_packets or {},
            )
        else:
            markdown = self._build_fallback_markdown(
                job=job,
                outline=outline,
                outline_summary=outline_summary,
                references=references,
                queries=queries,
                citation_map=citation_map,
                section_evidence_packets=section_evidence_packets or {},
            )

        summary = self.extract_summary(markdown) or outline_summary
        return DraftedReport(
            summary=summary,
            markdown_content=markdown,
            citation_map=citation_map,
        )

    def build_citation_map(
        self,
        outline: list[str],
        references: list[SourceReference],
        section_evidence_packets: dict[str, list[dict[str, object]]],
    ) -> list[dict[str, object]]:
        entries: list[dict[str, object]] = []
        label_by_source = {reference.source_id: reference.label for reference in references}
        for index, section in enumerate(outline):
            attached = self._pick_references_for_section(references, index)
            packets = section_evidence_packets.get(section, [])
            if packets:
                evidence_items = []
                for packet_index, packet in enumerate(packets, start=1):
                    source_id = str(packet.get("source_id") or "")
                    evidence_items.append(
                        {
                            "label": label_by_source.get(source_id, f"M{packet_index}"),
                            "source_id": source_id,
                            "source_title": str(packet.get("source_title") or source_id or "Untitled source"),
                            "source_url": str(packet.get("source_url") or ""),
                            "source_domain": str(packet.get("source_domain") or "") or None,
                            "search_query": str(packet.get("search_query") or "") or None,
                            "snippet": str(packet.get("snippet") or "") or None,
                        }
                    )
            else:
                evidence_items = [
                    {
                        "label": reference.label,
                        "source_id": reference.source_id,
                        "source_title": reference.title,
                        "source_url": reference.url,
                        "source_domain": reference.domain,
                        "search_query": reference.query,
                        "snippet": reference.snippet,
                    }
                    for reference in attached
                ]
            entries.append(
                {
                    "section": section,
                    "evidence_items": evidence_items,
                }
            )
        return entries

    def to_report_read(
        self,
        report: Report,
        *,
        review_summary: str | None = None,
        coverage_gaps: list[str] | None = None,
        report_quality_status: str | None = None,
    ) -> ReportRead:
        return ReportRead(
            id=report.id,
            job_id=report.job_id,
            status=report.status,
            title=report.title,
            summary=self.extract_summary(report.content_md),
            outline_sections=list(report.outline or []),
            review_summary=review_summary,
            coverage_gaps=list(coverage_gaps or []),
            report_quality_status=report_quality_status,
            markdown_content=report.content_md or "",
            citation_map=[
                self._normalize_citation_map_entry(item)
                for item in (report.citation_map or [])
                if isinstance(item, dict)
            ],
            source_count=report.source_count,
            created_at=report.created_at,
            updated_at=report.updated_at,
        )

    @staticmethod
    def extract_summary(markdown_content: str | None) -> str | None:
        if not markdown_content:
            return None
        for line in markdown_content.splitlines():
            cleaned = line.strip()
            if cleaned and not cleaned.startswith("#"):
                return cleaned
        return None

    @staticmethod
    def _top_domains(sources: list[Source]) -> list[str]:
        counts: dict[str, int] = {}
        for source in sources:
            if source.domain:
                counts[source.domain] = counts.get(source.domain, 0) + 1

        ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        return [domain for domain, _count in ordered[:5]]

    def _build_provider_backed_markdown(
        self,
        *,
        job: Job,
        outline: list[str],
        outline_summary: str,
        references: list[SourceReference],
        queries: list[str],
        provider_config: LLMProviderConfig,
        section_evidence_packets: dict[str, list[dict[str, object]]],
    ) -> str:
        system_prompt = (
            "You write concise market research reports in markdown. "
            "Use only the supplied evidence. Do not invent data. "
            "Keep the provided section headings. Cite evidence inline with labels like [S1]."
        )
        source_lines: list[str] = []
        for reference in references:
            source_lines.extend(
                [
                    f"{reference.label}. {reference.title}",
                    f"URL: {reference.url}",
                    f"Query: {reference.query}",
                    f"Evidence: {reference.snippet or 'Readable source content was extracted.'}",
                    "",
                ]
            )
        section_packet_lines: list[str] = []
        for section in outline:
            packets = section_evidence_packets.get(section, [])
            section_packet_lines.append(f"Section: {section}")
            if not packets:
                section_packet_lines.append("- No indexed evidence packets were retrieved.")
                section_packet_lines.append("")
                continue
            for packet in packets:
                section_packet_lines.extend(
                    [
                        f"- Source: {packet.get('source_title') or packet.get('source_id')}",
                        f"  Query: {packet.get('search_query') or 'n/a'}",
                        f"  Evidence chunk: {packet.get('snippet') or 'n/a'}",
                    ]
                )
            section_packet_lines.append("")

        user_prompt = "\n".join(
            [
                f"Topic: {job.topic}",
                f"Goal: {job.goal}",
                "Focus points:",
                *[f"- {point}" for point in job.focus_points],
                "",
                f"Planning summary: {outline_summary}",
                "Search queries:",
                *[f"- {query}" for query in queries],
                "",
                "Required outline:",
                *[f"- {section}" for section in outline],
                "",
                "Source pack:",
                *source_lines,
                "",
                "Section evidence packets:",
                *section_packet_lines,
                "Return markdown only. Include a final '## Sources' section listing the source labels and URLs.",
            ]
        )

        markdown = OpenAICompatibleChatProvider(provider_config).generate_markdown(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        ).strip()
        if not markdown.startswith("# "):
            markdown = f"# {job.topic} research report\n\n{markdown}"
        if "## Sources" not in markdown:
            markdown = "\n\n".join([markdown, "\n".join(self._build_sources_appendix(references))]).strip()
        return markdown

    def _build_fallback_markdown(
        self,
        *,
        job: Job,
        outline: list[str],
        outline_summary: str,
        references: list[SourceReference],
        queries: list[str],
        citation_map: list[dict[str, object]],
        section_evidence_packets: dict[str, list[dict[str, object]]],
    ) -> str:
        lines = [
            f"# {job.topic} research report",
            "",
            outline_summary,
            "",
            "## Research brief",
            f"- Goal: {job.goal}",
            *[f"- Focus point: {point}" for point in job.focus_points],
            "",
            "## Search coverage",
            *[f"- Query: {query}" for query in queries],
            "",
        ]

        for section_index, section in enumerate(outline):
            lines.append(f"## {section}")
            entry = citation_map[section_index] if section_index < len(citation_map) else None
            attached = self._pick_references_for_section(references, section_index)
            citation_suffix = self._citation_suffix(attached)
            packets = section_evidence_packets.get(section, [])
            if attached:
                lines.append(
                    f"This section synthesizes the current evidence for {section.lower()} in the context of {job.topic}.{citation_suffix}"
                )
                lines.append("")
                packet_by_source = {
                    str(packet.get("source_id")): str(packet.get("snippet") or "").strip()
                    for packet in packets
                    if isinstance(packet, dict)
                }
                for reference in attached:
                    evidence = packet_by_source.get(reference.source_id) or reference.snippet or (
                        "Readable source content was extracted during the fetch step."
                    )
                    lines.append(
                        f"- [{reference.label}] {reference.title} ({reference.domain or 'source'}) indicates {evidence}"
                    )
            else:
                lines.append("No readable sources are mapped to this section yet.")
            if entry:
                lines.append("")
                labels = [f"[{reference.label}]" for reference in attached]
                if labels:
                    lines.append("Mapped sources: " + ", ".join(labels))
            lines.append("")

        lines.extend(self._build_sources_appendix(references))
        return "\n".join(lines).strip()

    def _build_source_references(self, sources: list[Source]) -> list[SourceReference]:
        references: list[SourceReference] = []
        for index, source in enumerate(sources[:8], start=1):
            references.append(
                SourceReference(
                    label=f"S{index}",
                    source_id=source.id,
                    title=source.title,
                    url=source.url,
                    domain=source.domain,
                    query=source.query,
                    snippet=self._normalize_snippet(source.snippet or source.cleaned_text),
                )
            )
        return references

    @staticmethod
    def _pick_references_for_section(
        references: list[SourceReference],
        section_index: int,
    ) -> list[SourceReference]:
        if not references:
            return []
        if len(references) <= 2:
            return references

        start = min(section_index, max(len(references) - 2, 0))
        return references[start : start + 2]

    @staticmethod
    def _normalize_snippet(value: str | None) -> str | None:
        if not value:
            return None
        collapsed = " ".join(value.split())
        return collapsed[:320].strip() or None

    def _normalize_citation_map_entry(self, item: dict[str, object]) -> CitationMapEntryRead:
        if "evidence_items" in item:
            return CitationMapEntryRead.model_validate(item)

        source_ids = item.get("source_ids") or []
        source_titles = item.get("source_titles") or []
        source_urls = item.get("source_urls") or []

        evidence_items: list[CitationEvidenceItemRead] = []
        for index, source_id in enumerate(source_ids):
            if not isinstance(source_id, str):
                continue

            source_title = source_titles[index] if index < len(source_titles) else source_id
            source_url = source_urls[index] if index < len(source_urls) else ""
            evidence_items.append(
                CitationEvidenceItemRead(
                    label=f"S{index + 1}",
                    source_id=source_id,
                    source_title=source_title if isinstance(source_title, str) else source_id,
                    source_url=source_url if isinstance(source_url, str) else "",
                    source_domain=None,
                    search_query=None,
                    snippet=None,
                )
            )

        return CitationMapEntryRead(
            section=str(item.get("section") or "Untitled section"),
            evidence_items=evidence_items,
        )

    @staticmethod
    def _citation_suffix(references: list[SourceReference]) -> str:
        if not references:
            return ""
        return " " + " ".join(f"[{reference.label}]" for reference in references)

    @staticmethod
    def _build_sources_appendix(references: list[SourceReference]) -> list[str]:
        lines = ["## Sources", ""]
        if not references:
            lines.append("- No readable sources were available.")
            return lines

        for reference in references:
            lines.append(f"- [{reference.label}] {reference.title} - {reference.url}")
        return lines
