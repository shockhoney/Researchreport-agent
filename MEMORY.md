# MEMORY.md

## Active Phase & Goal
- **Phase:** Phase 1 - MVP Foundation and Core Research Loop
- **Goal:** Keep the React + FastAPI MVP moving toward a source-grounded end-to-end demo. The current slice now covers a graph-controlled multi-role agent runtime, intake through report retrieval, Markdown export, live status streaming, richer evidence-item traceability, explicit trace output, Chroma-backed evidence memory, Redis-backed status snapshot caching with graceful fallback, clearer provider failure surfacing, a server-backed recent job history list, user-triggered history deletion for completed jobs, and report-to-PPT export backed by `python-pptx`.
- **Target date:** 2026-04-15

## Current State
- The workspace is standardized for `VS Code + Codex` only.
- Backend is API-first and exposes:
  - `GET /api/jobs`
  - `POST /api/jobs`
  - `GET /api/jobs/{job_id}`
  - `GET /api/jobs/{job_id}/status`
  - `GET /api/jobs/{job_id}/events`
  - `GET /api/jobs/{job_id}/trace`
  - `GET /api/jobs/{job_id}/report`
  - `GET /api/jobs/{job_id}/report.md`
  - `POST /api/jobs/{job_id}/presentation`
  - `GET /api/jobs/{job_id}/presentation.pptx`
- Job creation boots a real workflow and runs it in:
  - `background` mode by default
  - `inline` mode for deterministic local debugging
- Implemented workflow stages:
  - `intake_normalize`
  - `plan_research`
  - `run_research`
  - `build_evidence_set`
  - `draft_sections`
  - `review_and_audit`
  - `replan_if_needed`
  - `finalize_report`
- Workflow orchestration is now graph-controlled and role-separated:
  - `PlannerAgent`
  - `ResearcherAgent`
  - `WriterAgent`
  - `ReviewerAgent`
- The reviewer can trigger a bounded `review -> replan -> re-research` loop and terminates in `succeeded` or `completed_with_warnings`.
- ChromaDB now has its first active responsibility:
  - index approved evidence chunks per job
  - retrieve section-level evidence packets for WriterAgent
- Redis now has its first active responsibility:
  - cache job status snapshots opportunistically
  - fall back silently to SQLite-backed status rebuilding when Redis is unavailable
- SQLite persistence is live for:
  - `Job`
  - `Source`
  - `Report`
- Search planning, Tavily adapter, page fetch/cleaning, source review, Chroma-backed evidence memory, report drafting, citation mapping, trace retrieval, Redis-backed status caching, and report retrieval are all wired.
- SQLite-backed job history retrieval is now wired through `GET /api/jobs`, returning recent jobs newest-first for the frontend home screen.
- Completed jobs in the history list can now be removed through `DELETE /api/jobs/{job_id}`, which deletes the persisted job and clears the matching browser cache entry.
- PPT export is now wired through `POST /api/jobs/{job_id}/presentation`, which combines the stored report plus a user-supplied prompt into a slide-deck spec and renders a downloadable `.pptx` into `data/exports/`.
- PPT generation uses a provider-backed JSON slide spec when an LLM is configured and falls back deterministically to a source-grounded deck when no provider is available or the provider response is invalid.
- Frontend job detail view now renders:
  - workflow stage and progress
  - active role, plan version, review iteration, and decision summary
  - query plan
  - source counts and top sources
  - compact agent trace
  - report summary
  - full markdown report when available
  - section-to-evidence-item citation traceability with snippets
  - actionable provider drafting errors with remediation hints
  - direct Markdown download
  - prompt-driven PPT export with one-click deck generation and download
  - SSE-first live status updates with polling fallback
- Frontend home view now renders:
  - a recent job history panel sourced from the backend first
  - fallback history merged from local browser cache when the server list is unavailable or incomplete
  - one-click reopen for prior jobs
  - one-click deletion for completed history items, with running jobs protected from deletion until they finish

## Verification Status
- `D:\applications\miniconda\envs\agent\python.exe -m pytest app\tests -q` -> `29 passed`
- `npm run build` in `frontend/` -> passed

## Locked Decisions
- Frontend: React + TypeScript + Tailwind CSS
- Backend: FastAPI + Python
- Workflow target: LangChain / LangGraph + DeepAgent
- Persistence: SQLite as the source of truth, with Redis and ChromaDB now holding scoped runtime responsibilities
- Search path: Tavily + page fetch / clean pipeline
- Progress transport strategy: SSE first, polling fallback preserved
- LLM provider config remains user-supplied through env vars, with Alibaba Bailian now treated as the default provider path
- If no LLM provider is configured, the app should still produce a deterministic fallback markdown report
- ChromaDB is active but currently uses lexical section-ranking over persisted chunks rather than a heavier embedding pipeline
- Redis caching is best-effort and must never become the source of truth over SQLite

## Open Questions
- When real Tavily credentials are provided, do we keep the current background-thread execution model or move immediately to Redis-backed job execution?
- Is the current section-to-evidence-item `citation_map` enough for the MVP, or do we need paragraph-level traceability before export hardening?
- Should exports also be persisted into `data/exports/`, or is the download endpoint enough for the MVP demo?
- When provider-specific behavior diverges from the OpenAI-compatible path, do we need a dedicated Bailian adapter next?
- Should Redis next own queueing / resume control, or stay limited to cache and SSE fan-out for the MVP?
- Should ChromaDB next move from lexical packet ranking to a true embedding-based retrieval policy?

## Near-Term Next Steps
1. Decide whether Redis should expand from status caching into queueing, resume control, or SSE fan-out.
2. Decide whether ChromaDB should expand from chunk persistence plus lexical retrieval into full embedding retrieval or semantic dedup.
3. Decide whether exports should also be persisted into `data/exports/` in addition to the download endpoint.
4. Decide whether citation traceability should stop at section-level evidence items for MVP, or go one level deeper.
5. Decide whether the new server-backed history list should remain global for the MVP or be the first step toward user-scoped job ownership.

## Risks To Watch
- Search quality can still collapse if Tavily results are thin or repetitive.
- The current background-thread executor is acceptable for local MVP use, but it is not a durable production job system.
- The new history list is server-backed, but it is still global because the MVP does not yet include auth or user-scoped ownership.
- PPT export is now persisted to `data/exports/`, but the slide layout is intentionally template-light and text-first for MVP reliability.
- The current citation map is evidence-item aware and deterministic, but it is still section-level rather than paragraph-level for strict audit workflows.
- Provider-backed drafting currently assumes an OpenAI-compatible chat-completions API shape, with Alibaba Bailian configured as the default endpoint family.
- Chroma-backed retrieval currently uses lightweight lexical ranking over stored chunks, so recall quality may still be shallow on harder topics.
- Redis caching is optional and best-effort; if it becomes stale or unavailable, the system correctly falls back, but this is not yet a durable execution substrate.
- Provider failures are clearer now, but they still land as terminal job errors instead of structured retryable states.

## Update Rule
- Update this file after each meaningful milestone or scope change.
- If the repository shifts phase, architecture, or execution mode, update this file first and then update `AGENTS.md`.
