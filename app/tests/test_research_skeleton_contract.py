from __future__ import annotations

import json
import time

import pytest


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


def _parse_sse_events(lines: list[str]) -> list[tuple[str, str]]:
    events: list[tuple[str, str]] = []
    current_event = "message"
    data_lines: list[str] = []

    for line in lines:
        if not line:
            if data_lines:
                events.append((current_event, "\n".join(data_lines)))
            current_event = "message"
            data_lines = []
            continue

        if line.startswith("event:"):
            current_event = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            data_lines.append(line.split(":", 1)[1].lstrip())

    if data_lines:
        events.append((current_event, "\n".join(data_lines)))

    return events


def test_status_contract_exposes_agent_roles_review_context_and_trace(client):
    create_response = client.post(
        "/api/jobs",
        json={
            "topic": "AI market research",
            "goal": "Build a research-ready market snapshot for the team",
            "focus_points": ["market size", "competitors", "risks"],
        },
    )
    job_id = create_response.json()["job_id"]

    body = wait_for_terminal_status(client, job_id)

    assert body["job_id"] == job_id
    assert body["status"] == "succeeded"
    assert body["current_stage"] == "finalize_report"
    assert body["current_stage_order"] == 8
    assert body["total_stages"] == 8
    assert body["current_stage_label"]
    assert body["current_stage_description"]
    assert body["progress_percent"] == 100
    assert body["output_language"] == "zh"
    assert body["active_role"] == "reviewer"
    assert body["active_role_label"] == "审核 Agent"
    assert body["plan_version"] == 1
    assert body["review_iteration"] == 1
    assert body["decision_summary"]
    assert body["pending_action"]
    assert body["last_review_outcome"] == "approved"
    assert body["queries"]
    assert body["source_count"] >= 1
    assert body["fetched_source_count"] >= 1
    assert body["failed_source_count"] == 0
    assert body["sources"]
    assert body["sources"][0]["url"].startswith("https://")
    assert body["report"] is not None
    assert body["report"]["outline_sections"]
    assert body["report"]["status"] == "ready"
    assert body["report"]["review_summary"]
    assert body["report"]["report_quality_status"] == "approved"

    trace_response = client.get(f"/api/jobs/{job_id}/trace")
    assert trace_response.status_code == 200
    trace_body = trace_response.json()
    assert len(trace_body) >= 6
    assert {item["role"] for item in trace_body} >= {"planner", "researcher", "writer", "reviewer"}
    assert any(item["stage"] == "plan_research" for item in trace_body)
    assert any(item["stage"] == "review_and_audit" for item in trace_body)
    build_evidence_trace = next(item for item in trace_body if item["stage"] == "build_evidence_set")
    draft_trace = next(item for item in trace_body if item["stage"] == "draft_sections")
    assert "indexed_chunks" in (build_evidence_trace.get("metadata") or {})
    assert "retrieved_packets" in (draft_trace.get("metadata") or {})
    evidence_trace = next(item for item in trace_body if item["stage"] == "build_evidence_set")
    draft_trace = next(item for item in trace_body if item["stage"] == "draft_sections")
    assert evidence_trace["metadata"]["memory_backend"] in {"chroma", "disabled"}
    assert evidence_trace["metadata"]["indexed_chunks"] >= 1
    assert draft_trace["metadata"]["retrieved_packets"] >= 1


def test_job_status_endpoint_reports_failed_stage_when_search_errors(
    client,
    monkeypatch: pytest.MonkeyPatch,
):
    from app.services.tavily_service import TavilySearchService

    def fail_search(self, queries: list[str], max_results_per_query: int = 3):  # noqa: ANN001
        raise RuntimeError("search backend unavailable")

    monkeypatch.setattr(TavilySearchService, "search_queries", fail_search)

    create_response = client.post(
        "/api/jobs",
        json={
            "topic": "Resilient search testing",
            "goal": "Exercise the workflow failure contract",
            "focus_points": ["retries", "errors"],
        },
    )
    job_id = create_response.json()["job_id"]

    body = wait_for_terminal_status(client, job_id)

    assert body["job_id"] == job_id
    assert body["status"] == "failed"
    assert body["current_stage"] == "run_research"
    assert body["active_role"] == "researcher"
    assert body["error_message"] == "search backend unavailable"
    assert body["source_count"] == 0
    assert body["sources"] == []
    assert body["report"] is None
    assert any(step["key"] == "run_research" and step["state"] == "failed" for step in body["steps"])


def test_job_status_endpoint_surfaces_provider_context_when_drafting_fails(
    client,
    monkeypatch: pytest.MonkeyPatch,
):
    import app.services.workflow_service as workflow_service_module
    from app.providers.base import LLMProviderConfig, LLMProviderRequestError
    from app.providers.openai_compatible import OpenAICompatibleChatProvider

    monkeypatch.setattr(
        workflow_service_module,
        "build_provider_config",
        lambda settings: LLMProviderConfig(
            provider="bailian",
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            api_key="test-key",
            model_name="qwen-plus",
        ),
    )

    def fail_generate_markdown(self, *, system_prompt: str, user_prompt: str):  # noqa: ANN001
        raise LLMProviderRequestError(
            "LLM provider request failed with status 401: invalid_api_key - Invalid API key provided."
        )

    monkeypatch.setattr(OpenAICompatibleChatProvider, "generate_markdown", fail_generate_markdown)

    create_response = client.post(
        "/api/jobs",
        json={
            "topic": "Provider failure testing",
            "goal": "Exercise provider-aware drafting failure messaging",
            "focus_points": ["provider config", "llm drafting"],
        },
    )
    job_id = create_response.json()["job_id"]

    body = wait_for_terminal_status(client, job_id)

    assert body["job_id"] == job_id
    assert body["status"] == "failed"
    assert body["current_stage"] == "draft_sections"
    assert body["active_role"] == "writer"
    assert 'provider "bailian"' in body["error_message"]
    assert '模型 "qwen-plus"' in body["error_message"]
    assert "invalid_api_key" in body["error_message"]
    assert "请检查 RAG_APP_LLM_API_KEY。" in body["error_message"]
    assert body["report"] is not None
    assert body["report"]["status"] == "outline_ready"
    assert any(step["key"] == "draft_sections" and step["state"] == "failed" for step in body["steps"])


def test_failed_job_can_resume_from_failed_stage_without_restarting_plan(
    client,
    monkeypatch: pytest.MonkeyPatch,
):
    import app.services.workflow_service as workflow_service_module
    from app.providers.base import LLMProviderConfig, LLMProviderRequestError
    from app.providers.openai_compatible import OpenAICompatibleChatProvider

    monkeypatch.setattr(
        workflow_service_module,
        "build_provider_config",
        lambda settings: LLMProviderConfig(
            provider="bailian",
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            api_key="test-key",
            model_name="qwen-plus",
        ),
    )

    calls = {"count": 0}

    def flaky_generate_markdown(self, *, system_prompt: str, user_prompt: str):  # noqa: ANN001
        calls["count"] += 1
        if calls["count"] == 1:
            raise LLMProviderRequestError("LLM provider request timed out after 90s: read timed out")
        return (
            "# Resume recovery report\n\n"
            "## Executive summary\n\n"
            "The resumed writer step completed from saved evidence.\n\n"
            "## Sources\n\n"
            "- [S1] Reused source"
        )

    monkeypatch.setattr(OpenAICompatibleChatProvider, "generate_markdown", flaky_generate_markdown)

    create_response = client.post(
        "/api/jobs",
        json={
            "topic": "Resume failed drafting",
            "goal": "Verify a failed drafting run can continue from the failed stage",
            "focus_points": ["resume", "drafting"],
            "output_language": "en",
        },
    )
    assert create_response.status_code == 201
    job_id = create_response.json()["job_id"]

    failed_body = wait_for_terminal_status(client, job_id)

    assert failed_body["status"] == "failed"
    assert failed_body["current_stage"] == "draft_sections"
    assert failed_body["plan_version"] == 1

    resume_response = client.post(f"/api/jobs/{job_id}/resume")

    assert resume_response.status_code == 202
    assert resume_response.json()["status"] in {"running", "succeeded", "completed_with_warnings"}

    resumed_body = wait_for_terminal_status(client, job_id, timeout_seconds=8.0)

    assert resumed_body["status"] in {"succeeded", "completed_with_warnings"}
    assert resumed_body["current_stage"] == "finalize_report"
    assert resumed_body["plan_version"] == 1
    assert calls["count"] == 2

    report_response = client.get(f"/api/jobs/{job_id}/report")
    assert report_response.status_code == 200
    assert "resumed writer step completed" in report_response.json()["markdown_content"].lower()


def test_completed_job_resume_returns_conflict(client):
    create_response = client.post(
        "/api/jobs",
        json={
            "topic": "Resume completed guard",
            "goal": "Verify completed jobs are not launched again",
            "focus_points": ["resume guard", "completion"],
            "output_language": "en",
        },
    )
    assert create_response.status_code == 201
    job_id = create_response.json()["job_id"]
    terminal_body = wait_for_terminal_status(client, job_id)
    assert terminal_body["status"] in {"succeeded", "completed_with_warnings"}

    response = client.post(f"/api/jobs/{job_id}/resume")

    assert response.status_code == 409


def test_job_events_endpoint_streams_status_payload(client):
    create_response = client.post(
        "/api/jobs",
        json={
            "topic": "Streaming contract",
            "goal": "Verify the SSE status stream contract",
            "focus_points": ["status updates", "frontend fallback"],
        },
    )
    job_id = create_response.json()["job_id"]
    wait_for_terminal_status(client, job_id)

    with client.stream("GET", f"/api/jobs/{job_id}/events") as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        lines = list(response.iter_lines())

    events = _parse_sse_events(lines)
    assert events
    event_name, data = events[-1]
    assert event_name == "job_status"

    payload = json.loads(data)
    assert payload["job_id"] == job_id
    assert payload["status"] == "succeeded"
    assert payload["current_stage"] == "finalize_report"
    assert payload["active_role"] == "reviewer"
    assert payload["decision_summary"]


def test_job_events_endpoint_prefers_buffered_redis_events_when_available(
    client,
    monkeypatch: pytest.MonkeyPatch,
):
    import app.routes.api_jobs as api_jobs_module
    import app.services.status_cache_service as status_cache_service_module

    store: dict[str, object] = {}

    class FakeRedis:
        @classmethod
        def from_url(cls, url: str, decode_responses: bool = True):  # noqa: ARG003
            return cls()

        def ping(self):
            return True

        def get(self, key: str):
            return store.get(key)

        def set(self, key: str, value: str, ex: int | None = None, nx: bool = False):  # noqa: ARG002
            if nx and key in store:
                return False
            store[key] = value
            return True

        def delete(self, key: str):
            store.pop(key, None)

        def rpush(self, key: str, value: str):
            store.setdefault(key, [])
            casted = store[key]
            assert isinstance(casted, list)
            casted.append(value)

        def ltrim(self, key: str, start: int, end: int):
            items = list(store.get(key, []))
            if not items:
                return
            normalized_start = len(items) + start if start < 0 else start
            normalized_end = len(items) + end if end < 0 else end
            store[key] = items[normalized_start : normalized_end + 1]

        def expire(self, key: str, ttl: int):  # noqa: ARG002
            return True

        def lrange(self, key: str, start: int, end: int):
            items = list(store.get(key, []))
            normalized_end = len(items) - 1 if end == -1 else end
            return items[start : normalized_end + 1]

    monkeypatch.setattr(status_cache_service_module.redis, "Redis", FakeRedis)

    create_response = client.post(
        "/api/jobs",
        json={
            "topic": "Buffered SSE contract",
            "goal": "Verify the SSE endpoint can stream buffered Redis events",
            "focus_points": ["event buffer", "redis"],
        },
    )
    job_id = create_response.json()["job_id"]
    wait_for_terminal_status(client, job_id)

    original = api_jobs_module.build_job_status_response
    call_count = {"count": 0}

    def wrapped_build_job_status_response(*args, **kwargs):  # noqa: ANN002, ANN003
        call_count["count"] += 1
        if call_count["count"] > 1:
            raise AssertionError("Buffered SSE path should not need a second status rebuild.")
        return original(*args, **kwargs)

    monkeypatch.setattr(api_jobs_module, "build_job_status_response", wrapped_build_job_status_response)

    with client.stream("GET", f"/api/jobs/{job_id}/events") as response:
        assert response.status_code == 200
        lines = list(response.iter_lines())

    events = _parse_sse_events(lines)
    assert events
    event_name, data = events[-1]
    assert event_name == "job_status"
    payload = json.loads(data)
    assert payload["job_id"] == job_id
    assert payload["status"] == "succeeded"


def test_reviewer_can_trigger_bounded_replan_loop(client, monkeypatch: pytest.MonkeyPatch):
    from app.services.tavily_service import TavilySearchHit, TavilySearchService

    def minimal_search(self, queries: list[str], max_results_per_query: int = 3):  # noqa: ANN001
        active_query = queries[0] if queries else "fallback query"
        return [
            TavilySearchHit(
                query=active_query,
                rank=1,
                title=f"Single source for {active_query}",
                url="https://single-source.example.com/only",
                domain="single-source.example.com",
                snippet=f"Only one snippet for {active_query}",
                score=0.95,
            )
        ]

    monkeypatch.setattr(TavilySearchService, "search_queries", minimal_search)

    create_response = client.post(
        "/api/jobs",
        json={
            "topic": "Thin evidence coverage",
            "goal": "Force the reviewer to request additional evidence passes",
            "focus_points": ["coverage", "diversity"],
        },
    )
    job_id = create_response.json()["job_id"]

    body = wait_for_terminal_status(client, job_id, timeout_seconds=8.0)

    assert body["job_id"] == job_id
    assert body["status"] == "completed_with_warnings"
    assert body["current_stage"] == "finalize_report"
    assert body["plan_version"] == 3
    assert body["review_iteration"] == 3
    assert body["last_review_outcome"] == "approved_with_warnings"
    assert body["report"]["report_quality_status"] == "warning"
    assert body["report"]["coverage_gaps"]
    step_state = {step["key"]: step["state"] for step in body["steps"]}
    assert step_state["replan_if_needed"] == "completed"

    trace_response = client.get(f"/api/jobs/{job_id}/trace")
    assert trace_response.status_code == 200
    trace_body = trace_response.json()
    assert sum(1 for item in trace_body if item["stage"] == "replan_if_needed") == 2
