from __future__ import annotations

import time

import pytest
from sqlalchemy import text

from app.db import get_engine
from app.tests.test_intake_flow import wait_for_terminal_status


def test_list_jobs_returns_empty_history_when_no_jobs_exist(client):
    response = client.get("/api/jobs")

    assert response.status_code == 200
    assert response.json() == []


def test_list_jobs_returns_recent_jobs_newest_first(client):
    first_response = client.post(
        "/api/jobs",
        json={
            "topic": "First research topic",
            "goal": "Research the first topic for the history list",
            "focus_points": ["market size", "buyers"],
        },
    )
    assert first_response.status_code == 201
    first_job_id = first_response.json()["job_id"]

    time.sleep(1.1)

    second_response = client.post(
        "/api/jobs",
        json={
            "topic": "Second research topic",
            "goal": "Research the second topic for the history list",
            "focus_points": ["competition", "risks"],
        },
    )
    assert second_response.status_code == 201
    second_job_id = second_response.json()["job_id"]

    response = client.get("/api/jobs")

    assert response.status_code == 200
    body = response.json()
    assert len(body) >= 2

    newest_job = body[0]
    older_job = body[1]

    assert newest_job["id"] == second_job_id
    assert older_job["id"] == first_job_id
    assert newest_job["topic"] == "Second research topic"
    assert newest_job["goal"] == "Research the second topic for the history list"
    assert newest_job["focus_points"] == ["competition", "risks"]
    assert newest_job["status"] in {"queued", "running", "succeeded", "completed_with_warnings", "failed"}
    assert newest_job["current_stage"]
    assert isinstance(newest_job["progress_percent"], int)
    assert "created_at" in newest_job
    assert "updated_at" in newest_job
    assert "report_title" in newest_job
    assert "report_status" in newest_job


def test_delete_job_removes_history_and_related_records(client, settings):
    create_response = client.post(
        "/api/jobs",
        json={
            "topic": "Delete me",
            "goal": "Verify deleting a history record removes the persisted job data",
            "focus_points": ["history cleanup", "persistence"],
        },
    )
    assert create_response.status_code == 201
    job_id = create_response.json()["job_id"]
    wait_for_terminal_status(client, job_id)

    delete_response = client.delete(f"/api/jobs/{job_id}")
    assert delete_response.status_code == 204
    assert delete_response.text == ""

    history_response = client.get("/api/jobs")
    assert history_response.status_code == 200
    history_ids = {item["id"] for item in history_response.json()}
    assert job_id not in history_ids

    missing_job_response = client.get(f"/api/jobs/{job_id}")
    assert missing_job_response.status_code == 404

    engine = get_engine(settings.resolved_database_url)
    with engine.begin() as connection:
        job_count = connection.execute(text("SELECT COUNT(*) FROM jobs WHERE id = :job_id"), {"job_id": job_id}).scalar_one()
        source_count = connection.execute(
            text("SELECT COUNT(*) FROM sources WHERE job_id = :job_id"),
            {"job_id": job_id},
        ).scalar_one()
        report_count = connection.execute(
            text("SELECT COUNT(*) FROM reports WHERE job_id = :job_id"),
            {"job_id": job_id},
        ).scalar_one()

    assert job_count == 0
    assert source_count == 0
    assert report_count == 0


def test_delete_job_returns_404_for_missing_job(client):
    response = client.delete("/api/jobs/does-not-exist")

    assert response.status_code == 404


def test_delete_job_returns_409_for_running_job(client, monkeypatch: pytest.MonkeyPatch):
    from app.services.workflow_service import WorkflowService

    monkeypatch.setattr(WorkflowService, "launch_job", lambda self, job_id: None)

    create_response = client.post(
        "/api/jobs",
        json={
            "topic": "Running deletion guard",
            "goal": "Verify running jobs are protected from deletion while work is active",
            "focus_points": ["guards", "history"],
        },
    )
    assert create_response.status_code == 201
    job_id = create_response.json()["job_id"]

    response = client.delete(f"/api/jobs/{job_id}")

    assert response.status_code == 409
