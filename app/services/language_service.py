from __future__ import annotations

from typing import Any, Literal


OutputLanguage = Literal["zh", "en"]
DEFAULT_OUTPUT_LANGUAGE: OutputLanguage = "zh"


def normalize_output_language(value: Any) -> OutputLanguage:
    normalized = str(value or DEFAULT_OUTPUT_LANGUAGE).strip().lower()
    return "en" if normalized == "en" else "zh"
