import { useEffect, useRef, useState } from "react";
import { RecentJobsPanel } from "./components/RecentJobsPanel";
import { ResearchForm } from "./components/ResearchForm";
import { ResearchReport } from "./components/ResearchReport";
import { SignalField } from "./components/SignalField";
import { WorkflowTimeline } from "./components/WorkflowTimeline";
import { createJob, deleteJob, getCurrentUser, getJob, getJobEventsUrl, getJobReport, getJobStatus, getJobTrace, getJobs, login, logout, register, resumeJob } from "./lib/api";
import { UI_COPY, getLanguageName, getRoleLabel, getStatusLabel, getStageCopy } from "./lib/i18n";
import { clearJobDrafts, listJobDrafts, loadJobDraft, loadOutputLanguage, removeJobDraft, saveJobDraft, saveOutputLanguage } from "./lib/storage";
import type {
  AuthUser,
  JobDetailResponse,
  JobListItemResponse,
  JobStatusResponse,
  JobTraceItem,
  OutputLanguage,
  RecentJobRecord,
  ReportSnapshot,
  ResearchFormState,
  SavedJobDraft,
} from "./lib/types";

type RouteState = { kind: "home" } | { kind: "job"; jobId: string };
type AuthMode = "login" | "register";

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

function formatFocusPoints(points: string[], language: OutputLanguage): string[] {
  return points.length > 0 ? points : [UI_COPY[language].noFocusPoints];
}

function safeParseDate(value: string | null | undefined): number {
  if (!value) {
    return 0;
  }

  const parsed = Date.parse(value);
  return Number.isNaN(parsed) ? 0 : parsed;
}

function formatDateTime(value: string | null | undefined, language: OutputLanguage): string {
  if (!value) {
    return UI_COPY[language].unknownTime;
  }

  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? UI_COPY[language].unknownTime : parsed.toLocaleString();
}

function jobListItemToRecentJob(job: JobListItemResponse, language: OutputLanguage): RecentJobRecord {
  const stageCopy = getStageCopy(job.current_stage, language, job.current_stage_label ?? job.current_stage);
  return {
    jobId: job.id,
    topic: job.topic,
    goal: job.goal,
    focusPoints: job.focus_points ?? [],
    createdAt: job.created_at ?? job.createdAt ?? job.updated_at ?? job.updatedAt ?? null,
    status: job.status ?? job.report?.status ?? "unknown",
    currentStageLabel: stageCopy.label,
    progressPercent: job.progress_percent ?? 0,
    outputLanguage: job.output_language ?? "zh",
    sourceCount: job.source_count ?? 0,
    fetchedSourceCount: job.fetched_source_count ?? 0,
    failedSourceCount: job.failed_source_count ?? 0,
    reportTitle: job.report?.title ?? job.report_title ?? null,
    reportStatus: job.report?.status ?? job.report_status ?? null,
    frontendPath: job.frontend_path ?? `/jobs/${job.id}`,
    origin: "server",
  };
}

function savedDraftToRecentJob(draft: SavedJobDraft, language: OutputLanguage): RecentJobRecord {
  return {
    jobId: draft.jobId,
    topic: draft.topic,
    goal: draft.goal,
    focusPoints: draft.focusPoints,
    createdAt: draft.createdAt ?? null,
    status: draft.status ?? draft.report?.status ?? "cached",
    currentStageLabel: draft.currentStageLabel ?? (draft.queryPlan?.length ? UI_COPY[language].savedResearchDraft : UI_COPY[language].savedDraft),
    progressPercent: draft.progressPercent ?? (draft.report ? 100 : 0),
    outputLanguage: draft.outputLanguage ?? "zh",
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
    outputLanguage: next.outputLanguage ?? base.outputLanguage,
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

function mergeRecentJobs(serverJobs: JobListItemResponse[], cachedDrafts: SavedJobDraft[], language: OutputLanguage): RecentJobRecord[] {
  const merged = new Map<string, RecentJobRecord>();

  for (const draft of cachedDrafts) {
    const recent = savedDraftToRecentJob(draft, language);
    merged.set(recent.jobId, recent);
  }

  for (const job of serverJobs) {
    const recent = jobListItemToRecentJob(job, language);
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
    outputLanguage: status?.output_language ?? job.output_language ?? "zh",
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
  const [outputLanguage, setOutputLanguage] = useState<OutputLanguage>(() => loadOutputLanguage());
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [authMode, setAuthMode] = useState<AuthMode>("login");
  const [authForm, setAuthForm] = useState({ email: "", password: "", displayName: "" });
  const [authError, setAuthError] = useState<string | null>(null);
  const [authSubmitting, setAuthSubmitting] = useState(false);
  const [recentJobs, setRecentJobs] = useState<RecentJobRecord[]>([]);
  const [recentJobsLoading, setRecentJobsLoading] = useState(false);
  const [recentJobsError, setRecentJobsError] = useState<string | null>(null);
  const [recentJobsReloadToken, setRecentJobsReloadToken] = useState(0);
  const [deletingJobId, setDeletingJobId] = useState<string | null>(null);
  const [resumingJobId, setResumingJobId] = useState<string | null>(null);
  const [jobReloadToken, setJobReloadToken] = useState(0);
  const [job, setJob] = useState<SavedJobDraft | null>(null);
  const [status, setStatus] = useState<JobStatusResponse | null>(null);
  const [report, setReport] = useState<ReportSnapshot | null>(null);
  const [trace, setTrace] = useState<JobTraceItem[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submissionError, setSubmissionError] = useState<string | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [reportError, setReportError] = useState<string | null>(null);
  const [traceError, setTraceError] = useState<string | null>(null);
  const [resumeError, setResumeError] = useState<string | null>(null);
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
    saveOutputLanguage(outputLanguage);
  }, [outputLanguage]);

  useEffect(() => {
    let cancelled = false;

    async function loadSession() {
      setAuthLoading(true);
      try {
        const user = await getCurrentUser();
        if (!cancelled) {
          setCurrentUser(user);
          setAuthError(null);
        }
      } catch {
        if (!cancelled) {
          setCurrentUser(null);
          setAuthError(UI_COPY[outputLanguage].auth.sessionExpired);
        }
      } finally {
        if (!cancelled) {
          setAuthLoading(false);
        }
      }
    }

    void loadSession();

    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (authLoading || currentUser === null || route.kind !== "home") {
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

        setRecentJobs(mergeRecentJobs(serverJobs, cachedDrafts, outputLanguage));
        if (cachedDrafts.length > 0 && serverJobs.length === 0) {
          setRecentJobsError(UI_COPY[outputLanguage].serverHistoryFallback);
        }
      } catch (error) {
        if (cancelled) {
          return;
        }

        const cachedDrafts = listJobDrafts();
        setRecentJobs(mergeRecentJobs([], cachedDrafts, outputLanguage));
        setRecentJobsError(
          cachedDrafts.length > 0
            ? `${UI_COPY[outputLanguage].cachedHistoryPrefix}${error instanceof Error ? ` ${error.message}` : ""}`
            : error instanceof Error
              ? error.message
              : UI_COPY[outputLanguage].readHistoryError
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
  }, [authLoading, currentUser, route.kind, recentJobsReloadToken, outputLanguage]);

  useEffect(() => {
    if (authLoading || currentUser === null) {
      return;
    }

    const activeJobId = route.kind === "job" ? route.jobId : null;

    if (activeJobId === null) {
      setJob(null);
      setStatus(null);
      setStatusError(null);
      setReport(null);
      setReportError(null);
      setTrace([]);
      setTraceError(null);
      setResumeError(null);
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
    setResumeError(null);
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
          const message = error instanceof Error ? error.message : UI_COPY[outputLanguage].readReportError;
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
          const message = error instanceof Error ? error.message : UI_COPY[outputLanguage].readTraceError;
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
          setStatusError(error instanceof Error ? error.message : UI_COPY[outputLanguage].readStatusError);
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
        eventSource = new EventSource(getJobEventsUrl(currentJobId), { withCredentials: true });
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
            setStatusError(error instanceof Error ? error.message : UI_COPY[outputLanguage].parseSseError);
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
  }, [authLoading, currentUser, route, outputLanguage, jobReloadToken]);

  async function handleAuthSubmit() {
    setAuthError(null);
    setAuthSubmitting(true);

    try {
      const payload = {
        email: authForm.email.trim(),
        password: authForm.password,
      };
      const response =
        authMode === "register"
          ? await register({ ...payload, display_name: authForm.displayName.trim() || null })
          : await login(payload);
      setCurrentUser(response.user);
      setAuthForm({ email: "", password: "", displayName: "" });
      setRecentJobsReloadToken((current) => current + 1);
    } catch (error) {
      setAuthError(
        error instanceof Error
          ? error.message
          : authMode === "register"
            ? UI_COPY[outputLanguage].auth.registerFailed
            : UI_COPY[outputLanguage].auth.loginFailed
      );
    } finally {
      setAuthSubmitting(false);
    }
  }

  async function handleLogout() {
    try {
      await logout();
    } finally {
      clearJobDrafts();
      setCurrentUser(null);
      setRecentJobs([]);
      setJob(null);
      setStatus(null);
      setReport(null);
      setTrace([]);
      setRoute({ kind: "home" });
      window.history.pushState({}, "", "/");
    }
  }

  async function handleCreateJob() {
    setSubmissionError(null);
    setIsSubmitting(true);

    try {
      const focusPoints = focusPointsToArray(form.focusPointsText);
      if (focusPoints.length === 0) {
        throw new Error(UI_COPY[outputLanguage].createFocusError);
      }

      const createPayload = {
        topic: form.topic.trim(),
        goal: form.goal.trim(),
        focus_points: focusPoints,
        output_language: outputLanguage,
      };
      const response = await createJob(createPayload);

      const snapshot: SavedJobDraft = {
        jobId: response.job_id,
        topic: form.topic.trim(),
        goal: form.goal.trim(),
        focusPoints,
        createdAt: new Date().toISOString(),
        status: response.status,
        currentStageLabel: response.current_stage,
        progressPercent: response.progress_percent,
        outputLanguage: response.output_language ?? outputLanguage,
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
      setSubmissionError(error instanceof Error ? error.message : UI_COPY[outputLanguage].createJobError);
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

  async function handleDeleteRecentJob(jobToDelete: RecentJobRecord) {
    const confirmed = window.confirm(UI_COPY[outputLanguage].deleteConfirm(jobToDelete.topic));
    if (!confirmed) {
      return;
    }

    setDeletingJobId(jobToDelete.jobId);
    setRecentJobsError(null);

    try {
      if (jobToDelete.origin === "server") {
        await deleteJob(jobToDelete.jobId);
      }
      removeJobDraft(jobToDelete.jobId);
      setRecentJobs((current) => current.filter((item) => item.jobId !== jobToDelete.jobId));
      setRecentJobsReloadToken((current) => current + 1);
    } catch (error) {
      setRecentJobsError(error instanceof Error ? error.message : UI_COPY[outputLanguage].deleteHistoryError);
    } finally {
      setDeletingJobId(null);
    }
  }

  async function handleResumeJob(jobId: string, frontendPath?: string) {
    setResumingJobId(jobId);
    setResumeError(null);
    setStatusError(null);

    try {
      const nextStatus = await resumeJob(jobId);
      setStatus(nextStatus);
      setRecentJobsReloadToken((current) => current + 1);
      if (route.kind !== "job" || route.jobId !== jobId) {
        setRoute({ kind: "job", jobId });
        window.history.pushState({}, "", frontendPath ?? `/jobs/${jobId}`);
      }
      setJobReloadToken((current) => current + 1);
    } catch (error) {
      const message = error instanceof Error ? error.message : UI_COPY[outputLanguage].resumeJobError;
      setResumeError(message);
      if (route.kind !== "job") {
        setRecentJobsError(message);
      }
    } finally {
      setResumingJobId(null);
    }
  }

  const copy = UI_COPY[outputLanguage];
  if (authLoading || currentUser === null) {
    const authCopy = copy.auth;
    const isRegistering = authMode === "register";

    return (
      <div className="app-shell auth-shell">
        <SignalField mode="hero" />
        <div className="vignette-layer" aria-hidden="true" />
        <div className="scan-layer" aria-hidden="true" />

        <header className="top-nav">
          <div className="brand-lockup auth-brand" aria-label="Research Worker">
            <span className="brand-name">Research Worker</span>
            <span className="brand-caption">{copy.brandCaption}</span>
          </div>
          <div className="nav-tools">
            <div className="global-language-control" aria-label={copy.globalLanguage}>
              <span>{copy.globalLanguage}</span>
              <div className="language-segments">
                <button
                  type="button"
                  className={outputLanguage === "zh" ? "is-selected" : ""}
                  onClick={() => setOutputLanguage("zh")}
                  aria-pressed={outputLanguage === "zh"}
                >
                  中文
                </button>
                <button
                  type="button"
                  className={outputLanguage === "en" ? "is-selected" : ""}
                  onClick={() => setOutputLanguage("en")}
                  aria-pressed={outputLanguage === "en"}
                >
                  English
                </button>
              </div>
            </div>
          </div>
        </header>

        <main className="auth-main">
          <section className="auth-panel">
            <p className="microcopy">{authCopy.kicker}</p>
            <h1>{authCopy.title}</h1>
            <p>{authLoading ? authCopy.loading : authCopy.subtitle}</p>

            {!authLoading ? (
              <form
                className="auth-form"
                onSubmit={(event) => {
                  event.preventDefault();
                  void handleAuthSubmit();
                }}
              >
                <label>
                  <span>{authCopy.email}</span>
                  <input
                    type="email"
                    value={authForm.email}
                    placeholder={authCopy.emailPlaceholder}
                    autoComplete="email"
                    onChange={(event) => setAuthForm((current) => ({ ...current, email: event.target.value }))}
                    required
                  />
                </label>
                {isRegistering ? (
                  <label>
                    <span>{authCopy.displayName}</span>
                    <input
                      type="text"
                      value={authForm.displayName}
                      placeholder={authCopy.displayNamePlaceholder}
                      autoComplete="name"
                      onChange={(event) => setAuthForm((current) => ({ ...current, displayName: event.target.value }))}
                    />
                  </label>
                ) : null}
                <label>
                  <span>{authCopy.password}</span>
                  <input
                    type="password"
                    value={authForm.password}
                    placeholder={authCopy.passwordPlaceholder}
                    autoComplete={isRegistering ? "new-password" : "current-password"}
                    minLength={isRegistering ? 8 : 1}
                    onChange={(event) => setAuthForm((current) => ({ ...current, password: event.target.value }))}
                    required
                  />
                </label>
                {authError ? (
                  <div className="form-error" role="alert">
                    {authError}
                  </div>
                ) : null}
                <button className="primary-command" type="submit" disabled={authSubmitting}>
                  {authSubmitting ? authCopy.submitting : isRegistering ? authCopy.submitRegister : authCopy.submitLogin}
                  <span aria-hidden="true">-&gt;</span>
                </button>
                <button
                  className="text-button auth-mode-switch"
                  type="button"
                  onClick={() => {
                    setAuthMode(isRegistering ? "login" : "register");
                    setAuthError(null);
                  }}
                >
                  {isRegistering ? authCopy.switchToLogin : authCopy.switchToRegister}
                </button>
              </form>
            ) : null}
          </section>
        </main>
      </div>
    );
  }

  const jobInfo = job ?? null;
  const focusPoints = jobInfo ? formatFocusPoints(jobInfo.focusPoints, outputLanguage) : [];
  const progress = Math.max(0, Math.min(100, status?.progress_percent ?? jobInfo?.progressPercent ?? 0));
  const sourceCount = status?.source_count ?? jobInfo?.sourceCount ?? 0;
  const readableSourceCount = status?.fetched_source_count ?? jobInfo?.fetchedSourceCount ?? 0;
  const failedSourceCount = status?.failed_source_count ?? jobInfo?.failedSourceCount ?? 0;
  const queryCount = status?.queries.length ?? jobInfo?.queryPlan?.length ?? 0;
  const reportStatus = status?.report?.status ?? jobInfo?.report?.status ?? "not_generated_yet";
  const currentOutputLanguage = status?.output_language ?? jobInfo?.outputLanguage ?? outputLanguage;
  const currentStageCopy = getStageCopy(status?.current_stage, outputLanguage, status?.current_stage_label ?? jobInfo?.currentStageLabel);
  const activeRoleLabel = getRoleLabel(status?.active_role, outputLanguage, status?.active_role_label);
  const reportSnapshot = report ?? jobInfo?.report ?? null;
  const reportLoading = route.kind === "job" && !reportSnapshot && status?.status !== "failed";
  const activeRouteJobId = route.kind === "job" ? route.jobId : null;
  const canResumeCurrentJob = activeRouteJobId !== null && (status?.status ?? jobInfo?.status) === "failed";
  const recentSourceTotal = recentJobs.reduce((total, item) => total + item.sourceCount, 0);
  const runningRecentJobs = recentJobs.filter((item) => item.status === "running").length;
  const progressDialStyle = {
    background: `conic-gradient(#e6ff69 ${progress * 3.6}deg, rgba(255, 255, 255, 0.08) 0deg)`,
  };

  return (
    <div className="app-shell">
      <SignalField mode={route.kind === "home" ? "hero" : "ambient"} />
      <div className="vignette-layer" aria-hidden="true" />
      <div className="scan-layer" aria-hidden="true" />

      <header className="top-nav">
        <button className="brand-lockup" type="button" onClick={goHome} aria-label={copy.job.back}>
          <span className="brand-name">Research Worker</span>
          <span className="brand-caption">{copy.brandCaption}</span>
        </button>
        <div className="nav-status" aria-live="polite">
          <span className="status-dot" aria-hidden="true" />
          {route.kind === "home" ? copy.navHome : copy.navJob}
        </div>
        <div className="nav-tools">
          <div className="global-language-control" aria-label={copy.globalLanguage}>
            <span>{copy.globalLanguage}</span>
            <div className="language-segments">
              <button
                type="button"
                className={outputLanguage === "zh" ? "is-selected" : ""}
                onClick={() => setOutputLanguage("zh")}
                aria-pressed={outputLanguage === "zh"}
              >
                中文
              </button>
              <button
                type="button"
                className={outputLanguage === "en" ? "is-selected" : ""}
                onClick={() => setOutputLanguage("en")}
                aria-pressed={outputLanguage === "en"}
              >
                English
              </button>
            </div>
          </div>
          <div className="account-chip">
            <span>{currentUser.display_name || currentUser.email}</span>
            <button type="button" onClick={() => void handleLogout()}>
              {copy.auth.logout}
            </button>
          </div>
          <div className="nav-readout">
            <span>{recentJobs.length} {copy.jobsUnit}</span>
            <span>{route.kind === "job" ? `${progress}%` : `${runningRecentJobs} ${copy.runningUnit}`}</span>
          </div>
        </div>
      </header>

      <main className="app-main">
        {route.kind === "home" ? (
          <section className="launch-layout">
            <div className="launch-hero">
              <p className="microcopy">{copy.hero.micro}</p>
              <h1 className="hero-title">
                <span>{copy.hero.title}</span>
                <span className="hero-title-sub">{copy.hero.subtitle}</span>
              </h1>
              <p className="hero-lede">{copy.hero.lede}</p>

              <div className="hero-token-board" aria-label={copy.hero.boardAria}>
                <div>
                  <span className="board-label">{copy.hero.recentJobs}</span>
                  <strong>{String(recentJobs.length).padStart(2, "0")}</strong>
                </div>
                <div>
                  <span className="board-label">{copy.hero.sources}</span>
                  <strong>{String(recentSourceTotal).padStart(2, "0")}</strong>
                </div>
                <div>
                  <span className="board-label">{copy.hero.live}</span>
                  <strong>{String(runningRecentJobs).padStart(2, "0")}</strong>
                </div>
              </div>
            </div>

            <div className="launch-console" id="launch-console">
              <div className="console-topline">
                <span>{copy.launch.title}</span>
                <span>{copy.launch.apiOnline}</span>
              </div>
              <ResearchForm
                language={outputLanguage}
                value={form}
                isSubmitting={isSubmitting}
                error={submissionError}
                onChange={setForm}
                onSubmit={handleCreateJob}
              />
            </div>

            <RecentJobsPanel
              language={outputLanguage}
              jobs={recentJobs}
              loading={recentJobsLoading}
              error={recentJobsError}
              onOpenJob={openJob}
              onResumeJob={handleResumeJob}
              onDeleteJob={handleDeleteRecentJob}
              onRefresh={() => setRecentJobsReloadToken((current) => current + 1)}
              deletingJobId={deletingJobId}
              resumingJobId={resumingJobId}
            />
          </section>
        ) : (
          <section className="control-room">
            <div className="job-command">
              <div className="job-command-copy">
                <button className="text-button" type="button" onClick={goHome}>
                  {copy.job.back}
                </button>
                <p className="microcopy">{copy.job.room}</p>
                <h1>{jobInfo?.topic ?? copy.job.loadingTitle}</h1>
                <p>{jobInfo?.goal ?? copy.job.loadingGoal}</p>
                <div className="focus-rail">
                  {focusPoints.map((point) => (
                    <span key={point} className="focus-chip">
                      {point}
                    </span>
                  ))}
                </div>
                {canResumeCurrentJob ? (
                  <div className="resume-console" role="status">
                    <div>
                      <strong>{copy.job.resumeTitle}</strong>
                      <span>{copy.job.resumeHint(currentStageCopy.label ?? status?.current_stage ?? copy.unknownStage)}</span>
                    </div>
                    <button
                      className="primary-command resume-command"
                      type="button"
                      onClick={() => activeRouteJobId && void handleResumeJob(activeRouteJobId, `/jobs/${activeRouteJobId}`)}
                      disabled={activeRouteJobId === null || resumingJobId === activeRouteJobId}
                    >
                      {resumingJobId === activeRouteJobId ? copy.job.resuming : copy.job.resume}
                    </button>
                  </div>
                ) : null}
                {resumeError && route.kind === "job" ? (
                  <div className="soft-alert" role="alert">
                    {resumeError}
                  </div>
                ) : null}
              </div>

              <div className="progress-dial" style={progressDialStyle} aria-label={copy.job.progressAria(progress)}>
                <div>
                  <strong>{progress}</strong>
                  <span>%</span>
                </div>
                <em>{getStatusLabel(status?.status ?? jobInfo?.status, outputLanguage)}</em>
              </div>
            </div>

            <dl className="telemetry-strip">
              <div>
                <dt>{copy.job.currentStage}</dt>
                <dd>{currentStageCopy.label ?? copy.job.syncing}</dd>
              </div>
              <div>
                <dt>{copy.job.evidenceSources}</dt>
                <dd>{sourceCount}</dd>
              </div>
              <div>
                <dt>{copy.job.readableSources}</dt>
                <dd>{readableSourceCount}</dd>
              </div>
              <div>
                <dt>{copy.job.queries}</dt>
                <dd>{queryCount}</dd>
              </div>
            </dl>

            <div className="workspace-grid">
              <div className="workspace-main">
                <WorkflowTimeline
                  language={outputLanguage}
                  status={status}
                  loading={!status && route.kind === "job"}
                  error={statusError}
                  trace={trace}
                  traceError={traceError}
                />
                <ResearchReport
                  language={outputLanguage}
                  jobId={route.kind === "job" ? route.jobId : null}
                  report={reportSnapshot}
                  loading={reportLoading}
                  error={reportError}
                />
              </div>

              <aside className="workspace-side">
                <section className="side-panel role-panel">
                  <p className="panel-kicker">{copy.job.activeRole}</p>
                  <h2>{activeRoleLabel}</h2>
                  <p>{status?.decision_summary ?? copy.job.roleDecisionFallback}</p>
                  <div className="role-grid">
                    <span>{copy.workflow.plan} v{status?.plan_version ?? 1}</span>
                    <span>{copy.workflow.review} {status?.review_iteration ?? 0}</span>
                    <span>{status?.last_review_outcome ?? copy.job.notReviewed}</span>
                  </div>
                </section>

                <section className="side-panel snapshot-panel">
                  <p className="panel-kicker">{copy.job.snapshot}</p>
                  <dl>
                    <div>
                      <dt>{copy.job.jobId}</dt>
                      <dd>{route.jobId}</dd>
                    </div>
                    <div>
                      <dt>{copy.job.createdAt}</dt>
                      <dd>{formatDateTime(jobInfo?.createdAt, outputLanguage)}</dd>
                    </div>
                    <div>
                      <dt>{copy.job.failedSources}</dt>
                      <dd>{failedSourceCount}</dd>
                    </div>
                    <div>
                      <dt>{copy.job.reportStatus}</dt>
                      <dd>{getStatusLabel(reportStatus, outputLanguage)}</dd>
                    </div>
                    <div>
                      <dt>{copy.job.outputLanguage}</dt>
                      <dd>{getLanguageName(currentOutputLanguage, outputLanguage)}</dd>
                    </div>
                  </dl>
                </section>

                {(status?.status_url ?? jobInfo?.statusUrl ?? status?.api_url ?? jobInfo?.apiUrl) ? (
                  <section className="side-panel dev-panel">
                    <p className="panel-kicker">{copy.job.developer}</p>
                    <div className="dev-link-list">
                      {(status?.status_url ?? jobInfo?.statusUrl) ? (
                        <a href={status?.status_url ?? jobInfo?.statusUrl} target="_blank" rel="noreferrer">
                          Status API
                        </a>
                      ) : null}
                      {(status?.api_url ?? jobInfo?.apiUrl) ? (
                        <a href={status?.api_url ?? jobInfo?.apiUrl} target="_blank" rel="noreferrer">
                          Job API
                        </a>
                      ) : null}
                    </div>
                  </section>
                ) : null}
              </aside>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
