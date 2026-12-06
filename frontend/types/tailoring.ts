import type { JobBrief } from "@/types/matching";

export interface SelectedSkillSnapshot {
  name: string;
  category: string;
  verification_status: string;
}

export interface MissingQualificationWarning {
  requirement: string;
  severity: "blocker" | "high" | "advisory" | string;
  category: string;
  message: string;
}

export interface TailoredPackage {
  id: string;
  job_id: string;
  profile_id: string;
  profile_version: number;
  job_content_hash: string;
  analysis_mode: string;
  ai_status: string;
  tailored_headline: string;
  tailored_summary: string;
  selected_skills: SelectedSkillSnapshot[];
  tailored_experiences: Array<Record<string, unknown>>;
  tailored_projects: Array<Record<string, unknown>>;
  education_snapshot: Array<Record<string, unknown>>;
  languages_snapshot: Array<Record<string, unknown>>;
  certifications_snapshot: Array<Record<string, unknown>>;
  cover_letter: string;
  comparison_summary: {
    match_score?: number;
    match_category?: string;
    match_confidence?: string;
    tailoring_rationale?: string;
    matched_strengths?: string[];
    missing_required_skills?: string[];
    tailored_experience_bullets?: string[];
    diff?: {
      headline?: { original: string; tailored: string };
      summary?: { original: string; tailored: string };
      emphasized_skills_count?: number;
    };
  };
  missing_qualification_warnings: MissingQualificationWarning[];
  truthfulness_checks: {
    passed?: boolean;
    synonym_mappings?: Array<{ requested: string; canonical_evidence: string }>;
    stripped_unverified_skills?: string[];
    warnings?: string[];
    verified_against_profile_version?: number;
  };
  approval_status: "draft" | "pending_review" | "approved" | "rejected" | string;
  reviewer_notes: string | null;
  approved_at: string | null;
  docx_cv_path: string | null;
  pdf_cv_path: string | null;
  docx_cover_letter_path: string | null;
  pdf_cover_letter_path: string | null;
  model_used: string | null;
  tokens_in: number;
  tokens_out: number;
  estimated_cost_usd: number;
  job: JobBrief | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentExportStatus {
  package_id: string;
  approval_status: string;
  docx_cv_available: boolean;
  pdf_cv_available: boolean;
  docx_cover_letter_available: boolean;
  pdf_cover_letter_available: boolean;
}

export type ApplicationTrackingStatus =
  | "discovered"
  | "preparing"
  | "ready_for_review"
  | "approved"
  | "applied_manually"
  | "assessment"
  | "interview"
  | "offer"
  | "rejected"
  | "withdrawn";

export interface ApplicationRecord {
  id: string;
  job_id: string;
  tailored_package_id: string | null;
  status: ApplicationTrackingStatus | string;
  eligibility_confirmed: boolean;
  liveness_confirmed: boolean;
  package_approved: boolean;
  auto_submit_blocked: boolean;
  external_application_url: string | null;
  submission_channel: string | null;
  applied_at: string | null;
  follow_up_date: string | null;
  next_interview_at: string | null;
  latest_recruiter_response_at: string | null;
  notes: string | null;
  preparation_checklist?: Record<string, boolean>;
  submission_reference?: string | null;
  job: JobBrief | null;
  created_at: string;
  updated_at: string;
}
