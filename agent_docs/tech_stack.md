# Tech Stack & Tools

## Product Fit Summary
This MVP is now a two-part system:

1. A FastAPI backend that owns persistence, workflow state, and JSON APIs.
2. A React + TypeScript + Tailwind frontend that owns the user experience.

The stack is optimized for a small, demoable MVP with low operational overhead and a clear migration path to real workflow orchestration.

## Chosen Stack

| Layer | Choice | Notes |
|---|---|---|
| Frontend | React + TypeScript + HTML + Tailwind CSS | Primary UI stack in `frontend/` |
| Backend | FastAPI + Python | JSON API backend in `app/` |
| Workflow | LangChain / LangGraph + DeepAgent | Placeholder workflow now, real graph later |
| Database | SQLite for MVP, Redis, ChromaDB | SQLite is the source of truth for jobs; Redis/ChromaDB are reserved for workflow memory and retrieval layers |
| LLM Provider | Placeholder URL + API key | Intentionally left blank for later user-provided values |
| Search | Tavily API + page fetch/clean pipeline | Still the source discovery plan |
| Realtime progress | SSE first, polling fallback | API contract remains progress-oriented |
| Testing | pytest + httpx test client; optional Playwright later | Frontend build check added separately |
| Frontend tooling | Vite + Tailwind + PostCSS | Lightweight local dev workflow |

## Setup Commands

### Backend

```bash
D:\Miniconda\envs\rag\python.exe -m uvicorn app.main:app --reload
D:\Miniconda\envs\rag\python.exe -m pytest
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

### Frontend Build Check

```bash
cd frontend
npm run build
```

## Planned Folder Layout

```text
frontend/
  index.html
  package.json
  tsconfig.json
  vite.config.ts
  tailwind.config.ts
  postcss.config.cjs
  src/
    App.tsx
    main.tsx
    index.css
    components/
    lib/
app/
  main.py
  config.py
  db.py
  models/
  schemas/
  routes/
  services/
  graph/
data/
  app.db
  exports/
prompts/
```

## Implementation Notes
- The React frontend in `frontend/` is the only UI implementation that should be extended going forward.
- The frontend talks to the backend through `/api/jobs` and `/api/jobs/{id}/status` using the Vite dev proxy.
- The current workflow service is a placeholder. It exists to prove navigation, persistence, and status polling before search and long-form generation are wired in.
- Provider URL and API key values must remain blank in source until the user supplies them.

## Example Frontend Data Flow

```tsx
// UI -> POST /api/jobs -> store job draft locally -> navigate to /jobs/:id -> poll status API
```

## Naming Conventions
- Feature folders should stay small and explicit.
- Frontend components should be PascalCase.
- React hooks and helpers should live under `src/lib/` when they are shared across screens.
- API payloads should be typed and reused between screens.
- Backend job status values stay stable: `queued`, `running`, `succeeded`, `failed`.

## Decisions Still Open
- Whether Redis is used immediately or kept as a later workflow cache layer.
- Whether ChromaDB is used in the first workflow slice or only after search grounding lands.
