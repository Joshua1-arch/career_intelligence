import type { ApplicationRecord } from "@/types/tailoring";

export type InterviewSessionStatus = "scheduled" | "completed" | "cancelled";
export type InterviewMode = "video" | "phone" | "onsite" | "other";

export interface InterviewQuestion {
  id?: string;
  question: string;
  my_answer: string;
  reflection: string;
  struggled: boolean;
  improvement_note: string;
}

export interface InterviewSession {
  id: string;
  application_id: string;
  label: string;
  round_number: number;
  scheduled_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
  status: InterviewSessionStatus | string;
  interviewer_name: string | null;
  interviewer_role: string | null;
  mode: InterviewMode | string | null;
  questions: InterviewQuestion[];
  overall_reflection: string | null;
  struggled_areas: string[];
  improvement_notes: string | null;
  deleted_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApplicationEvent {
  id: string;
  application_id: string;
  event_type: string;
  source: string;
  from_status: string | null;
  to_status: string | null;
  occurred_at: string;
  summary: string;
  notes: string | null;
  details: Record<string, unknown>;
  related_interview_id: string | null;
  is_legacy: boolean;
  created_at: string;
}

export interface FollowUpQueue {
  overdue: ApplicationRecord[];
  this_week: ApplicationRecord[];
  later: ApplicationRecord[];
}

export interface ApplicationInsights {
  applied_count: number;
  progressed_count: number;
  progression_rate: number | null;
  assessment_count: number;
  interview_count: number;
  offer_count: number;
  confirmed_response_count: number;
  confirmed_response_rate: number | null;
  pre_application_contact_count: number;
  median_days_to_confirmed_response: number | null;
  median_days_to_first_scheduled_interview: number | null;
  median_days_to_first_completed_interview: number | null;
  follow_up_overdue: number;
  follow_up_this_week: number;
  follow_up_later: number;
  cancelled_interview_count: number;
  source_notes: string;
}

export interface RecruiterResponseInput {
  occurred_at: string;
  channel: "email" | "linkedin" | "phone" | "other";
  response_type:
    | "screening_invite"
    | "interview_invite"
    | "assessment_invite"
    | "rejection"
    | "offer"
    | "information_request"
    | "other";
  notes?: string | null;
}

export interface InterviewBriefQuestion {
  question: string;
  category: string;
  why_asked: string;
  answer_outline: string;
}

export interface InterviewBriefStarStory {
  question: string;
  situation: string;
  task: string;
  action: string;
  result: string;
  evidence_refs: string[];
}

export interface InterviewBriefChecklistItem {
  id: string;
  item: string;
  done: boolean;
}

export interface InterviewBrief {
  id: string;
  application_id: string;
  job_id: string;
  profile_id: string;
  profile_version: number;
  job_content_hash: string;
  analysis_mode: string;
  ai_status: string;
  likely_questions: InterviewBriefQuestion[];
  star_stories: InterviewBriefStarStory[];
  questions_to_ask: string[];
  prep_checklist: InterviewBriefChecklistItem[];
  truthfulness_checks: Record<string, unknown>;
  company_notes: string | null;
  logistics_notes: string | null;
  generated_at: string | null;
  model_used: string | null;
  tokens_in: number;
  tokens_out: number;
  estimated_cost_usd: number;
  is_stale: boolean;
  stale_reason: "profile_changed" | "job_changed" | string | null;
  created_at: string;
  updated_at: string;
}

export interface InterviewBriefUpdateInput {
  company_notes?: string | null;
  logistics_notes?: string | null;
  checklist_done?: Record<string, boolean>;
}
