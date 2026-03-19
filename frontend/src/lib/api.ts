const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8001/api/v1";

async function fetchJSON<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!res.ok) throw new Error(`API ${res.status}: ${await res.text()}`);
  return res.json();
}

// ── Health ───────────────────────────────────────────────────────────────
export const getHealth = () => fetchJSON<{
  status: string; database: string; llm_provider: string; version: string;
}>("/health");

// ── Dashboard ────────────────────────────────────────────────────────────
export interface DashboardOverview {
  total_imports: number;
  successful_imports: number;
  pending_corrections: number;
  unresolved_errors: number;
  last_import_at: string | null;
  recent_imports: ImportJob[];
  table_row_counts: Record<string, number>;
}

export interface ImportJob {
  job_id: string;
  filename: string;
  facility_id: string;
  status: string;
  detected_format: string | null;
  target_table: string | null;
  rows_total: number;
  rows_loaded: number;
  rows_rejected: number;
  errors_count: number;
  warnings_count: number;
  created_at: string;
  completed_at: string | null;
  error_message: string | null;
}

export const getDashboardOverview = () =>
  fetchJSON<DashboardOverview>("/dashboard/overview");

export const getDashboardSources = () =>
  fetchJSON<{
    by_format: { detected_format: string; cnt: number; total_loaded: number; total_rejected: number }[];
    by_table: { target_table: string; cnt: number; total_loaded: number }[];
  }>("/dashboard/sources");

// ── Quality ──────────────────────────────────────────────────────────────
export interface TableQuality {
  table_name: string;
  total_rows: number;
  clean_rows: number;
  error_rows: number;
  warning_rows: number;
  completeness_pct: number;
  error_breakdown: Record<string, number>;
}

export const getQuality = () =>
  fetchJSON<{ tables: TableQuality[] }>("/quality");

export const getQualityDetail = (table: string) =>
  fetchJSON<{ table: string; columns: { column: string; errors: Record<string, number> }[] }>(
    `/quality/${table}`
  );

// ── Anomalies ────────────────────────────────────────────────────────────
export interface Anomaly {
  id: number;
  job_id: string;
  source_file: string;
  target_table: string;
  target_column: string;
  row_index: number;
  error_code: string;
  severity: string;
  current_value: string | null;
  suggested_fix: string | null;
  resolved: number;
  created_at: string;
}

export const getAnomalies = (params?: Record<string, string>) => {
  const qs = params ? "?" + new URLSearchParams(params).toString() : "";
  return fetchJSON<{ total: number; anomalies: Anomaly[] }>(`/anomalies${qs}`);
};

export const resolveAnomaly = (id: number) =>
  fetchJSON<{ message: string }>(`/anomalies/${id}/resolve`, { method: "POST" });

// ── Corrections ──────────────────────────────────────────────────────────
export interface Correction {
  id: number;
  job_id: string;
  source_column: string;
  target_table: string;
  target_column: string;
  confidence: number;
  sample_format: string;
  rows_held: number;
  rationale: string;
  status: string;
  created_at: string;
  resolved_at: string | null;
}

export const getCorrections = (status = "pending") =>
  fetchJSON<{ corrections: Correction[] }>(`/corrections?status=${status}`);

export const approveCorrection = (id: number) =>
  fetchJSON<{ message: string }>(`/corrections/${id}/approve`, { method: "POST" });

export const rejectCorrection = (id: number) =>
  fetchJSON<{ message: string }>(`/corrections/${id}/reject`, { method: "POST" });

// ── Rules ────────────────────────────────────────────────────────────────
export interface MappingRule {
  schema_fingerprint: string;
  mappings: { source_column: string; target_column: string; confidence: number }[];
  confirmed_by: string;
  confirmed_at: string | null;
  import_count: number;
}

export const getRules = () =>
  fetchJSON<{ rules: MappingRule[] }>("/rules");

export const deleteRule = (fingerprint: string) =>
  fetchJSON<{ message: string }>(`/rules/${fingerprint}`, { method: "DELETE" });

// ── Imports ──────────────────────────────────────────────────────────────
export const getImports = (limit = 50, offset = 0) =>
  fetchJSON<{ total: number; imports: ImportJob[] }>(`/imports?limit=${limit}&offset=${offset}`);

export const getImport = (jobId: string) =>
  fetchJSON<{ job: ImportJob; error_summary: { error_code: string; severity: string; cnt: number }[] }>(
    `/imports/${jobId}`
  );

// ── Upload ───────────────────────────────────────────────────────────────
export async function uploadFile(file: File, facilityId = "default", targetTable?: string) {
  const form = new FormData();
  form.append("file", file);
  form.append("facility_id", facilityId);
  if (targetTable) form.append("target_table", targetTable);

  const res = await fetch(`${API_BASE}/import`, { method: "POST", body: form });
  if (!res.ok) throw new Error(`Upload failed: ${res.status}`);
  return res.json();
}
