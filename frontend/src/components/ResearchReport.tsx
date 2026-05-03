import { useState, type ReactNode } from "react";
import { downloadJobReportDocxWithTemplate, getJobReportDocxDownloadUrl, getJobReportDownloadUrl } from "../lib/api";
import { UI_COPY, getStatusLabel } from "../lib/i18n";
import type { JobReportResponse, OutputLanguage, ReportEvidenceItem, ReportSnapshot } from "../lib/types";
import { PresentationExportPanel } from "./PresentationExportPanel";

interface Props {
  language: OutputLanguage;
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

type ReportTab = "preview" | "citations" | "export";
const MAX_TEMPLATE_BYTES = 5 * 1024 * 1024;
const ALLOWED_TEMPLATE_EXTENSIONS = [".docx", ".md", ".txt"];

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
      const Tag: "h1" | "h2" | "h3" = block.level === 1 ? "h1" : block.level === 2 ? "h2" : "h3";
      return (
        <Tag key={`${block.type}-${index}`} className={`markdown-heading markdown-h${block.level}`}>
          {block.text}
        </Tag>
      );
    }

    if (block.type === "paragraph") {
      return <p key={`${block.type}-${index}`}>{block.text}</p>;
    }

    if (block.type === "unordered-list") {
      return (
        <ul key={`${block.type}-${index}`}>
          {block.items.map((item, itemIndex) => (
            <li key={`${index}-${itemIndex}`}>{item}</li>
          ))}
        </ul>
      );
    }

    if (block.type === "ordered-list") {
      return (
        <ol key={`${block.type}-${index}`}>
          {block.items.map((item, itemIndex) => (
            <li key={`${index}-${itemIndex}`}>{item}</li>
          ))}
        </ol>
      );
    }

    return (
      <pre key={`${block.type}-${index}`}>
        <code>{block.text}</code>
      </pre>
    );
  });
}

function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.rel = "noreferrer";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function ResearchReport({ language, jobId, report, loading, error }: Props) {
  const [activeTab, setActiveTab] = useState<ReportTab>("preview");
  const [wordTemplateFile, setWordTemplateFile] = useState<File | null>(null);
  const [isWordExporting, setIsWordExporting] = useState(false);
  const [wordExportError, setWordExportError] = useState<string | null>(null);
  const copy = UI_COPY[language].report;
  const fullReport = isFullReport(report) ? report : null;
  const reportDownloadUrl = jobId ? getJobReportDownloadUrl(jobId) : null;
  const reportDocxDownloadUrl = jobId ? getJobReportDocxDownloadUrl(jobId) : null;
  const reviewSummary = report?.review_summary ?? fullReport?.review_summary ?? null;
  const coverageGaps = report?.coverage_gaps ?? fullReport?.coverage_gaps ?? [];
  const qualityStatus = report?.report_quality_status ?? fullReport?.report_quality_status ?? null;
  const outlineSections = report?.outline_sections ?? [];
  const citationCount = fullReport?.citation_map.length ?? 0;
  const activeTabClass = (tab: ReportTab) => (activeTab === tab ? "is-selected" : "");

  function handleTemplateChange(file: File | null) {
    setWordExportError(null);
    if (!file) {
      setWordTemplateFile(null);
      return;
    }

    const lowerName = file.name.toLowerCase();
    const isAllowed = ALLOWED_TEMPLATE_EXTENSIONS.some((extension) => lowerName.endsWith(extension));
    if (!isAllowed) {
      setWordExportError(copy.templateInvalid);
      return;
    }
    if (file.size > MAX_TEMPLATE_BYTES) {
      setWordExportError(copy.templateTooLarge);
      return;
    }

    setWordTemplateFile(file);
  }

  async function handleWordDownload() {
    if (!jobId) {
      return;
    }

    if (!wordTemplateFile && reportDocxDownloadUrl) {
      window.location.href = reportDocxDownloadUrl;
      return;
    }

    if (!wordTemplateFile) {
      return;
    }

    setIsWordExporting(true);
    setWordExportError(null);
    try {
      const result = await downloadJobReportDocxWithTemplate(jobId, wordTemplateFile);
      if (result.blob) {
        downloadBlob(result.blob, result.filename ?? `research-worker-${jobId}.docx`);
      }
    } catch (nextError) {
      setWordExportError(nextError instanceof Error ? nextError.message : copy.templateDownloadError);
    } finally {
      setIsWordExporting(false);
    }
  }

  return (
    <section className="report-panel" aria-labelledby="report-title">
      <div className="report-actionbar">
        <div>
          <p className="panel-kicker">{copy.kicker}</p>
          <h2 id="report-title">{report?.title ?? copy.waitingTitle}</h2>
        </div>
        <div className="report-actions">
          <span className="status-badge">{report?.status ? getStatusLabel(report.status, language) : loading ? copy.generating : copy.waiting}</span>
          {qualityStatus ? <span className="origin-badge">{qualityStatus}</span> : null}
        </div>
      </div>

      <p className="report-summary">
        {report?.summary ??
          (loading ? copy.summaryLoading : copy.summaryEmpty)}
      </p>

      {error ? (
        <div className="form-alert" role="alert">
          {error}
        </div>
      ) : null}

      {fullReport ? (
        <>
          <div className="report-tabs" role="tablist" aria-label={copy.kicker}>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "preview"}
              className={activeTabClass("preview")}
              onClick={() => setActiveTab("preview")}
            >
              {copy.tabsPreview}
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "citations"}
              className={activeTabClass("citations")}
              onClick={() => setActiveTab("citations")}
            >
              {copy.tabsCitations}
              <span>{citationCount}</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "export"}
              className={activeTabClass("export")}
              onClick={() => setActiveTab("export")}
            >
              {copy.tabsExport}
            </button>
          </div>

          {activeTab === "preview" ? (
            <div className="report-reader" role="tabpanel">
              <article className="markdown-body">{renderMarkdown(fullReport.markdown_content)}</article>

              <div className="report-facts">
                <section>
                  <p className="panel-kicker">{copy.outline}</p>
                  <div className="query-cloud">
                    {outlineSections.length > 0 ? outlineSections.map((section) => <span key={section}>{section}</span>) : <span>{copy.waitingOutline}</span>}
                  </div>
                </section>
                <section>
                  <p className="panel-kicker">{copy.traceability}</p>
                  <dl className="compact-facts">
                    <div>
                      <dt>{copy.sources}</dt>
                      <dd>{fullReport.source_count}</dd>
                    </div>
                    <div>
                      <dt>{copy.body}</dt>
                      <dd>{copy.readable}</dd>
                    </div>
                  </dl>
                </section>
                <section>
                  <p className="panel-kicker">{copy.review}</p>
                  <p>{reviewSummary ?? copy.reviewEmpty}</p>
                  <div className="focus-rail compact">
                    {coverageGaps.length > 0 ? (
                      coverageGaps.map((gap) => (
                        <span key={gap} className="focus-chip">
                          {gap}
                        </span>
                      ))
                    ) : (
                      <span className="focus-chip">{copy.noCoverageGaps}</span>
                    )}
                  </div>
                </section>
              </div>
            </div>
          ) : null}

          {activeTab === "citations" ? (
            <section className="citation-bay" aria-labelledby="citation-title" role="tabpanel">
              <div className="section-heading compact-heading">
                <div>
                  <p className="panel-kicker">{copy.citationMap}</p>
                  <h2 id="citation-title">{copy.citationTitle}</h2>
                </div>
                <span className="status-badge">{fullReport.citation_map.length} {copy.sections}</span>
              </div>

              {fullReport.citation_map.length > 0 ? (
                <div className="citation-list">
                  {fullReport.citation_map.map((entry) => {
                    const evidenceItems = getEvidenceItems(entry);

                    return (
                      <article key={entry.section} className="citation-card">
                        <div className="citation-card-head">
                          <div>
                            <h3>{entry.section}</h3>
                            <p>{copy.evidenceMapped(evidenceItems.length)}</p>
                          </div>
                          <div className="query-cloud compact-cloud">
                            {evidenceItems.map((item) => (
                              <span key={`${entry.section}-${item.source_id}-${item.label}`}>{item.label}</span>
                            ))}
                          </div>
                        </div>

                        <div className="evidence-list">
                          {evidenceItems.map((item, index) => {
                            const content = (
                              <>
                                <div className="evidence-title-row">
                                  <h4>{item.source_title}</h4>
                                  <span>{item.label}</span>
                                </div>
                                <p>{item.source_domain ?? item.source_url}</p>
                                {item.search_query ? <small>{copy.searchQuery}{item.search_query}</small> : null}
                                <blockquote>{item.snippet ?? copy.snippetEmpty}</blockquote>
                              </>
                            );

                            if (item.source_url) {
                              return (
                                <a
                                  key={`${entry.section}-${item.source_id}-${index}`}
                                  className="evidence-card"
                                  href={item.source_url}
                                  target="_blank"
                                  rel="noreferrer"
                                >
                                  {content}
                                </a>
                              );
                            }

                            return (
                              <div key={`${entry.section}-${item.source_id}-${index}`} className="evidence-card">
                                {content}
                              </div>
                            );
                          })}
                        </div>
                      </article>
                    );
                  })}
                </div>
              ) : (
                <div className="empty-state">{copy.citationEmpty}</div>
              )}
            </section>
          ) : null}

          {activeTab === "export" ? (
            <div className="report-export-stack" role="tabpanel">
              <section className="document-export-panel">
                <div>
                  <p className="panel-kicker">{copy.exportKicker}</p>
                  <h3>{copy.exportTitle}</h3>
                  <p>{copy.exportHint}</p>
                </div>
                <div className="document-format-grid">
                  {reportDownloadUrl ? (
                    <a className="export-format-card" href={reportDownloadUrl} download>
                      <span>{copy.markdown}</span>
                      <strong>.md</strong>
                      <small>{copy.markdownHint}</small>
                    </a>
                  ) : null}
                  {reportDocxDownloadUrl ? (
                    <button className="export-format-card" type="button" onClick={handleWordDownload} disabled={isWordExporting}>
                      <span>{copy.word}</span>
                      <strong>.docx</strong>
                      <small>{isWordExporting ? copy.templateDownloading : copy.wordHint}</small>
                    </button>
                  ) : null}
                </div>
                <div className="template-upload-block export-template-block">
                  <div>
                    <span>{copy.template}</span>
                    <p>{copy.templateHint}</p>
                  </div>
                  <div className="template-upload-actions">
                    <label className="secondary-command template-file-trigger">
                      {copy.templateChoose}
                      <input
                        type="file"
                        accept=".docx,.md,.txt,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/markdown,text/plain"
                        onChange={(event) => handleTemplateChange(event.target.files?.[0] ?? null)}
                      />
                    </label>
                    {wordTemplateFile ? (
                      <button className="secondary-command danger-command" type="button" onClick={() => handleTemplateChange(null)}>
                        {copy.templateRemove}
                      </button>
                    ) : null}
                  </div>
                  <strong>{wordTemplateFile ? wordTemplateFile.name : copy.templateEmpty}</strong>
                </div>
                {wordExportError ? <div className="form-alert">{wordExportError}</div> : null}
              </section>

              <PresentationExportPanel language={language} jobId={jobId} reportTitle={report?.title ?? fullReport.title} />
            </div>
          ) : null}
        </>
      ) : (
        <div className="empty-state">{copy.empty}</div>
      )}
    </section>
  );
}
