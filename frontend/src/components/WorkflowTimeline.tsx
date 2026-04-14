import type { JobStatusResponse, JobTraceItem } from "../lib/types";

interface Props {
  status: JobStatusResponse | null;
  loading: boolean;
  error: string | null;
  trace: JobTraceItem[];
  traceError: string | null;
}

export function WorkflowTimeline({ status, loading, error, trace, traceError }: Props) {
  const progress = status?.progress_percent ?? (loading ? 12 : 0);
  const sources = status?.sources ?? [];
  const report = status?.report ?? null;
  const activeRoleLabel = status?.active_role_label ?? "Planner";
  const activeRole = status?.active_role ?? "planner";
  const decisionSummary = status?.decision_summary ?? "Preparing the next execution step.";
  const pendingAction = status?.pending_action ?? "Waiting for the backend to advance the workflow.";
  const planVersion = status?.plan_version ?? 1;
  const reviewIteration = status?.review_iteration ?? 0;
  const lastReviewOutcome = status?.last_review_outcome ?? "not_reviewed";

  return (
    <section className="glass-panel p-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="eyebrow">Workflow status</p>
          <h3 className="mt-2 text-2xl font-semibold text-text">
            {status?.current_stage_label ?? "Waiting for a job"}
          </h3>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            {status?.current_stage_description ??
              "Create a job to see the research workflow progress stream."}
          </p>
        </div>
        <div className="rounded-full border border-line bg-white/5 px-4 py-2 text-sm font-semibold text-accent-soft">
          {progress}%
        </div>
      </div>

      <div className="mt-5 h-2 overflow-hidden rounded-full bg-white/10">
        <div
          className="h-full rounded-full bg-gradient-to-r from-accent to-accent-soft transition-all duration-500"
          style={{ width: `${progress}%` }}
        />
      </div>

      <div className="mt-5 grid gap-3 lg:grid-cols-2">
        <div className="rounded-2xl border border-line bg-white/[0.03] p-4">
          <p className="text-sm font-semibold text-accent-soft">Active role</p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <span className="chip chip-inline">{activeRoleLabel}</span>
            <span className="text-xs uppercase tracking-[0.18em] text-muted">{activeRole}</span>
          </div>
          <p className="mt-3 text-sm leading-6 text-muted">{decisionSummary}</p>
        </div>

        <div className="rounded-2xl border border-line bg-white/[0.03] p-4">
          <p className="text-sm font-semibold text-accent-soft">Review context</p>
          <div className="mt-3 grid gap-2 text-sm leading-6 text-muted">
            <p>Plan version: {planVersion}</p>
            <p>Review iteration: {reviewIteration}</p>
            <p>Last review outcome: {lastReviewOutcome}</p>
          </div>
        </div>
      </div>

      {error ? <p className="mt-4 text-sm text-rose-200">{error}</p> : null}

      {status?.error_message ? (
        <div className="mt-4 rounded-2xl border border-rose-400/20 bg-rose-500/10 px-4 py-3 text-sm text-rose-100">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-rose-200">Action required</p>
          <p className="mt-2 whitespace-pre-wrap leading-6">{status.error_message}</p>
        </div>
      ) : null}

      <div className="mt-4 text-sm leading-6 text-muted">
        Stage {status?.current_stage_order ?? 0} of {status?.total_stages ?? 0}
      </div>

      <div className="mt-4 rounded-2xl border border-line bg-white/[0.03] p-4">
        <p className="text-sm font-semibold text-accent-soft">Pending action</p>
        <p className="mt-2 text-sm leading-6 text-muted">{pendingAction}</p>
      </div>

      <div className="mt-6 grid gap-3">
        {(status?.steps ?? []).map((step) => (
          <div
            key={step.key}
            className={`rounded-2xl border px-4 py-4 transition ${
              step.state === "current"
                ? "border-accent/40 bg-accent/10"
                : step.state === "failed"
                  ? "border-rose-400/20 bg-rose-500/10"
                  : "border-line bg-white/[0.03]"
            }`}
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-sm font-semibold text-accent-soft">{step.label}</p>
                <p className="mt-1 text-sm leading-6 text-muted">{step.description}</p>
              </div>
              <span className="rounded-full border border-line px-3 py-1 text-xs font-semibold uppercase tracking-[0.18em] text-muted">
                {step.state}
              </span>
            </div>
          </div>
        ))}
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-line bg-white/[0.03] p-4">
          <p className="text-sm font-semibold text-accent-soft">Query plan</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {(status?.queries ?? []).map((query) => (
              <span key={query} className="chip chip-inline">
                {query}
              </span>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-line bg-white/[0.03] p-4">
          <p className="text-sm font-semibold text-accent-soft">Evidence summary</p>
          <div className="mt-3 space-y-2 text-sm leading-6 text-muted">
            <p>Sources discovered: {status?.source_count ?? 0}</p>
            <p>Readable sources: {status?.fetched_source_count ?? 0}</p>
            <p>Failed sources: {status?.failed_source_count ?? 0}</p>
            <p>Report status: {report?.status ?? "not generated yet"}</p>
          </div>
        </div>
      </div>

      {sources.length > 0 ? (
        <div className="mt-6 rounded-2xl border border-line bg-white/[0.03] p-4">
          <p className="text-sm font-semibold text-accent-soft">Top sources</p>
          <div className="mt-3 space-y-3">
            {sources.slice(0, 3).map((source) => (
              <a
                key={source.id}
                className="block rounded-2xl border border-line px-4 py-3 transition hover:border-accent/40 hover:bg-white/[0.04]"
                href={source.url}
                target="_blank"
                rel="noreferrer"
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="text-sm font-semibold text-text">{source.title ?? source.url}</p>
                    <p className="mt-1 text-xs uppercase tracking-[0.18em] text-muted">
                      {source.domain ?? "unknown domain"} / {source.status}
                    </p>
                    <p className="mt-2 text-xs leading-5 text-muted">
                      {source.search_query ?? "No query metadata"} / {source.word_count} words
                    </p>
                  </div>
                  <span className="rounded-full border border-line px-3 py-1 text-xs font-semibold text-accent-soft">
                    {typeof source.search_score === "number" ? source.search_score.toFixed(2) : "n/a"}
                  </span>
                </div>
              </a>
            ))}
          </div>
        </div>
      ) : null}

      <div className="mt-6 rounded-2xl border border-line bg-white/[0.03] p-4">
        <div className="flex items-center justify-between gap-3">
          <p className="text-sm font-semibold text-accent-soft">Compact trace</p>
          <span className="text-xs uppercase tracking-[0.18em] text-muted">{trace.length} items</span>
        </div>
        {traceError ? <p className="mt-3 text-sm text-rose-200">{traceError}</p> : null}
        {trace.length > 0 ? (
          <div className="mt-3 space-y-2">
            {trace.slice(-4).map((item, index) => (
              <div key={`${item.stage}-${item.timestamp ?? index}`} className="rounded-xl border border-line bg-black/10 p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="chip chip-inline">{item.role_label ?? item.role}</span>
                  <span className="text-xs uppercase tracking-[0.18em] text-muted">{item.stage}</span>
                </div>
                <p className="mt-2 text-sm leading-6 text-text">{item.summary}</p>
                {item.metadata && Object.keys(item.metadata).length > 0 ? (
                  <p className="mt-1 text-xs leading-5 text-muted">
                    {Object.entries(item.metadata)
                      .slice(0, 2)
                      .map(([key, value]) => `${key}=${typeof value === "string" ? value : JSON.stringify(value)}`)
                      .join(" · ")}
                  </p>
                ) : null}
              </div>
            ))}
          </div>
        ) : (
          <p className="mt-3 text-sm leading-6 text-muted">Trace events will appear here as the agent advances.</p>
        )}
      </div>
    </section>
  );
}
