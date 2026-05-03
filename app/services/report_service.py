from __future__ import annotations

from dataclasses import dataclass
import re

from app.models.job import Job
from app.models.report import Report
from app.models.source import Source
from app.providers.base import LLMProviderConfig, LLMProviderRequestError
from app.providers.openai_compatible import OpenAICompatibleChatProvider
from app.schemas.report import CitationEvidenceItemRead, CitationMapEntryRead, ReportRead
from app.services.language_service import normalize_output_language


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

    def build_outline(
        self,
        job: Job,
        sources: list[Source],
        queries: list[str],
        *,
        output_language: object = None,
        template_requirements: str | None = None,
    ) -> ReportPlan:
        language = normalize_output_language(output_language)
        dominant_domains = self._top_domains(sources)
        template_outline = self._outline_from_template_requirements(template_requirements, language)
        outline = template_outline or self._market_research_outline(job, language)
        framework_lines = [f"- {item}" for item in self._market_research_frameworks(language)]
        if language == "zh":
            summary = (
                f"已从 {len(sources)} 个来源、{len(dominant_domains)} 个域名准备市场研究覆盖；"
                "报告将按咨询式结构输出市场规模、竞争格局、驱动因素、风险和行动建议。"
            )
            top_domain_lines = [f"- {domain}" for domain in dominant_domains] or ["- 暂无已抓取域名"]
            markdown_lines = [
                f"# {job.topic} 市场研究计划",
                "",
                summary,
                "",
                "## 检索式",
                *[f"- {query}" for query in queries],
                "",
                "## 咨询式大纲",
                *[f"- {section}" for section in outline],
                "",
                "## 应用框架",
                *framework_lines,
                "",
                *self._template_requirement_markdown_lines(template_requirements, language),
                "## 主要域名",
                *top_domain_lines,
            ]
            title = f"{job.topic} 市场研究报告"
        else:
            summary = (
                f"Prepared research coverage from {len(sources)} sources across "
                f"{len(dominant_domains)} domains. The report will use a consulting-style market research "
                "structure covering market sizing, competition, drivers, risks, and recommendations."
            )
            top_domain_lines = [f"- {domain}" for domain in dominant_domains] or ["- No fetched domains yet"]
            markdown_lines = [
                f"# {job.topic} market research plan",
                "",
                summary,
                "",
                "## Search queries",
                *[f"- {query}" for query in queries],
                "",
                "## Consulting-grade outline",
                *[f"- {section}" for section in outline],
                "",
                "## Applied frameworks",
                *framework_lines,
                "",
                *self._template_requirement_markdown_lines(template_requirements, language),
                "## Top domains",
                *top_domain_lines,
            ]
            title = f"{job.topic} market research report"
        return ReportPlan(
            title=title,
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
        output_language: object = None,
        template_requirements: str | None = None,
    ) -> DraftedReport:
        language = normalize_output_language(output_language)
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
                output_language=language,
                template_requirements=template_requirements,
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
                output_language=language,
                template_requirements=template_requirements,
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
            markdown_content=self.strip_sources_appendix(report.content_md or ""),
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

    @classmethod
    def strip_sources_appendix(cls, markdown_content: str | None) -> str:
        if not markdown_content:
            return ""
        body_lines, _sources_lines = cls._split_markdown_sources(markdown_content)
        return "\n".join(body_lines).rstrip()

    def build_template_adapted_markdown(
        self,
        *,
        job: Job,
        report: Report,
        template_requirements: str | None,
        provider_config: LLMProviderConfig,
        output_language: object = None,
    ) -> str:
        requirements = self._limit_text(template_requirements, 6000)
        current_markdown = report.content_md or ""
        if not requirements or not current_markdown.strip():
            return current_markdown

        if provider_config.is_configured:
            try:
                return self._build_provider_template_adapted_markdown(
                    job=job,
                    report=report,
                    template_requirements=requirements,
                    provider_config=provider_config,
                    output_language=output_language,
                )
            except LLMProviderRequestError:
                pass

        return self._build_fallback_template_adapted_markdown(
            job=job,
            report=report,
            template_requirements=requirements,
            output_language=output_language,
        )

    def _build_provider_template_adapted_markdown(
        self,
        *,
        job: Job,
        report: Report,
        template_requirements: str,
        provider_config: LLMProviderConfig,
        output_language: object = None,
    ) -> str:
        language = normalize_output_language(output_language)
        system_prompt = (
            "You are a report-formatting agent. Rewrite the existing source-grounded research report so it follows "
            "the uploaded template or format-requirement document. Preserve factual claims, evidence labels, URLs, "
            "and source limitations. Do not invent data. Do not copy instructional template text as final report content. "
            "Return markdown only."
        )
        if language == "zh":
            system_prompt = f"{system_prompt} Write the final report in Simplified Chinese."

        current_markdown = self._limit_text(report.content_md or "", 30000)
        user_prompt = "\n".join(
            [
                f"Topic: {job.topic}",
                f"Goal: {job.goal}",
                "Focus points:",
                *[f"- {point}" for point in job.focus_points],
                "",
                "Uploaded template / format requirements:",
                template_requirements,
                "",
                "Current source-grounded report markdown:",
                current_markdown,
            ]
        )
        markdown = OpenAICompatibleChatProvider(provider_config).generate_markdown(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        ).strip()
        if not markdown.startswith("# "):
            markdown = f"# {report.title or job.topic}\n\n{markdown}"
        return markdown

    def _build_fallback_template_adapted_markdown(
        self,
        *,
        job: Job,
        report: Report,
        template_requirements: str,
        output_language: object = None,
    ) -> str:
        language = normalize_output_language(output_language)
        outline = self._outline_from_template_requirements(template_requirements, language)
        if not outline:
            return report.content_md or ""

        body_lines, _sources_lines = self._split_markdown_sources(report.content_md or "")
        body_items = self._markdown_body_items(body_lines)
        body_chunks = self._chunk_items(body_items, max(1, len([section for section in outline if not self._is_source_like_section(section)])))
        chunk_index = 0
        title = report.title or (f"{job.topic} research report")
        lines = [f"# {title}", ""]
        summary = self.extract_summary(report.content_md) or job.goal

        for section in outline:
            lines.extend([f"## {section}", ""])
            if self._is_toc_like_section(section):
                lines.extend(f"- {item}" for item in outline)
            elif self._is_summary_like_section(section):
                lines.append(summary)
            elif self._is_source_like_section(section):
                lines.append(summary)
            else:
                chunk = body_chunks[chunk_index] if chunk_index < len(body_chunks) else []
                chunk_index += 1
                if chunk:
                    lines.extend(chunk)
                else:
                    lines.append(summary)
            lines.append("")

        return "\n".join(lines).strip()

    @classmethod
    def _template_requirement_prompt_lines(cls, template_requirements: str | None, language: object) -> list[str]:
        requirements = cls._limit_text(template_requirements, 6000)
        if not requirements:
            return []
        heading = "Uploaded template / format requirements"
        return [f"{heading}:", requirements, ""]

    @classmethod
    def _template_requirement_markdown_lines(cls, template_requirements: str | None, language: object) -> list[str]:
        return []

    @classmethod
    def _outline_from_template_requirements_legacy(cls, template_requirements: str | None, language: object) -> list[str]:
        if not template_requirements:
            return []

        candidates: list[str] = []
        seen: set[str] = set()
        for raw_line in template_requirements.splitlines():
            cleaned = cls._strip_template_heading_marker(raw_line)
            lowered = cleaned.lower()
            if not cleaned or lowered.startswith("template file:"):
                continue
            if "{{" in cleaned or "}}" in cleaned:
                continue
            if len(cleaned) > 90:
                continue

            looks_structural = bool(
                re.match(r"^(#{1,6}\s+|\d+(\.\d+)*[.)、]\s*|chapter\s+\d+|section\s+\d+)", raw_line.strip(), re.I)
                or re.match(r"^(\u7b2c[\u4e00-\u9fa5\d]+[\u7ae0\u8282\u90e8\u5206\u7bc7]|[\u4e00-\u9fa5]{1,3}[、.])", raw_line.strip())
                or any(token in lowered for token in cls._template_heading_tokens())
            )
            if not looks_structural:
                continue
            if cleaned in seen:
                continue
            seen.add(cleaned)
            candidates.append(cleaned)
            if len(candidates) >= 12:
                break

        return candidates if len(candidates) >= 2 else []

    @staticmethod
    def _template_heading_tokens() -> tuple[str, ...]:
        return (
            "executive summary",
            "summary",
            "abstract",
            "introduction",
            "market",
            "competitive",
            "competition",
            "recommendation",
            "methodology",
            "source",
            "reference",
            "appendix",
            "conclusion",
            "\u6458\u8981",
            "\u76ee\u5f55",
            "\u5f15\u8a00",
            "\u5e02\u573a",
            "\u7ade\u4e89",
            "\u5efa\u8bae",
            "\u7ed3\u8bba",
            "\u65b9\u6cd5",
            "\u6765\u6e90",
            "\u53c2\u8003\u6587\u732e",
            "\u9644\u5f55",
        )

    @staticmethod
    def _strip_template_heading_marker_legacy(value: str) -> str:
        cleaned = value.strip().lstrip("#").strip()
        cleaned = re.sub(r"^\d+(\.\d+)*[.)、]\s*", "", cleaned)
        cleaned = re.sub(r"^(chapter|section)\s+\d+[:.)\s-]*", "", cleaned, flags=re.I)
        cleaned = re.sub(r"^(\u7b2c[\u4e00-\u9fa5\d]+[\u7ae0\u8282\u90e8\u5206\u7bc7])\s*", "", cleaned)
        cleaned = re.sub(r"^[\u4e00-\u9fa5]{1,3}[、.]\s*", "", cleaned)
        return cleaned.strip(" :-\t")

    @staticmethod
    def _split_markdown_sources(markdown: str) -> tuple[list[str], list[str]]:
        lines = markdown.splitlines()
        for index, line in enumerate(lines):
            stripped = line.strip()
            if stripped.startswith("##") and ReportService._is_sources_appendix_heading(stripped):
                return lines[:index], lines[index:]
        return lines, []

    @staticmethod
    def _is_sources_appendix_heading(markdown_heading: str) -> bool:
        heading = markdown_heading.lstrip("#").strip().strip(":：").lower()
        exact_headings = {
            "source",
            "sources",
            "references",
            "reference list",
            "bibliography",
            "citation map",
            "sources and citation map",
            "methodology, sources, and limitations",
        }
        if heading in exact_headings:
            return True
        if heading.startswith(("sources", "references", "bibliography", "citation map")):
            return True
        return heading in {"来源", "引用来源", "参考文献", "引用映射", "来源与引用映射", "研究方法、来源与限制"}

    @staticmethod
    def _markdown_body_items(lines: list[str]) -> list[str]:
        items: list[str] = []
        for line in lines:
            cleaned = line.strip()
            if not cleaned or cleaned.startswith("#"):
                continue
            items.append(cleaned)
        return items

    @staticmethod
    def _chunk_items(items: list[str], chunk_count: int) -> list[list[str]]:
        if chunk_count <= 0:
            return [items]
        size = max(1, (len(items) + chunk_count - 1) // chunk_count)
        return [items[index : index + size] for index in range(0, len(items), size)]

    @staticmethod
    def _is_source_like_section(section: str) -> bool:
        lowered = section.lower()
        return any(token in lowered for token in ("source", "reference", "bibliography", "citation")) or any(
            token in section for token in ("\u6765\u6e90", "\u53c2\u8003\u6587\u732e", "\u5f15\u7528")
        )

    @staticmethod
    def _is_summary_like_section(section: str) -> bool:
        lowered = section.lower()
        return any(token in lowered for token in ("summary", "abstract", "overview")) or any(
            token in section for token in ("\u6458\u8981", "\u6982\u8ff0", "\u7efc\u8ff0")
        )

    @staticmethod
    def _is_toc_like_section(section: str) -> bool:
        lowered = section.lower()
        return "table of contents" in lowered or "\u76ee\u5f55" in section

    @staticmethod
    def _sources_from_citation_map(report: Report) -> list[str]:
        lines = ["## Sources", ""]
        seen: set[tuple[str, str]] = set()
        for entry in report.citation_map or []:
            if not isinstance(entry, dict):
                continue
            for item in entry.get("evidence_items") or []:
                if not isinstance(item, dict):
                    continue
                label = str(item.get("label") or "")
                title = str(item.get("source_title") or item.get("source_id") or "")
                url = str(item.get("source_url") or "")
                marker = (label, url)
                if marker in seen:
                    continue
                seen.add(marker)
                lines.append(f"- [{label}] {title} - {url}" if label else f"- {title} - {url}")
        if len(lines) == 2:
            lines.append("- No sources were available.")
        return lines

    @staticmethod
    def _limit_text(value: str | None, limit: int) -> str:
        if not value:
            return ""
        cleaned = value.strip()
        return cleaned if len(cleaned) <= limit else f"{cleaned[:limit].rstrip()}\n...[truncated]"

    @classmethod
    def _outline_from_template_requirements(cls, template_requirements: str | None, language: object) -> list[str]:
        if not template_requirements:
            return []

        candidates: list[str] = []
        seen: set[str] = set()
        for raw_line in template_requirements.splitlines():
            cleaned = cls._strip_template_heading_marker(raw_line)
            lowered = cleaned.lower()
            if not cleaned or lowered.startswith("template file:"):
                continue
            if "{{" in cleaned or "}}" in cleaned or len(cleaned) > 90:
                continue
            looks_structural = bool(
                re.match("^(#{1,6}\\s+|\\d+(\\.\\d+)*[.)\\u3001]\\s*|chapter\\s+\\d+|section\\s+\\d+)", raw_line.strip(), re.I)
                or re.match("^(\\u7b2c[\\u4e00-\\u9fa5\\d]+[\\u7ae0\\u8282\\u90e8\\u5206\\u7bc7]|[\\u4e00-\\u9fa5]{1,3}[\\u3001.])", raw_line.strip())
                or any(token in lowered for token in cls._template_heading_tokens())
            )
            if not looks_structural or cleaned in seen:
                continue
            seen.add(cleaned)
            candidates.append(cleaned)
            if len(candidates) >= 12:
                break

        return candidates if len(candidates) >= 2 else []

    @staticmethod
    def _strip_template_heading_marker(value: str) -> str:
        cleaned = value.strip().lstrip("#").strip()
        cleaned = re.sub("^\\d+(\\.\\d+)*[.)\\u3001]\\s*", "", cleaned)
        cleaned = re.sub(r"^(chapter|section)\s+\d+[:.)\s-]*", "", cleaned, flags=re.I)
        cleaned = re.sub("^(\\u7b2c[\\u4e00-\\u9fa5\\d]+[\\u7ae0\\u8282\\u90e8\\u5206\\u7bc7])\\s*", "", cleaned)
        cleaned = re.sub("^[\\u4e00-\\u9fa5]{1,3}[\\u3001.]\\s*", "", cleaned)
        return cleaned.strip(" :-\t")

    @staticmethod
    def _top_domains(sources: list[Source]) -> list[str]:
        counts: dict[str, int] = {}
        for source in sources:
            if source.domain:
                counts[source.domain] = counts.get(source.domain, 0) + 1

        ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        return [domain for domain, _count in ordered[:5]]

    @staticmethod
    def _market_research_outline(job: Job, language: object) -> list[str]:
        if language == "zh":
            outline = [
                "执行摘要与市场快照",
                "市场定义、范围与价值链",
                "市场规模与增长分析（TAM / SAM / SOM）",
                "行业驱动因素与 PESTLE 趋势",
                "竞争格局与波特五力",
                "客户细分、需求与购买行为",
                "技术与创新格局",
                "监管与政策环境",
                "风险热力图与缓释策略",
                "战略机会、优先级与建议",
                "实施路线图与成功指标",
                "研究方法、来源与限制",
            ]
            focus_sections = [f"重点问题专项分析：{point}" for point in job.focus_points[:3]]
            return outline[:2] + focus_sections + outline[2:]

        outline = [
            "Executive summary and market snapshot",
            "Market definition, scope, and value chain",
            "Market size and growth analysis (TAM / SAM / SOM)",
            "Industry drivers and PESTLE trends",
            "Competitive landscape and Porter's Five Forces",
            "Customer segmentation, needs, and buying behavior",
            "Technology and innovation landscape",
            "Regulatory and policy environment",
            "Risk heatmap and mitigation strategy",
            "Strategic opportunities, priorities, and recommendations",
            "Implementation roadmap and success metrics",
            "Methodology, sources, and limitations",
        ]
        focus_sections = [f"Priority focus analysis: {point}" for point in job.focus_points[:3]]
        return outline[:2] + focus_sections + outline[2:]

    @staticmethod
    def _market_research_frameworks(language: object) -> list[str]:
        if language == "zh":
            return [
                "TAM / SAM / SOM 市场规模拆解",
                "波特五力竞争结构分析",
                "PESTLE 外部环境分析",
                "SWOT 与机会优先级矩阵",
                "客户细分与价值主张分析",
                "风险热力图与缓释矩阵",
                "分阶段实施路线图",
            ]
        return [
            "TAM / SAM / SOM market sizing",
            "Porter's Five Forces competitive structure",
            "PESTLE external environment scan",
            "SWOT and opportunity prioritization matrix",
            "Customer segmentation and value proposition analysis",
            "Risk heatmap and mitigation matrix",
            "Phased implementation roadmap",
        ]

    @staticmethod
    def _market_section_guidance(section: str, language: object) -> list[str]:
        section_lower = section.lower()
        if language == "zh":
            if "tam" in section_lower or "规模" in section:
                return [
                    "框架：用 TAM / SAM / SOM 拆分市场机会，并明确假设。",
                    "质量要求：所有规模、CAGR、份额判断必须引用来源；缺数据时标注为待验证假设。",
                ]
            if "竞争" in section or "五力" in section:
                return [
                    "框架：覆盖波特五力、主要玩家、定位维度和进入壁垒。",
                    "质量要求：区分已验证事实、竞争推断和仍需补充的数据。",
                ]
            if "pestle" in section_lower or "驱动" in section or "趋势" in section:
                return [
                    "框架：按政治、经济、社会、技术、法律、环境六类识别驱动因素。",
                    "质量要求：说明每个驱动因素的影响方向、时间窗口和证据强度。",
                ]
            if "风险" in section:
                return [
                    "框架：按概率和影响评估风险，并给出缓释动作。",
                    "质量要求：风险必须连接到市场、竞争、监管、技术或运营证据。",
                ]
            if "建议" in section or "机会" in section or "路线图" in section:
                return [
                    "框架：按影响、可执行性、资源需求和时间窗口排序建议。",
                    "质量要求：每条建议都要给出预期结果、依赖项和成功指标。",
                ]
            return [
                "框架：先给结论，再列证据，最后说明战略含义。",
                "质量要求：避免泛泛描述；每个关键判断都要绑定来源标签。",
            ]

        if "tam" in section_lower or "market size" in section_lower or "growth" in section_lower:
            return [
                "Framework: Decompose opportunity with TAM / SAM / SOM and explicit assumptions.",
                "Quality bar: Cite all sizing, CAGR, and share claims; mark missing data as assumptions to validate.",
            ]
        if "competitive" in section_lower or "porter" in section_lower:
            return [
                "Framework: Cover Porter's Five Forces, major players, positioning axes, and entry barriers.",
                "Quality bar: Separate verified facts, competitive inference, and remaining data gaps.",
            ]
        if "pestle" in section_lower or "drivers" in section_lower or "trends" in section_lower:
            return [
                "Framework: Evaluate political, economic, social, technological, legal, and environmental drivers.",
                "Quality bar: State direction of impact, time horizon, and evidence strength for each driver.",
            ]
        if "risk" in section_lower:
            return [
                "Framework: Assess risks by probability and impact, then pair each with mitigation actions.",
                "Quality bar: Tie each risk to market, competitive, regulatory, technology, or operating evidence.",
            ]
        if "recommend" in section_lower or "opportunit" in section_lower or "roadmap" in section_lower:
            return [
                "Framework: Prioritize actions by impact, feasibility, resource need, and time horizon.",
                "Quality bar: Every recommendation needs expected outcome, dependency, and success metric.",
            ]
        return [
            "Framework: Lead with the insight, then evidence, then strategic implication.",
            "Quality bar: Avoid generic description; connect important judgments to source labels.",
        ]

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
        output_language: object = None,
        template_requirements: str | None = None,
    ) -> str:
        language = normalize_output_language(output_language)
        if language == "zh":
            system_prompt = (
                "你用中文撰写咨询级市场研究报告，格式为 Markdown。"
                "报告必须体现 market-research-reports skill 的结构和质量标准："
                "执行摘要、市场定义、TAM/SAM/SOM、PESTLE、波特五力、客户细分、风险、战略建议和路线图。"
                "只能使用用户提供的证据，不要编造数据。"
                "如证据不足，明确写出数据缺口和待验证假设。"
                "保留用户提供的章节标题，并用 [S1] 这样的标签做行内引用。"
            )
            no_packet_text = "- 未检索到已索引证据片段。"
            prompt_labels = {
                "topic": "主题",
                "goal": "目标",
                "focus": "重点问题",
                "planning": "规划摘要",
                "queries": "检索式",
                "outline": "必须使用的大纲",
                "source_pack": "来源包",
                "section_packets": "章节证据片段",
                "quality_rules": "市场研究质量要求",
                "return": "只返回 Markdown。不要在正文末尾追加来源、引用、References 或 Sources 列表；引用映射由系统单独展示。",
            }
        else:
            system_prompt = (
                "You write consulting-grade market research reports in markdown. "
                "Apply the market-research-reports skill structure and quality bar: executive summary, "
                "market definition, TAM/SAM/SOM, PESTLE, Porter's Five Forces, customer segmentation, "
                "risk heatmap logic, strategic recommendations, and implementation roadmap. "
                "Use only the supplied evidence. Do not invent data. "
                "When evidence is thin, state the data gap or assumption explicitly. "
                "Keep the provided section headings. Cite evidence inline with labels like [S1]."
            )
            no_packet_text = "- No indexed evidence packets were retrieved."
            prompt_labels = {
                "topic": "Topic",
                "goal": "Goal",
                "focus": "Focus points",
                "planning": "Planning summary",
                "queries": "Search queries",
                "outline": "Required outline",
                "source_pack": "Source pack",
                "section_packets": "Section evidence packets",
                "quality_rules": "Market research quality rules",
                "return": "Return markdown only. Do not append a Sources, References, citation, or bibliography section at the end; source mapping is displayed separately by the system.",
            }
        if template_requirements:
            system_prompt = (
                f"{system_prompt} Uploaded template requirements are binding for report structure, "
                "section order, writing constraints, table/list expectations, citation rules, and formatting intent. "
                "Do not copy instructional template text as report content."
            )

        source_lines: list[str] = []
        for reference in references:
            if language == "zh":
                source_lines.extend(
                    [
                        f"{reference.label}. {reference.title}",
                        f"URL：{reference.url}",
                        f"检索式：{reference.query}",
                        f"证据：{reference.snippet or '已提取可读来源内容。'}",
                        "",
                    ]
                )
            else:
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
            section_packet_lines.append(("章节：" if language == "zh" else "Section: ") + section)
            if not packets:
                section_packet_lines.append(no_packet_text)
                section_packet_lines.append("")
                continue
            for packet in packets:
                section_packet_lines.extend(
                    (
                        [
                            f"- 来源：{packet.get('source_title') or packet.get('source_id')}",
                            f"  检索式：{packet.get('search_query') or 'n/a'}",
                            f"  证据片段：{packet.get('snippet') or 'n/a'}",
                        ]
                        if language == "zh"
                        else [
                            f"- Source: {packet.get('source_title') or packet.get('source_id')}",
                            f"  Query: {packet.get('search_query') or 'n/a'}",
                            f"  Evidence chunk: {packet.get('snippet') or 'n/a'}",
                        ]
                    )
                )
            section_packet_lines.append("")

        user_prompt = "\n".join(
            [
                f"{prompt_labels['topic']}: {job.topic}",
                f"{prompt_labels['goal']}: {job.goal}",
                f"{prompt_labels['focus']}:",
                *[f"- {point}" for point in job.focus_points],
                "",
                f"{prompt_labels['planning']}: {outline_summary}",
                f"{prompt_labels['queries']}:",
                *[f"- {query}" for query in queries],
                "",
                f"{prompt_labels['outline']}:",
                *[f"- {section}" for section in outline],
                "",
                f"{prompt_labels['quality_rules']}:",
                *[f"- {item}" for item in self._market_research_frameworks(language)],
                "",
                *self._template_requirement_prompt_lines(template_requirements, language),
                f"{prompt_labels['source_pack']}:",
                *source_lines,
                "",
                f"{prompt_labels['section_packets']}:",
                *section_packet_lines,
                prompt_labels["return"],
            ]
        )

        markdown = OpenAICompatibleChatProvider(provider_config).generate_markdown(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        ).strip()
        if not markdown.startswith("# "):
            title_suffix = "调研报告" if language == "zh" else "research report"
            markdown = f"# {job.topic} {title_suffix}\n\n{markdown}"
        return self.strip_sources_appendix(markdown)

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
        output_language: object = None,
        template_requirements: str | None = None,
    ) -> str:
        language = normalize_output_language(output_language)
        if language == "zh":
            lines = [
                f"# {job.topic} 调研报告",
                "",
                outline_summary,
                "",
                "## 调研简报",
                f"- 目标：{job.goal}",
                *[f"- 重点问题：{point}" for point in job.focus_points],
                "",
                "## 检索覆盖",
                *[f"- 检索式：{query}" for query in queries],
                "",
            ]
        else:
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

        lines.extend(self._template_requirement_markdown_lines(template_requirements, language))

        if language == "zh":
            lines.extend(
                [
                    "## 市场研究框架覆盖",
                    *[f"- {item}" for item in self._market_research_frameworks(language)],
                    "",
                    "## 证据质量说明",
                    "- 本报告只使用已抓取并批准的来源，不生成未被证据支持的数字。",
                    "- 市场规模、份额和增长率如缺少直接来源，会标记为待验证假设。",
                    "- 每个关键判断都通过来源标签映射到原始网页或证据片段。",
                    "",
                ]
            )
        else:
            lines.extend(
                [
                    "## Market research framework coverage",
                    *[f"- {item}" for item in self._market_research_frameworks(language)],
                    "",
                    "## Evidence quality notes",
                    "- This report uses only fetched and approved sources; unsupported numbers are not generated.",
                    "- Market size, share, and growth-rate claims are marked as assumptions when direct evidence is missing.",
                    "- Key judgments are mapped back to source labels and evidence snippets.",
                    "",
                ]
            )

        for section_index, section in enumerate(outline):
            lines.append(f"## {section}")
            lines.extend(f"- {item}" for item in self._market_section_guidance(section, language))
            lines.append("")
            entry = citation_map[section_index] if section_index < len(citation_map) else None
            attached = self._pick_references_for_section(references, section_index)
            citation_suffix = self._citation_suffix(attached)
            packets = section_evidence_packets.get(section, [])
            if attached:
                section_name = section.lower() if language == "en" else section
                lines.append(
                    (
                        f"本节围绕「{section_name}」综合当前证据，并放在「{job.topic}」的语境中分析。{citation_suffix}"
                        if language == "zh"
                        else f"This section synthesizes the current evidence for {section_name} in the context of {job.topic}.{citation_suffix}"
                    )
                )
                lines.append("")
                packet_by_source = {
                    str(packet.get("source_id")): str(packet.get("snippet") or "").strip()
                    for packet in packets
                    if isinstance(packet, dict)
                }
                for reference in attached:
                    evidence = packet_by_source.get(reference.source_id) or reference.snippet or (
                        "抓取阶段已提取可读来源内容。"
                        if language == "zh"
                        else "Readable source content was extracted during the fetch step."
                    )
                    lines.append(
                        (
                            f"- [{reference.label}] {reference.title}（{reference.domain or '来源'}）显示：{evidence}"
                            if language == "zh"
                            else f"- [{reference.label}] {reference.title} ({reference.domain or 'source'}) indicates {evidence}"
                        )
                    )
            else:
                lines.append("本节暂未映射可读来源。" if language == "zh" else "No readable sources are mapped to this section yet.")
            if entry:
                lines.append("")
                labels = [f"[{reference.label}]" for reference in attached]
                if labels:
                    prefix = "映射来源：" if language == "zh" else "Mapped sources: "
                    lines.append(prefix + ", ".join(labels))
            lines.append("")

        return self.strip_sources_appendix("\n".join(lines).strip())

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
    def _build_sources_appendix(references: list[SourceReference], *, output_language: object = None) -> list[str]:
        language = normalize_output_language(output_language)
        heading = "来源" if language == "zh" else "Sources"
        lines = [f"## {heading}", ""]
        if not references:
            lines.append("- 暂无可读来源。" if language == "zh" else "- No readable sources were available.")
            return lines

        for reference in references:
            lines.append(f"- [{reference.label}] {reference.title} - {reference.url}")
        return lines
