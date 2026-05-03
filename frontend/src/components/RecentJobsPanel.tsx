import { useEffect, useMemo, useState } from "react";
import { UI_COPY, getLanguageName, getStatusLabel } from "../lib/i18n";
import type { OutputLanguage } from "../lib/types";
import type { RecentJobRecord } from "../lib/types";

const HISTORY_PAGE_SIZE = 10;

interface Props {
  language: OutputLanguage;
  jobs: RecentJobRecord[];
  loading: boolean;
  error: string | null;
  onOpenJob: (jobId: string, frontendPath?: string) => void;
  onResumeJob: (jobId: string, frontendPath?: string) => void;
  onDeleteJob: (job: RecentJobRecord) => void;
  onRefresh: () => void;
  deletingJobId?: string | null;
  resumingJobId?: string | null;
}

function formatCreatedAt(createdAt: string | null, language: OutputLanguage): string {
  if (!createdAt) {
    return UI_COPY[language].unknownTime;
  }

  const parsed = new Date(createdAt);
  return Number.isNaN(parsed.getTime()) ? UI_COPY[language].unknownTime : parsed.toLocaleString();
}

function canDeleteJob(job: RecentJobRecord): boolean {
  return job.status !== "running";
}

function canResumeJob(job: RecentJobRecord): boolean {
  return job.status === "failed";
}

export function RecentJobsPanel({
  language,
  jobs,
  loading,
  error,
  onOpenJob,
  onResumeJob,
  onDeleteJob,
  onRefresh,
  deletingJobId,
  resumingJobId,
}: Props) {
  const copy = UI_COPY[language].recent;
  const [isExpanded, setIsExpanded] = useState(false);
  const [currentPage, setCurrentPage] = useState(1);
  const totalPages = Math.max(1, Math.ceil(jobs.length / HISTORY_PAGE_SIZE));
  const boundedPage = Math.min(currentPage, totalPages);
  const pageStartIndex = (boundedPage - 1) * HISTORY_PAGE_SIZE;
  const pageEndIndex = Math.min(pageStartIndex + HISTORY_PAGE_SIZE, jobs.length);
  const visibleJobs = useMemo(
    () => jobs.slice(pageStartIndex, pageEndIndex),
    [jobs, pageEndIndex, pageStartIndex]
  );
  const latestJob = jobs[0] ?? null;

  useEffect(() => {
    setCurrentPage(1);
  }, [jobs.length, language]);

  useEffect(() => {
    if (currentPage > totalPages) {
      setCurrentPage(totalPages);
    }
  }, [currentPage, totalPages]);

  return (
    <section className="history-panel" aria-labelledby="recent-jobs-title">
      <div className="section-heading">
        <div>
          <p className="panel-kicker">{copy.kicker}</p>
          <h2 id="recent-jobs-title">{copy.title}</h2>
        </div>
        <div className="history-heading-actions">
          <span className="status-badge">{copy.total(jobs.length)}</span>
          <button className="secondary-command" type="button" onClick={onRefresh} disabled={loading}>
            {loading ? copy.loading : copy.refresh}
          </button>
          <button
            className="secondary-command"
            type="button"
            onClick={() => setIsExpanded((current) => !current)}
            aria-expanded={isExpanded}
            aria-controls="recent-jobs-list"
          >
            {isExpanded ? copy.collapse : copy.expand}
          </button>
        </div>
      </div>

      {error ? (
        <div className="soft-alert" role="status">
          {error}
        </div>
      ) : null}

      {!isExpanded ? (
        <div className="history-summary-strip">
          <div>
            <span>{copy.latest}</span>
            <strong>{latestJob?.topic ?? copy.noLatest}</strong>
          </div>
          <p>{latestJob ? `${getStatusLabel(latestJob.status, language)} / ${formatCreatedAt(latestJob.createdAt, language)}` : copy.empty}</p>
        </div>
      ) : null}

      <div className="history-list" id="recent-jobs-list" hidden={!isExpanded}>
        {loading && jobs.length === 0 ? <div className="empty-state">{copy.loadingEmpty}</div> : null}

        {!loading && jobs.length === 0 ? <div className="empty-state">{copy.empty}</div> : null}

        {visibleJobs.map((job) => {
          const deletionDisabled = deletingJobId === job.jobId || !canDeleteJob(job);
          const resumeDisabled = resumingJobId === job.jobId || !canResumeJob(job);
          const progress = Math.max(0, Math.min(100, job.progressPercent));

          return (
            <article key={job.jobId} className="history-row">
              <div className="history-main">
                <div className="history-title-row">
                  <h3>{job.topic}</h3>
                  <span className="status-badge">{getStatusLabel(job.status, language)}</span>
                  <span className="origin-badge">{job.origin === "server" ? copy.server : copy.cache}</span>
                  <span className="origin-badge">{getLanguageName(job.outputLanguage ?? "zh", language)}</span>
                </div>
                <p>{job.goal}</p>
                <div className="history-meta">
                  <span>{job.currentStageLabel}</span>
                  <span>{formatCreatedAt(job.createdAt, language)}</span>
                </div>
              </div>

              <div className="history-side">
                <strong>{progress}%</strong>
                <div className="history-actions">
                  <button
                    className="secondary-command"
                    type="button"
                    onClick={() => onOpenJob(job.jobId, job.frontendPath)}
                    disabled={deletingJobId === job.jobId}
                  >
                    {copy.open}
                  </button>
                  {canResumeJob(job) ? (
                    <button
                      className="secondary-command resume-secondary-command"
                      type="button"
                      onClick={() => onResumeJob(job.jobId, job.frontendPath)}
                      disabled={resumeDisabled}
                    >
                      {resumingJobId === job.jobId ? copy.resuming : copy.resume}
                    </button>
                  ) : null}
                  <button
                    className="secondary-command danger-command"
                    type="button"
                    onClick={() => onDeleteJob(job)}
                    disabled={deletionDisabled}
                    title={!canDeleteJob(job) ? copy.runningDeleteDisabled : undefined}
                  >
                    {deletingJobId === job.jobId ? copy.deleting : copy.delete}
                  </button>
                </div>
              </div>

              <div className="history-progress" aria-hidden="true">
                <span style={{ width: `${progress}%` }} />
              </div>

              <dl className="history-stats">
                <div>
                  <dt>{copy.sources}</dt>
                  <dd>{job.sourceCount}</dd>
                </div>
                <div>
                  <dt>{copy.readable}</dt>
                  <dd>{job.fetchedSourceCount}</dd>
                </div>
                <div>
                  <dt>{copy.failed}</dt>
                  <dd>{job.failedSourceCount}</dd>
                </div>
              </dl>

              <div className="focus-rail compact">
                {(job.focusPoints.length > 0 ? job.focusPoints : [copy.noFocus]).map((point) => (
                  <span key={`${job.jobId}-${point}`} className="focus-chip">
                    {point}
                  </span>
                ))}
              </div>

              {job.reportTitle ? (
                <p className="history-report">
                  {copy.latestReport}<strong>{job.reportTitle}</strong>
                  {job.reportStatus ? <span> / {getStatusLabel(job.reportStatus, language)}</span> : null}
                </p>
              ) : null}
            </article>
          );
        })}
      </div>

      {isExpanded && jobs.length > HISTORY_PAGE_SIZE ? (
        <div className="history-pagination" aria-label={copy.pageStatus(boundedPage, totalPages)}>
          <button
            className="secondary-command"
            type="button"
            onClick={() => setCurrentPage((page) => Math.max(1, page - 1))}
            disabled={boundedPage <= 1}
          >
            {copy.previousPage}
          </button>
          <div>
            <strong>{copy.pageStatus(boundedPage, totalPages)}</strong>
            <span>{copy.rangeStatus(pageStartIndex + 1, pageEndIndex, jobs.length)}</span>
          </div>
          <button
            className="secondary-command"
            type="button"
            onClick={() => setCurrentPage((page) => Math.min(totalPages, page + 1))}
            disabled={boundedPage >= totalPages}
          >
            {copy.nextPage}
          </button>
        </div>
      ) : null}
    </section>
  );
}
