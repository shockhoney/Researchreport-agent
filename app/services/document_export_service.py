from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
import re
from pathlib import Path
from xml.sax.saxutils import escape, unescape
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from app.models.job import Job
from app.models.report import Report
from app.services.language_service import normalize_output_language
from app.services.report_service import ReportService


DOCX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@dataclass(frozen=True)
class ParsedMarkdownBlock:
    kind: str
    text: str
    level: int = 0


class DocumentExportService:
    @staticmethod
    def build_docx_export_filename(job: Job) -> str:
        return f"research-worker-{job.id}.docx"

    def build_docx_bytes(
        self,
        *,
        job: Job,
        report: Report,
        output_language: object = None,
        template_filename: str | None = None,
        template_type: str | None = None,
        template_content: bytes | None = None,
    ) -> bytes:
        language = normalize_output_language(output_language)
        if template_content and template_type == "docx":
            templated = self._build_from_docx_template_bytes(
                template_bytes=template_content,
                job=job,
                report=report,
                output_language=language,
            )
            if templated:
                return templated

        if template_content and template_type in {"md", "txt"}:
            template_text = self._decode_template_text(template_content=template_content)
            filled_template = self._fill_text_template(
                template_text=template_text,
                job=job,
                report=report,
                output_language=language,
            )
            if filled_template:
                document_xml = self._build_document_xml_from_markdown_text(filled_template)
                return self._build_docx_package(document_xml=document_xml, title=report.title)

            document_xml = self._build_document_xml(
                job=job,
                report=report,
                output_language=language,
            )
            return self._build_docx_package(document_xml=document_xml, title=report.title)

        template_path = self._template_path(job)
        if template_path and template_path.exists() and job.template_type == "docx":
            templated = self._build_from_docx_template(
                template_path=template_path,
                job=job,
                report=report,
                output_language=language,
            )
            if templated:
                return templated

        template_notes = self._load_template_notes(job, template_path, output_language=language)
        if template_notes and self._contains_template_placeholder(template_notes):
            filled_template = self._fill_text_template(
                template_text=template_notes,
                job=job,
                report=report,
                output_language=language,
            )
            if filled_template:
                document_xml = self._build_document_xml_from_markdown_text(filled_template)
                return self._build_docx_package(document_xml=document_xml, title=report.title)

        document_xml = self._build_document_xml(
            job=job,
            report=report,
            output_language=language,
        )

        return self._build_docx_package(document_xml=document_xml, title=report.title)

    def _build_docx_package(self, *, document_xml: str, title: str) -> bytes:
        buffer = BytesIO()
        with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
            archive.writestr("[Content_Types].xml", self._content_types_xml())
            archive.writestr("_rels/.rels", self._root_rels_xml())
            archive.writestr("docProps/core.xml", self._core_props_xml(title))
            archive.writestr("docProps/app.xml", self._app_props_xml())
            archive.writestr("word/document.xml", document_xml)
            archive.writestr("word/_rels/document.xml.rels", self._document_rels_xml())
        return buffer.getvalue()

    def _build_document_xml(
        self,
        *,
        job: Job,
        report: Report,
        output_language: object,
        template_notes: str | None = None,
    ) -> str:
        body_parts = self._build_report_body_parts(
            job=job,
            report=report,
            output_language=output_language,
            template_notes=template_notes,
        )
        body_parts.append(self._section_properties())
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body>{''.join(body_parts)}</w:body>"
            "</w:document>"
        )

    def _build_report_body_parts(
        self,
        *,
        job: Job,
        report: Report,
        output_language: object,
        template_notes: str | None = None,
        include_title: bool = True,
        include_citations: bool = False,
        style_ids: dict[str, str | None] | None = None,
    ) -> list[str]:
        language = normalize_output_language(output_language)
        body_parts: list[str] = []
        title = report.title.strip() or (f"{job.topic} 调研报告" if language == "zh" else f"{job.topic} research report")
        if include_title:
            body_parts.append(self._paragraph(title, size=36, bold=True, style_id=self._style_id(style_ids, "title")))

        if template_notes:
            heading = "模板/格式要求" if language == "zh" else "Template / Format Requirements"
            body_parts.append(self._paragraph(heading, size=28, bold=True, style_id=self._style_id(style_ids, "heading2")))
            for line in template_notes.splitlines():
                cleaned = line.strip()
                if cleaned:
                    body_parts.append(self._paragraph(cleaned, size=20, style_id=self._style_id(style_ids, "body")))

        markdown_content = ReportService.strip_sources_appendix(report.content_md or "")
        if markdown_content:
            for block in self._parse_markdown(markdown_content):
                if block.kind == "heading":
                    size = 32 if block.level == 1 else 26 if block.level == 2 else 22
                    style_key = "heading1" if block.level == 1 else "heading2" if block.level == 2 else "heading3"
                    body_parts.append(self._paragraph(block.text, size=size, bold=True, style_id=self._style_id(style_ids, style_key)))
                elif block.kind == "bullet":
                    body_parts.append(self._paragraph(f"- {block.text}", size=22, style_id=self._style_id(style_ids, "list")))
                elif block.kind == "numbered":
                    body_parts.append(self._paragraph(block.text, size=22, style_id=self._style_id(style_ids, "list")))
                elif block.kind == "code":
                    body_parts.append(self._paragraph(block.text, size=20, font="Consolas"))
                else:
                    body_parts.append(self._paragraph(block.text, size=22, style_id=self._style_id(style_ids, "body")))

        if include_citations:
            body_parts.extend(self._citation_paragraphs(report, output_language=language, style_ids=style_ids))
        return body_parts

    def _build_document_xml_from_markdown_text(self, markdown_text: str) -> str:
        body_parts: list[str] = []
        for block in self._parse_markdown(markdown_text):
            if block.kind == "heading":
                size = 32 if block.level == 1 else 26 if block.level == 2 else 22
                body_parts.append(self._paragraph(block.text, size=size, bold=True))
            elif block.kind == "bullet":
                body_parts.append(self._paragraph(f"- {block.text}", size=22))
            elif block.kind == "numbered":
                body_parts.append(self._paragraph(block.text, size=22))
            elif block.kind == "code":
                body_parts.append(self._paragraph(block.text, size=20, font="Consolas"))
            else:
                body_parts.append(self._paragraph(block.text, size=22))
        body_parts.append(self._section_properties())
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body>{''.join(body_parts)}</w:body>"
            "</w:document>"
        )

    def _build_from_docx_template(
        self,
        *,
        template_path: Path,
        job: Job,
        report: Report,
        output_language: object,
    ) -> bytes | None:
        try:
            with ZipFile(template_path, "r") as template_archive:
                return self._build_from_docx_template_archive(
                    template_archive=template_archive,
                    job=job,
                    report=report,
                    output_language=output_language,
                )
        except (BadZipFile, OSError):
            return None

    def _build_from_docx_template_bytes(
        self,
        *,
        template_bytes: bytes,
        job: Job,
        report: Report,
        output_language: object,
    ) -> bytes | None:
        try:
            with ZipFile(BytesIO(template_bytes), "r") as template_archive:
                return self._build_from_docx_template_archive(
                    template_archive=template_archive,
                    job=job,
                    report=report,
                    output_language=output_language,
                )
        except (BadZipFile, OSError):
            return None

    def _build_from_docx_template_archive(
        self,
        *,
        template_archive: ZipFile,
        job: Job,
        report: Report,
        output_language: object,
    ) -> bytes | None:
        language = normalize_output_language(output_language)
        entries = {name: template_archive.read(name) for name in template_archive.namelist()}
        document_xml_bytes = entries.get("word/document.xml")
        if not document_xml_bytes:
            return None

        document_xml = document_xml_bytes.decode("utf-8", errors="replace")
        style_ids = self._template_style_ids(entries.get("word/styles.xml"))
        report_parts = self._build_report_body_parts(
            job=job,
            report=report,
            output_language=language,
            include_title=True,
            include_citations=False,
            style_ids=style_ids,
        )
        body_fragment = "".join(report_parts)
        citation_fragment = "".join(self._citation_paragraphs(report, output_language=language, style_ids=style_ids))
        summary = self._first_report_summary(report)

        document_xml = self._replace_text_placeholder(document_xml, "{{report_title}}", report.title)
        document_xml = self._replace_text_placeholder(document_xml, "{{topic}}", job.topic)
        document_xml = self._replace_text_placeholder(document_xml, "{{goal}}", job.goal)
        document_xml = self._replace_text_placeholder(document_xml, "{{report_summary}}", summary)
        document_xml, replaced_body = self._replace_paragraph_placeholder(
            document_xml,
            ["{{research_report}}", "{{report_body}}", "{{report_markdown}}"],
            body_fragment,
        )
        document_xml, replaced_sources = self._replace_paragraph_placeholder(
            document_xml,
            ["{{sources}}", "{{citation_map}}"],
            citation_fragment,
        )
        if not replaced_body:
            document_xml = self._replace_body_with_fragment(document_xml, body_fragment)
        elif not replaced_sources and "{{sources}}" in document_xml:
            document_xml = self._insert_before_section_properties(document_xml, citation_fragment)

        output = BytesIO()
        with ZipFile(output, "w", ZIP_DEFLATED) as archive:
            for name, data in entries.items():
                archive.writestr(name, document_xml.encode("utf-8") if name == "word/document.xml" else data)
        return output.getvalue()

    def _citation_paragraphs(
        self,
        report: Report,
        *,
        output_language: object,
        style_ids: dict[str, str | None] | None = None,
    ) -> list[str]:
        language = normalize_output_language(output_language)
        citation_map = [entry for entry in (report.citation_map or []) if isinstance(entry, dict)]
        if not citation_map:
            return []

        heading = "引用来源" if language == "zh" else "Sources and Citation Map"
        paragraphs = [self._paragraph(heading, size=28, bold=True, style_id=self._style_id(style_ids, "heading2"))]
        seen: set[tuple[str, str]] = set()

        for entry in citation_map:
            section = str(entry.get("section") or ("未命名章节" if language == "zh" else "Untitled section"))
            paragraphs.append(self._paragraph(section, size=23, bold=True, style_id=self._style_id(style_ids, "heading3")))
            evidence_items = entry.get("evidence_items") or []
            if not isinstance(evidence_items, list) or not evidence_items:
                empty = "本章节暂无证据映射。" if language == "zh" else "No evidence mapped to this section."
                paragraphs.append(self._paragraph(f"- {empty}", size=21, style_id=self._style_id(style_ids, "list")))
                continue

            for item in evidence_items:
                if not isinstance(item, dict):
                    continue
                label = str(item.get("label") or "")
                title = str(item.get("source_title") or item.get("source_id") or "")
                url = str(item.get("source_url") or "")
                marker = (label, url)
                if marker in seen:
                    continue
                seen.add(marker)
                line = f"[{label}] {title} - {url}" if label else f"{title} - {url}"
                paragraphs.append(self._paragraph(f"- {line}", size=21, style_id=self._style_id(style_ids, "list")))
                snippet = str(item.get("snippet") or "").strip()
                if snippet:
                    prefix = "摘录：" if language == "zh" else "Snippet: "
                    paragraphs.append(self._paragraph(prefix + snippet[:500], size=20, style_id=self._style_id(style_ids, "body")))

        return paragraphs

    @staticmethod
    def _parse_markdown(markdown: str) -> list[ParsedMarkdownBlock]:
        blocks: list[ParsedMarkdownBlock] = []
        paragraph: list[str] = []
        code_lines: list[str] | None = None

        def flush_paragraph() -> None:
            if paragraph:
                blocks.append(ParsedMarkdownBlock(kind="paragraph", text=" ".join(paragraph).strip()))
                paragraph.clear()

        for raw_line in markdown.splitlines():
            line = raw_line.strip()

            if code_lines is not None:
                if line.startswith("```"):
                    blocks.append(ParsedMarkdownBlock(kind="code", text="\n".join(code_lines).strip()))
                    code_lines = None
                else:
                    code_lines.append(raw_line)
                continue

            if line.startswith("```"):
                flush_paragraph()
                code_lines = []
                continue

            if not line:
                flush_paragraph()
                continue

            heading_match = line.startswith("#")
            if heading_match:
                marker, _, text = line.partition(" ")
                if marker and set(marker) == {"#"} and 1 <= len(marker) <= 6:
                    flush_paragraph()
                    blocks.append(ParsedMarkdownBlock(kind="heading", text=text.strip(), level=min(len(marker), 3)))
                    continue

            if line.startswith(("- ", "* ")):
                flush_paragraph()
                blocks.append(ParsedMarkdownBlock(kind="bullet", text=line[2:].strip()))
                continue

            ordered_prefix = line.split(" ", 1)[0]
            if ordered_prefix.rstrip(".").isdigit() and ordered_prefix.endswith(".") and " " in line:
                flush_paragraph()
                blocks.append(ParsedMarkdownBlock(kind="numbered", text=line))
                continue

            paragraph.append(line)

        flush_paragraph()
        if code_lines:
            blocks.append(ParsedMarkdownBlock(kind="code", text="\n".join(code_lines).strip()))
        return blocks

    @staticmethod
    def _paragraph(
        text: str,
        *,
        size: int,
        bold: bool = False,
        font: str | None = None,
        style_id: str | None = None,
    ) -> str:
        clean = escape(text or "")
        if not clean:
            clean = " "
        ppr = f'<w:pPr><w:pStyle w:val="{escape(style_id)}"/></w:pPr>' if style_id else ""
        rpr_parts: list[str] = []
        if not style_id:
            rpr_parts.extend([f'<w:sz w:val="{size}"/>', f'<w:szCs w:val="{size}"/>'])
        if bold and not style_id:
            rpr_parts.insert(0, "<w:b/>")
        if font:
            rpr_parts.insert(0, f'<w:rFonts w:ascii="{escape(font)}" w:hAnsi="{escape(font)}"/>')
        rpr = f"<w:rPr>{''.join(rpr_parts)}</w:rPr>" if rpr_parts else ""
        return f"<w:p>{ppr}<w:r>{rpr}<w:t xml:space=\"preserve\">{clean}</w:t></w:r></w:p>"

    @staticmethod
    def _section_properties() -> str:
        return """
        <w:sectPr>
          <w:pgSz w:w="12240" w:h="15840"/>
          <w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="720" w:footer="720" w:gutter="0"/>
        </w:sectPr>
        """.strip()

    @staticmethod
    def _template_path(job: Job) -> Path | None:
        if not job.template_storage_path:
            return None
        return Path(job.template_storage_path)

    @staticmethod
    def _load_template_notes(job: Job, template_path: Path | None, *, output_language: object) -> str | None:
        if not template_path or not template_path.exists() or job.template_type not in {"md", "txt"}:
            return None
        try:
            text = template_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = template_path.read_text(encoding="utf-8", errors="replace")
        heading = f"Template file: {job.template_filename}" if output_language == "en" else f"模板文件：{job.template_filename}"
        return "\n".join([heading, text.strip()]).strip()

    @staticmethod
    def _decode_template_notes(
        *,
        filename: str | None,
        template_content: bytes,
        output_language: object,
    ) -> str:
        text = template_content.decode("utf-8", errors="replace")
        heading = f"Template file: {filename}" if output_language == "en" else f"模板文件：{filename}"
        return "\n".join([heading, text.strip()]).strip()

    @staticmethod
    def _decode_template_text(*, template_content: bytes) -> str:
        return template_content.decode("utf-8", errors="replace")

    @staticmethod
    def _build_template_notes(
        *,
        filename: str | None,
        template_text: str,
        output_language: object,
    ) -> str:
        heading = f"Template file: {filename}" if output_language == "en" else f"模板文件：{filename}"
        return "\n".join([heading, template_text.strip()]).strip()

    @classmethod
    def _contains_template_placeholder(cls, value: str | None) -> bool:
        if not value:
            return False
        return any(placeholder in value for placeholder in cls._template_text_replacements().keys())

    def _fill_text_template(
        self,
        *,
        template_text: str,
        job: Job,
        report: Report,
        output_language: object,
    ) -> str | None:
        if not self._contains_template_placeholder(template_text):
            return None
        replacements = self._template_text_replacements(
            report_title=report.title,
            topic=job.topic,
            goal=job.goal,
            report_summary=self._first_report_summary(report),
            research_report=ReportService.strip_sources_appendix(report.content_md or ""),
            sources=self._sources_plain_text(report, output_language=output_language),
        )
        filled = template_text
        for placeholder, replacement in replacements.items():
            filled = filled.replace(placeholder, replacement)
        return filled

    @staticmethod
    def _template_text_replacements(
        *,
        report_title: str = "",
        topic: str = "",
        goal: str = "",
        report_summary: str = "",
        research_report: str = "",
        sources: str = "",
    ) -> dict[str, str]:
        return {
            "{{report_title}}": report_title,
            "{{topic}}": topic,
            "{{goal}}": goal,
            "{{report_summary}}": report_summary,
            "{{research_report}}": research_report,
            "{{report_body}}": research_report,
            "{{report_markdown}}": research_report,
            "{{sources}}": sources,
            "{{citation_map}}": sources,
        }

    @staticmethod
    def _replace_text_placeholder(document_xml: str, placeholder: str, value: str | None) -> str:
        replacement = value or ""
        next_xml = document_xml.replace(placeholder, escape(replacement))
        if next_xml != document_xml:
            return next_xml

        def replace_paragraph(match: re.Match[str]) -> str:
            paragraph_xml = match.group(0)
            text = DocumentExportService._xml_text(paragraph_xml)
            if placeholder not in text:
                return paragraph_xml
            return DocumentExportService._replace_paragraph_text(paragraph_xml, text.replace(placeholder, replacement))

        return re.sub(r"<w:p\b[^>]*>.*?</w:p>", replace_paragraph, document_xml, flags=re.DOTALL)

    @staticmethod
    def _replace_paragraph_placeholder(
        document_xml: str,
        placeholders: list[str],
        replacement_xml: str,
    ) -> tuple[str, bool]:
        replaced = False
        next_xml = document_xml
        for placeholder in placeholders:
            matched = False

            def replace_paragraph(match: re.Match[str]) -> str:
                nonlocal matched
                paragraph_xml = match.group(0)
                if placeholder in paragraph_xml or placeholder in DocumentExportService._xml_text(paragraph_xml):
                    matched = True
                    return replacement_xml
                return paragraph_xml

            next_xml = re.sub(r"<w:p\b[^>]*>.*?</w:p>", replace_paragraph, next_xml, flags=re.DOTALL)
            count = 1 if matched else 0
            if count == 0:
                if placeholder in next_xml:
                    next_xml = next_xml.replace(placeholder, "")
                    next_xml = DocumentExportService._insert_before_section_properties(next_xml, replacement_xml)
                    count = 1
            replaced = replaced or count > 0
        return next_xml, replaced

    @staticmethod
    def _xml_text(xml_fragment: str) -> str:
        parts = re.findall(r"<w:t\b[^>]*>(.*?)</w:t>", xml_fragment, flags=re.DOTALL)
        return unescape("".join(parts))

    @staticmethod
    def _replace_paragraph_text(paragraph_xml: str, text: str) -> str:
        ppr_match = re.search(r"<w:pPr\b.*?</w:pPr>", paragraph_xml, flags=re.DOTALL)
        ppr = ppr_match.group(0) if ppr_match else ""
        return f'<w:p>{ppr}<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'

    @staticmethod
    def _insert_before_section_properties(document_xml: str, fragment_xml: str) -> str:
        body_end = document_xml.rfind("</w:body>")
        if body_end < 0:
            return document_xml

        body = document_xml[:body_end]
        tail = document_xml[body_end:]
        sect_match = re.search(r"<w:sectPr\b.*?</w:sectPr>\s*$", body, re.DOTALL)
        if sect_match:
            start = sect_match.start()
            return f"{body[:start]}{fragment_xml}{body[start:]}{tail}"
        return f"{body}{fragment_xml}{tail}"

    @staticmethod
    def _replace_body_with_fragment(document_xml: str, fragment_xml: str) -> str:
        body_match = re.search(r"(<w:body\b[^>]*>)(.*?)(</w:body>)", document_xml, flags=re.DOTALL)
        if not body_match:
            return DocumentExportService._insert_before_section_properties(document_xml, fragment_xml)

        body_content = body_match.group(2)
        sect_match = re.search(r"(<w:sectPr\b.*?</w:sectPr>)\s*$", body_content, flags=re.DOTALL)
        section_properties = sect_match.group(1) if sect_match else DocumentExportService._section_properties()
        next_body = f"{body_match.group(1)}{fragment_xml}{section_properties}{body_match.group(3)}"
        return f"{document_xml[:body_match.start()]}{next_body}{document_xml[body_match.end():]}"

    def _first_report_summary(self, report: Report) -> str:
        markdown_content = ReportService.strip_sources_appendix(report.content_md or "")
        if not markdown_content:
            return report.title
        for block in self._parse_markdown(markdown_content):
            if block.kind == "paragraph" and block.text:
                return block.text
        return report.title

    def _sources_plain_text(self, report: Report, *, output_language: object) -> str:
        paragraphs = self._citation_paragraphs(report, output_language=output_language)
        lines = [self._xml_text(paragraph) for paragraph in paragraphs]
        return "\n".join(line for line in lines if line.strip())

    @staticmethod
    def _template_style_ids(styles_xml_bytes: bytes | None) -> dict[str, str | None]:
        if not styles_xml_bytes:
            return {}
        styles_xml = styles_xml_bytes.decode("utf-8", errors="replace")
        by_id = set(re.findall(r'<w:style\b[^>]*\bw:styleId="([^"]+)"', styles_xml))
        by_name: dict[str, str] = {}
        for block in re.findall(r"<w:style\b.*?</w:style>", styles_xml, flags=re.DOTALL):
            style_id_match = re.search(r'\bw:styleId="([^"]+)"', block)
            name_match = re.search(r'<w:name\b[^>]*\bw:val="([^"]+)"', block)
            if style_id_match and name_match:
                by_name[name_match.group(1).strip().lower()] = style_id_match.group(1)

        def choose(*candidates: str) -> str | None:
            for candidate in candidates:
                if candidate in by_id:
                    return candidate
                named = by_name.get(candidate.lower())
                if named:
                    return named
            return None

        return {
            "title": choose("Title", "title", "Heading 1", "heading 1"),
            "heading1": choose("Heading1", "Heading 1", "heading 1"),
            "heading2": choose("Heading2", "Heading 2", "heading 2"),
            "heading3": choose("Heading3", "Heading 3", "heading 3"),
            "body": choose("Normal", "normal", "Body Text", "body text"),
            "list": choose("ListParagraph", "List Paragraph", "list paragraph", "Normal", "normal"),
        }

    @staticmethod
    def _style_id(style_ids: dict[str, str | None] | None, key: str) -> str | None:
        if not style_ids:
            return None
        return style_ids.get(key)

    @staticmethod
    def _content_types_xml() -> str:
        return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>""".strip()

    @staticmethod
    def _root_rels_xml() -> str:
        return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>""".strip()

    @staticmethod
    def _document_rels_xml() -> str:
        return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>""".strip()

    @staticmethod
    def _core_props_xml(title: str) -> str:
        return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dc:title>{escape(title or "Research Worker report")}</dc:title>
  <dc:creator>Research Worker</dc:creator>
</cp:coreProperties>""".strip()

    @staticmethod
    def _app_props_xml() -> str:
        return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  <Application>Research Worker</Application>
</Properties>""".strip()
