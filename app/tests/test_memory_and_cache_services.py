from __future__ import annotations

from dataclasses import dataclass

import pytest
from redis.exceptions import RedisError

import app.services.status_cache_service as status_cache_service_module
from app.models.source import Source, SourceStatus
from app.services.evidence_memory_service import EvidenceMemoryService
from app.services.status_cache_service import StatusCacheService


@dataclass
class JobStub:
    id: str


def test_status_cache_service_round_trips_payload_with_fake_redis(monkeypatch: pytest.MonkeyPatch, settings):
    store: dict[str, Any] = {}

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
            store[key].append(value)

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

    service = StatusCacheService(settings)
    payload = {"job_id": "job-1", "status": "running", "progress_percent": 34}
    service.store("job-1", payload)

    assert service.load("job-1") == payload

    service.clear("job-1")
    assert service.load("job-1") is None

    service.append_event("job-1", event_name="job_status", payload=payload)
    events = service.read_events("job-1")
    assert len(events) == 1
    assert events[0]["event"] == "job_status"
    assert events[0]["payload"] == payload

    assert service.acquire_run_lock("job-1", "owner-a") is True
    assert service.acquire_run_lock("job-1", "owner-b") is False
    service.release_run_lock("job-1", "owner-a")
    assert service.acquire_run_lock("job-1", "owner-b") is True


def test_status_cache_service_gracefully_handles_unavailable_redis(monkeypatch: pytest.MonkeyPatch, settings):
    class BrokenRedis:
        @classmethod
        def from_url(cls, url: str, decode_responses: bool = True):  # noqa: ARG003
            raise RedisError("redis unavailable")

    monkeypatch.setattr(status_cache_service_module.redis, "Redis", BrokenRedis)

    service = StatusCacheService(settings)
    service.store("job-1", {"status": "running"})
    assert service.load("job-1") is None
    assert service.read_events("job-1") == []
    assert service.acquire_run_lock("job-1", "owner") is True


def test_evidence_memory_service_indexes_and_retrieves_section_packets(settings):
    service = EvidenceMemoryService(settings)
    job = JobStub(id="memory-job-1")
    sources = [
        Source(
            id="source-1",
            job_id=job.id,
            query="ai market overview",
            title="AI market overview",
            url="https://example.com/ai-overview",
            domain="example.com",
            snippet="AI market size is growing quickly.",
            cleaned_text="AI market size is growing quickly across enterprise automation and workflow tooling.",
            status=SourceStatus.RANKED.value,
            rank=1,
            relevance_score=0.9,
        ),
        Source(
            id="source-2",
            job_id=job.id,
            query="ai competition",
            title="AI competition analysis",
            url="https://example.org/ai-competition",
            domain="example.org",
            snippet="Competition is intensifying among workflow vendors.",
            cleaned_text="Competition is intensifying among workflow vendors, copilots, and agent tooling providers.",
            status=SourceStatus.RANKED.value,
            rank=2,
            relevance_score=0.8,
        ),
    ]

    summary = service.index_sources(job, sources)
    assert summary["backend"] in {"chroma", "disabled"}
    if summary["backend"] == "disabled":
        pytest.skip(f"ChromaDB unavailable in this environment: {summary['error']}")

    packets = service.retrieve_section_packets(
        job_id=job.id,
        sections=["Market definition and scope", "Competitive landscape"],
        source_ids=[source.id for source in sources],
        topic="AI workflow research",
        focus_points=["market size", "competition"],
    )

    assert packets["Market definition and scope"]
    assert packets["Competitive landscape"]
    assert packets["Market definition and scope"][0]["source_id"] in {"source-1", "source-2"}
