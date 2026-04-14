# Code Patterns

## Goal
Define the implementation patterns that should stay stable as the frontend and backend evolve.

## Pattern 1: Thin API Routes, Real Services
Route handlers should only validate I/O and delegate business logic.

```python
from fastapi import APIRouter, Depends

router = APIRouter()


@router.post("/api/jobs")
async def create_job(payload, service=Depends(...)):
    job = await service.create_job(payload)
    return {"job_id": job.id, "status": job.status}
```

Why:
- Easier testing
- Smaller route surface
- Cleaner separation for future workflow changes

## Pattern 2: Typed Frontend State
Keep form state and API payloads typed and explicit.

```tsx
type ResearchFormState = {
  topic: string;
  goal: string;
  focusPointsText: string;
};
```

Why:
- Prevents drift between screens
- Makes API payload creation obvious
- Keeps the React UI predictable

## Pattern 3: Client Draft Cache
Use local storage only as a draft cache, not as the source of truth.

```ts
// save the submitted intake payload so refreshes can still render the job detail screen
```

Why:
- The backend remains the source of truth for job status
- The frontend can recover after refresh
- No extra backend detail endpoint is required for the MVP shell

## Pattern 4: Honest Progress Events
Progress must reflect real phase names.

Recommended event names:
- `query_expanded`
- `searching`
- `fetching`
- `cleaning`
- `ranking_sources`
- `generating_outline`
- `writing_sections`
- `mapping_citations`
- `finalizing`
- `completed`
- `failed`

## Pattern 5: Provider Adapter Boundary
Keep provider-specific URL and API key values out of business logic.

Why:
- Lets the user fill credentials later
- Reduces lock-in
- Makes switching providers possible without rewriting the app layer

## Pattern 6: Evidence First, Writing Second
Do not let the model write before the evidence pipeline is ready.

Sequence:
1. query understanding
2. search
3. fetch
4. clean
5. rank evidence
6. build outline
7. write sections
8. map citations
9. export

## Pattern 7: Small Slices Over Big Bang
Build and verify one slice at a time.

Good slice example:
- intake form
- create job
- detail page
- status polling

Not a good slice:
- full search
- full report generation
- export
- auth
- history

## Pattern 8: Frontend Screen Structure
Keep the frontend organized by screen and shared utilities.

Recommended `frontend/src` shape:
- `components/`
- `lib/`
- `App.tsx`
- `index.css`

## Pattern 9: Job Snapshot Contract
When the frontend creates a job, keep a stable snapshot in local storage.

Stored fields:
- job id
- topic
- goal
- focus points
- created timestamp

This is enough for the current detail screen until the real workflow/report slice lands.
