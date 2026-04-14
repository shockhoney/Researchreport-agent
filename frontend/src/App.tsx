import { useEffect, useRef, useState } from "react";
import { RecentJobsPanel } from "./components/RecentJobsPanel";
import { ResearchForm } from "./components/ResearchForm";
import { ResearchReport } from "./components/ResearchReport";
import { WorkflowTimeline } from "./components/WorkflowTimeline";
import { createJob, deleteJob, getJob, getJobEventsUrl, getJobReport, getJobStatus, getJobTrace, getJobs } from "./lib/api";
import { listJobDrafts, loadJobDraft, removeJobDraft, saveJobDraft } from "./lib/storage";
import type {
  JobDetailResponse,
  JobListItemResponse,
  JobStatusResponse,
  JobTraceItem,
  ReportSnapshot,
  ResearchFormState,
  RecentJobRecord,
  SavedJobDraft,
} from "./lib/types";

type RouteState = { kind: "home" } | { kind: "job"; jobId: string };

function resolveRoute(pathname: string): RouteState {
  const match = pathname.match(/^\/jobs\/([^/]+)\/?$/);
  return match ? { kind: "job", jobId: match[1] } : { kind: "home" };
}

function focusPointsToArray(text: string): string[] {
  return text
    .split(/\r?\n/)
    .map((line) => line.replace(/^\s*[-*]\s*/, "").trim())
    .filter(Boolean);
}

function formatFocusPoints(points: string[]): string[] {
  return points.length > 0 ? points : ["No focus points saved on this device."];
}

function safeParseDate(value: string | null | undefined): number {
  if (!value) {
    return 0;
  }

  const parsed = Date.parse(value);
  return Number.isNaN(parsed) ? 0 : parsed;
}

function jobListItemToRecentJob(job: JobListItemResponse): RecentJobRecord {
  return {
    jobId: job.id,
    topic: job.topic,
    goal: job.goal,
    focusPoints: job.focus_points ?? [],
    createdAt: job.created_at ?? job.createdAt ?? job.updated_at ?? job.updatedAt ?? null,
    status: job.status ?? job.report?.status ?? "unknown",
    currentStageLabel: job.current_stage_label ?? job.current_stage ?? "Unknown stage",
    progressPercent: job.progress_percent ?? 0,
    sourceCount: job.source_count ?? 0,
    fetchedSourceCount: job.fetched_source_count ?? 0,
    failedSourceCount: job.failed_source_count ?? 0,
    reportTitle: job.report?.title ?? job.report_title ?? null,
    reportStatus: job.report?.status ?? job.report_status ?? null,
    frontendPath: job.frontend_path ?? `/jobs/${job.id}`,
    origin: "server",
  };
}

function savedDraftToRecentJob(draft: SavedJobDraft): RecentJobRecord {
  return {
    jobId: draft.jobId,
    topic: draft.topic,
    goal: draft.goal,
    focusPoints: draft.focusPoints,
    createdAt: draft.createdAt ?? null,
    status: draft.status ?? draft.report?.status ?? "cached",
    currentStageLabel:
      draft.currentStageLabel ?? (draft.queryPlan?.length ? "Saved research draft" : "Saved draft"),
    progressPercent: draft.progressPercent ?? (draft.report ? 100 : 0),
    sourceCount: draft.sourceCount ?? 0,
    fetchedSourceCount: draft.fetchedSourceCount ?? 0,
    failedSourceCount: draft.failedSourceCount ?? 0,
    reportTitle: draft.report?.title ?? null,
    reportStatus: draft.report?.status ?? null,
    frontendPath: draft.frontendPath ?? `/jobs/${draft.jobId}`,
    origin: "local",
  };
}

function mergeRecentJob(base: RecentJobRecord | undefined, next: RecentJobRecord): RecentJobRecord {
  if (!base) {
    return next;
  }

  return {
    ...base,
    ...next,
    focusPoints: next.focusPoints.length > 0 ? next.focusPoints : base.focusPoints,
    createdAt: next.createdAt ?? base.createdAt,
    status: next.status || base.status,
    currentStageLabel: next.currentStageLabel || base.currentStageLabel,
    progressPercent: next.progressPercent ?? base.progressPercent,
    sourceCount: next.sourceCount ?? base.sourceCount,
    fetchedSourceCount: next.fetchedSourceCount ?? base.fetchedSourceCount,
    failedSourceCount: next.failedSourceCount ?? base.failedSourceCount,
    reportTitle: next.reportTitle ?? base.reportTitle,
    reportStatus: next.reportStatus ?? base.reportStatus,
    frontendPath: next.frontendPath || base.frontendPath,
    origin: next.origin === "server" ? "server" : base.origin,
  };
}

function sortRecentJobs(jobs: RecentJobRecord[]): RecentJobRecord[] {
  return [...jobs].sort((left, right) => safeParseDate(right.createdAt) - safeParseDate(left.createdAt));
}

function mergeRecentJobs(serverJobs: JobListItemResponse[], cachedDrafts: SavedJobDraft[]): RecentJobRecord[] {
  const merged = new Map<string, RecentJobRecord>();

  for (const draft of cachedDrafts) {
    const recent = savedDraftToRecentJob(draft);
    merged.set(recent.jobId, recent);
  }

  for (const job of serverJobs) {
    const recent = jobListItemToRecentJob(job);
    merged.set(recent.jobId, mergeRecentJob(merged.get(recent.jobId), recent));
  }

  return sortRecentJobs([...merged.values()]);
}

function isFullReport(report: ReportSnapshot | null): report is Extract<ReportSnapshot, { markdown_content: string }> {
  return Boolean(report && "markdown_content" in report);
}

function shouldFetchReport(status: JobStatusResponse | null): boolean {
  if (!status?.report?.id) {
    return false;
  }

  return status.status === "succeeded" || status.report.status === "ready" || status.report.status === "draft_ready" || status.report.status === "outline_ready";
}

function toSavedDraft(
  job: JobDetailResponse,
  createdAt?: string,
  report?: ReportSnapshot | null,
  status?: JobStatusResponse | null
): SavedJobDraft {
  return {
    jobId: job.id,
    topic: job.topic,
    goal: job.goal,
    focusPoints: job.focus_points,
    createdAt: createdAt ?? new Date().toISOString(),
    status: status?.status ?? job.status,
    currentStageLabel: status?.current_stage_label ?? job.current_stage,
    progressPercent: status?.progress_percent ?? job.progress_percent,
    apiUrl: job.api_url,
    statusUrl: job.status_url,
    frontendPath: job.frontend_path,
    queryPlan: job.query_plan,
    sourceCount: job.source_count,
    fetchedSourceCount: job.fetched_source_count,
    failedSourceCount: job.failed_source_count,
    sources: job.sources,
    report: report ?? job.report ?? null,
  };
}

export default function App() {
  const [route, setRoute] = useState<RouteState>(() => resolveRoute(window.location.pathname));
  const [form, setForm] = useState<ResearchFormState>({
    topic: "",
    goal: "",
    focusPointsText: "",
  });
  const [recentJobs, setRecentJobs] = useState<RecentJobRecord[]>([]);
  const [recentJobsLoading, setRecentJobsLoading] = useState(false);
  const [recentJobsError, setRecentJobsError] = useState<string | null>(null);
  const [recentJobsReloadToken, setRecentJobsReloadToken] = useState(0);
  const [deletingJobId, setDeletingJobId] = useState<string | null>(null);
  const [job, setJob] = useState<SavedJobDraft | null>(null);
  const [status, setStatus] = useState<JobStatusResponse | null>(null);
  const [report, setReport] = useState<ReportSnapshot | null>(null);
  const [trace, setTrace] = useState<JobTraceItem[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submissionError, setSubmissionError] = useState<string | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [reportError, setReportError] = useState<string | null>(null);
  const [traceError, setTraceError] = useState<string | null>(null);
  const currentJobRef = useRef<JobDetailResponse | null>(null);
  const currentReportRef = useRef<ReportSnapshot | null>(null);
  const latestReportIdRef = useRef<string | null>(null);
  const reportAttemptAtRef = useRef<number>(0);
  const reportAttemptIdRef = useRef<string | null>(null);

  useEffect(() => {
    const onPopState = () => {
      setRoute(resolveRoute(window.location.pathname));
    };

    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  useEffect(() => {
    if (route.kind !== "home") {
      return;
    }

    let cancelled = false;

    async function loadRecentJobs() {
      setRecentJobsLoading(true);
      setRecentJobsError(null);

      try {
        const [serverJobs, cachedDrafts] = await Promise.all([getJobs(), Promise.resolve(listJobDrafts())]);
        if (cancelled) {
          return;
        }

        setRecentJobs(mergeRecentJobs(serverJobs, cachedDrafts));
        if (cachedDrafts.length > 0 && serverJobs.length === 0) {
          setRecentJobsError("The server returned no recent jobs yet, so local cache is being used as a backup.");
        }
      } catch (error) {
        if (cancelled) {
          return;
        }

        const cachedDrafts = listJobDrafts();
        setRecentJobs(mergeRecentJobs([], cachedDrafts));
        setRecentJobsError(
          cachedDrafts.length > 0
            ? `Unable to load server history. Showing cached jobs from this device. ${
                error instanceof Error ? error.message : "Unknown history loading error."
              }`
            : error instanceof Error
              ? error.message
              : "Unable to load recent jobs."
        );
      } finally {
        if (!cancelled) {
          setRecentJobsLoading(false);
        }
      }
    }

    void loadRecentJobs();

    return () => {
      cancelled = true;
    };
  }, [route.kind, recentJobsReloadToken]);

  useEffect(() => {
    const activeJobId = route.kind === "job" ? route.jobId : null;

    if (activeJobId === null) {
      setJob(null);
      setStatus(null);
      setStatusError(null);
      setReport(null);
      setReportError(null);
      setTrace([]);
      setTraceError(null);
      return;
    }

    const currentJobId = activeJobId;
    const cached = loadJobDraft(currentJobId);
    const cachedReport = cached?.report ?? null;
    setJob(cached);
    setReport(cachedReport);
    setReportError(null);
    setTrace([]);
    setTraceError(null);
    currentJobRef.current = null;
    currentReportRef.current = cachedReport;
    latestReportIdRef.current = isFullReport(cachedReport) ? cachedReport.id : null;
    reportAttemptAtRef.current = 0;
    reportAttemptIdRef.current = null;

    let cancelled = false;
    let pollingTimer: number | null = null;
    let eventSource: EventSource | null = null;

    async function refreshReportIfNeeded(nextStatus: JobStatusResponse) {
      const reportId = nextStatus.report?.id;
      if (!reportId || !shouldFetchReport(nextStatus)) {
        return;
      }

      if (latestReportIdRef.current === reportId) {
        return;
      }

      const now = Date.now();
      if (reportAttemptIdRef.current === reportId && now - reportAttemptAtRef.current < 2000) {
        return;
      }

      reportAttemptIdRef.current = reportId;
      reportAttemptAtRef.current = now;

      try {
        const nextReport = await getJobReport(currentJobId);
        if (cancelled || !nextReport) {
          return;
        }

        latestReportIdRef.current = nextReport.id;
        const baseJob = currentJobRef.current;
        if (!baseJob) {
          return;
        }

        const reportDraft = toSavedDraft(baseJob, cached?.createdAt, nextReport, nextStatus);
        currentReportRef.current = nextReport;
        saveJobDraft(reportDraft);
        setJob(reportDraft);
        setReport(nextReport);
        setReportError(null);
      } catch (error) {
        if (!cancelled) {
          const message = error instanceof Error ? error.message : "Unable to load report.";
          if (!message.includes("404")) {
            setReportError(message);
          }
        }
      }
    }

    async function refreshTrace() {
      try {
        const nextTrace = await getJobTrace(currentJobId);
        if (cancelled) {
          return;
        }

        setTrace(nextTrace);
        setTraceError(null);
      } catch (error) {
        if (!cancelled) {
          const message = error instanceof Error ? error.message : "Unable to load trace.";
          if (!message.includes("404")) {
            setTraceError(message);
          }
        }
      }
    }

    async function applyJobSnapshot(nextJob: JobDetailResponse, nextStatus: JobStatusResponse) {
      currentJobRef.current = nextJob;
      const existingReport = cached?.report ?? nextStatus.report ?? nextJob.report ?? null;
      const draft = toSavedDraft(nextJob, cached?.createdAt, existingReport, nextStatus);
      currentReportRef.current = existingReport;
      saveJobDraft(draft);
      setJob(draft);
      setStatus(nextStatus);
      setStatusError(null);

      if (isFullReport(existingReport)) {
        latestReportIdRef.current = existingReport.id;
        setReport(existingReport);
      }

      await refreshReportIfNeeded(nextStatus);
      await refreshTrace();
    }

    async function refreshJobAndStatus() {
      try {
        const [nextJob, nextStatus] = await Promise.all([getJob(currentJobId), getJobStatus(currentJobId)]);
        if (cancelled) {
          return;
        }
        await applyJobSnapshot(nextJob, nextStatus);
      } catch (error) {
        if (!cancelled) {
          setStatusError(error instanceof Error ? error.message : "Unable to load status.");
        }
      }
    }

    function startPollingFallback() {
      if (pollingTimer !== null) {
        return;
      }

      pollingTimer = window.setInterval(() => {
        void refreshJobAndStatus();
      }, 2500);
    }

    function stopPollingFallback() {
      if (pollingTimer === null) {
        return;
      }

      window.clearInterval(pollingTimer);
      pollingTimer = null;
    }

    function connectEventStream() {
      if (typeof window.EventSource === "undefined") {
        startPollingFallback();
        return;
      }

      try {
        eventSource = new EventSource(getJobEventsUrl(currentJobId));
      } catch {
        startPollingFallback();
        return;
      }

      eventSource.addEventListener("job_status", (event) => {
        if (cancelled) {
          return;
        }

        try {
          const nextStatus = JSON.parse((event as MessageEvent<string>).data) as JobStatusResponse;
          setStatus(nextStatus);
          setStatusError(null);

          const baseJob = currentJobRef.current;
          if (baseJob) {
            const existingReport = currentReportRef.current ?? cached?.report ?? nextStatus.report ?? baseJob.report ?? null;
            const draft = toSavedDraft(baseJob, cached?.createdAt, existingReport, nextStatus);
            saveJobDraft(draft);
            setJob(draft);
          }

          void refreshReportIfNeeded(nextStatus);
          void refreshTrace();
        } catch (error) {
          if (!cancelled) {
            setStatusError(error instanceof Error ? error.message : "Unable to parse live status update.");
          }
        }
      });

      eventSource.onerror = () => {
        if (cancelled) {
          return;
        }

        eventSource?.close();
        eventSource = null;
        startPollingFallback();
      };
    }

    void refreshJobAndStatus().then(() => {
      if (!cancelled) {
        stopPollingFallback();
        connectEventStream();
      }
    });

    return () => {
      cancelled = true;
      eventSource?.close();
      stopPollingFallback();
    };
  }, [route]);

  async function handleCreateJob() {
    setSubmissionError(null);
    setIsSubmitting(true);

    try {
      const focusPoints = focusPointsToArray(form.focusPointsText);
      if (focusPoints.length === 0) {
        throw new Error("Please add at least one focus point.");
      }

      const response = await createJob({
        topic: form.topic.trim(),
        goal: form.goal.trim(),
        focus_points: focusPoints,
      });

      const snapshot: SavedJobDraft = {
        jobId: response.job_id,
        topic: form.topic.trim(),
        goal: form.goal.trim(),
        focusPoints,
        createdAt: new Date().toISOString(),
        status: response.status,
        currentStageLabel: response.current_stage,
        progressPercent: response.progress_percent,
        apiUrl: response.api_url,
        statusUrl: response.status_url,
        frontendPath: response.frontend_path,
        queryPlan: [],
        sourceCount: 0,
        fetchedSourceCount: 0,
        failedSourceCount: 0,
        sources: [],
        report: null,
      };

      saveJobDraft(snapshot);
      setJob(snapshot);
      setRoute({ kind: "job", jobId: response.job_id });
      window.history.pushState({}, "", response.frontend_path);
    } catch (error) {
      setSubmissionError(error instanceof Error ? error.message : "Unable to create job.");
    } finally {
      setIsSubmitting(false);
    }
  }

  function goHome() {
    setRoute({ kind: "home" });
    setStatus(null);
    setJob(null);
    setReport(null);
    setTrace([]);
    setSubmissionError(null);
    setStatusError(null);
    setReportError(null);
    setTraceError(null);
    window.history.pushState({}, "", "/");
  }

  function openJob(jobId: string, frontendPath?: string) {
    setRoute({ kind: "job", jobId });
    window.history.pushState({}, "", frontendPath ?? `/jobs/${jobId}`);
  }

  async function handleDeleteRecentJob(job: RecentJobRecord) {
    const confirmed = window.confirm(`Delete the history record for "${job.topic}"?`);
    if (!confirmed) {
      return;
    }

    setDeletingJobId(job.jobId);
    setRecentJobsError(null);

    try {
      if (job.origin === "server") {
        await deleteJob(job.jobId);
      }
      removeJobDraft(job.jobId);
      setRecentJobs((current) => current.filter((item) => item.jobId !== job.jobId));
      setRecentJobsReloadToken((current) => current + 1);
    } catch (error) {
      setRecentJobsError(error instanceof Error ? error.message : "Unable to delete the selected history record.");
    } finally {
      setDeletingJobId(null);
    }
  }

  const jobInfo = job ?? null;
  const focusPoints = jobInfo ? formatFocusPoints(jobInfo.focusPoints) : [];
  const sourceCount = status?.source_count ?? jobInfo?.sourceCount ?? 0;
  const reportStatus = status?.report?.status ?? jobInfo?.report?.status ?? "not generated yet";
  const reportSnapshot = report ?? jobInfo?.report ?? null;
  const reportLoading = route.kind === "job" && !reportSnapshot && status?.status !== "failed";

  return (
    <div className="app-shell">
      <div className="absolute inset-0 -z-10 bg-[radial-gradient(circle_at_top_left,_rgba(102,214,255,0.18),_transparent_30%),radial-gradient(circle_at_top_right,_rgba(65,184,239,0.16),_transparent_28%),linear-gradient(180deg,_#020711_0%,_#07111f_55%,_#020711_100%)]" />
      <div className="absolute inset-0 -z-10 bg-radial-grid bg-[length:24px_24px] opacity-[0.18]" />

      <main className="mx-auto flex min-h-screen w-full max-w-[1280px] flex-col gap-8 px-6 py-8 lg:px-10">
        <header className="glass-panel flex flex-col gap-4 px-6 py-5 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <p className="eyebrow">Field Research MVP</p>
            <h1 className="headline mt-2">Research Worker</h1>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-muted">
              Input a research topic, create a job, and watch the research workflow progress while the backend
              grows toward the full report pipeline.
            </p>
          </div>

          <div className="flex flex-wrap gap-3 text-xs font-semibold uppercase tracking-[0.18em] text-accent-soft">
            <span className="chip">React + TypeScript</span>
            <span className="chip">Tailwind CSS</span>
            <span className="chip">FastAPI API</span>
          </div>
        </header>

        {route.kind === "home" ? (
          <section className="space-y-6">
            <div className="grid gap-6 lg:grid-cols-[1.15fr_0.85fr]">
              <div className="glass-panel p-6 lg:p-8">
                <div className="max-w-2xl">
                  <p className="eyebrow">Intake</p>
                  <h2 className="mt-3 text-3xl font-semibold text-text">Start with a clear research question.</h2>
                  <p className="mt-3 text-sm leading-6 text-muted">
                    This slice creates the job, persists it, and walks through a real research skeleton. Live
                    source discovery, drafting, report retrieval, and citation mapping are now in place.
                  </p>
                </div>

                <div className="mt-8">
                  <ResearchForm
                    value={form}
                    isSubmitting={isSubmitting}
                    error={submissionError}
                    onChange={setForm}
                    onSubmit={handleCreateJob}
                  />
                </div>
              </div>

              <aside className="space-y-6">
                <div className="glass-panel p-6">
                  <p className="eyebrow">What this slice does</p>
                  <ul className="mt-4 space-y-3 text-sm leading-6 text-muted">
                    <li>Creates a job through <code>POST /api/jobs</code>.</li>
                    <li>Persists the current draft in local storage for refresh-safe detail rendering.</li>
                    <li>Steps through search, fetch, cleaning, drafting, and citation mapping via the status API.</li>
                  </ul>
                </div>

                <div className="glass-panel p-6">
                  <p className="eyebrow">Recommended next slice</p>
                  <p className="mt-4 text-sm leading-6 text-muted">
                    Harden provider/runtime failures and then decide the first concrete Redis / Chroma responsibilities.
                  </p>
                </div>
              </aside>
            </div>

            <RecentJobsPanel
              jobs={recentJobs}
              loading={recentJobsLoading}
              error={recentJobsError}
              onOpenJob={openJob}
              onDeleteJob={handleDeleteRecentJob}
              onRefresh={() => setRecentJobsReloadToken((current) => current + 1)}
              deletingJobId={deletingJobId}
            />
          </section>
        ) : (
          <section className="grid gap-6 lg:grid-cols-[1.08fr_0.92fr]">
            <div className="space-y-6">
              <div className="glass-panel p-6 lg:p-8">
                <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
                  <div>
                    <p className="eyebrow">Job detail</p>
                    <h2 className="mt-3 text-3xl font-semibold text-text">{jobInfo?.topic ?? "Research job"}</h2>
                    <p className="mt-3 max-w-2xl text-sm leading-6 text-muted">
                      {jobInfo?.goal ??
                        "The job was created successfully. This panel will keep showing the current job snapshot."}
                    </p>
                  </div>

                  <div className="status-pill">{status?.status ?? "running"}</div>
                </div>

                <dl className="mt-8 grid gap-5 lg:grid-cols-2">
                  <div className="detail-card">
                    <dt>Job ID</dt>
                    <dd>{route.jobId}</dd>
                  </div>
                  <div className="detail-card">
                    <dt>Current stage</dt>
                    <dd>{status?.current_stage_label ?? "Loading workflow status..."}</dd>
                  </div>
                  <div className="detail-card">
                    <dt>Sources</dt>
                    <dd>{sourceCount}</dd>
                  </div>
                  <div className="detail-card">
                    <dt>Readable sources</dt>
                    <dd>{status?.fetched_source_count ?? jobInfo?.fetchedSourceCount ?? 0}</dd>
                  </div>
                  <div className="detail-card lg:col-span-2">
                    <dt>Focus points</dt>
                    <dd className="mt-3 flex flex-wrap gap-2">
                      {focusPoints.map((point) => (
                        <span key={point} className="chip chip-inline">
                          {point}
                        </span>
                      ))}
                    </dd>
                  </div>
                </dl>

                <div className="mt-6 flex flex-wrap gap-3">
                  <button className="ui-button" type="button" onClick={goHome}>
                    Back to intake
                  </button>
                  <a
                    className="ui-button ui-button-secondary"
                    href={status?.status_url ?? jobInfo?.statusUrl ?? "#"}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Open status API
                  </a>
                  <a
                    className="ui-button ui-button-secondary"
                    href={status?.api_url ?? jobInfo?.apiUrl ?? "#"}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Open job API
                  </a>
                </div>
              </div>

              <div className="glass-panel p-6">
                <p className="eyebrow">Saved draft</p>
                <div className="mt-4 grid gap-4 text-sm leading-6 text-muted">
                  <p>
                    <span className="font-semibold text-text">Topic:</span> {jobInfo?.topic ?? "Unknown"}
                  </p>
                  <p>
                    <span className="font-semibold text-text">Goal:</span> {jobInfo?.goal ?? "Unknown"}
                  </p>
                  <p>
                    <span className="font-semibold text-text">Created:</span>{" "}
                    {jobInfo?.createdAt ? new Date(jobInfo.createdAt).toLocaleString() : "Unknown"}
                  </p>
                  <p>
                    <span className="font-semibold text-text">Query plan:</span>{" "}
                    {status?.queries.length ?? jobInfo?.queryPlan?.length ?? 0}
                  </p>
                  <p>
                    <span className="font-semibold text-text">Failed sources:</span>{" "}
                    {status?.failed_source_count ?? jobInfo?.failedSourceCount ?? 0}
                  </p>
                  <p>
                    <span className="font-semibold text-text">Last error:</span>{" "}
                    {status?.error_message ?? jobInfo?.report?.summary ?? "None"}
                  </p>
                  <p>
                    <span className="font-semibold text-text">Report:</span> {reportStatus}
                  </p>
                </div>
              </div>

              <ResearchReport
                jobId={route.kind === "job" ? route.jobId : null}
                report={reportSnapshot}
                loading={reportLoading}
                error={reportError}
              />
            </div>

            <div className="space-y-6">
              <WorkflowTimeline
                status={status}
                loading={!status && route.kind === "job"}
                error={statusError}
                trace={trace}
                traceError={traceError}
              />
              <div className="glass-panel p-6">
                <p className="eyebrow">Current slice</p>
                <p className="mt-3 text-sm leading-6 text-muted">
                  The backend now runs query planning, search, fetch/clean, drafting, citation mapping, a dedicated
                  report retrieval endpoint, and Markdown export. SSE streaming is live, with polling preserved as fallback.
                  Provider failures now surface with actionable drafting hints instead of raw upstream noise.
                </p>
              </div>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
