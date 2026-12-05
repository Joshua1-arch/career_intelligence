"use client";

import type { MatchResult, SkillsGapItem } from "@/types/matching";

const MATCH_LABELS: Record<string, string> = {
  excellent_match: "Excellent Match",
  strong_match: "Strong Match",
  moderate_match: "Moderate Match",
  weak_match: "Weak Match",
  poor_match: "Poor Match",
};

const GAP_BADGE: Record<string, string> = {
  confirmed_strength: "bg-emerald-100 text-emerald-800 border-emerald-200",
  transferable_skill: "bg-sky-100 text-sky-800 border-sky-200",
  partially_supported: "bg-amber-100 text-amber-800 border-amber-200",
  missing_skill: "bg-rose-100 text-rose-800 border-rose-200",
  needs_confirmation: "bg-purple-100 text-purple-800 border-purple-200",
};

const SCORE_MAX: Record<string, { label: string; max: number }> = {
  required_skills: { label: "Required Skills", max: 30 },
  relevant_experience: { label: "Relevant Experience", max: 25 },
  responsibilities: { label: "Role Responsibilities", max: 15 },
  education_domain: { label: "Education & Domain", max: 10 },
  seniority_alignment: { label: "Seniority Alignment", max: 10 },
  preferred_qualifications: { label: "Preferred Qualifications", max: 10 },
};

interface MatchDetailModalProps {
  match: MatchResult | null;
  skillsGaps: SkillsGapItem[];
  onClose: () => void;
}

export function MatchDetailModal({
  match,
  skillsGaps,
  onClose,
}: MatchDetailModalProps) {
  if (!match) return null;

  const gaps = skillsGaps.length > 0 ? skillsGaps : match.skills_gaps || [];
  const elig = match.eligibility_summary || {};

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Detailed Match Analysis and Skills Gap"
    >
      <div className="max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 pb-4">
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              {match.job?.title || "Opportunity Analysis"}
            </h2>
            <p className="text-sm text-slate-600">
              {match.job?.company_name} • Profile v{match.profile_version} • Mode:{" "}
              <span className="font-medium">{match.analysis_mode}</span> ({match.ai_status})
            </p>
          </div>
          <div className="flex items-center gap-3">
            <div className="text-right">
              <div className="text-2xl font-bold text-indigo-700">
                {match.overall_score.toFixed(1)} / 100
              </div>
              <div className="text-xs text-slate-500">
                {MATCH_LABELS[match.match_category] || match.match_category} • confidence: {match.confidence}
              </div>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Close
            </button>
          </div>
        </div>

        {/* Explanation */}
        <section className="mt-4">
          <h3 className="text-sm font-semibold text-slate-900">Why This Score</h3>
          <p className="mt-1 text-sm text-slate-700">{match.explanation}</p>
        </section>

        {/* Weighted Component Breakdown */}
        <section className="mt-5">
          <h3 className="text-sm font-semibold text-slate-900">Score Breakdown (100-Point Rubric)</h3>
          <div className="mt-2 grid gap-3 sm:grid-cols-2">
            {Object.entries(SCORE_MAX).map(([key, meta]) => {
              const val = Number(match.component_scores?.[key] ?? 0);
              const pct = Math.min(100, Math.round((val / meta.max) * 100));
              return (
                <div key={key} className="rounded-lg border border-slate-200 p-3">
                  <div className="flex justify-between text-xs font-medium text-slate-700">
                    <span>{meta.label}</span>
                    <span>
                      {val.toFixed(1)} / {meta.max}
                    </span>
                  </div>
                  <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full rounded-full bg-indigo-600"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Separated Eligibility Check */}
        <section className="mt-5 rounded-lg border border-slate-200 bg-slate-50 p-4">
          <h3 className="text-sm font-semibold text-slate-900">
            Application & Country Eligibility (Separate from Match Score)
          </h3>
          <div className="mt-2 flex flex-wrap gap-2 text-xs">
            <span className="rounded bg-white px-2.5 py-1 border border-slate-200">
              Country Status: <strong>{String(elig.country_eligibility_status || "unknown")}</strong>
            </span>
            <span className="rounded bg-white px-2.5 py-1 border border-slate-200">
              Source Claim: <strong>{String(elig.source_claimed_eligibility || "unknown")}</strong>
            </span>
            <span className="rounded bg-white px-2.5 py-1 border border-slate-200">
              Work Auth: <strong>{String(elig.work_authorization_status || "unknown")}</strong>
            </span>
          </div>
          {Boolean(elig.eligibility_evidence) && (
            <p className="mt-2 text-xs text-slate-600">{String(elig.eligibility_evidence)}</p>
          )}
        </section>

        {/* Strengths & Transferable Skills */}
        <div className="mt-5 grid gap-4 md:grid-cols-2">
          <section className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-4">
            <h3 className="text-sm font-semibold text-emerald-900">Confirmed Strengths</h3>
            {match.strengths.length === 0 ? (
              <p className="mt-1 text-xs text-slate-600">No direct strengths matched yet.</p>
            ) : (
              <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-slate-800">
                {match.strengths.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            )}
          </section>

          <section className="rounded-lg border border-sky-200 bg-sky-50/50 p-4">
            <h3 className="text-sm font-semibold text-sky-900">Transferable Skills</h3>
            {match.transferable_skills.length === 0 ? (
              <p className="mt-1 text-xs text-slate-600">None flagged for this role.</p>
            ) : (
              <ul className="mt-2 space-y-2 text-xs text-slate-800">
                {match.transferable_skills.map((item, idx) => (
                  <li key={idx}>
                    <div className="font-semibold">
                      {item.profile_evidence} → {item.job_requirement}
                    </div>
                    <div className="text-slate-600">{item.rationale}</div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        {/* Potential Concerns */}
        {match.potential_concerns.length > 0 && (
          <section className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-4">
            <h3 className="text-sm font-semibold text-amber-900">Potential Concerns</h3>
            <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-amber-900">
              {match.potential_concerns.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          </section>
        )}

        {/* Dedicated Skills-Gap Breakdown */}
        <section className="mt-5">
          <h3 className="text-sm font-semibold text-slate-900">
            Skills-Gap Analysis ({gaps.length} requirements evaluated)
          </h3>
          {gaps.length === 0 ? (
            <p className="mt-1 text-xs text-slate-500">No structured requirements extracted.</p>
          ) : (
            <div className="mt-2 space-y-2">
              {gaps.map((gap, idx) => (
                <div
                  key={gap.id || `${gap.requirement}-${idx}`}
                  className="rounded-lg border border-slate-200 p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-slate-900">{gap.requirement}</span>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-700">
                        {gap.requirement_type}
                      </span>
                      <span
                        className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
                          GAP_BADGE[gap.classification] || "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {gap.classification}
                      </span>
                      {gap.is_application_blocker && (
                        <span className="rounded bg-rose-100 px-1.5 py-0.5 text-[11px] font-semibold text-rose-800">
                          Blocker
                        </span>
                      )}
                    </div>
                    <span className="text-[11px] text-slate-500">
                      Priority: {gap.learning_priority} • {gap.learnable ? "Learnable" : "Fixed/Credential"}
                    </span>
                  </div>
                  <p className="mt-1 text-slate-600">{gap.why_it_matters}</p>
                  {gap.profile_evidence && (
                    <p className="mt-1 text-emerald-700">Evidence: {gap.profile_evidence}</p>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>

        <footer className="mt-5 flex flex-wrap justify-between border-t border-slate-200 pt-3 text-[11px] text-slate-500">
          <span>
            Model: {match.model_used || "deterministic_rubric"} • Tokens: {match.tokens_in} in /{" "}
            {match.tokens_out} out
          </span>
          <span>Estimated Cost: ${match.estimated_cost_usd.toFixed(6)}</span>
        </footer>
      </div>
    </div>
  );
}
