import type { ReactNode } from "react";
import type { JobReportResponse, ReportEvidenceItem, ReportSnapshot } from "../lib/types";
import { getJobReportDownloadUrl } from "../lib/api";
import { PresentationExportPanel } from "./PresentationExportPanel";

interface Props {
  jobId: string | null;
  report: ReportSnapshot | null;
  loading: boolean;
  error: string | null;
}

type MarkdownBlock =
  | { type: "heading"; level: 1 | 2 | 3; text: string }
  | { type: "paragraph"; text: string }
  | { type: "unordered-list"; items: string[] }
  | { type: "ordered-list"; items: string[] }
  | { type: "code"; text: string };

type CitationEntryWithLegacyFields = JobReportResponse["citation_map"][number] & {
  source_ids?: string[];
  source_urls?: string[];
  source_titles?: string[];
};

function isFullReport(report: ReportSnapshot | null): report is JobReportResponse {
  return Boolean(report && "markdown_content" in report);
}

function getEvidenceItems(entry: CitationEntryWithLegacyFields): ReportEvidenceItem[] {
  if (entry.evidence_items?.length) {
    return entry.evidence_items;
  }

  const sourceIds = entry.source_ids ?? [];
  const sourceUrls = entry.source_urls ?? [];
  const sourceTitles = entry.source_titles ?? [];

  return sourceIds.map((sourceId, index) => ({
    label: sourceId,
    source_id: sourceId,
    source_title: sourceTitles[index] ?? sourceId,
    source_url: sourceUrls[index] ?? "",
  }));
}

function parseMarkdown(markdown: string): MarkdownBlock[] {
  const blocks: MarkdownBlock[] = [];
  const lines = markdown.split(/\r?\n/);
  let paragraph: string[] = [];
  let listType: "unordered-list" | "ordered-list" | null = null;
  let listItems: string[] = [];
  let codeLines: string[] | null = null;

  const flushParagraph = () => {
    if (paragraph.length > 0) {
      blocks.push({ type: "paragraph", text: paragraph.join(" ") });
      paragraph = [];
    }
  };

  const flushList = () => {
    if (listType && listItems.length > 0) {
      blocks.push({ type: listType, items: listItems });
    }
    listType = null;
    listItems = [];
  };

  for (const rawLine of lines) {
    const line = rawLine.trimEnd();

    if (codeLines) {
      if (line.startsWith("```")) {
        blocks.push({ type: "code", text: codeLines.join("\n") });
        codeLines = null;
      } else {
        codeLines.push(rawLine);
      }
      continue;
    }

    if (line.startsWith("```")) {
      flushParagraph();
      flushList();
      codeLines = [];
      continue;
    }

    if (!line.trim()) {
      flushParagraph();
      flushList();
      continue;
    }

    const headingMatch = line.match(/^(#{1,3})\s+(.*)$/);
    if (headingMatch) {
      flushParagraph();
      flushList();
      blocks.push({
        type: "heading",
        level: headingMatch[1].length as 1 | 2 | 3,
        text: headingMatch[2].trim(),
      });
      continue;
    }

    const unorderedMatch = line.match(/^[*-]\s+(.*)$/);
    if (unorderedMatch) {
      flushParagraph();
      if (listType && listType !== "unordered-list") {
        flushList();
      }
      listType = "unordered-list";
      listItems.push(unorderedMatch[1].trim());
      continue;
    }

    const orderedMatch = line.match(/^\d+\.\s+(.*)$/);
    if (orderedMatch) {
      flushParagraph();
      if (listType && listType !== "ordered-list") {
        flushList();
      }
      listType = "ordered-list";
      listItems.push(orderedMatch[1].trim());
      continue;
    }

    flushList();
    paragraph.push(line.trim());
  }

  flushParagraph();
  flushList();

  if (codeLines && codeLines.length > 0) {
    blocks.push({ type: "code", text: codeLines.join("\n") });
  }

  return blocks;
}

function renderMarkdown(markdown: string): ReactNode[] {
  const blocks = parseMarkdown(markdown);
  return blocks.map((block, index) => {
    if (block.type === "heading") {
      const className = block.level === 1 ? "text-2xl font-semibold text-text" : block.level === 2 ? "text-xl font-semibold text-text" : "text-lg font-semibold text-text";
      const marginClass = index > 0 ? "mt-6" : "";
      const Tag: "h1" | "h2" | "h3" = block.level === 1 ? "h1" : block.level === 2 ? "h2" : "h3";
      return (
        <Tag key={`${block.type}-${index}`} className={`${className} ${marginClass}`.trim()}>
          {block.text}
        </Tag>
      );
    }

    if (block.type === "paragraph") {
      return (
        <p key={`${block.type}-${index}`} className="text-sm leading-7 text-muted">
          {block.text}
        </p>
      );
    }

    if (block.type === "unordered-list") {
      return (
        <ul key={`${block.type}-${index}`} className="space-y-2 text-sm leading-7 text-muted">
          {block.items.map((item, itemIndex) => (
            <li key={`${index}-${itemIndex}`} className="flex gap-3">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-accent" />
              <span>{item}</span>
            </li>
          ))}
        </ul>
      );
    }

    if (block.type === "ordered-list") {
      return (
        <ol key={`${block.type}-${index}`} className="space-y-2 text-sm leading-7 text-muted">
          {block.items.map((item, itemIndex) => (
            <li key={`${index}-${itemIndex}`} className="flex gap-3">
              <span className="font-semibold text-accent-soft">{itemIndex + 1}.</span>
              <span>{item}</span>
            </li>
          ))}
        </ol>
      );
    }

    return (
      <pre
        key={`${block.type}-${index}`}
        className="overflow-x-auto rounded-2xl border border-line bg-black/20 p-4 text-xs leading-6 text-accent-soft"
      >
        <code>{block.text}</code>
      </pre>
    );
  });
}

export function ResearchReport({ jobId, report, loading, error }: Props) {
  const fullReport = isFullReport(report) ? report : null;
  const reportDownloadUrl = jobId ? getJobReportDownloadUrl(jobId) : null;
  const reviewSummary = report?.review_summary ?? fullReport?.review_summary ?? null;
  const coverageGaps = report?.coverage_gaps ?? fullReport?.coverage_gaps ?? [];
  const qualityStatus = report?.report_quality_status ?? fullReport?.report_quality_status ?? null;

  return (
    <section className="glass-panel p-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="eyebrow">Report</p>
          <h3 className="mt-2 text-2xl font-semibold text-text">{report?.title ?? "Waiting for report"}</h3>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            {report?.summary ??
              (loading
                ? "The report endpoint is still warming up. This panel will show the drafted markdown once available."
                : "No report payload has been returned yet for this job.")}
          </p>
        </div>
        <div className="flex flex-col items-end gap-3">
          <div className="rounded-full border border-line bg-white/5 px-4 py-2 text-sm font-semibold text-accent-soft">
            {report?.status ?? (loading ? "loading" : "pending")}
          </div>
          {qualityStatus ? (
            <div className="rounded-full border border-line bg-white/5 px-4 py-2 text-xs font-semibold uppercase tracking-[0.18em] text-muted">
              {qualityStatus}
            </div>
          ) : null}
          {reportDownloadUrl ? (
            <a className="ui-button ui-button-secondary" href={reportDownloadUrl} download>
              Download Markdown
            </a>
          ) : null}
        </div>
      </div>

      {error ? <p className="mt-4 text-sm text-rose-200">{error}</p> : null}

      <div className="mt-6">
        <PresentationExportPanel jobId={jobId} reportTitle={report?.title ?? fullReport?.title ?? null} />
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <div className="rounded-2xl border border-line bg-white/[0.03] p-4">
          <p className="text-sm font-semibold text-accent-soft">Outline sections</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {(report?.outline_sections ?? []).map((section) => (
              <span key={section} className="chip chip-inline">
                {section}
              </span>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-line bg-white/[0.03] p-4">
          <p className="text-sm font-semibold text-accent-soft">Source traceability</p>
          <div className="mt-3 space-y-2 text-sm leading-6 text-muted">
            <p>Sources linked: {fullReport?.source_count ?? 0}</p>
            <p>Markdown payload: {fullReport ? "available" : "pending"}</p>
          </div>
        </div>

        <div className="rounded-2xl border border-line bg-white/[0.03] p-4">
          <p className="text-sm font-semibold text-accent-soft">Review summary</p>
          <div className="mt-3 space-y-3 text-sm leading-6 text-muted">
            <p>{reviewSummary ?? "No review summary has been returned yet."}</p>
            <div className="flex flex-wrap gap-2">
              {coverageGaps.length > 0 ? (
                coverageGaps.map((gap) => (
                  <span key={gap} className="chip chip-inline">
                    {gap}
                  </span>
                ))
              ) : (
                <span className="chip chip-inline">No coverage gaps reported</span>
              )}
            </div>
          </div>
        </div>
      </div>

      {fullReport ? (
        <div className="mt-6 space-y-6 rounded-2xl border border-line bg-white/[0.03] p-5">
          <div className="space-y-4">{renderMarkdown(fullReport.markdown_content)}</div>

          <div className="border-t border-line pt-5">
            <p className="text-sm font-semibold text-accent-soft">Citation map</p>
            <div className="mt-4 space-y-4">
              {fullReport.citation_map.length > 0 ? (
                fullReport.citation_map.map((entry) => {
                  const evidenceItems = getEvidenceItems(entry);

                  return (
                  <div key={entry.section} className="rounded-2xl border border-line bg-black/10 p-4">
                    <div className="flex flex-col gap-2 lg:flex-row lg:items-start lg:justify-between">
                      <div>
                        <p className="text-sm font-semibold text-text">{entry.section}</p>
                        <p className="mt-1 text-xs uppercase tracking-[0.18em] text-muted">
                          {evidenceItems.length} evidence items mapped
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {evidenceItems.map((item) => (
                          <span key={`${entry.section}-${item.source_id}-${item.label}`} className="chip chip-inline">
                            {item.label}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div className="mt-4 space-y-3">
                      {evidenceItems.map((item, index) => {
                        const content = (
                          <>
                            <div className="flex flex-wrap items-center gap-2">
                              <p className="text-sm font-semibold text-text">{item.source_title}</p>
                              <span className="chip chip-inline">{item.label}</span>
                            </div>
                            <p className="mt-1 text-xs uppercase tracking-[0.18em] text-muted">
                              {item.source_domain ?? item.source_url}
                            </p>
                            {item.search_query ? (
                              <p className="mt-3 text-xs uppercase tracking-[0.18em] text-accent-soft">
                                Search query: {item.search_query}
                              </p>
                            ) : null}
                            {item.snippet ? (
                              <p className="mt-3 text-sm leading-6 text-muted">{item.snippet}</p>
                            ) : (
                              <p className="mt-3 text-sm leading-6 text-muted">
                                No extracted snippet was provided for this evidence item.
                              </p>
                            )}
                          </>
                        );

                        const cardClassName =
                          "block rounded-2xl border border-line px-4 py-3 transition hover:border-accent/40 hover:bg-white/[0.04]";

                        if (item.source_url) {
                          return (
                            <a
                              key={`${entry.section}-${item.source_id}-${index}`}
                              className={cardClassName}
                              href={item.source_url}
                              target="_blank"
                              rel="noreferrer"
                            >
                              {content}
                            </a>
                          );
                        }

                        return (
                          <div key={`${entry.section}-${item.source_id}-${index}`} className={cardClassName}>
                            {content}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                  );
                })
              ) : (
                <p className="text-sm leading-6 text-muted">
                  The backend has not returned citation mappings yet.
                </p>
              )}
            </div>
          </div>
        </div>
      ) : (
        <div className="mt-6 rounded-2xl border border-line bg-white/[0.03] p-5 text-sm leading-6 text-muted">
          The report will appear here after the backend finishes drafting and returns the markdown payload.
        </div>
      )}
    </section>
  );
}
