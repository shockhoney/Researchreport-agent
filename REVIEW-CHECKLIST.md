# REVIEW-CHECKLIST.md

## Scope Check
- [ ] The change stays inside the current phase
- [ ] No unapproved MVP features were added
- [ ] No user files were deleted or overwritten accidentally

## Architecture Check
- [ ] FastAPI route handlers stay thin
- [ ] Backend business logic lives in `services/` or `graph/`
- [ ] React frontend owns the user interface
- [ ] API payloads are typed and stable

## Product Check
- [ ] The change directly serves one of the five MVP must-have features
- [ ] The UI makes system work visible
- [ ] The output remains structured and traceable
- [ ] Placeholder content is not presented as final demo content

## Quality Check
- [ ] Errors are visible in the UI or API response
- [ ] Long-running jobs show honest progress
- [ ] Key paths have backend tests or frontend build verification
- [ ] The backend and frontend contracts still match

## Citation and Progress Check
- [ ] Any conclusion that appears in the UI can still be traced to a source later
- [ ] Status updates use stable stage names
- [ ] Polling or SSE behavior is honest, not fake loading

## Release Check
- [ ] `D:\Miniconda\envs\rag\python.exe -m pytest` passes
- [ ] `cd frontend && npm run build` passes
- [ ] The local UI flow was smoke-tested
- [ ] `MEMORY.md` and `AGENTS.md` were updated if the architecture changed
