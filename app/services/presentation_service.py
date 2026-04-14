from __future__ import annotations

import json
import re
from dataclasses import dataclass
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


class PresentationService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.report_service = ReportService()

    def generate_presentation(self, *, job: Job, report: Report, user_prompt: str) -> PresentationExportResult:
        deck, generation_mode = self.build_deck_spec(job=job, report=report, user_prompt=user_prompt)
        file_path = self.build_export_path(job.id)
        self.render_pptx(deck, file_path)
        return PresentationExportResult(
            file_path=file_path,
            slide_count=len(deck.slides) + 1,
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

    def render_pptx(self, deck: PresentationDeckRead, file_path: Path) -> None:
        file_path.parent.mkdir(parents=True, exist_ok=True)

        presentation = Presentation()
        presentation.slide_width = Inches(13.333)
        presentation.slide_height = Inches(7.5)

        self._add_title_slide(presentation, deck)
        for index, slide_spec in enumerate(deck.slides, start=1):
            self._add_content_slide(presentation, slide_spec, slide_index=index, slide_total=len(deck.slides))

        presentation.save(file_path)

    def _build_provider_deck(self, *, job: Job, report: Report, user_prompt: str, provider) -> PresentationDeckRead:  # noqa: ANN001
        system_prompt = (
            "You produce concise PowerPoint slide decks as strict JSON only. "
            "Do not return markdown or code fences. "
            "Return an object with title, optional subtitle, and a slides array. "
            "Each slide must have title, bullets, optional citations, and optional notes. "
            "Use only the supplied research report and user prompt. "
            "Keep the deck to 4 to 7 slides and make bullets short."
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
        slides: list[PresentationSlideRead] = [
            PresentationSlideRead(
                title="What this deck covers",
                bullets=[
                    f"User prompt: {self._truncate_text(user_prompt, limit=140)}",
                    f"Research goal: {job.goal}",
                    f"Focus points: {', '.join(job.focus_points[:3])}",
                ],
                notes="Generated from the stored report plus the user's PPT prompt.",
            ),
            PresentationSlideRead(
                title="Executive summary",
                bullets=[
                    summary,
                    f"Report status: {report.status}",
                    f"Evidence sources: {report.source_count}",
                ],
            ),
        ]

        for entry in citation_map[:4]:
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
            )
        )

        subtitle = self._truncate_text(user_prompt, limit=120) or f"{job.goal}"
        return PresentationDeckRead(
            title=report.title,
            subtitle=subtitle,
            slides=slides,
        )

    def _add_title_slide(self, presentation: Presentation, deck: PresentationDeckRead) -> None:
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        self._set_background(slide, RGBColor(11, 18, 32))

        title_box = slide.shapes.add_textbox(Inches(0.8), Inches(1.0), Inches(11.8), Inches(1.6))
        title_frame = title_box.text_frame
        title_frame.clear()
        title_run = title_frame.paragraphs[0].add_run()
        title_run.text = deck.title
        title_run.font.size = Pt(28)
        title_run.font.bold = True
        title_run.font.color.rgb = RGBColor(248, 250, 252)

        if deck.subtitle:
            subtitle_box = slide.shapes.add_textbox(Inches(0.8), Inches(2.55), Inches(11.2), Inches(1.0))
            subtitle_frame = subtitle_box.text_frame
            subtitle_frame.clear()
            subtitle_paragraph = subtitle_frame.paragraphs[0]
            subtitle_paragraph.text = deck.subtitle
            subtitle_paragraph.font.size = Pt(16)
            subtitle_paragraph.font.color.rgb = RGBColor(148, 163, 184)

        accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(3.5), Inches(4.2), Inches(0.08))
        accent.fill.solid()
        accent.fill.fore_color.rgb = RGBColor(103, 232, 249)
        accent.line.fill.background()

        footer_box = slide.shapes.add_textbox(Inches(0.8), Inches(6.5), Inches(10.5), Inches(0.4))
        footer_frame = footer_box.text_frame
        footer_frame.clear()
        footer_paragraph = footer_frame.paragraphs[0]
        footer_paragraph.text = "Source-grounded PPT export"
        footer_paragraph.font.size = Pt(11)
        footer_paragraph.font.color.rgb = RGBColor(148, 163, 184)

    def _add_content_slide(self, presentation: Presentation, slide_spec: PresentationSlideRead, *, slide_index: int, slide_total: int) -> None:
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        self._set_background(slide, RGBColor(248, 250, 252))

        title_box = slide.shapes.add_textbox(Inches(0.7), Inches(0.45), Inches(11.8), Inches(0.8))
        title_frame = title_box.text_frame
        title_frame.clear()
        title_paragraph = title_frame.paragraphs[0]
        title_paragraph.text = slide_spec.title
        title_paragraph.font.size = Pt(24)
        title_paragraph.font.bold = True
        title_paragraph.font.color.rgb = RGBColor(15, 23, 42)

        accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.7), Inches(1.15), Inches(2.6), Inches(0.05))
        accent.fill.solid()
        accent.fill.fore_color.rgb = RGBColor(59, 130, 246)
        accent.line.fill.background()

        body_box = slide.shapes.add_textbox(Inches(0.85), Inches(1.45), Inches(11.7), Inches(4.8))
        body_frame = body_box.text_frame
        body_frame.word_wrap = True
        body_frame.clear()
        for bullet_index, bullet in enumerate(slide_spec.bullets):
            paragraph = body_frame.paragraphs[0] if bullet_index == 0 else body_frame.add_paragraph()
            paragraph.text = f"- {bullet}"
            paragraph.font.size = Pt(19)
            paragraph.font.color.rgb = RGBColor(30, 41, 59)
            paragraph.space_after = Pt(10)

        if slide_spec.citations:
            citation_box = slide.shapes.add_textbox(Inches(0.85), Inches(6.35), Inches(11.0), Inches(0.35))
            citation_frame = citation_box.text_frame
            citation_frame.clear()
            citation_paragraph = citation_frame.paragraphs[0]
            citation_paragraph.text = "Sources: " + ", ".join(f"[{citation}]" for citation in slide_spec.citations)
            citation_paragraph.font.size = Pt(11)
            citation_paragraph.font.color.rgb = RGBColor(100, 116, 139)

        slide_number_box = slide.shapes.add_textbox(Inches(12.0), Inches(6.75), Inches(0.6), Inches(0.25))
        slide_number_frame = slide_number_box.text_frame
        slide_number_frame.clear()
        slide_number_paragraph = slide_number_frame.paragraphs[0]
        slide_number_paragraph.text = f"{slide_index + 1}/{slide_total + 1}"
        slide_number_paragraph.font.size = Pt(10)
        slide_number_paragraph.font.color.rgb = RGBColor(100, 116, 139)
        slide_number_paragraph.alignment = PP_ALIGN.RIGHT

    @staticmethod
    def _set_background(slide, color: RGBColor) -> None:  # noqa: ANN001
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = color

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
