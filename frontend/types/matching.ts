export interface TransferableSkillItem {
  profile_evidence: string;
  job_requirement: string;
  rationale: string;
}

export interface SkillsGapItem {
  id?: string;
  requirement: string;
  requirement_type: string;
  classification: string;
  profile_evidence: string | null;
  why_it_matters: string;
  learnable: boolean;
  learning_priority: string;
  is_application_blocker: boolean;
}

export interface JobBrief {
  id: string;
  source: string;
  company_name: string;
  title: string;
  location_raw: string;
  category: string;
  listing_url: string;
  application_url: string | null;
  attribution_required: boolean;
  attribution_text: string | null;
  country_eligibility_status: string;
  source_claimed_eligibility: string;
  work_authorization_status: string;
  eligibility_evidence: string;
  freshness_status: string;
  application_availability: string;
}

export interface MatchResult {
  id: string;
  job_id: string;
  profile_id: string;
  profile_version: number;
  job_content_hash: string;
  overall_score: number;
  match_category: string;
  confidence: string;
  analysis_mode: string;
  ai_status: string;
  component_scores: Record<string, number>;
  strengths: string[];
  relevant_experience: string[];
  relevant_education: string[];
  transferable_skills: TransferableSkillItem[];
  missing_required_skills: string[];
  missing_preferred_skills: string[];
  potential_concerns: string[];
  eligibility_summary: Record<string, unknown>;
  explanation: string;
  review_status: string;
  review_notes: string | null;
  model_used: string | null;
  tokens_in: number;
  tokens_out: number;
  estimated_cost_usd: number;
  skills_gaps: SkillsGapItem[];
  job: JobBrief | null;
  created_at: string;
  updated_at: string;
}

export interface MatchRunSummary {
  run_id: string;
  profile_id: string;
  profile_version: number;
  total_evaluated: number;
  ai_analyzed: number;
  deterministic_only: number;
  cache_hits: number;
  errors: string[];
  tokens_in: number;
  tokens_out: number;
  estimated_cost_usd: number;
}

export interface MatchSummary {
  total_matched: number;
  by_category: Record<string, number>;
  by_review_status: Record<string, number>;
  by_ai_status: Record<string, number>;
  average_score: number;
}
