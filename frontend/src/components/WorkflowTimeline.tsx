import { UI_COPY, getRoleLabel, getStageCopy, getStatusLabel, getStepStateLabel } from "../lib/i18n";
import type { OutputLanguage } from "../lib/types";
import type { JobStatusResponse, JobTraceItem } from "../lib/types";

interface Props {
  language: OutputLanguage;
  status: JobStatusResponse | null;
  loading: boolean;
  error: string | null;
  trace: JobTraceItem[];
  traceError: string | null;
}

export function WorkflowTimeline({ language, status, loading, error, trace, traceError }: Props) {
  const copy = UI_COPY[language].workflow;
  const progress = status?.progress_percent ?? (loading ? 12 : 0);
  const boundedProgress = Math.max(0, Math.min(100, progress));
  const sources = status?.sources ?? [];
  const report = status?.report ?? null;
  const activeRoleLabel = getRoleLabel(status?.active_role, language, status?.active_role_label);
  const activeRole = status?.active_role ?? "planner";
  const decisionSummary = status?.decision_summary ?? copy.decisionFallback;
  const pendingAction = status?.pending_action ?? copy.pendingFallback;
  const planVersion = status?.plan_version ?? 1;
  const reviewIteration = status?.review_iteration ?? 0;
  const lastReviewOutcome = status?.last_review_outcome ?? "not_reviewed";
  const currentStage = getStageCopy(status?.current_stage, language, status?.current_stage_label, status?.current_stage_description);

  return (
    <section className="workflow-panel" aria-labelledby="workflow-title">
      <div className="section-heading">
        <div>
          <p className="panel-kicker">{copy.kicker}</p>
          <h2 id="workflow-title">{status ? currentStage.label : copy.waitingTitle}</h2>
          <p>{status ? currentStage.description : copy.waitingDescription}</p>
        </div>
        <div className="mini-readout">
          <strong>{boundedProgress}%</strong>
          <span>
            {status?.current_stage_order ?? 0}/{status?.total_stages ?? 0}
          </span>
        </div>
      </div>

      <div className="linear-progress" aria-hidden="true">
        <span style={{ width: `${boundedProgress}%` }} />
      </div>

      {error ? (
        <div className="form-alert" role="alert">
          {error}
        </div>
      ) : null}

      {status?.error_message ? (
        <div className="form-alert" role="alert">
          <strong>{copy.needAction}</strong>
          <span>{status.error_message}</span>
        </div>
      ) : null}

      <div className="workflow-split">
        <div className="role-console-inline">
          <p className="panel-kicker">{copy.roleHandoff}</p>
          <h3>{activeRoleLabel}</h3>
          <span>{activeRole}</span>
          <p>{decisionSummary}</p>
        </div>

        <div className="review-console-inline">
          <p className="panel-kicker">{copy.reviewLoop}</p>
          <dl>
            <div>
              <dt>{copy.plan}</dt>
              <dd>v{planVersion}</dd>
            </div>
            <div>
              <dt>{copy.review}</dt>
              <dd>{reviewIteration}</dd>
            </div>
            <div>
              <dt>{copy.outcome}</dt>
              <dd>{lastReviewOutcome}</dd>
            </div>
          </dl>
        </div>
      </div>

      <div className="pending-strip">
        <span>{copy.pending}</span>
        <p>{pendingAction}</p>
      </div>

      <div className="stage-ladder">
        {(status?.steps ?? []).map((step) => {
          const stepCopy = getStageCopy(step.key, language, step.label, step.description);
          return (
          <article key={step.key} className={`stage-item stage-${step.state}`}>
            <div className="stage-marker" aria-hidden="true" />
            <div>
              <div className="stage-title-row">
                <h3>{stepCopy.label}</h3>
                <span>{getStepStateLabel(step.state, language)}</span>
              </div>
              <p>{stepCopy.description}</p>
            </div>
          </article>
          );
        })}
      </div>

      <div className="evidence-grid">
        <section>
          <p className="panel-kicker">{copy.queryPlan}</p>
          <div className="query-cloud">
            {(status?.queries ?? []).length > 0 ? (
              (status?.queries ?? []).map((query) => <span key={query}>{query}</span>)
            ) : (
              <span>{copy.waitingQueries}</span>
            )}
          </div>
        </section>

        <section>
          <p className="panel-kicker">{copy.evidence}</p>
          <dl className="compact-facts">
            <div>
              <dt>{copy.discovered}</dt>
              <dd>{status?.source_count ?? 0}</dd>
            </div>
            <div>
              <dt>{copy.readable}</dt>
              <dd>{status?.fetched_source_count ?? 0}</dd>
            </div>
            <div>
              <dt>{copy.failed}</dt>
              <dd>{status?.failed_source_count ?? 0}</dd>
            </div>
            <div>
              <dt>{copy.report}</dt>
              <dd>{getStatusLabel(report?.status ?? "pending", language)}</dd>
            </div>
          </dl>
        </section>
      </div>

      {sources.length > 0 ? (
        <section className="source-stack">
          <p className="panel-kicker">{copy.topSources}</p>
          {sources.slice(0, 3).map((source) => (
            <a key={source.id} className="source-row" href={source.url} target="_blank" rel="noreferrer">
              <div>
                <h3>{source.title ?? source.url}</h3>
                <p>
                  {source.domain ?? copy.unknownDomain} / {getStatusLabel(source.status, language)} / {source.word_count} {copy.words}
                </p>
                <span>{source.search_query ?? copy.noSearchMetadata}</span>
              </div>
              <strong>{typeof source.search_score === "number" ? source.search_score.toFixed(2) : "n/a"}</strong>
            </a>
          ))}
        </section>
      ) : null}

      <section className="trace-console">
        <div className="section-heading compact-heading">
          <div>
            <p className="panel-kicker">{copy.trace}</p>
            <h2>{copy.traceTitle}</h2>
          </div>
          <span className="status-badge">{trace.length} {copy.items}</span>
        </div>
        {traceError ? <div className="form-alert">{traceError}</div> : null}
        {trace.length > 0 ? (
          <div className="trace-list">
            {trace.slice(-5).map((item, index) => (
              <article key={`${item.stage}-${item.timestamp ?? index}`} className="trace-row">
                <div>
                  <span>{getRoleLabel(item.role, language, item.role_label)}</span>
                  <strong>{item.stage}</strong>
                </div>
                <p>{item.summary}</p>
                {item.metadata && Object.keys(item.metadata).length > 0 ? (
                  <small>
                    {Object.entries(item.metadata)
                      .slice(0, 2)
                      .map(([key, value]) => `${key}=${typeof value === "string" ? value : JSON.stringify(value)}`)
                      .join(" / ")}
                  </small>
                ) : null}
              </article>
            ))}
          </div>
        ) : (
          <div className="empty-state">{copy.traceEmpty}</div>
        )}
      </section>
    </section>
  );
}
