import { useEffect, useState } from "react";
import { generateJobPresentation } from "../lib/api";
import { UI_COPY } from "../lib/i18n";
import type { OutputLanguage } from "../lib/types";

interface Props {
  language: OutputLanguage;
  jobId: string | null;
  reportTitle?: string | null;
}

const MAX_PPT_TEMPLATE_BYTES = 5 * 1024 * 1024;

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

function buildDefaultFilename(reportTitle?: string | null): string {
  const base = (reportTitle ?? "research-deck")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");

  return `${base || "research-deck"}.pptx`;
}

export function PresentationExportPanel({ language, jobId, reportTitle }: Props) {
  const copy = UI_COPY[language].presentation;
  const [prompt, setPrompt] = useState<string>(copy.defaultPrompt);
  const [promptTouched, setPromptTouched] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [templateFile, setTemplateFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!promptTouched) {
      setPrompt(copy.defaultPrompt);
    }
  }, [copy.defaultPrompt, promptTouched]);

  function handleTemplateChange(file: File | null) {
    setError(null);
    if (!file) {
      setTemplateFile(null);
      return;
    }

    if (!file.name.toLowerCase().endsWith(".pptx")) {
      setError(copy.templateInvalid);
      return;
    }

    if (file.size > MAX_PPT_TEMPLATE_BYTES) {
      setError(copy.templateTooLarge);
      return;
    }

    setTemplateFile(file);
  }

  async function handleGenerate() {
    if (!jobId) {
      setError(copy.noJob);
      return;
    }

    const trimmedPrompt = prompt.trim();
    if (!trimmedPrompt) {
      setError(copy.noPrompt);
      return;
    }

    setIsGenerating(true);
    setError(null);
    setMessage(null);

    try {
      const result = await generateJobPresentation(jobId, { user_prompt: trimmedPrompt }, templateFile);
      const filename = result.filename ?? buildDefaultFilename(reportTitle);

      if (result.downloadUrl) {
        const anchor = document.createElement("a");
        anchor.href = result.downloadUrl;
        anchor.download = filename;
        anchor.rel = "noreferrer";
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
        setMessage(result.message ?? copy.downloaded(filename));
        return;
      }

      if (result.blob) {
        downloadBlob(result.blob, filename);
        setMessage(result.message ?? copy.downloaded(filename));
        return;
      }

      setMessage(result.message ?? copy.noFile);
    } catch (nextError) {
      setError(nextError instanceof Error ? nextError.message : copy.failed);
    } finally {
      setIsGenerating(false);
    }
  }

  return (
    <section className="export-panel">
      <div className="section-heading compact-heading">
        <div>
          <p className="panel-kicker">{copy.kicker}</p>
          <h2>{copy.title}</h2>
        </div>
        <span className="origin-badge">{copy.badge}</span>
      </div>

      <label className="field-block export-field">
        <span>{copy.field}</span>
        <textarea
          value={prompt}
          onChange={(event) => {
            setPromptTouched(true);
            setPrompt(event.target.value);
          }}
          placeholder={copy.placeholder}
        />
      </label>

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
              accept=".pptx,application/vnd.openxmlformats-officedocument.presentationml.presentation"
              onChange={(event) => handleTemplateChange(event.target.files?.[0] ?? null)}
            />
          </label>
          {templateFile ? (
            <button className="secondary-command danger-command" type="button" onClick={() => handleTemplateChange(null)}>
              {copy.templateRemove}
            </button>
          ) : null}
        </div>
        <strong>{templateFile ? templateFile.name : copy.templateEmpty}</strong>
      </div>

      <div className="export-actions">
        <p>{copy.hint}</p>
        <button className="secondary-command" type="button" onClick={handleGenerate} disabled={isGenerating}>
          {isGenerating ? copy.generating : copy.generate}
        </button>
      </div>

      {error ? <div className="form-alert">{error}</div> : null}
      {message ? <div className="success-alert">{message}</div> : null}
    </section>
  );
}
