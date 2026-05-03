# MEMORY.md

## Active Phase & Goal
- **Phase:** Phase 1 - MVP Foundation and Core Research Loop
- **Goal:** Keep the React + FastAPI MVP moving toward a source-grounded end-to-end demo. The current slice now covers a graph-controlled multi-role agent runtime, resumable workflow execution from interrupted stages, intake through report retrieval, Markdown and Word export, live status streaming, richer evidence-item traceability, explicit trace output, Chroma-backed evidence memory, Redis-backed status snapshot caching with graceful fallback, clearer provider failure surfacing, a server-backed recent job history list, user-triggered history deletion for completed jobs, market-research skill guided report drafting, uploaded template/format-requirement aware report writing and Word export, `pptx` skill guided report-to-PPT export backed by `python-pptx`, a full frontend visual redesign, global Chinese/English UI plus output-language selection, and first-pass account login with user-scoped jobs.
- **Target date:** 2026-04-15

## Current State
- The workspace is standardized for `VS Code + Codex` only.
- Backend is API-first and exposes:
  - `POST /api/auth/register`
  - `POST /api/auth/login`
  - `POST /api/auth/logout`
  - `GET /api/auth/me`
  - `GET /api/jobs`
  - `POST /api/jobs`
  - `GET /api/jobs/{job_id}`
  - `GET /api/jobs/{job_id}/status`
  - `GET /api/jobs/{job_id}/events`
  - `GET /api/jobs/{job_id}/trace`
  - `GET /api/jobs/{job_id}/report`
  - `GET /api/jobs/{job_id}/report.md`
  - `GET /api/jobs/{job_id}/report.docx`
  - `POST /api/jobs/{job_id}/report.docx`
  - `POST /api/jobs/{job_id}/presentation`
  - `GET /api/jobs/{job_id}/presentation.pptx`
- Job creation boots a real workflow and runs it in:
  - `background` mode by default
  - `inline` mode for deterministic local debugging
- User login is now available through database-backed accounts and HttpOnly cookie sessions. New jobs are written with `jobs.user_id`; job list/detail/status/trace/report/export/resume/delete routes require authentication and only expose jobs owned by the current user, while legacy unowned jobs remain visible for local compatibility.
- Interrupted or failed jobs can now be resumed through `POST /api/jobs/{job_id}/resume`; resume starts from the persisted `current_stage` instead of restarting from graph entry, reusing saved plan, sources, evidence, report outline/draft, review state, and trace payload.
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
  - `User`
  - `AuthSession`
  - `Job`
  - `Source`
  - `Report`
- Search planning, Tavily adapter, page fetch/cleaning, source review, Chroma-backed evidence memory, report drafting, citation mapping, trace retrieval, Redis-backed status caching, and report retrieval are all wired.
- Report generation now applies the local `market-research-reports` skill guidance: consulting-style outline structure, TAM/SAM/SOM, PESTLE, Porter's Five Forces, competitive landscape, customer segmentation, risk heatmap, recommendations, roadmap, source limitations, evidence-only synthesis, and explicit assumption/gap handling in both provider prompts and deterministic fallback reports.
- LLM provider requests now use configurable timeout/retry settings through `RAG_APP_LLM_REQUEST_TIMEOUT_SECONDS`, `RAG_APP_LLM_REQUEST_MAX_RETRIES`, and `RAG_APP_LLM_REQUEST_RETRY_BACKOFF_SECONDS`; the local default has been raised for long-form report drafting to avoid premature `read operation timed out` failures.
- SQLite-backed job history retrieval is now wired through `GET /api/jobs`, returning recent jobs newest-first for the frontend home screen.
- Completed jobs in the history list can now be removed through `DELETE /api/jobs/{job_id}`, which deletes the persisted job and clears the matching browser cache entry.
- PPT export is now wired through `POST /api/jobs/{job_id}/presentation`, which combines the stored report plus a user-supplied prompt into a slide-deck spec and renders a downloadable `.pptx` into `data/exports/`.
- PPT generation uses a provider-backed JSON slide spec when an LLM is configured and falls back deterministically to a source-grounded deck when no provider is available or the provider response is invalid.
- PPT generation now applies the local `pptx` skill guidance: varied slide layouts, no text-only slides, topic-specific color palettes, market-research framework slides, lead metrics, source coverage, and a visual element on every generated slide.
- PPT export now supports optional final-step `.pptx` template upload. If the template contains placeholders such as `{{presentation_title}}`, `{{presentation_subtitle}}`, `{{slides}}`, or `{{sources}}`, the generated deck fills them; otherwise the uploaded PPTX is used as the base theme/layout for a new deck.
- PPT export template handling now also works for ordinary `.pptx` templates without placeholders: existing template slides are retained as visible format pages, placeholder/sample text is cleared, generated report content is overlaid into those slides, and extra generated slides reuse the uploaded deck's dimensions/layout context.
- Word export is now available at `GET /api/jobs/{job_id}/report.docx`, generated with the Python standard library as a minimal openable `.docx` package containing the report body and citation/source appendix.
- Word export now also supports final-step user templates through `POST /api/jobs/{job_id}/report.docx`; the frontend lets users choose an optional `.docx`, `.md`, or `.txt` template only inside the report export module, not during job creation.
- Word export template handling now works for placeholder templates, style-only templates, and format-requirement documents. Placeholder templates fill `{{research_report}}`, `{{report_title}}`, `{{report_summary}}`, `{{sources}}`, etc.; ordinary `.docx` templates without placeholders are treated as style/format sources, with the generated report replacing the template body while retaining the package styles and section settings.
- Uploaded `.docx`, `.md`, and `.txt` templates are now parsed into template/format requirements. If a template is attached to a job before drafting, WriterAgent uses those requirements to shape the report outline and drafting prompt. If a template is uploaded only during final Word export, the backend first restructures the export-only markdown around the uploaded requirements, then renders the `.docx`. Template requirement text is treated as instruction-only context and is no longer emitted as a visible report section or Word appendix.
- Report bodies no longer append source/reference lists such as `## Sources`, `## References`, `引用来源`, or `参考文献`. Source visibility remains available through `citation_map` and the frontend citation/evidence tab, while Markdown preview/download and Word export keep the report body clean.
- Job creation now accepts `output_language` (`zh` or `en`) stored in `workflow_payload`; new workflow stage copy, role labels, trace summaries, fallback reports, provider prompts, and query planning terms follow the selected language.
- The frontend now has a global Chinese/English language switch in the top navigation. It localizes the app shell, launch console, form, history, mission-control panels, timeline labels, report tabs, export controls, and also drives the language sent for newly created jobs.
- Frontend job detail view now renders:
  - workflow stage and progress
  - active role, plan version, review iteration, and decision summary
  - query plan
  - source counts and top sources
  - compact agent trace
  - report summary
  - full markdown report when available
  - default in-page report preview before download actions
  - section-to-evidence-item citation traceability with snippets
  - actionable provider drafting errors with remediation hints
  - direct Markdown and Word document download, with optional Word template selection in the final export module
  - prompt-driven PPT export with optional PPTX template upload, one-click deck generation, and download
  - SSE-first live status updates with polling fallback
- Frontend home view now renders:
  - a recent job history panel sourced from the backend first
  - fallback history merged from local browser cache when the server list is unavailable or incomplete
  - one-click reopen for prior jobs
  - one-click resume for failed jobs, which reopens the mission-control view and reconnects live status streaming
  - one-click deletion for completed history items, with running jobs protected from deletion until they finish
- Frontend visual design has been fully replaced with:
  - a dark research launchpad home screen with canvas signal-field animation
  - a mission-control job detail layout for progress, role state, trace, sources, and report status
  - a report reading bay that prioritizes Markdown preview, citation cards, document export, optional Word/PPT templates, and prompted PPT export
  - Chinese-first UI copy while preserving the existing React state flow and API contracts

## Verification Status
- `D:\applications\miniconda\envs\agent\python.exe -m pytest app\tests -q` -> `43 passed`
- `$env:PATH='C:\Program Files\nodejs;' + $env:PATH; & 'C:\Program Files\nodejs\npm.cmd' run build` in `frontend/` -> passed
- `D:\applications\miniconda\envs\agent\python.exe -m pytest app\tests -q` after adding auth -> `45 passed`
- `$env:PATH='C:\Program Files\nodejs;' + $env:PATH; npm.cmd run build` in `frontend/` after adding auth -> passed

## Locked Decisions
- Frontend: React + TypeScript + Tailwind CSS
- Backend: FastAPI + Python
- Workflow target: LangChain / LangGraph + DeepAgent
- Persistence: SQLite as the source of truth, with Redis and ChromaDB now holding scoped runtime responsibilities
- Auth: MVP login uses SQLite-backed users plus hashed session tokens stored in HttpOnly cookies; no external identity provider is introduced yet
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
- PPT export is now persisted to `data/exports/`, but generated slides remain intentionally text-first for MVP reliability. Uploaded templates are supported, but complex template semantics beyond placeholder replacement and base-theme reuse are not yet deeply interpreted.
- The current citation map is evidence-item aware and deterministic, but it is still section-level rather than paragraph-level for strict audit workflows.
- Provider-backed drafting currently assumes an OpenAI-compatible chat-completions API shape, with Alibaba Bailian configured as the default endpoint family.
- Chroma-backed retrieval currently uses lightweight lexical ranking over stored chunks, so recall quality may still be shallow on harder topics.
- Redis caching is optional and best-effort; if it becomes stale or unavailable, the system correctly falls back, but this is not yet a durable execution substrate.
- Provider failures are clearer now, but they still land as terminal job errors instead of structured retryable states.

## Update Rule
- Update this file after each meaningful milestone or scope change.
- If the repository shifts phase, architecture, or execution mode, update this file first and then update `AGENTS.md`.
