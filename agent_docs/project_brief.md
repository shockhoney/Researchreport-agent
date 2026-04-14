# Project Brief

## Product Vision
Turn the manual "research + report writing" loop into a repeatable, explainable workflow that produces structured reports with visible sources.

## Core User Promise
- The user gives the topic, goal, and focus points once.
- The system creates a job and shows progress immediately.
- The final result is a structured report with source tracing, not a pile of disconnected summaries.

## Working Mode
- Default to user level `C`: explain clearly, but keep the engineering discipline.
- AI owns most implementation work; the user owns direction, validation, and the final judgment of usefulness.
- Work in small feature slices.
- Treat `AGENTS.md` and `MEMORY.md` as the source of truth.

## Core Conventions
- Backend first, API first.
- React is the primary UI stack. Legacy HTML templates may remain only as transitional compatibility code.
- Keep route handlers thin.
- Keep business logic in `services/` and workflow logic in `graph/`.
- Keep provider-specific details inside `providers/` or a future adapter layer.
- Source mapping is a product contract, not a cosmetic feature.

## Quality Gates
- Every meaningful change needs a verification path: `pytest`, backend API smoke check, or frontend build check.
- Long-running work must expose honest progress.
- Errors must be visible, not silently swallowed.
- Placeholder content must not ship as final demo content.
- Do not add features outside the current phase.

## Key Commands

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
npm run build
```

## Phase Focus
- Phase 1 is still the MVP foundation and core research loop.
- The immediate priority is the React intake/detail shell, then the real research workflow.
- V2 items such as login, historical reports, multi-report compare, collaboration, and advanced export remain out of scope.

## Update Cadence
- Update `AGENTS.md` when the active phase or stack changes.
- Update `MEMORY.md` after each meaningful milestone.
- Update `tech_stack.md` and `code_patterns.md` when the implementation pattern changes.

## Definition of Done for the MVP
- The user can start a job from the React frontend.
- The backend can persist and serve the job.
- The frontend can show workflow status.
- The final report and citation flow can be added without changing the overall contract.
