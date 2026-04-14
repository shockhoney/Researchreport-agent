import { useState } from "react";
import { generateJobPresentation } from "../lib/api";

interface Props {
  jobId: string | null;
  reportTitle?: string | null;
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

function buildDefaultFilename(reportTitle?: string | null): string {
  const base = (reportTitle ?? "research-deck")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");

  return `${base || "research-deck"}.pptx`;
}

export function PresentationExportPanel({ jobId, reportTitle }: Props) {
  const [prompt, setPrompt] = useState(
    "Create a concise, board-ready PowerPoint deck. Use the report findings, keep the tone clear and business-focused, and include a final slide with sources and next steps."
  );
  const [isGenerating, setIsGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function handleGenerate() {
    if (!jobId) {
      setError("No job is available for PPT export.");
      return;
    }

    const trimmedPrompt = prompt.trim();
    if (!trimmedPrompt) {
      setError("Please enter a prompt for the PPT deck.");
      return;
    }

    setIsGenerating(true);
    setError(null);
    setMessage(null);

    try {
      const result = await generateJobPresentation(jobId, { user_prompt: trimmedPrompt });
      const filename = result.filename ?? buildDefaultFilename(reportTitle);

      if (result.downloadUrl) {
        const anchor = document.createElement("a");
        anchor.href = result.downloadUrl;
        anchor.download = filename;
        anchor.rel = "noreferrer";
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
        setMessage(result.message ?? `PPTX download started as ${filename}.`);
        return;
      }

      if (result.blob) {
        downloadBlob(result.blob, filename);
        setMessage(result.message ?? `PPTX download started as ${filename}.`);
        return;
      }

      setMessage(result.message ?? "PPT generation finished, but no downloadable file was returned yet.");
    } catch (nextError) {
      setError(nextError instanceof Error ? nextError.message : "Unable to generate the PPT deck.");
    } finally {
      setIsGenerating(false);
    }
  }

  return (
    <div className="rounded-2xl border border-line bg-white/[0.03] p-5">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div className="max-w-2xl">
          <p className="text-sm font-semibold text-accent-soft">PPT export</p>
          <p className="mt-2 text-sm leading-6 text-muted">
            Add a short prompt, let the backend turn the report into slides, and download the generated
            <code className="mx-1 rounded bg-white/5 px-1.5 py-0.5 text-xs text-text">.pptx</code> file.
          </p>
        </div>
        <div className="chip chip-inline self-start">Prompted export</div>
      </div>

      <div className="mt-4 space-y-3">
        <label className="block">
          <span className="sr-only">PPT export prompt</span>
          <textarea
            className="ui-textarea min-h-[132px]"
            value={prompt}
            onChange={(event) => setPrompt(event.target.value)}
            placeholder="Describe the audience, tone, slide count, and any emphasis you want in the deck."
          />
        </label>

        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <p className="text-xs leading-6 text-muted">
            Example: "Make this into an 8-slide investor update with a stronger emphasis on market opportunity and
            cite the most important sources on the final slide."
          </p>
          <button className="ui-button ui-button-secondary" type="button" onClick={handleGenerate} disabled={isGenerating}>
            {isGenerating ? "Generating PPTX..." : "Generate PPTX"}
          </button>
        </div>

        {error ? <p className="text-sm leading-6 text-rose-200">{error}</p> : null}
        {message ? <p className="text-sm leading-6 text-emerald-200">{message}</p> : null}
      </div>
    </div>
  );
}
