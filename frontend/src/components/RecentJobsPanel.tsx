import type { RecentJobRecord } from "../lib/types";

interface Props {
  jobs: RecentJobRecord[];
  loading: boolean;
  error: string | null;
  onOpenJob: (jobId: string, frontendPath?: string) => void;
  onDeleteJob: (job: RecentJobRecord) => void;
  onRefresh: () => void;
  deletingJobId?: string | null;
}

function formatCreatedAt(createdAt: string | null): string {
  if (!createdAt) {
    return "Unknown creation time";
  }

  const parsed = new Date(createdAt);
  return Number.isNaN(parsed.getTime()) ? "Unknown creation time" : parsed.toLocaleString();
}

function canDeleteJob(job: RecentJobRecord): boolean {
  return job.status !== "running";
}

export function RecentJobsPanel({ jobs, loading, error, onOpenJob, onDeleteJob, onRefresh, deletingJobId }: Props) {
  return (
    <section className="glass-panel p-6 lg:p-8">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="max-w-2xl">
          <p className="eyebrow">History</p>
          <h2 className="mt-3 text-3xl font-semibold text-text">Recent jobs</h2>
          <p className="mt-3 text-sm leading-6 text-muted">
            This panel reads from the server first and uses the device cache only to fill gaps, so your history stays
            available even before the backend list is fully populated.
          </p>
        </div>

        <button className="ui-button ui-button-secondary self-start" type="button" onClick={onRefresh} disabled={loading}>
          {loading ? "Refreshing..." : "Refresh history"}
        </button>
      </div>

      {error ? (
        <div className="mt-5 rounded-2xl border border-amber-400/20 bg-amber-500/10 px-4 py-3 text-sm leading-6 text-amber-100">
          {error}
        </div>
      ) : null}

      <div className="mt-6 grid gap-4">
        {loading && jobs.length === 0 ? (
          <div className="rounded-2xl border border-line bg-white/[0.03] p-5 text-sm leading-6 text-muted">
            Loading recent jobs...
          </div>
        ) : null}

        {!loading && jobs.length === 0 ? (
          <div className="rounded-2xl border border-line bg-white/[0.03] p-5 text-sm leading-6 text-muted">
            No job history was found yet. Create a research job and it will show up here.
          </div>
        ) : null}

        {jobs.map((job) => {
          const deletionDisabled = deletingJobId === job.jobId || !canDeleteJob(job);
          return (
            <article
              key={job.jobId}
              className="rounded-2xl border border-line bg-white/[0.03] p-5 transition hover:border-accent/40 hover:bg-white/[0.05]"
            >
            <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
              <div className="max-w-3xl">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-base font-semibold text-text">{job.topic}</p>
                  <span className="chip chip-inline">{job.status}</span>
                  <span className="chip chip-inline">{job.origin === "server" ? "Server" : "Cached"}</span>
                </div>
                <p className="mt-2 text-sm leading-6 text-muted">{job.goal}</p>
                <p className="mt-3 text-xs uppercase tracking-[0.18em] text-muted">
                  {job.currentStageLabel} | {formatCreatedAt(job.createdAt)}
                </p>
              </div>

              <div className="flex flex-col items-start gap-3 lg:items-end">
                <div className="rounded-full border border-line bg-white/5 px-4 py-2 text-sm font-semibold text-accent-soft">
                  {job.progressPercent}%
                </div>
                <div className="flex flex-wrap gap-3 lg:justify-end">
                  <button
                    className="ui-button ui-button-secondary"
                    type="button"
                    onClick={() => onOpenJob(job.jobId, job.frontendPath)}
                    disabled={deletingJobId === job.jobId}
                  >
                    Reopen
                  </button>
                  <button
                    className="ui-button ui-button-secondary"
                    type="button"
                    onClick={() => onDeleteJob(job)}
                    disabled={deletionDisabled}
                  >
                    {deletingJobId === job.jobId ? "Deleting..." : "Delete"}
                  </button>
                </div>
              </div>
            </div>

            <div className="mt-4 grid gap-3 lg:grid-cols-3">
              <div className="rounded-2xl border border-line bg-black/10 px-4 py-3">
                <p className="text-xs uppercase tracking-[0.18em] text-muted">Sources</p>
                <p className="mt-2 text-sm font-semibold text-text">{job.sourceCount}</p>
              </div>
              <div className="rounded-2xl border border-line bg-black/10 px-4 py-3">
                <p className="text-xs uppercase tracking-[0.18em] text-muted">Readable</p>
                <p className="mt-2 text-sm font-semibold text-text">{job.fetchedSourceCount}</p>
              </div>
              <div className="rounded-2xl border border-line bg-black/10 px-4 py-3">
                <p className="text-xs uppercase tracking-[0.18em] text-muted">Failed</p>
                <p className="mt-2 text-sm font-semibold text-text">{job.failedSourceCount}</p>
              </div>
            </div>

            <div className="mt-4 h-2 overflow-hidden rounded-full bg-white/10">
              <div
                className="h-full rounded-full bg-gradient-to-r from-accent to-accent-soft transition-all duration-500"
                style={{ width: `${Math.max(0, Math.min(100, job.progressPercent))}%` }}
              />
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
              {(job.focusPoints.length > 0 ? job.focusPoints : ["No focus points cached"]).map((point) => (
                <span key={`${job.jobId}-${point}`} className="chip chip-inline">
                  {point}
                </span>
              ))}
            </div>

            {job.reportTitle ? (
              <p className="mt-4 text-sm leading-6 text-muted">
                Latest report: <span className="font-semibold text-text">{job.reportTitle}</span>
                {job.reportStatus ? <span className="text-accent-soft"> | {job.reportStatus}</span> : null}
              </p>
            ) : null}
            {!canDeleteJob(job) ? (
              <p className="mt-4 text-xs uppercase tracking-[0.18em] text-muted">
                This job is still running and cannot be deleted yet.
              </p>
            ) : null}
            </article>
          );
        })}
      </div>
    </section>
  );
}
