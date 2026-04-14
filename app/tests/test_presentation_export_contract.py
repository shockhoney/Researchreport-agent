from __future__ import annotations

import json
from pathlib import Path

from pptx import Presentation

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
    assert "Source coverage" in slide_text or "Sources" in slide_text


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
