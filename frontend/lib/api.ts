import type {
  DiscoveryRunSummary,
  JobOpportunity,
  JobStats,
  SourceBoard,
} from "@/types/job";
import type {
  MatchResult,
  MatchRunSummary,
  MatchSummary,
  SkillsGapItem,
} from "@/types/matching";
import type {
  CareerProfile,
  ProfileCertification,
  ProfileClaim,
  ProfileExperience,
  ProfileLanguage,
  ProfileSkill,
} from "@/types/profile";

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

// ── Phase 1 & 2: Discovery, Sources, Liveness ────────────────────────────────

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

// ── Phase 3: Master Career Profile & Verification ────────────────────────────

export async function fetchProfile(): Promise<CareerProfile> {
  return apiFetch<CareerProfile>("/api/v1/profile");
}

export async function updateProfile(
  payload: Partial<{
    full_name: string;
    headline: string;
    summary: string;
    primary_location: string | null;
    preferred_categories: string[];
    employment_types: string[];
    work_authorization_countries: string[];
    willing_to_relocate: boolean | null;
    willing_onsite: boolean | null;
    preferred_working_hours: string | null;
    salary_expectation: string | null;
    career_interests: string[];
  }>
): Promise<CareerProfile> {
  return apiFetch<CareerProfile>("/api/v1/profile", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function addProfileSkill(payload: {
  name: string;
  category: string;
  proficiency?: string | null;
}): Promise<ProfileSkill> {
  return apiFetch<ProfileSkill>("/api/v1/profile/skills", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function deleteProfileSkill(skillId: string): Promise<void> {
  await apiFetch(`/api/v1/profile/skills/${skillId}`, { method: "DELETE" });
}

export async function updateProfileLanguage(
  langId: string,
  payload: { proficiency?: string | null; verification_status?: string }
): Promise<ProfileLanguage> {
  return apiFetch<ProfileLanguage>(`/api/v1/profile/languages/${langId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function updateProfileExperience(
  expId: string,
  payload: {
    start_date?: string | null;
    end_date?: string | null;
    is_current?: boolean;
    verification_status?: string;
  }
): Promise<ProfileExperience> {
  return apiFetch<ProfileExperience>(`/api/v1/profile/experiences/${expId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function addProfileCertification(payload: {
  name: string;
  issuer?: string | null;
  credential_id?: string | null;
}): Promise<ProfileCertification> {
  return apiFetch<ProfileCertification>("/api/v1/profile/certifications", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function confirmProfileClaim(
  claimId: string,
  reviewerNotes?: string
): Promise<ProfileClaim> {
  return apiFetch<ProfileClaim>(`/api/v1/profile/claims/${claimId}/confirm`, {
    method: "POST",
    body: JSON.stringify({ reviewer_notes: reviewerNotes || null }),
  });
}

export async function rejectProfileClaim(
  claimId: string,
  reviewerNotes?: string
): Promise<ProfileClaim> {
  return apiFetch<ProfileClaim>(`/api/v1/profile/claims/${claimId}/reject`, {
    method: "POST",
    body: JSON.stringify({ reviewer_notes: reviewerNotes || null }),
  });
}

// ── Phase 3: Matching & Skills Gaps ──────────────────────────────────────────

export async function runMatchingBatch(payload: {
  limit?: number;
  only_unmatched?: boolean;
  force_refresh?: boolean;
}): Promise<MatchRunSummary> {
  return apiFetch<MatchRunSummary>("/api/v1/matching/run", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function matchSingleJob(
  jobId: string,
  forceRefresh = false
): Promise<MatchResult> {
  return apiFetch<MatchResult>(
    `/api/v1/matching/jobs/${jobId}?force_refresh=${forceRefresh ? "true" : "false"}`,
    { method: "POST" }
  );
}

export async function fetchMatchResults(filters: {
  min_score?: number;
  match_category?: string;
  review_status?: string;
  source?: string;
  category?: string;
  country_eligibility_status?: string;
  skill?: string;
  q?: string;
  sort_by?: string;
  limit?: number;
} = {}): Promise<MatchResult[]> {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([k, v]) => {
    if (v !== undefined && v !== null && String(v).trim() !== "") {
      params.set(k, String(v));
    }
  });
  const qs = params.toString();
  return apiFetch<MatchResult[]>(`/api/v1/matching/results${qs ? `?${qs}` : ""}`);
}

export async function fetchMatchSummary(): Promise<MatchSummary> {
  return apiFetch<MatchSummary>("/api/v1/matching/summary");
}

export async function reviewMatch(
  jobId: string,
  reviewStatus: "unreviewed" | "interesting" | "dismissed",
  reviewNotes?: string
): Promise<MatchResult> {
  return apiFetch<MatchResult>(`/api/v1/matching/jobs/${jobId}/review`, {
    method: "PATCH",
    body: JSON.stringify({
      review_status: reviewStatus,
      review_notes: reviewNotes ?? null,
    }),
  });
}

export async function fetchJobSkillsGap(jobId: string): Promise<SkillsGapItem[]> {
  return apiFetch<SkillsGapItem[]>(`/api/v1/matching/jobs/${jobId}/skills-gap`);
}
