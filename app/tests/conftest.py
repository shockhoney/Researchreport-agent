from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.services.page_fetch_service import PageFetchResult
from app.services.tavily_service import TavilySearchHit


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    db_path = tmp_path / "test.db"
    db_url = f"sqlite+pysqlite:///{db_path.resolve().as_posix()}"
    data_dir = tmp_path / "data"
    export_dir = data_dir / "exports"
    upload_dir = data_dir / "uploads"
    chroma_dir = data_dir / "chroma"
    data_dir.mkdir(parents=True, exist_ok=True)
    export_dir.mkdir(parents=True, exist_ok=True)
    upload_dir.mkdir(parents=True, exist_ok=True)
    chroma_dir.mkdir(parents=True, exist_ok=True)

    return Settings(
        app_name="Research Worker Test",
        debug=True,
        database_url=db_url,
        data_dir=data_dir,
        export_dir=export_dir,
        upload_dir=upload_dir,
        chroma_persist_dir=chroma_dir,
        llm_base_url="",
        llm_api_key="",
        llm_model_name="",
        tavily_api_key="tvly-test-key",
        workflow_run_mode="background",
    )


@pytest.fixture(autouse=True)
def fake_research_services(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.page_fetch_service import PageFetchService
    from app.services.tavily_service import TavilySearchService

    def fake_search_queries(self, queries: list[str], max_results_per_query: int = 3):  # noqa: ANN001
        hits: list[TavilySearchHit] = []
        for rank, query in enumerate(queries[: max_results_per_query], start=1):
            hits.append(
                TavilySearchHit(
                    query=query,
                    rank=rank,
                    title=f"Source {rank} for {query}",
                    url=f"https://example{rank}.com/{rank}",
                    domain=f"example{rank}.com",
                    snippet=f"Snippet for {query}",
                    score=0.95 - (rank * 0.1),
                )
            )
        return hits

    def fake_fetch(self, url: str):  # noqa: ANN001
        readable_text = f"Readable content extracted from {url}. " * 25
        return PageFetchResult(
            url=url,
            title=f"Fetched {url}",
            cleaned_text=readable_text,
            http_status=200,
            error_message=None,
        )

    monkeypatch.setattr(TavilySearchService, "search_queries", fake_search_queries)
    monkeypatch.setattr(PageFetchService, "fetch", fake_fetch)


@pytest.fixture()
def create_app_factory():
    from app.main import create_app

    return create_app


@pytest.fixture()
def app(settings: Settings, create_app_factory):
    return create_app_factory(settings=settings)


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/auth/register",
            json={
                "email": "test@example.com",
                "password": "test-password",
                "display_name": "Test User",
            },
        )
        assert response.status_code in {201, 409}
        if response.status_code == 409:
            login_response = test_client.post(
                "/api/auth/login",
                json={"email": "test@example.com", "password": "test-password"},
            )
            assert login_response.status_code == 200
        yield test_client
