import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, Response, StreamingResponse
from sqlalchemy.orm import Session

from app.db import get_session_from_settings, session_scope
from app.schemas.job import CreateJobRequest, CreateJobResponse, JobDetailResponse, JobHistoryRead
from app.schemas.presentation import CreatePresentationRequest, PresentationExportRead
from app.schemas.report import ReportRead
from app.schemas.trace import AgentTraceEntryRead
from app.schemas.workflow import JobStatusResponse
from app.services.job_service import JobService
from app.services.presentation_service import PresentationService
from app.services.status_cache_service import StatusCacheService
from app.services.workflow_service import WorkflowService


router = APIRouter(tags=["jobs"])


def get_session(request: Request):
    yield from get_session_from_settings(request.app.state.settings)


def build_job_status_response(
    *,
    job_id: str,
    request: Request,
    session: Session,
) -> JobStatusResponse:
    job_service = JobService(session=session, settings=request.app.state.settings)
    job = job_service.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    workflow_service = WorkflowService(session=session, settings=request.app.state.settings)
    response = workflow_service.get_status_response(job)
    response.status_url = str(request.url_for("get_job_status", job_id=job.id))
    response.api_url = str(request.url_for("get_job", job_id=job.id))
    response.frontend_path = f"/jobs/{job.id}"
    return response


@router.post(
    "/jobs",
    response_model=CreateJobResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_job(
    payload: CreateJobRequest,
    request: Request,
    session: Session = Depends(get_session),
) -> CreateJobResponse:
    service = JobService(session=session, settings=request.app.state.settings)
    job = service.create_job(payload)
    api_url = request.url_for("get_job", job_id=job.id)
    status_url = request.url_for("get_job_status", job_id=job.id)
    return CreateJobResponse(
        job_id=job.id,
        status=job.status,
        current_stage=job.current_stage,
        progress_percent=job.progress_percent,
        api_url=str(api_url),
        status_url=str(status_url),
        frontend_path=f"/jobs/{job.id}",
    )


@router.get(
    "/jobs",
    response_model=list[JobHistoryRead],
    name="list_jobs",
)
def list_jobs(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
) -> list[JobHistoryRead]:
    job_service = JobService(session=session, settings=request.app.state.settings)
    return job_service.list_recent_jobs(limit=limit)


@router.delete(
    "/jobs/{job_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    name="delete_job",
)
def delete_job(
    job_id: str,
    request: Request,
    session: Session = Depends(get_session),
) -> Response:
    job_service = JobService(session=session, settings=request.app.state.settings)
    deleted = job_service.delete_job(job_id)
    if deleted is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Running jobs cannot be deleted until the workflow finishes.",
        )
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/jobs/{job_id}",
    response_model=JobDetailResponse,
    name="get_job",
)
def get_job(
    job_id: str,
    request: Request,
    session: Session = Depends(get_session),
) -> JobDetailResponse:
    job_service = JobService(session=session, settings=request.app.state.settings)
    job = job_service.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    return job_service.build_job_detail_response(
        job,
        api_url=str(request.url_for("get_job", job_id=job.id)),
        status_url=str(request.url_for("get_job_status", job_id=job.id)),
        frontend_path=f"/jobs/{job.id}",
    )


@router.get(
    "/jobs/{job_id}/status",
    response_model=JobStatusResponse,
    name="get_job_status",
)
def get_job_status(
    job_id: str,
    request: Request,
    session: Session = Depends(get_session),
) -> JobStatusResponse:
    return build_job_status_response(job_id=job_id, request=request, session=session)


@router.get(
    "/jobs/{job_id}/events",
    name="stream_job_events",
)
async def stream_job_events(
    job_id: str,
    request: Request,
) -> StreamingResponse:
    settings = request.app.state.settings
    with session_scope(settings) as session:
        build_job_status_response(job_id=job_id, request=request, session=session)

    async def event_stream():
        last_payload: str | None = None
        last_event_id: str | None = None
        cache_service = StatusCacheService(settings)

        while True:
            if await request.is_disconnected():
                break

            buffered_events = cache_service.read_events(job_id, after_event_id=last_event_id)

            emitted = False
            terminal_status: str | None = None
            for item in buffered_events:
                event_name = str(item.get("event") or "job_status")
                payload_obj = item.get("payload")
                event_id = str(item.get("id") or "").strip()
                if not isinstance(payload_obj, dict):
                    continue
                payload = json.dumps(payload_obj, ensure_ascii=False)
                yield f"id: {event_id}\nevent: {event_name}\ndata: {payload}\n\n"
                last_event_id = event_id or last_event_id
                last_payload = payload
                emitted = True
                terminal_status = str(payload_obj.get("status") or "")

            if emitted:
                if terminal_status and terminal_status != "running":
                    break
                await asyncio.sleep(1.0)
                continue

            with session_scope(settings) as stream_session:
                response = build_job_status_response(
                    job_id=job_id,
                    request=request,
                    session=stream_session,
                )
                payload = json.dumps(response.model_dump(mode="json"), ensure_ascii=False)

            if payload != last_payload:
                yield f"event: job_status\ndata: {payload}\n\n"
                last_payload = payload
            else:
                yield ": keepalive\n\n"

            if response.status != "running":
                break

            await asyncio.sleep(1.0)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/jobs/{job_id}/trace",
    response_model=list[AgentTraceEntryRead],
    name="get_job_trace",
)
def get_job_trace(
    job_id: str,
    request: Request,
    session: Session = Depends(get_session),
) -> list[AgentTraceEntryRead]:
    job_service = JobService(session=session, settings=request.app.state.settings)
    job = job_service.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return job_service.build_trace_response(job)


@router.get(
    "/jobs/{job_id}/report",
    response_model=ReportRead,
    name="get_job_report",
)
def get_job_report(
    job_id: str,
    request: Request,
    session: Session = Depends(get_session),
) -> ReportRead:
    job_service = JobService(session=session, settings=request.app.state.settings)
    job = job_service.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    report = job_service.get_latest_report(job_id)
    if report is None or not report.content_md:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")

    return job_service.build_report_response(job, report)


@router.get(
    "/jobs/{job_id}/report.md",
    name="download_job_report_markdown",
)
def download_job_report_markdown(
    job_id: str,
    request: Request,
    session: Session = Depends(get_session),
) -> Response:
    job_service = JobService(session=session, settings=request.app.state.settings)
    job = job_service.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    report = job_service.get_latest_report(job_id)
    if report is None or not report.content_md:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")

    filename = job_service.build_report_markdown_filename(job)
    return Response(
        content=report.content_md,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


@router.post(
    "/jobs/{job_id}/presentation",
    response_model=PresentationExportRead,
    status_code=status.HTTP_201_CREATED,
    name="generate_job_presentation",
)
def generate_job_presentation(
    job_id: str,
    payload: CreatePresentationRequest,
    request: Request,
    session: Session = Depends(get_session),
) -> PresentationExportRead:
    job_service = JobService(session=session, settings=request.app.state.settings)
    job = job_service.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    report = job_service.get_latest_report(job_id)
    if report is None or not report.content_md:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")

    presentation_service = PresentationService(session=session, settings=request.app.state.settings)
    result = presentation_service.generate_presentation(job=job, report=report, user_prompt=payload.user_prompt)
    return PresentationExportRead(
        job_id=job.id,
        report_id=report.id,
        status=report.status,
        title=result.deck.title,
        file_name=result.file_path.name,
        download_url=str(request.url_for("download_job_presentation", job_id=job.id)),
        slide_count=result.slide_count,
        generation_mode=result.generation_mode,
    )


@router.get(
    "/jobs/{job_id}/presentation.pptx",
    name="download_job_presentation",
)
def download_job_presentation(
    job_id: str,
    request: Request,
    session: Session = Depends(get_session),
) -> FileResponse:
    job_service = JobService(session=session, settings=request.app.state.settings)
    job = job_service.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    report = job_service.get_latest_report(job_id)
    if report is None or not report.content_md:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")

    presentation_service = PresentationService(session=session, settings=request.app.state.settings)
    file_path = presentation_service.build_export_path(job.id)
    if not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Presentation not found.")

    return FileResponse(
        path=file_path,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename=file_path.name,
    )
