export type OutputLanguage = "zh" | "en";

export interface AuthUser {
  id: string;
  email: string;
  display_name?: string | null;
  created_at?: string | null;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest extends LoginRequest {
  display_name?: string | null;
}

export interface AuthSessionResponse {
  user: AuthUser;
  expires_at: string;
}

export interface CreateJobRequest {
  topic: string;
  goal: string;
  focus_points: string[];
  output_language: OutputLanguage;
}

export interface CreateJobResponse {
  job_id: string;
  status: string;
  current_stage: string;
  progress_percent: number;
  output_language: OutputLanguage;
  template_type?: string | null;
  template_filename?: string | null;
  api_url: string;
  status_url: string;
  frontend_path: string;
}

export interface SourcePreviewRead {
  id: string;
  url: string;
  title?: string | null;
  domain?: string | null;
  status: string;
  search_query?: string | null;
  search_score?: number | null;
  word_count: number;
}

export interface ReportSummaryRead {
  id: string;
  status: string;
  title: string;
  summary?: string | null;
  outline_sections: string[];
  review_summary?: string | null;
  coverage_gaps?: string[];
  report_quality_status?: string | null;
}

export interface ReportEvidenceItem {
  label: string;
  source_id: string;
  source_title: string;
  source_url: string;
  source_domain?: string | null;
  search_query?: string | null;
  snippet?: string | null;
}

export interface ReportCitationMapEntry {
  section: string;
  evidence_items: ReportEvidenceItem[];
}

export interface JobReportResponse extends ReportSummaryRead {
  job_id: string;
  markdown_content: string;
  citation_map: ReportCitationMapEntry[];
  source_count: number;
}

export type ReportSnapshot = ReportSummaryRead | JobReportResponse;

export interface JobPresentationRequest {
  user_prompt: string;
  template_filename?: string | null;
  template_content_base64?: string | null;
}

export interface JobPresentationResponse {
  job_id: string;
  status?: string;
  message?: string | null;
  filename?: string | null;
  download_url?: string | null;
  artifact_url?: string | null;
  content_type?: string | null;
}

export interface JobListItemResponse {
  id: string;
  topic: string;
  goal: string;
  focus_points?: string[];
  status?: string;
  current_stage?: string;
  current_stage_label?: string;
  progress_percent?: number;
  output_language?: OutputLanguage;
  error_message?: string | null;
  source_count?: number;
  fetched_source_count?: number;
  failed_source_count?: number;
  report_title?: string | null;
  report_status?: string | null;
  report?: ReportSummaryRead | null;
  created_at?: string | null;
  createdAt?: string | null;
  updated_at?: string | null;
  updatedAt?: string | null;
  api_url?: string;
  status_url?: string;
  frontend_path?: string;
}

export interface JobDetailResponse {
  id: string;
  topic: string;
  goal: string;
  focus_points: string[];
  status: string;
  current_stage: string;
  progress_percent: number;
  output_language?: OutputLanguage;
  error_message?: string | null;
  active_role?: string | null;
  active_role_label?: string | null;
  plan_version?: number | null;
  review_iteration?: number | null;
  decision_summary?: string | null;
  pending_action?: string | null;
  last_review_outcome?: string | null;
  template_type?: string | null;
  template_filename?: string | null;
  template_storage_path?: string | null;
  query_plan: string[];
  source_count: number;
  fetched_source_count: number;
  failed_source_count: number;
  sources: SourcePreviewRead[];
  report: ReportSummaryRead | null;
  api_url: string;
  status_url: string;
  frontend_path: string;
}

export interface WorkflowStepRead {
  key: string;
  label: string;
  description: string;
  progress_percent: number;
  state: "completed" | "current" | "pending" | "failed";
}

export interface JobStatusResponse {
  job_id: string;
  status: string;
  current_stage: string;
  output_language?: OutputLanguage;
  current_stage_label: string;
  current_stage_description: string;
  current_stage_order: number;
  total_stages: number;
  progress_percent: number;
  error_message?: string | null;
  active_role?: string | null;
  active_role_label?: string | null;
  plan_version?: number | null;
  review_iteration?: number | null;
  decision_summary?: string | null;
  pending_action?: string | null;
  last_review_outcome?: string | null;
  queries: string[];
  source_count: number;
  fetched_source_count: number;
  failed_source_count: number;
  sources: SourcePreviewRead[];
  report: ReportSummaryRead | null;
  steps: WorkflowStepRead[];
  status_url?: string | null;
  api_url?: string | null;
  frontend_path?: string | null;
}

export interface JobTraceItem {
  role: string;
  stage: string;
  summary: string;
  metadata?: Record<string, unknown> | null;
  role_label?: string | null;
  timestamp?: string | null;
}

export interface SavedJobDraft {
  jobId: string;
  topic: string;
  goal: string;
  focusPoints: string[];
  createdAt: string;
  status?: string;
  currentStageLabel?: string;
  progressPercent?: number;
  outputLanguage?: OutputLanguage;
  apiUrl?: string;
  statusUrl?: string;
  frontendPath?: string;
  queryPlan?: string[];
  sourceCount?: number;
  fetchedSourceCount?: number;
  failedSourceCount?: number;
  sources?: SourcePreviewRead[];
  report?: ReportSnapshot | null;
}

export interface RecentJobRecord {
  jobId: string;
  topic: string;
  goal: string;
  focusPoints: string[];
  createdAt: string | null;
  status: string;
  currentStageLabel: string;
  progressPercent: number;
  outputLanguage?: OutputLanguage;
  sourceCount: number;
  fetchedSourceCount: number;
  failedSourceCount: number;
  reportTitle?: string | null;
  reportStatus?: string | null;
  frontendPath: string;
  origin: "server" | "local";
}

export interface ResearchFormState {
  topic: string;
  goal: string;
  focusPointsText: string;
}

export interface PresentationExportResult {
  blob: Blob | null;
  filename: string | null;
  downloadUrl: string | null;
  message: string | null;
}
