import type {
  DiscoveryRunSummary,
  JobOpportunity,
  JobRequirementsAnalysis,
  JobStats,
  PaginatedJobsResponse,
  SourceBoard,
  SourceConfig,
} from "@/types/job";
import type {
  MatchResult,
  MatchRunSummary,
  MatchSummary,
  SkillsGapItem,
} from "@/types/matching";
import type {
  CareerProfile,
  LearningPlanItem,
  ProfileCertification,
  ProfileClaim,
  ProfileExperience,
  ProfileLanguage,
  ProfileSkill,
} from "@/types/profile";
import type {
  ApplicationEvent,
  ApplicationInsights,
  FollowUpQueue,
  InterviewSession,
  InterviewSessionStatus,
  InterviewBrief,
  InterviewBriefUpdateInput,
  RecruiterResponseInput,
} from "@/types/interview";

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
  if (resp.status === 204) {
    return undefined as T;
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

export async function fetchJob(jobId: string): Promise<JobOpportunity> {
  return apiFetch<JobOpportunity>(`/api/v1/jobs/${jobId}`);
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

export interface JobSearchParams {
  q?: string;
  category?: string;
  employment_type?: string;
  company?: string;
  source?: string;
  location?: string;
  work_mode?: string;
  country_eligibility_status?: string;
  application_availability?: string;
  has_compensation?: boolean;
  experience_level?: string;
  posted_within_days?: number;
  freshness_status?: string;
  min_match_score?: number;
  saved_only?: boolean;
  sort_by?:
    | "best_match"
    | "recently_published"
    | "recently_discovered"
    | "company_name"
    | "compensation";
  page?: number;
  page_size?: number;
}

export async function searchJobsPaginated(
  filters: JobSearchParams = {}
): Promise<PaginatedJobsResponse> {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([k, v]) => {
    if (v !== undefined && v !== null && String(v).trim() !== "") {
      params.set(k, String(v));
    }
  });
  const qs = params.toString();
  return apiFetch<PaginatedJobsResponse>(`/api/v1/jobs/search${qs ? `?${qs}` : ""}`);
}

export async function toggleJobBookmark(
  jobId: string,
  isSaved: boolean
): Promise<JobOpportunity> {
  return apiFetch<JobOpportunity>(`/api/v1/jobs/${jobId}/bookmark`, {
    method: "PATCH",
    body: JSON.stringify({ is_saved: isSaved }),
  });
}

export async function fetchSourceConfigs(): Promise<SourceConfig[]> {
  return apiFetch<SourceConfig[]>("/api/v1/sources/configs");
}

export async function toggleSourceConfig(
  sourceName: string,
  enabled: boolean
): Promise<SourceConfig> {
  return apiFetch<SourceConfig>(`/api/v1/sources/configs/${sourceName}`, {
    method: "PATCH",
    body: JSON.stringify({ enabled }),
  });
}

export async function ingestOpportunity(payload: {
  source_platform: string;
  raw_text: string;
  post_url: string;
  application_url?: string | null;
  source_author?: string | null;
  company_name?: string | null;
  title_hint?: string | null;
}): Promise<JobOpportunity> {
  return apiFetch<JobOpportunity>("/api/v1/discovery/ingest", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchJobRequirementsAnalysis(
  jobId: string
): Promise<JobRequirementsAnalysis> {
  return apiFetch<JobRequirementsAnalysis>(
    `/api/v1/jobs/${jobId}/requirements-analysis`
  );
}

export async function fetchLearningPlan(): Promise<LearningPlanItem[]> {
  return apiFetch<LearningPlanItem[]>("/api/v1/profile/learning-plan");
}

export async function addLearningPlanItem(payload: {
  skill_name: string;
  target_job_id?: string | null;
  context?: string;
}): Promise<LearningPlanItem> {
  return apiFetch<LearningPlanItem>("/api/v1/profile/learning-plan", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateLearningPlanItem(
  itemId: string,
  payload: { status?: string; context?: string }
): Promise<LearningPlanItem> {
  return apiFetch<LearningPlanItem>(`/api/v1/profile/learning-plan/${itemId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function promoteLearningPlanItem(
  itemId: string,
  proficiency?: string
): Promise<{ learning_item: LearningPlanItem; verified_skill: ProfileSkill }> {
  const qs = proficiency ? `?proficiency=${encodeURIComponent(proficiency)}` : "";
  return apiFetch<{ learning_item: LearningPlanItem; verified_skill: ProfileSkill }>(
    `/api/v1/profile/learning-plan/${itemId}/promote${qs}`,
    { method: "POST" }
  );
}

export async function confirmExternalSubmission(payload: {
  job_id: string;
  submitted: boolean;
  submission_reference?: string | null;
  notes?: string | null;
  submission_channel?: string | null;
  external_application_url?: string | null;
  eligibility_confirmed?: boolean;
  liveness_confirmed?: boolean;
}): Promise<ApplicationRecord> {
  return apiFetch<ApplicationRecord>("/api/v1/applications/confirm-submission", {
    method: "POST",
    body: JSON.stringify(payload),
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
  verification_status?: string;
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


// ── Phase 4: Tailoring, Approval, Export & Application Tracking ───────────────

import type {
  ApplicationRecord,
  ApplicationTrackingStatus,
  DocumentExportStatus,
  TailoredPackage,
} from "@/types/tailoring";

export async function fetchTailoredPackages(
  approvalStatus?: string
): Promise<TailoredPackage[]> {
  const qs = approvalStatus ? `?approval_status=${encodeURIComponent(approvalStatus)}` : "";
  return apiFetch<TailoredPackage[]>(`/api/v1/tailoring/packages${qs}`);
}

export async function generateTailoredPackage(
  jobId: string,
  options: { force_refresh?: boolean; allow_ineligible_draft?: boolean } = {}
): Promise<TailoredPackage> {
  return apiFetch<TailoredPackage>(`/api/v1/tailoring/jobs/${jobId}/generate`, {
    method: "POST",
    body: JSON.stringify({
      force_refresh: Boolean(options.force_refresh),
      allow_ineligible_draft: options.allow_ineligible_draft ?? true,
    }),
  });
}

export async function updateTailoredPackage(
  packageId: string,
  payload: {
    tailored_headline?: string;
    tailored_summary?: string;
    selected_skills?: string[];
    tailored_experience_bullets?: string[];
    cover_letter?: string;
    reviewer_notes?: string;
  }
): Promise<TailoredPackage> {
  return apiFetch<TailoredPackage>(`/api/v1/tailoring/packages/${packageId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function approveTailoredPackage(
  packageId: string,
  reviewerNotes?: string
): Promise<TailoredPackage> {
  return apiFetch<TailoredPackage>(`/api/v1/tailoring/packages/${packageId}/approve`, {
    method: "POST",
    body: JSON.stringify({ reviewer_notes: reviewerNotes ?? null }),
  });
}

export async function rejectTailoredPackage(
  packageId: string,
  reviewerNotes?: string
): Promise<TailoredPackage> {
  return apiFetch<TailoredPackage>(`/api/v1/tailoring/packages/${packageId}/reject`, {
    method: "POST",
    body: JSON.stringify({ reviewer_notes: reviewerNotes ?? null }),
  });
}

export async function exportPackageDocuments(
  packageId: string
): Promise<DocumentExportStatus> {
  return apiFetch<DocumentExportStatus>(`/api/v1/tailoring/packages/${packageId}/export`, {
    method: "POST",
  });
}

export function getDownloadDocumentUrl(
  packageId: string,
  docType: "cv" | "cover_letter",
  fmt: "docx" | "pdf"
): string {
  return `${API_BASE}/api/v1/tailoring/packages/${packageId}/download/${docType}/${fmt}`;
}

export async function fetchApplications(
  status?: string
): Promise<ApplicationRecord[]> {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiFetch<ApplicationRecord[]>(`/api/v1/applications${qs}`);
}

export async function prepareApplication(payload: {
  job_id: string;
  tailored_package_id?: string | null;
  notes?: string | null;
}): Promise<ApplicationRecord> {
  return apiFetch<ApplicationRecord>("/api/v1/applications", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateApplication(
  appId: string,
  payload: {
    status?: ApplicationTrackingStatus;
    eligibility_confirmed?: boolean;
    liveness_confirmed?: boolean;
    external_application_url?: string | null;
    submission_channel?: string | null;
    applied_at?: string | null;
    follow_up_date?: string | null;
    notes?: string | null;
    preparation_checklist?: Record<string, boolean>;
    submission_reference?: string | null;
  }
): Promise<ApplicationRecord> {
  return apiFetch<ApplicationRecord>(`/api/v1/applications/${appId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

// ── Phase 4 Stage 3: Timeline, Interviews, Follow-ups & Insights ─────────────

export async function fetchApplicationTimeline(
  appId: string
): Promise<ApplicationEvent[]> {
  return apiFetch<ApplicationEvent[]>(`/api/v1/applications/${appId}/timeline`);
}

export async function addApplicationNote(
  appId: string,
  text: string
): Promise<ApplicationEvent> {
  return apiFetch<ApplicationEvent>(`/api/v1/applications/${appId}/notes`, {
    method: "POST",
    body: JSON.stringify({ text }),
  });
}

export async function fetchInterviewSessions(
  appId: string,
  options: { status?: InterviewSessionStatus; deleted?: boolean } = {}
): Promise<InterviewSession[]> {
  const params = new URLSearchParams();
  if (options.status) params.set("status", options.status);
  if (options.deleted) params.set("deleted", "true");
  const qs = params.toString();
  return apiFetch<InterviewSession[]>(
    `/api/v1/applications/${appId}/interviews${qs ? `?${qs}` : ""}`
  );
}

export async function fetchUpcomingInterviews(
  appId: string
): Promise<InterviewSession[]> {
  return apiFetch<InterviewSession[]>(
    `/api/v1/applications/${appId}/interviews/upcoming`
  );
}

export async function createInterviewSession(
  appId: string,
  payload: {
    label: string;
    round_number?: number;
    scheduled_at?: string | null;
    interviewer_name?: string | null;
    interviewer_role?: string | null;
    mode?: string | null;
    questions?: unknown[];
    overall_reflection?: string | null;
    struggled_areas?: string[];
    improvement_notes?: string | null;
  }
): Promise<InterviewSession> {
  return apiFetch<InterviewSession>(`/api/v1/applications/${appId}/interviews`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateInterviewSession(
  appId: string,
  sessionId: string,
  payload: Record<string, unknown>
): Promise<InterviewSession> {
  return apiFetch<InterviewSession>(
    `/api/v1/applications/${appId}/interviews/${sessionId}`,
    { method: "PATCH", body: JSON.stringify(payload) }
  );
}

export async function deleteInterviewSession(
  appId: string,
  sessionId: string
): Promise<void> {
  await apiFetch<void>(`/api/v1/applications/${appId}/interviews/${sessionId}`, {
    method: "DELETE",
  });
}

export async function fetchFollowUpQueue(): Promise<FollowUpQueue> {
  return apiFetch<FollowUpQueue>("/api/v1/applications/follow-ups");
}

export async function recordFollowUp(
  appId: string,
  payload: {
    occurred_at?: string;
    notes?: string | null;
    next_follow_up_date?: string | null;
  }
): Promise<ApplicationEvent> {
  return apiFetch<ApplicationEvent>(`/api/v1/applications/${appId}/follow-ups`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function recordRecruiterResponse(
  appId: string,
  payload: RecruiterResponseInput
): Promise<ApplicationEvent> {
  return apiFetch<ApplicationEvent>(
    `/api/v1/applications/${appId}/recruiter-responses`,
    { method: "POST", body: JSON.stringify(payload) }
  );
}

export async function fetchApplicationInsights(): Promise<ApplicationInsights> {
  return apiFetch<ApplicationInsights>("/api/v1/applications/insights");
}

export async function fetchInterviewBrief(
  appId: string
): Promise<InterviewBrief | null> {
  try {
    return await apiFetch<InterviewBrief>(
      `/api/v1/applications/${appId}/interview-brief`
    );
  } catch (err) {
    if (err instanceof Error && err.message.startsWith("API 404:")) {
      return null;
    }
    throw err;
  }
}

export async function generateInterviewBrief(
  appId: string,
  options: { forceRefresh?: boolean } = {}
): Promise<InterviewBrief> {
  return apiFetch<InterviewBrief>(
    `/api/v1/applications/${appId}/interview-brief/generate`,
    {
      method: "POST",
      body: JSON.stringify({ force_refresh: options.forceRefresh ?? false }),
    }
  );
}

export async function updateInterviewBrief(
  appId: string,
  payload: InterviewBriefUpdateInput
): Promise<InterviewBrief> {
  return apiFetch<InterviewBrief>(
    `/api/v1/applications/${appId}/interview-brief`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    }
  );
}
