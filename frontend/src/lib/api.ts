import type {
  CreateJobRequest,
  CreateJobResponse,
  JobPresentationRequest,
  JobPresentationResponse,
  JobListItemResponse,
  JobReportResponse,
  JobDetailResponse,
  JobStatusResponse,
  PresentationExportResult,
  JobTraceItem,
} from "./types";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed with status ${response.status}.`);
  }

  return (await response.json()) as T;
}

export function createJob(payload: CreateJobRequest): Promise<CreateJobResponse> {
  return requestJson<CreateJobResponse>("/api/jobs", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function deleteJob(jobId: string): Promise<void> {
  const response = await fetch(`${API_BASE}/api/jobs/${encodeURIComponent(jobId)}`, {
    method: "DELETE",
  });

  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed with status ${response.status}.`);
  }
}

function extractJobList(payload: unknown): JobListItemResponse[] {
  if (Array.isArray(payload)) {
    return payload as JobListItemResponse[];
  }

  if (!payload || typeof payload !== "object") {
    return [];
  }

  const candidates = [
    (payload as { items?: unknown }).items,
    (payload as { jobs?: unknown }).jobs,
    (payload as { data?: unknown }).data,
    (payload as { results?: unknown }).results,
    (payload as { recent_jobs?: unknown }).recent_jobs,
  ];

  for (const candidate of candidates) {
    if (Array.isArray(candidate)) {
      return candidate as JobListItemResponse[];
    }
  }

  return [];
}

export async function getJobs(): Promise<JobListItemResponse[]> {
  const payload = await requestJson<unknown>("/api/jobs");
  return extractJobList(payload);
}

export function getJob(jobId: string): Promise<JobDetailResponse> {
  return requestJson<JobDetailResponse>(`/api/jobs/${jobId}`);
}

export function getJobStatus(jobId: string): Promise<JobStatusResponse> {
  return requestJson<JobStatusResponse>(`/api/jobs/${jobId}/status`);
}

export function getJobEventsUrl(jobId: string): string {
  return `${API_BASE}/api/jobs/${jobId}/events`;
}

export function getJobTraceUrl(jobId: string): string {
  return `${API_BASE}/api/jobs/${jobId}/trace`;
}

export function getJobReportDownloadUrl(jobId: string): string {
  return `${API_BASE}/api/jobs/${encodeURIComponent(jobId)}/report.md`;
}

export async function getJobReport(jobId: string): Promise<JobReportResponse | null> {
  const response = await fetch(`${API_BASE}/api/jobs/${jobId}/report`);

  if (response.status === 404) {
    return null;
  }

  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed with status ${response.status}.`);
  }

  return (await response.json()) as JobReportResponse;
}

export async function getJobTrace(jobId: string): Promise<JobTraceItem[]> {
  return requestJson<JobTraceItem[]>(`/api/jobs/${jobId}/trace`);
}

function extractFilename(contentDisposition: string | null): string | null {
  if (!contentDisposition) {
    return null;
  }

  const filenameMatch = contentDisposition.match(/filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i);
  const encoded = filenameMatch?.[1];
  const plain = filenameMatch?.[2];

  if (encoded) {
    try {
      return decodeURIComponent(encoded);
    } catch {
      return encoded;
    }
  }

  return plain ?? null;
}

function isJsonResponse(contentType: string | null): boolean {
  return Boolean(contentType && (contentType.includes("application/json") || contentType.includes("+json")));
}

export async function generateJobPresentation(
  jobId: string,
  payload: JobPresentationRequest
): Promise<PresentationExportResult> {
  const response = await fetch(`${API_BASE}/api/jobs/${encodeURIComponent(jobId)}/presentation`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json, application/vnd.openxmlformats-officedocument.presentationml.presentation, application/octet-stream",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed with status ${response.status}.`);
  }

  const contentType = response.headers.get("content-type");
  const filename = extractFilename(response.headers.get("content-disposition"));

  if (isJsonResponse(contentType)) {
    const data = (await response.json()) as JobPresentationResponse;
    return {
      blob: null,
      filename: data.filename ?? filename,
      downloadUrl: data.download_url ?? data.artifact_url ?? null,
      message: data.message ?? null,
    };
  }

  return {
    blob: await response.blob(),
    filename,
    downloadUrl: null,
    message: null,
  };
}
