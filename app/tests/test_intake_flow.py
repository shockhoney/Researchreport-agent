from __future__ import annotations

import time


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


def test_create_job_api_returns_initial_running_state(client):
    response = client.post(
        "/api/jobs",
        json={
            "topic": "AI for HR",
            "goal": "Research the market landscape",
            "focus_points": ["market size", "key players", "risks"],
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["job_id"]
    assert body["status"] == "running"
    assert body["current_stage"] == "intake_normalize"
    assert body["progress_percent"] == 8
    assert body["output_language"] == "zh"
    assert body["api_url"].endswith(f"/api/jobs/{body['job_id']}")
    assert body["status_url"].endswith(f"/api/jobs/{body['job_id']}/status")
    assert body["frontend_path"] == f"/jobs/{body['job_id']}"


def test_get_job_api_returns_agent_oriented_summary(client):
    create_response = client.post(
        "/api/jobs",
        json={
            "topic": "Fintech payments",
            "goal": "Prepare for interviews with a market snapshot",
            "focus_points": ["market size", "competition", "regulation"],
        },
    )
    job_id = create_response.json()["job_id"]
    wait_for_terminal_status(client, job_id)

    response = client.get(f"/api/jobs/{job_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == job_id
    assert body["topic"] == "Fintech payments"
    assert body["goal"] == "Prepare for interviews with a market snapshot"
    assert body["focus_points"] == ["market size", "competition", "regulation"]
    assert body["query_plan"]
    assert body["source_count"] >= 1
    assert body["fetched_source_count"] >= 1
    assert body["failed_source_count"] == 0
    assert len(body["sources"]) >= 1
    assert body["active_role"] == "reviewer"
    assert body["output_language"] == "zh"
    assert body["active_role_label"] == "审核 Agent"
    assert body["plan_version"] == 1
    assert body["review_iteration"] == 1
    assert body["decision_summary"]
    assert body["pending_action"]
    assert body["last_review_outcome"] == "approved"
    assert body["report"] is not None
    assert body["report"]["status"] == "ready"
    assert body["report"]["review_summary"]
    assert body["report"]["report_quality_status"] == "approved"
    assert body["api_url"].endswith(f"/api/jobs/{job_id}")
    assert body["status_url"].endswith(f"/api/jobs/{job_id}/status")
    assert body["frontend_path"] == f"/jobs/{job_id}"


def test_job_status_endpoint_returns_completed_finalize_report_state(client):
    create_response = client.post(
        "/api/jobs",
        json={
            "topic": "Healthcare AI",
            "goal": "Prepare a focused market snapshot for interviews",
            "focus_points": ["market size", "buyer type"],
        },
    )
    job_id = create_response.json()["job_id"]

    body = wait_for_terminal_status(client, job_id)

    assert body["job_id"] == job_id
    assert body["status"] == "succeeded"
    assert body["current_stage"] == "finalize_report"
    assert body["current_stage_order"] == body["total_stages"]
    assert body["current_stage_label"]
    assert body["current_stage_description"]
    assert body["progress_percent"] == 100
    assert [step["key"] for step in body["steps"]] == [
        "intake_normalize",
        "plan_research",
        "run_research",
        "build_evidence_set",
        "draft_sections",
        "review_and_audit",
        "replan_if_needed",
        "finalize_report",
    ]
    step_state = {step["key"]: step["state"] for step in body["steps"]}
    assert step_state["intake_normalize"] == "completed"
    assert step_state["plan_research"] == "completed"
    assert step_state["run_research"] == "completed"
    assert step_state["build_evidence_set"] == "completed"
    assert step_state["draft_sections"] == "completed"
    assert step_state["review_and_audit"] == "completed"
    assert step_state["replan_if_needed"] == "pending"
    assert step_state["finalize_report"] == "completed"
    assert body["active_role"] == "reviewer"
    assert body["output_language"] == "zh"
    assert body["current_stage_label"] == "定稿报告"
    assert body["steps"][0]["label"] == "规范化调研输入"
    assert body["active_role_label"] == "审核 Agent"
    assert body["plan_version"] == 1
    assert body["review_iteration"] == 1
    assert body["last_review_outcome"] == "approved"
    assert body["decision_summary"]
    assert body["pending_action"]
    assert body["queries"]
    assert body["source_count"] >= 1
    assert body["fetched_source_count"] >= 1
    assert body["failed_source_count"] == 0
    assert len(body["sources"]) >= 1
    assert body["report"] is not None
    assert body["report"]["status"] == "ready"
    assert body["report"]["report_quality_status"] == "approved"


def test_create_job_can_select_english_output_language(client):
    response = client.post(
        "/api/jobs",
        json={
            "topic": "AI workflow automation",
            "goal": "Prepare an English market snapshot for leadership",
            "focus_points": ["adoption", "vendors"],
            "output_language": "en",
        },
    )

    assert response.status_code == 201
    job_id = response.json()["job_id"]
    assert response.json()["output_language"] == "en"

    body = wait_for_terminal_status(client, job_id)

    assert body["output_language"] == "en"
    assert body["current_stage_label"] == "Finalize the report"
    assert body["steps"][0]["label"] == "Normalize the research intake"
    assert body["active_role_label"] == "Reviewer Agent"
