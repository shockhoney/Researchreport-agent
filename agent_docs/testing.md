# Testing Strategy

## Test Philosophy
Verify the current slice at the contract boundary:
- Backend API behavior
- Frontend build correctness
- The intake to status flow
- Source mapping and long-running progress behavior when those land

## Test Layers

### Backend Unit and Integration Tests
- **Tool:** `pytest`
- **Tool:** `httpx` test client
- **Focus:**
  - job creation
  - status polling
  - workflow placeholder state transitions
  - future citation and report formatting logic

### Frontend Verification
- **Tool:** `npm run build`
- **Optional:** Browser smoke check in the Vite dev server
- **Focus:**
  - compile the React app
  - confirm the intake form renders
  - confirm job detail routing works
  - confirm status polling renders without runtime errors

### Manual Checks
- Create a job from the frontend.
- Confirm the app navigates to `/jobs/:id`.
- Confirm the status panel updates from the backend API.
- Refresh the page and verify the saved draft still renders.
- Confirm the backend still returns valid JSON from `/api/jobs` and `/api/jobs/{id}/status`.

### Optional Browser Automation
- Add Playwright later if the UI flow gets complex.
- Do not block the current MVP on browser automation.

## Verification Loop
After each slice:
1. Run backend tests.
2. Run the frontend build.
3. Do a quick browser smoke check for the intake/detail path.
4. Fix failures before moving on.

## Minimum Commit Gate
- `D:\Miniconda\envs\rag\python.exe -m pytest`
- `cd frontend && npm run build`
- At least one smoke check for the changed surface

## High-Value Demo Scenarios
1. Create a job from the React intake screen.
2. Land on the job detail view and see the mock workflow progress.
3. Refresh the browser and recover the draft data from local storage.

## Failure Conditions That Must Block Completion
- The frontend compiles but cannot create a job.
- The job detail page cannot read status.
- The backend and frontend contracts diverge.
- Errors only appear in logs and not in the UI.
