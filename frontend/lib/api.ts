import type {
  DiscoveryRunSummary,
  JobOpportunity,
  JobStats,
  SourceBoard,
} from "@/types/job";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ||
  "http://127.0.0.1:8000";

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!resp.ok) {
    const detail = await resp.text();
    throw new Error(`API ${resp.status}: ${detail}`);
  }
  return resp.json() as Promise<T>;
}

export interface JobFilterParams {
  source?: string;
  category?: string;
  skill?: string;
  country_eligibility_status?: string;
  freshness_status?: string;
  q?: string;
  limit?: number;
}

export async function fetchJobs(
  filters: JobFilterParams = {}
): Promise<JobOpportunity[]> {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([k, v]) => {
    if (v !== undefined && v !== null && String(v).trim() !== "") {
      params.set(k, String(v));
    }
  });
  const qs = params.toString();
  return apiFetch<JobOpportunity[]>(`/api/v1/jobs${qs ? `?${qs}` : ""}`);
}

export async function fetchJobStats(): Promise<JobStats> {
  return apiFetch<JobStats>("/api/v1/jobs/stats");
}

export async function runDiscovery(
  sources: string[],
  limitPerSource = 20
): Promise<DiscoveryRunSummary> {
  return apiFetch<DiscoveryRunSummary>("/api/v1/discovery/run", {
    method: "POST",
    body: JSON.stringify({ sources, limit_per_source: limitPerSource }),
  });
}

export async function fetchSourceBoards(): Promise<SourceBoard[]> {
  return apiFetch<SourceBoard[]>("/api/v1/sources/boards");
}

export async function upsertSourceBoard(payload: {
  provider: "greenhouse" | "ashby" | "lever";
  board_token: string;
  company_name: string;
  category_hint?: string | null;
}): Promise<SourceBoard> {
  return apiFetch<SourceBoard>("/api/v1/sources/boards", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function toggleSourceBoard(
  boardId: string,
  enabled: boolean
): Promise<SourceBoard> {
  return apiFetch<SourceBoard>(`/api/v1/sources/boards/${boardId}`, {
    method: "PATCH",
    body: JSON.stringify({ enabled }),
  });
}

export async function checkJobLiveness(jobId: string): Promise<JobOpportunity> {
  return apiFetch<JobOpportunity>(`/api/v1/jobs/${jobId}/check-liveness`, {
    method: "POST",
  });
}
