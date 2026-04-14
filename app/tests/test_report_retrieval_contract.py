from __future__ import annotations

import json
import time

from sqlalchemy import text

from app.db import get_engine


def wait_for_terminal_status(client, job_id: str, *, timeout_seconds: float = 5.0) -> dict:
    deadline = time.time() + timeout_seconds
    last_body: dict | None = None
    while time.time() < deadline:
        response = client.get(f"/api/jobs/{job_id}/status")
        assert response.status_code == 200
        last_body = response.json()
        if last_body["status"] != "running":
            return last_body
        time.sleep(0.05)

    raise AssertionError(f"Job {job_id} did not reach a terminal state. Last body: {last_body}")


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


def _extract_report_body(payload: dict) -> dict:
    nested_report = payload.get("report")
    if isinstance(nested_report, dict):
        return nested_report
    return payload


def _extract_markdown(payload: dict) -> str:
    report_body = _extract_report_body(payload)
    markdown = (
        payload.get("markdown_content")
        or payload.get("content_md")
        or report_body.get("markdown_content")
        or report_body.get("content_md")
    )
    assert isinstance(markdown, str)
    return markdown


def _extract_job_id(payload: dict) -> str:
    report_body = _extract_report_body(payload)
    job_id = payload.get("job_id") or report_body.get("job_id")
    assert isinstance(job_id, str)
    return job_id


def _extract_citation_map(payload: dict) -> list[dict]:
    report_body = _extract_report_body(payload)
    citation_map = report_body.get("citation_map")
    assert isinstance(citation_map, list)
    return citation_map


def test_report_retrieval_returns_metadata_and_markdown_without_llm_provider(client):
    job_id = _create_completed_job(
        client,
        topic="AI market research",
        goal="Build a research-ready market snapshot for the team",
        focus_points=["market size", "competitors", "risks"],
    )

    response = client.get(f"/api/jobs/{job_id}/report")

    assert response.status_code == 200
    body = response.json()
    report_body = _extract_report_body(body)
    markdown = _extract_markdown(body)

    assert _extract_job_id(body) == job_id
    assert report_body.get("id")
    assert report_body.get("title")
    assert report_body.get("status") in {"outline_ready", "draft_ready", "ready"}
    assert markdown.strip()
    assert markdown.startswith("# ")
    assert "AI market research" in markdown
    assert "##" in markdown
    assert any(keyword in markdown for keyword in ("Search queries", "Outline", "Sources"))

    citation_map = _extract_citation_map(body)
    assert citation_map
    first_entry = citation_map[0]
    assert "section" in first_entry
    assert isinstance(first_entry.get("evidence_items"), list)
    assert first_entry["evidence_items"]

    first_evidence = first_entry["evidence_items"][0]
    assert first_evidence["label"].startswith("S")
    assert first_evidence["source_id"]
    assert first_evidence["source_title"]
    assert first_evidence["source_url"].startswith("https://")
    assert first_evidence["source_domain"]
    assert first_evidence["search_query"]
    assert first_evidence["snippet"]
    assert any(token in first_evidence["snippet"] for token in ("Snippet for", "Readable content extracted"))


def test_report_retrieval_is_deterministic_when_llm_provider_is_not_configured(client):
    first_job_id = _create_completed_job(
        client,
        topic="Fintech payments",
        goal="Prepare a repeatable market snapshot for interview prep",
        focus_points=["market size", "competition", "regulation"],
    )
    second_job_id = _create_completed_job(
        client,
        topic="Fintech payments",
        goal="Prepare a repeatable market snapshot for interview prep",
        focus_points=["market size", "competition", "regulation"],
    )

    first_response = client.get(f"/api/jobs/{first_job_id}/report")
    second_response = client.get(f"/api/jobs/{second_job_id}/report")

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    first_markdown = _extract_markdown(first_response.json())
    second_markdown = _extract_markdown(second_response.json())

    assert first_markdown == second_markdown


def test_report_retrieval_returns_404_for_missing_job_or_missing_report(client, settings):
    missing_job_response = client.get("/api/jobs/does-not-exist/report")
    assert missing_job_response.status_code == 404

    job_id = _create_completed_job(
        client,
        topic="Healthcare AI",
        goal="Prepare a focused market snapshot for interviews",
        focus_points=["market size", "buyer type"],
    )

    engine = get_engine(settings.resolved_database_url)
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM reports WHERE job_id = :job_id"), {"job_id": job_id})

    missing_report_response = client.get(f"/api/jobs/{job_id}/report")
    assert missing_report_response.status_code == 404


def test_report_retrieval_normalizes_legacy_citation_map_entries(client, settings):
    job_id = _create_completed_job(
        client,
        topic="Legacy citation map",
        goal="Verify old citation payloads still serialize through the report API",
        focus_points=["backward compatibility", "traceability"],
    )

    legacy_citation_map = [
        {
            "section": "Executive summary",
            "source_ids": ["legacy-source-1"],
            "source_urls": ["https://legacy.example.com/summary"],
            "source_titles": ["Legacy summary source"],
        }
    ]

    engine = get_engine(settings.resolved_database_url)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE reports SET citation_map = :citation_map WHERE job_id = :job_id"),
            {"job_id": job_id, "citation_map": json.dumps(legacy_citation_map)},
        )

    response = client.get(f"/api/jobs/{job_id}/report")

    assert response.status_code == 200
    body = response.json()
    citation_map = _extract_citation_map(body)
    assert len(citation_map) == 1
    assert citation_map[0]["section"] == "Executive summary"
    assert citation_map[0]["evidence_items"] == [
        {
            "label": "S1",
            "source_id": "legacy-source-1",
            "source_title": "Legacy summary source",
            "source_url": "https://legacy.example.com/summary",
            "source_domain": None,
            "search_query": None,
            "snippet": None,
        }
    ]


def test_report_markdown_download_returns_attachment_headers_and_markdown(client):
    job_id = _create_completed_job(
        client,
        topic="Markdown export",
        goal="Verify the downloadable markdown contract",
        focus_points=["export", "attachments"],
    )

    response = client.get(f"/api/jobs/{job_id}/report.md")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["content-disposition"].endswith('.md"')
    assert response.text.strip()
    assert response.text.startswith("# ")
    assert "Markdown export" in response.text


def test_markdown_export_downloads_report_with_attachment_headers(client):
    job_id = _create_completed_job(
        client,
        topic="Cloud security",
        goal="Prepare a concise security market snapshot",
        focus_points=["market drivers", "competition"],
    )

    response = client.get(f"/api/jobs/{job_id}/report.md")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert "attachment;" in response.headers["content-disposition"]
    assert response.headers["content-disposition"].endswith('.md"')
    assert response.text.startswith("# ")
    assert "## Sources" in response.text


def test_markdown_export_returns_404_for_missing_job_or_missing_report(client, settings):
    missing_job_response = client.get("/api/jobs/does-not-exist/report.md")
    assert missing_job_response.status_code == 404

    job_id = _create_completed_job(
        client,
        topic="Healthcare AI",
        goal="Prepare a focused market snapshot for interviews",
        focus_points=["market size", "buyer type"],
    )

    engine = get_engine(settings.resolved_database_url)
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM reports WHERE job_id = :job_id"), {"job_id": job_id})

    missing_report_response = client.get(f"/api/jobs/{job_id}/report.md")
    assert missing_report_response.status_code == 404
