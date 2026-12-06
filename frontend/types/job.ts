export interface JobOpportunity {
  id: string;
  source: string;
  source_id: string;
  company_name: string;
  title: string;
  location_raw: string;
  category: string;
  normalized_skills: string[];
  remote_scope: string;
  eligible_countries: string[];
  excluded_countries: string[];
  work_auth_requirements: string | null;
  eligibility_status: string;
  source_claimed_eligibility: string;
  country_eligibility_status: string;
  work_authorization_status: string;
  eligibility_evidence: string;
  listing_url: string;
  canonical_url: string;
  application_url: string | null;
  attribution_required: boolean;
  attribution_text: string | null;
  description_normalized: string;
  content_fingerprint: string | null;
  possible_duplicate_of_id: string | null;
  duplicate_similarity: number | null;
  duplicate_reason: string | null;
  is_active: boolean;
  freshness_status: string;
  application_availability: string;
  expiration_reason: string | null;
  last_seen_at: string;
  liveness_checked_at: string | null;
  posted_at: string | null;
  discovered_at: string;
  employment_type?: string;
  work_mode?: string;
  compensation_text?: string | null;
  compensation_min?: number | null;
  compensation_max?: number | null;
  compensation_currency?: string | null;
  experience_level?: string;
  education_requirements?: string | null;
  responsibilities?: string[];
  application_deadline?: string | null;
  source_platform?: string;
  source_author?: string | null;
  is_direct_employer?: boolean | null;
  is_incomplete?: boolean;
  scam_risk_flags?: string[];
  source_reliability?: string;
  is_saved?: boolean;
  match_score?: number | null;
  match_category?: string | null;
}

export interface PaginatedJobsResponse {
  items: JobOpportunity[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface SourceConfig {
  id: string;
  source_name: string;
  category: string;
  source_type: string;
  enabled: boolean;
  requires_credentials: boolean;
  credentials_env_vars: string[];
  credentials_configured: boolean;
  api_status: string;
  reliability: string;
  last_synced_at: string | null;
  last_error: string | null;
  opportunities_discovered: number;
  valid_opportunities_extracted: number;
  duplicates_detected: number;
}

export interface JobStats {
  total_jobs: number;
  active_jobs: number;
  expired_jobs: number;
  by_source: Record<string, number>;
  by_category: Record<string, number>;
  by_country_eligibility: Record<string, number>;
  by_freshness: Record<string, number>;
  by_application_availability?: Record<string, number>;
}

export interface SourceBoard {
  id: string;
  provider: "greenhouse" | "ashby" | "lever";
  board_token: string;
  company_name: string;
  source_url: string;
  category_hint: string | null;
  enabled: boolean;
  last_synced_at: string | null;
  last_error: string | null;
}

export interface DiscoveryRunSummary {
  run_id: string;
  sources_requested: string[];
  total_fetched: number;
  new_stored: number;
  exact_duplicates: number;
  near_duplicates_flagged: number;
  errors: string[];
  started_at: string;
  completed_at: string | null;
}
