export interface ProfileEducation {
  id: string;
  degree_or_program: string;
  institution: string;
  start_year: string | null;
  end_year: string | null;
  grade_or_classification: string | null;
  notes: string | null;
  source: string;
  verification_status: string;
}

export interface ProfileExperience {
  id: string;
  role_title: string;
  organization: string;
  start_date: string | null;
  end_date: string | null;
  is_current: boolean;
  description: string;
  responsibilities: string[];
  source: string;
  verification_status: string;
}

export interface ProfileProject {
  id: string;
  name: string;
  description: string;
  technologies: string[];
  achievements: string[];
  url: string | null;
  status?: string;
  source: string;
  verification_status: string;
}

export interface ProfileSkill {
  id: string;
  name: string;
  category: string;
  proficiency: string | null;
  source: string;
  source_section: string;
  verification_status: string;
}

export interface ProfileLanguage {
  id: string;
  language: string;
  proficiency: string | null;
  source: string;
  verification_status: string;
}

export interface ProfileCertification {
  id: string;
  name: string;
  issuer: string | null;
  credential_id: string | null;
  issued_date: string | null;
  source: string;
  verification_status: string;
}

export interface ProfileClaim {
  id: string;
  claim: string;
  category: string;
  source: string;
  source_section: string;
  verification_status: string;
  confidence: number;
  reviewer_notes: string | null;
  evidence_history: Array<Record<string, unknown>>;
}

export interface ConfirmationPromptItem {
  field_key: string;
  question: string;
  current_value: unknown;
  status: string;
  section: string;
}

export interface ProfileCompleteness {
  profile_id: string;
  profile_version: number;
  completeness_percentage: number;
  completeness_note: string;
  verification_breakdown: Record<string, number>;
  missing_or_unconfirmed_fields: string[];
  pending_questions: ConfirmationPromptItem[];
}

export interface CareerProfile {
  id: string;
  full_name: string;
  headline: string;
  summary: string;
  primary_location: string | null;
  version: number;
  source_document: string;
  preferred_categories: string[];
  employment_types: string[];
  location_preferences: Record<string, unknown>;
  work_authorization_countries: string[];
  willing_to_relocate: boolean | null;
  willing_onsite: boolean | null;
  preferred_working_hours: string | null;
  salary_expectation: string | null;
  career_interests: string[];
  education: ProfileEducation[];
  experiences: ProfileExperience[];
  projects: ProfileProject[];
  skills: ProfileSkill[];
  languages: ProfileLanguage[];
  certifications: ProfileCertification[];
  claims: ProfileClaim[];
  completeness: ProfileCompleteness | null;
}

export interface LearningPlanItem {
  id: string;
  profile_id: string;
  skill_name: string;
  skill_key: string;
  target_job_id: string | null;
  context: string;
  status: "learning" | "completed" | "acquired" | string;
  created_at: string;
  updated_at: string;
}
