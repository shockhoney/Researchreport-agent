from __future__ import annotations

import base64
import re
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import unescape
from zipfile import BadZipFile, ZipFile

from app.config import Settings


MAX_TEMPLATE_BYTES = 5 * 1024 * 1024


class TemplateUploadError(ValueError):
    """Raised when a user-supplied report template cannot be accepted."""


@dataclass(frozen=True)
class StoredTemplate:
    filename: str
    template_type: str
    storage_path: Path


@dataclass(frozen=True)
class DecodedTemplate:
    filename: str
    template_type: str
    content: bytes


class TemplateService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def save_template(
        self,
        *,
        job_id: str,
        filename: str | None,
        content_base64: str | None,
    ) -> StoredTemplate | None:
        if not filename and not content_base64:
            return None
        if not filename or not content_base64:
            raise TemplateUploadError("Template upload must include both a filename and file content.")

        decoded = self.decode_template(filename=filename, content_base64=content_base64)

        self.settings.upload_dir.mkdir(parents=True, exist_ok=True)
        storage_path = self.settings.upload_dir / f"{job_id}-{decoded.filename}"
        storage_path.write_bytes(decoded.content)
        return StoredTemplate(
            filename=decoded.filename,
            template_type=decoded.template_type,
            storage_path=storage_path,
        )

    def decode_template(
        self,
        *,
        filename: str | None,
        content_base64: str | None,
        allowed_extensions: tuple[str, ...] | None = None,
    ) -> DecodedTemplate:
        if not filename or not content_base64:
            raise TemplateUploadError("Template upload must include both a filename and file content.")

        safe_name = self._safe_filename(filename)
        extension = Path(safe_name).suffix.lower()
        accepted_extensions = allowed_extensions or self.settings.allowed_template_extensions
        if extension not in accepted_extensions:
            allowed = ", ".join(accepted_extensions)
            raise TemplateUploadError(f"Unsupported template file type. Allowed extensions: {allowed}.")

        try:
            raw_bytes = base64.b64decode(content_base64, validate=True)
        except ValueError as exc:
            raise TemplateUploadError("Template file content is not valid base64.") from exc

        if not raw_bytes:
            raise TemplateUploadError("Template file is empty.")
        if len(raw_bytes) > MAX_TEMPLATE_BYTES:
            raise TemplateUploadError("Template file is too large. Maximum size is 5 MB.")

        return DecodedTemplate(
            filename=safe_name,
            template_type=extension.lstrip("."),
            content=raw_bytes,
        )

    def extract_template_requirements(
        self,
        *,
        filename: str | None,
        template_type: str | None,
        content: bytes | None = None,
        path: Path | None = None,
        max_chars: int = 6000,
    ) -> str | None:
        if not template_type:
            return None

        raw_bytes = content
        if raw_bytes is None and path is not None:
            try:
                raw_bytes = path.read_bytes()
            except OSError:
                return None
        if not raw_bytes:
            return None

        extension = template_type.lower().lstrip(".")
        if extension == "docx":
            text = self._extract_docx_text(raw_bytes)
        elif extension in {"md", "txt"}:
            text = raw_bytes.decode("utf-8", errors="replace")
        else:
            return None

        cleaned = self._clean_template_text(text)
        if not cleaned:
            return None

        prefix = f"Template file: {filename or 'uploaded-template'}"
        return "\n".join([prefix, cleaned[:max_chars]]).strip()

    @classmethod
    def _extract_docx_text(cls, raw_bytes: bytes) -> str:
        try:
            with ZipFile(BytesIO(raw_bytes), "r") as archive:
                names = archive.namelist()
                xml_names = ["word/document.xml"]
                xml_names.extend(
                    sorted(
                        name
                        for name in names
                        if re.match(r"word/(header|footer|footnotes|endnotes)\d*\.xml$", name)
                    )
                )
                paragraphs: list[str] = []
                for name in xml_names:
                    if name not in names:
                        continue
                    xml = archive.read(name).decode("utf-8", errors="replace")
                    paragraphs.extend(cls._extract_word_xml_paragraphs(xml))
                return "\n".join(paragraphs)
        except (BadZipFile, OSError):
            return ""

    @staticmethod
    def _extract_word_xml_paragraphs(xml: str) -> list[str]:
        paragraphs: list[str] = []
        paragraph_xmls = re.findall(r"<w:p\b[^>]*>.*?</w:p>", xml, flags=re.DOTALL)
        if not paragraph_xmls:
            paragraph_xmls = [xml]

        for paragraph_xml in paragraph_xmls:
            normalized_xml = re.sub(r"<w:(tab|br)\b[^>]*/>", " ", paragraph_xml)
            text_parts = re.findall(r"<w:t\b[^>]*>(.*?)</w:t>", normalized_xml, flags=re.DOTALL)
            text = unescape("".join(text_parts))
            cleaned = " ".join(text.split()).strip()
            if cleaned:
                paragraphs.append(cleaned)
        return paragraphs

    @staticmethod
    def _clean_template_text(text: str) -> str:
        lines: list[str] = []
        seen: set[str] = set()
        for raw_line in text.splitlines():
            cleaned = " ".join(raw_line.split()).strip()
            if not cleaned or cleaned in seen:
                continue
            seen.add(cleaned)
            lines.append(cleaned)
        return "\n".join(lines).strip()

    @staticmethod
    def _safe_filename(filename: str) -> str:
        basename = Path(filename).name.strip()
        if not basename:
            raise TemplateUploadError("Template filename cannot be empty.")

        stem = Path(basename).stem
        suffix = Path(basename).suffix.lower()
        safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "-", stem).strip("-._")
        safe_stem = safe_stem or "template"
        return f"{safe_stem}{suffix}"
