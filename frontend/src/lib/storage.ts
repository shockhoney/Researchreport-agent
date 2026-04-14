import type { SavedJobDraft } from "./types";

const STORAGE_KEY = "research-worker.jobs";

function readAll(): Record<string, SavedJobDraft> {
  if (typeof window === "undefined") {
    return {};
  }

  const raw = window.localStorage.getItem(STORAGE_KEY);
  if (!raw) {
    return {};
  }

  try {
    return JSON.parse(raw) as Record<string, SavedJobDraft>;
  } catch {
    return {};
  }
}

function writeAll(value: Record<string, SavedJobDraft>): void {
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(value));
}

export function saveJobDraft(draft: SavedJobDraft): void {
  const current = readAll();
  current[draft.jobId] = draft;
  writeAll(current);
}

export function loadJobDraft(jobId: string): SavedJobDraft | null {
  return readAll()[jobId] ?? null;
}

export function listJobDrafts(): SavedJobDraft[] {
  return Object.values(readAll());
}

export function removeJobDraft(jobId: string): void {
  const current = readAll();
  if (!(jobId in current)) {
    return;
  }
  delete current[jobId];
  writeAll(current);
}
