# AGENTS.md

## Project Context
- **App:** Research Worker
- **One-line description:** A source-grounded research assistant that turns a topic, goal, and focus points into a structured report with visible citations.
- **Current repository state:** The React + FastAPI MVP is live. The codebase now runs a graph-controlled multi-role research workflow with Planner / Researcher / Writer / Reviewer roles, Tavily search, page fetch/clean, review-aware report drafting, evidence-item citation mapping, trace retrieval, Markdown export, SSE-first progress streaming with polling fallback, Chroma-backed evidence memory, optional Redis-backed status snapshot caching, and first-pass account login with user-scoped jobs. Provider failures now surface with actionable drafting errors. The next major slice is deeper runtime hardening plus deciding how far memory/retrieval should shape drafting and review.
- **Primary source documents:** `docs/PRD-领域调研报告打工人-MVP.md` and `docs/TechDesign-领域调研报告打工人-MVP.md`
- **User level assumption:** Intermediate learner. AI implements by default; the user sets direction and validates outcomes.
- **Primary tool in this workspace:** VS Code + Codex plugin

## Product Goal
Ship a demoable web MVP by `2026-04-15`. The user provides a topic, goal, and focus points; the system searches the web, cleans evidence, drafts a report, shows source mappings, and supports later export.

## Must-Have Features
1. Research intake
2. Web search and evidence collection
3. Report drafting
4. Citation and source visibility
5. Report viewing and export

## Not In MVP
- Multi-report management
- Collaboration
- Open-ended multi-agent swarm orchestration
- Advanced PDF/Word export
- Private-document ingestion as a primary flow

## Success Criteria
- End-to-end flow works from user input to report output.
- Users can see job progress.
- Reports include visible source mappings.
- Markdown export preserves structure and citations.

## Technical Blueprint

### Recommended Stack
- **Frontend:** React + TypeScript + HTML + Tailwind CSS
- **Backend:** FastAPI + Python
- **Workflow:** LangChain / LangGraph + DeepAgent
- **Database / Memory:** SQLite for MVP authority, Redis for optional status snapshot caching, ChromaDB for evidence chunk memory
- **LLM Provider:** Alibaba Bailian by default, with `RAG_APP_LLM_PROVIDER`, `RAG_APP_LLM_BAILIAN_REGION`, `RAG_APP_LLM_API_KEY`, and `RAG_APP_LLM_MODEL_NAME`
- **Search:** Tavily API + page fetch/clean pipeline
- **Realtime progress:** SSE first, polling fallback
- **Testing:** pytest + httpx test client; optional Playwright later

### Runtime Notes
- Tavily is required for real search jobs.
- Alibaba Bailian is the default LLM path in this repo.
- LLM config is optional right now.
- If no LLM provider is configured, the app still produces a deterministic fallback markdown draft.

### Planned Project Layout
```text
frontend/
  src/
  index.html
app/
  main.py
  config.py
  db.py
  models/
  schemas/
  routes/
  services/
  graph/
  providers/
  tests/
data/
  app.db
  exports/
prompts/
```

## Current Phase

### Phase 1: MVP Foundation and Core Research Loop
Work in this order unless the user changes priorities.

1. Scaffold the React frontend and FastAPI backend boundary.
2. Implement intake for `topic`, `goal`, `focus_points`, and optional template metadata.
3. Build the evidence pipeline:
   - query understanding
   - Tavily search
   - page fetch
   - text cleaning
   - evidence scoring and dedup
4. Build report generation:
   - outline generation
   - section-by-section drafting
   - citation mapping
5. Add result rendering, progress streaming, Markdown export, and agent traceability.

### Already Implemented In This Repo
- `POST /api/jobs`
- `GET /api/jobs/{job_id}`
- `GET /api/jobs/{job_id}/status`
- `GET /api/jobs/{job_id}/events`
- `GET /api/jobs/{job_id}/trace`
- `GET /api/jobs/{job_id}/report`
- `GET /api/jobs/{job_id}/report.md`
- `POST /api/auth/register`
- `POST /api/auth/login`
- `POST /api/auth/logout`
- `GET /api/auth/me`
- Graph-controlled Planner / Researcher / Writer / Reviewer execution with a bounded review -> replan loop
- SQLite-backed `User` and `AuthSession` records with HttpOnly cookie sessions and user-scoped job routes
- Chroma-backed evidence chunk indexing after evidence approval, and section-level retrieval during drafting
- Optional Redis-backed status snapshot caching with graceful fallback to SQLite-backed state rebuilding
- React job detail view with workflow timeline, live SSE status updates, compact agent trace, report rendering, evidence-item citation traceability, actionable provider failure surfacing, and Markdown download

## Working Rules

### Plan
- Read `AGENTS.md`, `MEMORY.md`, and only the relevant files under `agent_docs/`.
- Keep the active slice small enough to implement and verify in one pass.

### Execute
- Keep routes thin.
- Put business logic in `services/` and workflow orchestration in `graph/`.
- Keep provider-specific code inside `providers/`.

### Verify
- Run `pytest` after meaningful backend changes.
- Run `npm run build` after meaningful frontend changes.
- If checks fail, fix them before moving on.

## Engineering Constraints

### Layering
- `routes/` handle HTTP only.
- `services/` and `graph/` own business logic.
- `providers/` isolate LLM implementation details.
- Do not call the database directly from route handlers.

### Quality
- Errors must be explicit.
- Long-running jobs must update progress truthfully.
- Citation mappings are part of the product contract.
- Do not add features outside the active phase without user approval.

### Dependency Discipline
- Prefer the current dependency set before adding new packages.
- Do not introduce heavy frontend frameworks beyond the approved stack.

## Commands
```bash
uv sync
pytest
```

Backend local run:
```bash
D:\Miniconda\envs\rag\python.exe -m uvicorn app.main:app --reload
```

Frontend local run:
```bash
cd frontend
npm install
npm run dev
```

Frontend build:
```bash
cd frontend
npm run build
```

## Document Map
- `AGENTS.md`: master plan and project rules
- `MEMORY.md`: active phase, locked decisions, open questions, and next steps
- `agent_docs/tech_stack.md`: stack, dependencies, setup, and naming conventions
- `agent_docs/project_brief.md`: persistent working rules and quality gates
- `agent_docs/product_requirements.md`: exact product scope from the PRD
- `agent_docs/testing.md`: testing and verification policy
- `agent_docs/code_patterns.md`: preferred implementation patterns
- `agent_docs/resources.md`: external references

## Maintenance
- Update `MEMORY.md` after each meaningful milestone or scope change.
- Update `AGENTS.md` when the active phase, success criteria, or architecture decisions change.
- Keep this file as the source of truth for VS Code + Codex usage in this repository.
