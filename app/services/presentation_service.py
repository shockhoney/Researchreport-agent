from __future__ import annotations

import json
import re
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.config import Settings
from app.models.job import Job
from app.models.report import Report
from app.providers.base import LLMProviderNotConfiguredError, LLMProviderRequestError
from app.providers.factory import build_provider, build_provider_config
from app.schemas.presentation import PresentationDeckRead, PresentationSlideRead
from app.services.report_service import ReportService


@dataclass(frozen=True)
class PresentationExportResult:
    file_path: Path
    slide_count: int
    generation_mode: str
    deck: PresentationDeckRead


@dataclass(frozen=True)
class PresentationPalette:
    name: str
    primary: str
    secondary: str
    accent: str
    background: str
    surface: str
    text: str
    muted: str


class PresentationService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.report_service = ReportService()

    def generate_presentation(
        self,
        *,
        job: Job,
        report: Report,
        user_prompt: str,
        template_content: bytes | None = None,
    ) -> PresentationExportResult:
        deck, generation_mode = self.build_deck_spec(job=job, report=report, user_prompt=user_prompt)
        file_path = self.build_export_path(job.id)
        slide_count = self.render_pptx(deck, file_path, template_content=template_content)
        return PresentationExportResult(
            file_path=file_path,
            slide_count=slide_count,
            generation_mode=generation_mode,
            deck=deck,
        )

    def build_download_filename(self, job: Job) -> str:
        return self.build_export_path(job.id).name

    def build_export_path(self, job_id: str) -> Path:
        return Path(self.settings.export_dir) / f"research-worker-{job_id}.pptx"

    def build_deck_spec(self, *, job: Job, report: Report, user_prompt: str) -> tuple[PresentationDeckRead, str]:
        provider_config = build_provider_config(self.settings)
        if provider_config.is_configured:
            try:
                provider = build_provider(self.settings)
                return self._build_provider_deck(job=job, report=report, user_prompt=user_prompt, provider=provider), "provider"
            except (LLMProviderRequestError, LLMProviderNotConfiguredError, ValidationError, ValueError, json.JSONDecodeError):
                pass

        return self._build_fallback_deck(job=job, report=report, user_prompt=user_prompt), "fallback"

    def render_pptx(self, deck: PresentationDeckRead, file_path: Path, *, template_content: bytes | None = None) -> int:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        palette = self._select_palette(deck.title)

        if template_content:
            try:
                presentation = Presentation(BytesIO(template_content))
            except Exception as exc:  # pragma: no cover - python-pptx raises package-specific errors.
                raise ValueError("PPT template could not be opened.") from exc

            self._render_template_pptx(presentation, deck, palette=palette)
            presentation.save(file_path)
            return len(presentation.slides)

        presentation = Presentation()
        presentation.slide_width = Inches(13.333)
        presentation.slide_height = Inches(7.5)
        self._add_title_slide(presentation, deck, palette=palette)
        for index, slide_spec in enumerate(deck.slides, start=1):
            self._add_content_slide(
                presentation,
                slide_spec,
                slide_index=index,
                slide_total=len(deck.slides),
                palette=palette,
            )

        presentation.save(file_path)
        return len(presentation.slides)

    def _render_template_pptx(self, presentation: Presentation, deck: PresentationDeckRead, *, palette: PresentationPalette) -> None:
        replacement_result = self._replace_template_placeholders(presentation, deck)
        if replacement_result["any_replaced"]:
            if not replacement_result["content_replaced"]:
                self._append_content_slides(presentation, deck, use_template_style=True, palette=palette)
            return

        if len(presentation.slides) > 0:
            self._populate_template_slides(presentation, deck, palette=palette)
            return

        self._clear_slides(presentation)
        self._add_title_slide(presentation, deck, use_template_style=True, palette=palette)
        self._append_content_slides(presentation, deck, use_template_style=True, palette=palette)

    def _populate_template_slides(self, presentation: Presentation, deck: PresentationDeckRead, *, palette: PresentationPalette) -> None:
        target_slide_count = max(1, len(deck.slides) + 1)
        self._trim_slides(presentation, target_slide_count)

        title_slide = presentation.slides[0]
        self._clear_template_placeholder_text(title_slide)
        self._overlay_template_title(presentation, title_slide, deck, palette)

        for index, slide_spec in enumerate(deck.slides, start=1):
            if index < len(presentation.slides):
                slide = presentation.slides[index]
                self._clear_template_placeholder_text(slide)
            else:
                slide = presentation.slides.add_slide(self._blank_layout(presentation))
            self._overlay_template_content(
                presentation,
                slide,
                slide_spec,
                slide_index=index,
                slide_total=len(deck.slides),
                palette=palette,
            )

    def _overlay_template_title(
        self,
        presentation: Presentation,
        slide,
        deck: PresentationDeckRead,
        palette: PresentationPalette,
    ) -> None:  # noqa: ANN001
        slide_w, slide_h = self._slide_size_inches(presentation)
        margin = min(0.65, slide_w * 0.07)
        title_box = slide.shapes.add_textbox(Inches(margin), Inches(slide_h * 0.18), Inches(slide_w - margin * 2), Inches(1.35))
        title_frame = title_box.text_frame
        title_frame.clear()
        title_frame.word_wrap = True
        title = title_frame.paragraphs[0]
        title.text = deck.title
        title.font.size = Pt(34)
        title.font.bold = True
        title.font.color.rgb = self._rgb(palette.text)

        if deck.subtitle:
            subtitle_box = slide.shapes.add_textbox(Inches(margin), Inches(slide_h * 0.42), Inches(slide_w - margin * 2.4), Inches(0.85))
            subtitle_frame = subtitle_box.text_frame
            subtitle_frame.clear()
            subtitle_frame.word_wrap = True
            subtitle = subtitle_frame.paragraphs[0]
            subtitle.text = deck.subtitle
            subtitle.font.size = Pt(15)
            subtitle.font.color.rgb = self._rgb(palette.muted)

        badge = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(margin), Inches(slide_h - 0.78), Inches(min(3.8, slide_w - margin * 2)), Inches(0.35))
        badge.fill.solid()
        badge.fill.fore_color.rgb = self._rgb(palette.primary)
        badge.line.fill.background()
        badge.text_frame.clear()
        badge.text_frame.paragraphs[0].text = "Research Worker generated content"
        badge.text_frame.paragraphs[0].font.size = Pt(10)
        badge.text_frame.paragraphs[0].font.color.rgb = self._rgb("FFFFFF")

    def _overlay_template_content(
        self,
        presentation: Presentation,
        slide,
        slide_spec: PresentationSlideRead,
        *,
        slide_index: int,
        slide_total: int,
        palette: PresentationPalette,
    ) -> None:  # noqa: ANN001
        slide_w, slide_h = self._slide_size_inches(presentation)
        margin = min(0.58, slide_w * 0.06)
        body_w = max(4.6, slide_w * 0.62)
        visual_x = min(margin + body_w + 0.35, slide_w - 2.65)
        visual_w = max(1.85, slide_w - visual_x - margin)

        panel = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            Inches(margin * 0.72),
            Inches(0.32),
            Inches(slide_w - margin * 1.44),
            Inches(slide_h - 0.82),
        )
        panel.fill.solid()
        panel.fill.fore_color.rgb = self._rgb(palette.surface)
        panel.line.color.rgb = self._rgb(palette.secondary)

        title_box = slide.shapes.add_textbox(Inches(margin), Inches(0.55), Inches(slide_w - margin * 2), Inches(0.7))
        title_frame = title_box.text_frame
        title_frame.clear()
        title_frame.word_wrap = True
        title = title_frame.paragraphs[0]
        title.text = slide_spec.title
        title.font.size = Pt(24)
        title.font.bold = True
        title.font.color.rgb = self._rgb(palette.text)

        body_box = slide.shapes.add_textbox(Inches(margin), Inches(1.45), Inches(body_w), Inches(slide_h - 2.3))
        self._fill_bullets(body_box.text_frame, slide_spec.bullets, palette=palette)
        self._add_template_visual(slide, slide_spec, palette, x=visual_x, y=1.62, width=visual_w, height=max(2.8, slide_h - 3.1))

        if slide_spec.citations:
            citation_box = slide.shapes.add_textbox(Inches(margin), Inches(slide_h - 0.72), Inches(slide_w - margin * 2.3), Inches(0.3))
            citation_box.text_frame.clear()
            citation = citation_box.text_frame.paragraphs[0]
            citation.text = "Sources: " + ", ".join(f"[{item}]" for item in slide_spec.citations[:6])
            citation.font.size = Pt(9)
            citation.font.color.rgb = self._rgb(palette.muted)

        page_box = slide.shapes.add_textbox(Inches(slide_w - margin - 0.65), Inches(slide_h - 0.68), Inches(0.65), Inches(0.25))
        page_box.text_frame.clear()
        page = page_box.text_frame.paragraphs[0]
        page.text = f"{slide_index + 1}/{slide_total + 1}"
        page.font.size = Pt(9)
        page.font.color.rgb = self._rgb(palette.muted)
        page.alignment = PP_ALIGN.RIGHT

    def _add_template_visual(
        self,
        slide,
        slide_spec: PresentationSlideRead,
        palette: PresentationPalette,
        *,
        x: float,
        y: float,
        width: float,
        height: float,
    ) -> None:  # noqa: ANN001
        visual = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(width), Inches(height))
        visual.fill.solid()
        visual.fill.fore_color.rgb = self._rgb(palette.primary)
        visual.line.fill.background()

        visual.text_frame.clear()
        metric = slide_spec.lead_metric or ("SRC" if slide_spec.layout == "sources" else "3")
        visual.text_frame.paragraphs[0].text = metric
        visual.text_frame.paragraphs[0].font.size = Pt(28)
        visual.text_frame.paragraphs[0].font.bold = True
        visual.text_frame.paragraphs[0].font.color.rgb = self._rgb(palette.accent)
        visual.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER

        label_box = slide.shapes.add_textbox(Inches(x + 0.2), Inches(y + min(1.2, height * 0.45)), Inches(max(1.2, width - 0.4)), Inches(0.9))
        label_box.text_frame.clear()
        label = label_box.text_frame.paragraphs[0]
        label.text = self._template_visual_label(slide_spec.layout)
        label.font.size = Pt(11)
        label.font.color.rgb = self._rgb("FFFFFF")
        label.alignment = PP_ALIGN.CENTER

    @staticmethod
    def _template_visual_label(layout: str) -> str:
        labels = {
            "metric": "key metric",
            "matrix": "competitive lens",
            "timeline": "timing",
            "sources": "source coverage",
        }
        return labels.get(layout, "insight signal")

    def _clear_template_placeholder_text(self, slide) -> None:  # noqa: ANN001
        for text_container in self._iter_shape_text_containers(slide.shapes):
            if self._is_placeholder_like_text(text_container.text):
                text_container.text = ""

    @staticmethod
    def _is_placeholder_like_text(value: str | None) -> bool:
        text = " ".join(str(value or "").lower().split())
        if not text:
            return False
        placeholder_tokens = (
            "{{",
            "placeholder",
            "lorem",
            "ipsum",
            "click to add",
            "add title",
            "add text",
            "sample text",
            "dummy text",
        )
        return any(token in text for token in placeholder_tokens)

    @staticmethod
    def _trim_slides(presentation: Presentation, keep_count: int) -> None:
        slide_id_list = presentation.slides._sldIdLst  # noqa: SLF001
        for slide_id in list(slide_id_list)[keep_count:]:
            presentation.part.drop_rel(slide_id.rId)
            slide_id_list.remove(slide_id)

    @staticmethod
    def _slide_size_inches(presentation: Presentation) -> tuple[float, float]:
        emu_per_inch = float(Inches(1))
        return float(presentation.slide_width) / emu_per_inch, float(presentation.slide_height) / emu_per_inch

    def _build_provider_deck(self, *, job: Job, report: Report, user_prompt: str, provider) -> PresentationDeckRead:  # noqa: ANN001
        system_prompt = (
            "You produce concise PowerPoint slide decks as strict JSON only. "
            "Do not return markdown or code fences. "
            "Return an object with title, optional subtitle, and a slides array. "
            "Each slide must have title, bullets, optional citations, optional notes, optional layout, and optional lead_metric. "
            "Allowed layouts are insight, metric, matrix, timeline, and sources. "
            "Use only the supplied research report and user prompt. "
            "Apply the pptx skill quality rules: no text-only slides, one clear message per slide, short bullets, "
            "varied layouts, visible source coverage, and market-research frameworks such as TAM/SAM/SOM, "
            "PESTLE, Porter's Five Forces, risk, and recommendations. "
            "Keep the deck to 5 to 8 slides."
        )
        user_payload = {
            "job_topic": job.topic,
            "job_goal": job.goal,
            "focus_points": job.focus_points,
            "user_prompt": user_prompt,
            "report_title": report.title,
            "report_status": report.status,
            "report_summary": self.report_service.extract_summary(report.content_md) or report.title,
            "outline_sections": list(report.outline or []),
            "citation_map": self._serialize_citation_map(report.citation_map or []),
            "report_excerpt": self._truncate_text(report.content_md or "", limit=5000),
        }
        raw_output = provider.generate_markdown(system_prompt=system_prompt, user_prompt=json.dumps(user_payload, ensure_ascii=False, indent=2))
        deck_data = self._extract_json_object(raw_output)
        return PresentationDeckRead.model_validate(deck_data)

    def _build_fallback_deck(self, *, job: Job, report: Report, user_prompt: str) -> PresentationDeckRead:
        summary = self.report_service.extract_summary(report.content_md) or report.title
        citation_map = self._normalize_citation_map(report.citation_map or [])
        source_labels = self._collect_source_labels(citation_map)
        slides: list[PresentationSlideRead] = [
            PresentationSlideRead(
                title="Decision context",
                bullets=[
                    f"Audience request: {self._truncate_text(user_prompt, limit=130)}",
                    f"Research goal: {self._truncate_text(job.goal, limit=140)}",
                    f"Primary focus: {', '.join(job.focus_points[:3])}",
                ],
                layout="insight",
                notes="Generated from the stored report plus the user's PPT prompt.",
            ),
            PresentationSlideRead(
                title="Executive summary",
                bullets=[
                    summary,
                    f"Report status: {report.status}",
                    f"Evidence sources: {report.source_count}",
                ],
                layout="metric",
                lead_metric=str(report.source_count),
            ),
            PresentationSlideRead(
                title="Market sizing lens",
                bullets=[
                    "Use TAM / SAM / SOM to separate total opportunity, serviceable scope, and realistic capture.",
                    "Quantified sizing should remain evidence-bound; unsupported figures are assumptions to validate.",
                    "Focus the narrative on growth, segment attractiveness, and near-term obtainable market.",
                ],
                layout="metric",
                lead_metric="TAM",
            ),
            PresentationSlideRead(
                title="Competitive landscape",
                bullets=[
                    "Frame competition with Porter's Five Forces: rivalry, entrants, substitutes, suppliers, and buyers.",
                    "Compare players by market focus, solution breadth, and evidence-backed differentiation.",
                    "Call out barriers to entry and switching costs where sources support them.",
                ],
                layout="matrix",
                citations=source_labels[:4],
            ),
            PresentationSlideRead(
                title="Drivers, risks, and timing",
                bullets=[
                    "Use PESTLE to group macro drivers and regulatory/technology shifts.",
                    "Prioritize risks by probability and impact before recommending action.",
                    "Keep timing explicit: immediate, near-term, and medium-term implications.",
                ],
                layout="timeline",
                citations=source_labels[:4],
            ),
        ]

        for entry in citation_map[:2]:
            bullets = [f"Section: {entry['section']}"]
            evidence_items = entry.get("evidence_items", [])
            if evidence_items:
                evidence_labels = ", ".join(
                    f"[{item['label']}] {item['source_title']}" for item in evidence_items[:3]
                )
                bullets.append(f"Supporting sources: {evidence_labels}")
            slides.append(
                PresentationSlideRead(
                    title=str(entry["section"]),
                    bullets=bullets,
                    citations=[str(item["label"]) for item in evidence_items[:4]],
                    layout="insight",
                )
            )

        source_bullets = []
        for entry in citation_map[:6]:
            evidence_items = entry.get("evidence_items", [])
            for item in evidence_items[:2]:
                source_bullets.append(f"[{item['label']}] {item['source_title']} ({item['source_url']})")
        if not source_bullets:
            source_bullets = ["No source citations were available in the report."]
        slides.append(
            PresentationSlideRead(
                title="Source coverage",
                bullets=source_bullets[:6],
                layout="sources",
            )
        )

        subtitle = self._truncate_text(user_prompt, limit=120) or f"{job.goal}"
        return PresentationDeckRead(
            title=report.title,
            subtitle=subtitle,
            slides=slides,
        )

    def _append_content_slides(
        self,
        presentation: Presentation,
        deck: PresentationDeckRead,
        *,
        use_template_style: bool = False,
        palette: PresentationPalette,
    ) -> None:
        display_total = len(presentation.slides) + len(deck.slides)
        for slide_spec in deck.slides:
            self._add_content_slide(
                presentation,
                slide_spec,
                slide_index=len(presentation.slides),
                slide_total=max(display_total - 1, 0),
                use_template_style=use_template_style,
                palette=palette,
            )

    def _add_title_slide(
        self,
        presentation: Presentation,
        deck: PresentationDeckRead,
        *,
        use_template_style: bool = False,
        palette: PresentationPalette,
    ) -> None:
        slide = presentation.slides.add_slide(self._blank_layout(presentation))
        if not use_template_style:
            self._set_background(slide, self._rgb(palette.primary))
        else:
            self._add_side_rail(slide, palette)

        field = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.0), Inches(5.35), Inches(13.333), Inches(2.15))
        field.fill.solid()
        field.fill.fore_color.rgb = self._rgb(palette.secondary if not use_template_style else palette.surface)
        field.line.fill.background()

        title_box = slide.shapes.add_textbox(Inches(0.8), Inches(0.95), Inches(11.8), Inches(1.85))
        title_frame = title_box.text_frame
        title_frame.clear()
        title_run = title_frame.paragraphs[0].add_run()
        title_run.text = deck.title
        title_run.font.size = Pt(38)
        title_run.font.bold = True
        title_run.font.color.rgb = self._rgb(palette.text if use_template_style else "FFFFFF")

        if deck.subtitle:
            subtitle_box = slide.shapes.add_textbox(Inches(0.82), Inches(3.0), Inches(9.6), Inches(1.1))
            subtitle_frame = subtitle_box.text_frame
            subtitle_frame.clear()
            subtitle_paragraph = subtitle_frame.paragraphs[0]
            subtitle_paragraph.text = deck.subtitle
            subtitle_paragraph.font.size = Pt(16)
            subtitle_paragraph.font.color.rgb = self._rgb(palette.muted if use_template_style else "DDE7EA")

        marker = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(11.05), Inches(0.95), Inches(1.35), Inches(1.35))
        marker.fill.solid()
        marker.fill.fore_color.rgb = self._rgb(palette.accent)
        marker.line.fill.background()
        marker_text = marker.text_frame
        marker_text.clear()
        marker_text.paragraphs[0].text = "RW"
        marker_text.paragraphs[0].alignment = PP_ALIGN.CENTER
        marker_text.paragraphs[0].font.size = Pt(18)
        marker_text.paragraphs[0].font.bold = True
        marker_text.paragraphs[0].font.color.rgb = self._rgb(palette.primary)

        footer_box = slide.shapes.add_textbox(Inches(0.8), Inches(6.5), Inches(10.5), Inches(0.4))
        footer_frame = footer_box.text_frame
        footer_frame.clear()
        footer_paragraph = footer_frame.paragraphs[0]
        footer_paragraph.text = f"Source-grounded market research deck - {palette.name}"
        footer_paragraph.font.size = Pt(11)
        footer_paragraph.font.color.rgb = self._rgb(palette.muted if use_template_style else "DDE7EA")

    def _add_content_slide(
        self,
        presentation: Presentation,
        slide_spec: PresentationSlideRead,
        *,
        slide_index: int,
        slide_total: int,
        use_template_style: bool = False,
        palette: PresentationPalette,
    ) -> None:
        slide = presentation.slides.add_slide(self._blank_layout(presentation))
        if not use_template_style:
            self._set_background(slide, self._rgb(palette.background))
        self._add_side_rail(slide, palette)

        title_box = slide.shapes.add_textbox(Inches(0.65), Inches(0.42), Inches(11.5), Inches(0.9))
        title_frame = title_box.text_frame
        title_frame.clear()
        title_paragraph = title_frame.paragraphs[0]
        title_paragraph.text = slide_spec.title
        title_paragraph.font.size = Pt(30)
        title_paragraph.font.bold = True
        title_paragraph.font.color.rgb = self._rgb(palette.text)

        body_box = slide.shapes.add_textbox(Inches(0.85), Inches(1.55), Inches(8.0), Inches(4.9))
        self._fill_bullets(body_box.text_frame, slide_spec.bullets, palette=palette)

        if slide_spec.layout == "metric":
            self._add_metric_visual(slide, slide_spec, palette)
        elif slide_spec.layout == "matrix":
            self._add_matrix_visual(slide, palette)
        elif slide_spec.layout == "timeline":
            self._add_timeline_visual(slide, palette)
        elif slide_spec.layout == "sources":
            self._add_source_visual(slide, slide_spec, palette)
        else:
            self._add_insight_visual(slide, slide_spec, palette)

        if slide_spec.citations:
            citation_box = slide.shapes.add_textbox(Inches(0.85), Inches(6.35), Inches(11.0), Inches(0.35))
            citation_frame = citation_box.text_frame
            citation_frame.clear()
            citation_paragraph = citation_frame.paragraphs[0]
            citation_paragraph.text = "Sources: " + ", ".join(f"[{citation}]" for citation in slide_spec.citations)
            citation_paragraph.font.size = Pt(11)
            citation_paragraph.font.color.rgb = self._rgb(palette.muted)

        slide_number_box = slide.shapes.add_textbox(Inches(12.0), Inches(6.75), Inches(0.6), Inches(0.25))
        slide_number_frame = slide_number_box.text_frame
        slide_number_frame.clear()
        slide_number_paragraph = slide_number_frame.paragraphs[0]
        slide_number_paragraph.text = f"{slide_index + 1}/{slide_total + 1}"
        slide_number_paragraph.font.size = Pt(10)
        slide_number_paragraph.font.color.rgb = self._rgb(palette.muted)
        slide_number_paragraph.alignment = PP_ALIGN.RIGHT

    def _fill_bullets(self, text_frame, bullets: list[str], *, palette: PresentationPalette) -> None:  # noqa: ANN001
        text_frame.word_wrap = True
        text_frame.clear()
        cleaned_bullets = [self._truncate_text(str(item), limit=170) for item in bullets[:5] if str(item).strip()]
        if not cleaned_bullets:
            cleaned_bullets = ["No slide content was generated."]

        for bullet_index, bullet in enumerate(cleaned_bullets):
            paragraph = text_frame.paragraphs[0] if bullet_index == 0 else text_frame.add_paragraph()
            paragraph.text = bullet
            paragraph.level = 0
            paragraph.font.size = Pt(16)
            paragraph.font.color.rgb = self._rgb(palette.text)
            paragraph.space_after = Pt(10)

    def _add_side_rail(self, slide, palette: PresentationPalette) -> None:  # noqa: ANN001
        rail = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.22), Inches(7.5))
        rail.fill.solid()
        rail.fill.fore_color.rgb = self._rgb(palette.primary)
        rail.line.fill.background()

        accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.22), Inches(0), Inches(0.06), Inches(7.5))
        accent.fill.solid()
        accent.fill.fore_color.rgb = self._rgb(palette.accent)
        accent.line.fill.background()

    def _add_metric_visual(self, slide, slide_spec: PresentationSlideRead, palette: PresentationPalette) -> None:  # noqa: ANN001
        panel = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(9.15), Inches(1.35), Inches(3.45), Inches(4.85))
        panel.fill.solid()
        panel.fill.fore_color.rgb = self._rgb(palette.primary)
        panel.line.fill.background()

        metric_box = slide.shapes.add_textbox(Inches(9.45), Inches(2.15), Inches(2.85), Inches(1.25))
        metric_frame = metric_box.text_frame
        metric_frame.clear()
        metric = slide_spec.lead_metric or "3"
        metric_frame.paragraphs[0].text = metric
        metric_frame.paragraphs[0].font.size = Pt(44)
        metric_frame.paragraphs[0].font.bold = True
        metric_frame.paragraphs[0].font.color.rgb = self._rgb(palette.accent)
        metric_frame.paragraphs[0].alignment = PP_ALIGN.CENTER

        label_box = slide.shapes.add_textbox(Inches(9.5), Inches(3.45), Inches(2.75), Inches(1.0))
        label_frame = label_box.text_frame
        label_frame.clear()
        label_frame.paragraphs[0].text = "market evidence signal"
        label_frame.paragraphs[0].font.size = Pt(14)
        label_frame.paragraphs[0].font.color.rgb = self._rgb("FFFFFF")
        label_frame.paragraphs[0].alignment = PP_ALIGN.CENTER

    def _add_matrix_visual(self, slide, palette: PresentationPalette) -> None:  # noqa: ANN001
        x0, y0, cell_w, cell_h = 9.05, 1.55, 1.65, 1.55
        labels = ["Rivalry", "Entrants", "Buyers", "Substitutes"]
        for index, label in enumerate(labels):
            x = x0 + (index % 2) * (cell_w + 0.18)
            y = y0 + (index // 2) * (cell_h + 0.18)
            box = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(cell_w), Inches(cell_h))
            box.fill.solid()
            box.fill.fore_color.rgb = self._rgb(palette.surface if index % 2 else palette.secondary)
            box.line.color.rgb = self._rgb(palette.primary)
            text_frame = box.text_frame
            text_frame.clear()
            text_frame.paragraphs[0].text = label
            text_frame.paragraphs[0].font.size = Pt(13)
            text_frame.paragraphs[0].font.bold = True
            text_frame.paragraphs[0].font.color.rgb = self._rgb(palette.text)
            text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER

        caption = slide.shapes.add_textbox(Inches(9.05), Inches(5.0), Inches(3.5), Inches(0.55))
        caption.text_frame.clear()
        caption.text_frame.paragraphs[0].text = "Porter's Five Forces lens"
        caption.text_frame.paragraphs[0].font.size = Pt(12)
        caption.text_frame.paragraphs[0].font.color.rgb = self._rgb(palette.muted)

    def _add_timeline_visual(self, slide, palette: PresentationPalette) -> None:  # noqa: ANN001
        y = 3.25
        line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(9.05), Inches(y + 0.21), Inches(3.45), Inches(0.08))
        line.fill.solid()
        line.fill.fore_color.rgb = self._rgb(palette.primary)
        line.line.fill.background()
        labels = ["Now", "6-12m", "12-24m"]
        for index, label in enumerate(labels):
            x = 9.05 + index * 1.45
            dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(0.5), Inches(0.5))
            dot.fill.solid()
            dot.fill.fore_color.rgb = self._rgb(palette.accent if index == 0 else palette.secondary)
            dot.line.fill.background()
            label_box = slide.shapes.add_textbox(Inches(x - 0.2), Inches(y + 0.65), Inches(0.95), Inches(0.3))
            label_box.text_frame.clear()
            label_box.text_frame.paragraphs[0].text = label
            label_box.text_frame.paragraphs[0].font.size = Pt(10)
            label_box.text_frame.paragraphs[0].font.color.rgb = self._rgb(palette.text)
            label_box.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER

    def _add_source_visual(self, slide, slide_spec: PresentationSlideRead, palette: PresentationPalette) -> None:  # noqa: ANN001
        label = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(9.25), Inches(1.45), Inches(2.95), Inches(0.8))
        label.fill.solid()
        label.fill.fore_color.rgb = self._rgb(palette.primary)
        label.line.fill.background()
        label.text_frame.clear()
        label.text_frame.paragraphs[0].text = f"{len(slide_spec.bullets)} source notes"
        label.text_frame.paragraphs[0].font.size = Pt(16)
        label.text_frame.paragraphs[0].font.bold = True
        label.text_frame.paragraphs[0].font.color.rgb = self._rgb("FFFFFF")
        label.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER

    def _add_insight_visual(self, slide, slide_spec: PresentationSlideRead, palette: PresentationPalette) -> None:  # noqa: ANN001
        for index, label in enumerate(["1", "2", "3"]):
            y = 1.65 + index * 1.25
            dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(9.2), Inches(y), Inches(0.62), Inches(0.62))
            dot.fill.solid()
            dot.fill.fore_color.rgb = self._rgb(palette.accent if index == 0 else palette.secondary)
            dot.line.fill.background()
            dot.text_frame.clear()
            dot.text_frame.paragraphs[0].text = label
            dot.text_frame.paragraphs[0].font.size = Pt(13)
            dot.text_frame.paragraphs[0].font.bold = True
            dot.text_frame.paragraphs[0].font.color.rgb = self._rgb(palette.primary)
            dot.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER

        caption = slide.shapes.add_textbox(Inches(10.05), Inches(1.65), Inches(2.5), Inches(3.75))
        caption.text_frame.clear()
        caption.text_frame.word_wrap = True
        caption.text_frame.paragraphs[0].text = self._truncate_text(slide_spec.title, limit=90)
        caption.text_frame.paragraphs[0].font.size = Pt(17)
        caption.text_frame.paragraphs[0].font.bold = True
        caption.text_frame.paragraphs[0].font.color.rgb = self._rgb(palette.text)

    @staticmethod
    def _set_background(slide, color: RGBColor) -> None:  # noqa: ANN001
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = color

    @staticmethod
    def _rgb(hex_color: str) -> RGBColor:
        clean = hex_color.strip().replace("#", "")
        return RGBColor(int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16))

    @staticmethod
    def _select_palette(topic: str) -> PresentationPalette:
        text = topic.lower()
        if any(token in text for token in ("ai", "tech", "software", "cloud", "data")):
            return PresentationPalette("Teal trust", "028090", "CDEFE8", "02C39A", "F7FBFA", "FFFFFF", "102A2A", "5F7470")
        if any(token in text for token in ("health", "care", "medical", "bio")):
            return PresentationPalette("Sage calm", "50808E", "DDEDE7", "84B59F", "F8FBF9", "FFFFFF", "1F3136", "65777B")
        if any(token in text for token in ("finance", "fintech", "bank", "payment", "investment")):
            return PresentationPalette("Midnight executive", "1E2761", "CADCFC", "FFFFFF", "F6F8FE", "FFFFFF", "121633", "66708F")
        if any(token in text for token in ("energy", "climate", "green", "carbon")):
            return PresentationPalette("Forest and moss", "2C5F2D", "D9E7C8", "97BC62", "F8FAF4", "FFFFFF", "1D2E1E", "64745D")
        if any(token in text for token in ("security", "risk", "defense")):
            return PresentationPalette("Charcoal minimal", "36454F", "E5E7EB", "111827", "F8FAFC", "FFFFFF", "111827", "64748B")
        return PresentationPalette("Berry and cream", "6D2E46", "ECE2D0", "A26769", "FBF8F1", "FFFFFF", "24151C", "7B6A71")

    @staticmethod
    def _blank_layout(presentation: Presentation):  # noqa: ANN205
        if len(presentation.slide_layouts) > 6:
            return presentation.slide_layouts[6]
        return presentation.slide_layouts[len(presentation.slide_layouts) - 1]

    @staticmethod
    def _clear_slides(presentation: Presentation) -> None:
        slide_id_list = presentation.slides._sldIdLst  # noqa: SLF001
        for slide_id in list(slide_id_list):
            presentation.part.drop_rel(slide_id.rId)
            slide_id_list.remove(slide_id)

    def _replace_template_placeholders(self, presentation: Presentation, deck: PresentationDeckRead) -> dict[str, bool]:
        replacements, content_placeholders = self._presentation_template_replacements(deck)
        any_replaced = False
        content_replaced = False

        for text_container in self._iter_text_containers(presentation):
            original = text_container.text
            updated = original
            for placeholder, replacement in replacements.items():
                if placeholder in updated:
                    updated = updated.replace(placeholder, replacement)
                    any_replaced = True
                    if placeholder in content_placeholders:
                        content_replaced = True
            if updated != original:
                text_container.text = updated

        return {"any_replaced": any_replaced, "content_replaced": content_replaced}

    @classmethod
    def _iter_text_containers(cls, presentation: Presentation):  # noqa: ANN206
        for slide in presentation.slides:
            yield from cls._iter_shape_text_containers(slide.shapes)

    @classmethod
    def _iter_shape_text_containers(cls, shapes):  # noqa: ANN206, ANN001
        for shape in shapes:
            if getattr(shape, "has_text_frame", False):
                yield shape
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    for cell in row.cells:
                        yield cell
            nested_shapes = getattr(shape, "shapes", None)
            if nested_shapes is not None:
                yield from cls._iter_shape_text_containers(nested_shapes)

    def _presentation_template_replacements(self, deck: PresentationDeckRead) -> tuple[dict[str, str], set[str]]:
        slides_text = self._deck_slides_text(deck)
        sources_text = self._deck_sources_text(deck)
        summary_text = self._deck_summary_text(deck)
        replacements = {
            "{{presentation_title}}": deck.title,
            "{{deck_title}}": deck.title,
            "{{report_title}}": deck.title,
            "{{presentation_subtitle}}": deck.subtitle or "",
            "{{deck_subtitle}}": deck.subtitle or "",
            "{{report_summary}}": summary_text,
            "{{slides}}": slides_text,
            "{{research_report}}": slides_text,
            "{{sources}}": sources_text,
            "{{citation_map}}": sources_text,
        }
        content_placeholders = {
            "{{report_summary}}",
            "{{slides}}",
            "{{research_report}}",
            "{{sources}}",
            "{{citation_map}}",
        }

        for index, slide in enumerate(deck.slides, start=1):
            indexed_replacements = {
                f"{{{{slide_{index}_title}}}}": slide.title,
                f"{{{{slide_{index}_bullets}}}}": "\n".join(f"- {bullet}" for bullet in slide.bullets),
                f"{{{{slide_{index}_citations}}}}": ", ".join(f"[{citation}]" for citation in slide.citations),
                f"{{{{slide_{index}_notes}}}}": slide.notes or "",
            }
            replacements.update(indexed_replacements)
            content_placeholders.update(indexed_replacements)

        return replacements, content_placeholders

    @staticmethod
    def _deck_summary_text(deck: PresentationDeckRead) -> str:
        for slide in deck.slides:
            if slide.title.lower() == "executive summary" and slide.bullets:
                return slide.bullets[0]
        for slide in deck.slides:
            if slide.bullets:
                return slide.bullets[0]
        return deck.subtitle or deck.title

    @staticmethod
    def _deck_sources_text(deck: PresentationDeckRead) -> str:
        lines: list[str] = []
        for slide in deck.slides:
            if slide.citations:
                lines.append(f"{slide.title}: " + ", ".join(f"[{citation}]" for citation in slide.citations))
            if slide.title.lower() in {"source coverage", "sources"}:
                lines.extend(f"- {bullet}" for bullet in slide.bullets)
        if not lines:
            lines = ["No source citations were available in the generated deck."]
        return "\n".join(lines)

    @staticmethod
    def _deck_slides_text(deck: PresentationDeckRead) -> str:
        lines: list[str] = []
        for index, slide in enumerate(deck.slides, start=1):
            lines.append(f"{index}. {slide.title}")
            lines.extend(f"- {bullet}" for bullet in slide.bullets)
            if slide.citations:
                lines.append("Sources: " + ", ".join(f"[{citation}]" for citation in slide.citations))
        return "\n".join(lines)

    @staticmethod
    def _truncate_text(value: str, *, limit: int) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) <= limit:
            return cleaned
        return cleaned[: limit - 3].rstrip() + "..."

    @staticmethod
    def _serialize_citation_map(citation_map: list[dict[str, Any]]) -> list[dict[str, Any]]:
        serialized: list[dict[str, Any]] = []
        for entry in citation_map:
            if not isinstance(entry, dict):
                continue
            evidence_items = []
            for item in entry.get("evidence_items", []) or []:
                if not isinstance(item, dict):
                    continue
                evidence_items.append(
                    {
                        "label": str(item.get("label") or ""),
                        "source_id": str(item.get("source_id") or ""),
                        "source_title": str(item.get("source_title") or ""),
                        "source_url": str(item.get("source_url") or ""),
                    }
                )
            serialized.append(
                {
                    "section": str(entry.get("section") or ""),
                    "evidence_items": evidence_items,
                }
            )
        return serialized

    @staticmethod
    def _normalize_citation_map(citation_map: list[dict[str, Any]]) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        for entry in citation_map:
            if not isinstance(entry, dict):
                continue
            evidence_items = []
            for item in entry.get("evidence_items", []) or []:
                if not isinstance(item, dict):
                    continue
                evidence_items.append(
                    {
                        "label": str(item.get("label") or ""),
                        "source_title": str(item.get("source_title") or ""),
                        "source_url": str(item.get("source_url") or ""),
                    }
                )
            normalized.append(
                {
                    "section": str(entry.get("section") or "Untitled section"),
                    "evidence_items": evidence_items,
                }
            )
        return normalized

    @staticmethod
    def _collect_source_labels(citation_map: list[dict[str, Any]]) -> list[str]:
        labels: list[str] = []
        for entry in citation_map:
            evidence_items = entry.get("evidence_items", [])
            if not isinstance(evidence_items, list):
                continue
            for item in evidence_items:
                if not isinstance(item, dict):
                    continue
                label = str(item.get("label") or "").strip()
                if label:
                    labels.append(label)
        return list(dict.fromkeys(labels))

    @staticmethod
    def _extract_json_object(raw_output: str) -> dict[str, Any]:
        cleaned = raw_output.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\s*```$", "", cleaned)

        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start >= 0 and end > start:
            parsed = json.loads(cleaned[start : end + 1])
            if isinstance(parsed, dict):
                return parsed

        raise ValueError("LLM response did not contain a valid JSON object.")
