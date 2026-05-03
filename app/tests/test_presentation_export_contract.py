from __future__ import annotations

import base64
import json
from io import BytesIO
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE

from app.config import Settings
from app.tests.test_intake_flow import wait_for_terminal_status


def _create_completed_job(client, *, topic: str, goal: str, focus_points: list[str]) -> str:
    response = client.post(
        "/api/jobs",
        json={
            "topic": topic,
            "goal": goal,
            "focus_points": focus_points,
        },
    )
    assert response.status_code == 201
    job_id = response.json()["job_id"]
    wait_for_terminal_status(client, job_id)
    return job_id


def _build_presentation_template_bytes() -> bytes:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    slide.shapes.add_textbox(914400, 457200, 9144000, 457200).text = "Research Worker PPT Template"
    slide.shapes.add_textbox(914400, 1005840, 9144000, 457200).text = "{{presentation_title}}"
    slide.shapes.add_textbox(914400, 1645920, 9144000, 3657600).text = "{{slides}}"
    slide.shapes.add_textbox(914400, 5577840, 9144000, 914400).text = "{{sources}}"

    buffer = BytesIO()
    presentation.save(buffer)
    return buffer.getvalue()


def _build_plain_presentation_template_bytes() -> bytes:
    presentation = Presentation()
    for index in range(3):
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, 609600, 6858000)
        slide.shapes.add_textbox(685800, 274320, 4114800, 274320).text = "Executive Template Brand"
        slide.shapes.add_textbox(685800, 1005840, 6400800, 457200).text = "Template title placeholder"
        slide.shapes.add_textbox(685800, 1645920, 6400800, 2743200).text = f"Template content placeholder {index + 1}"

    buffer = BytesIO()
    presentation.save(buffer)
    return buffer.getvalue()


def test_generate_presentation_export_renders_deterministic_fallback_pptx_without_provider(client, settings: Settings, tmp_path: Path):
    job_id = _create_completed_job(
        client,
        topic="AI market research",
        goal="Build a concise presentation from the research report and prompt",
        focus_points=["market size", "competition", "risks"],
    )

    response = client.post(
        f"/api/jobs/{job_id}/presentation",
        json={
            "user_prompt": "Make a board-ready deck with a short executive summary and source slide.",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["job_id"] == job_id
    assert body["generation_mode"] == "fallback"
    assert body["download_url"].endswith(f"/api/jobs/{job_id}/presentation.pptx")
    assert body["file_name"].endswith(".pptx")
    assert body["slide_count"] >= 3

    download_response = client.get(body["download_url"])
    assert download_response.status_code == 200
    assert download_response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    )

    export_path = Path(settings.export_dir) / body["file_name"]
    assert export_path.exists()

    local_copy = tmp_path / body["file_name"]
    local_copy.write_bytes(download_response.content)
    presentation = Presentation(str(local_copy))
    assert len(presentation.slides) == body["slide_count"]

    slide_text = "\n".join(
        shape.text
        for slide in presentation.slides
        for shape in slide.shapes
        if hasattr(shape, "text")
    )
    assert "AI market research" in slide_text
    assert "board-ready deck" in slide_text
    assert "Market sizing lens" in slide_text
    assert "Competitive landscape" in slide_text
    assert "Porter's Five Forces" in slide_text
    assert "Source coverage" in slide_text or "Sources" in slide_text


def test_generate_presentation_export_fills_uploaded_pptx_template(client, settings: Settings, tmp_path: Path):
    job_id = _create_completed_job(
        client,
        topic="PPT template export",
        goal="Fill a user supplied PowerPoint template with research output",
        focus_points=["template placeholders", "source coverage"],
    )

    template_bytes = _build_presentation_template_bytes()
    response = client.post(
        f"/api/jobs/{job_id}/presentation",
        json={
            "user_prompt": "Use the uploaded deck template and keep source coverage visible.",
            "template_filename": "leadership-template.pptx",
            "template_content_base64": base64.b64encode(template_bytes).decode("ascii"),
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["job_id"] == job_id
    assert body["file_name"].endswith(".pptx")

    download_response = client.get(body["download_url"])
    assert download_response.status_code == 200

    local_copy = tmp_path / body["file_name"]
    local_copy.write_bytes(download_response.content)
    presentation = Presentation(str(local_copy))
    slide_text = "\n".join(
        shape.text
        for slide in presentation.slides
        for shape in slide.shapes
        if hasattr(shape, "text")
    )

    assert "Research Worker PPT Template" in slide_text
    assert "{{slides}}" not in slide_text
    assert "PPT template export" in slide_text
    assert "Source coverage" in slide_text or "Sources:" in slide_text


def test_generate_presentation_export_applies_plain_pptx_template_without_placeholders(client, settings: Settings, tmp_path: Path):
    job_id = _create_completed_job(
        client,
        topic="Plain PPT template export",
        goal="Use a PowerPoint template as the visible generation format without requiring placeholders",
        focus_points=["template style", "slide generation"],
    )

    template_bytes = _build_plain_presentation_template_bytes()
    response = client.post(
        f"/api/jobs/{job_id}/presentation",
        json={
            "user_prompt": "Use the plain uploaded template styling for the final board deck.",
            "template_filename": "plain-board-template.pptx",
            "template_content_base64": base64.b64encode(template_bytes).decode("ascii"),
        },
    )

    assert response.status_code == 201
    body = response.json()
    download_response = client.get(body["download_url"])
    assert download_response.status_code == 200

    local_copy = tmp_path / body["file_name"]
    local_copy.write_bytes(download_response.content)
    presentation = Presentation(str(local_copy))
    slide_text = "\n".join(
        shape.text
        for slide in presentation.slides
        for shape in slide.shapes
        if hasattr(shape, "text")
    )

    assert "Executive Template Brand" in slide_text
    assert "Template content placeholder" not in slide_text
    assert "Plain PPT template export" in slide_text
    assert "Source coverage" in slide_text


def test_generate_presentation_export_uses_configured_provider_when_available(client, settings: Settings, monkeypatch):
    import app.services.presentation_service as presentation_service_module
    import app.services.workflow_service as workflow_service_module
    from app.providers.base import LLMProviderConfig

    class FakeProvider:
        def generate_markdown(self, *, system_prompt: str, user_prompt: str) -> str:  # noqa: ARG002
            return json.dumps(
                {
                    "title": "Provider Deck",
                    "subtitle": "Generated from configured LLM provider",
                    "slides": [
                        {
                            "title": "Opening",
                            "bullets": ["Provider-backed deck", "Uses prompt context"],
                            "citations": ["S1"],
                        },
                        {
                            "title": "Close",
                            "bullets": ["Finished with provider output"],
                        },
                    ],
                }
            )

    monkeypatch.setattr(presentation_service_module, "build_provider", lambda _settings: FakeProvider())
    monkeypatch.setattr(
        workflow_service_module,
        "build_provider_config",
        lambda _settings: LLMProviderConfig(
            provider="bailian",
            base_url="",
            api_key="",
            model_name="",
        ),
    )

    configured_settings = settings.model_copy(
        update={
            "llm_base_url": "https://example.invalid/v1",
            "llm_api_key": "test-key",
            "llm_model_name": "test-model",
        }
    )

    from app.main import create_app
    from fastapi.testclient import TestClient

    app = create_app(settings=configured_settings)
    with TestClient(app) as configured_client:
        auth_response = configured_client.post(
            "/api/auth/register",
            json={
                "email": "provider-test@example.com",
                "password": "test-password",
                "display_name": "Provider Test",
            },
        )
        assert auth_response.status_code == 201
        job_id = _create_completed_job(
            configured_client,
            topic="Configured provider deck",
            goal="Verify the PPT export uses the provider path when available",
            focus_points=["provider", "rendering"],
        )

        response = configured_client.post(
            f"/api/jobs/{job_id}/presentation",
            json={
                "user_prompt": "Create a concise 2-slide leadership update.",
            },
        )

        assert response.status_code == 201
        body = response.json()
        assert body["generation_mode"] == "provider"
        assert body["title"] == "Provider Deck"
        assert body["slide_count"] == 3

        download_response = configured_client.get(body["download_url"])
        assert download_response.status_code == 200

        export_path = Path(configured_settings.export_dir) / body["file_name"]
        assert export_path.exists()

        presentation = Presentation(str(export_path))
        slide_text = "\n".join(
            shape.text
            for slide in presentation.slides
            for shape in slide.shapes
            if hasattr(shape, "text")
        )
        assert "Provider Deck" in slide_text
        assert "Provider-backed deck" in slide_text
