"use client";

import type { JobOpportunity } from "@/types/job";

interface OpportunityDetailModalProps {
  job: JobOpportunity | null;
  onClose: () => void;
  onToggleBookmark: (job: JobOpportunity) => void;
  onCheckLiveness: (jobId: string) => void;
  checkingLiveness: boolean;
}

export function OpportunityDetailModal({
  job,
  onClose,
  onToggleBookmark,
  onCheckLiveness,
  checkingLiveness,
}: OpportunityDetailModalProps) {
  if (!job) return null;

  const isInaccessible =
    job.country_eligibility_status === "excluded" ||
    job.application_availability === "closed_verified" ||
    !job.is_active;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4"
      role="dialog"
      aria-modal="true"
      aria-label={`Opportunity details for ${job.title}`}
    >
      <div className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-2xl border border-slate-200 bg-white shadow-xl">
        <div className="sticky top-0 flex items-start justify-between gap-4 border-b border-slate-200 bg-white px-6 py-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-indigo-700">
              {job.company_name} • {job.source_platform || job.source}
            </p>
            <h2 className="mt-0.5 text-lg font-bold text-slate-900">{job.title}</h2>
            <p className="mt-1 text-xs text-slate-500">
              {job.location_raw || "Location unspecified"} •{" "}
              {job.work_mode || "unknown"} • {job.employment_type || "unknown"}
              {job.experience_level && job.experience_level !== "unspecified"
                ? ` • ${job.experience_level}`
                : ""}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Close
          </button>
        </div>

        <div className="space-y-5 px-6 py-5 text-sm text-slate-700">
          {/* Status & Quality Signals */}
          <div className="grid gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 sm:grid-cols-2">
            <div>
              <span className="text-xs font-semibold uppercase text-slate-500">
                Country Eligibility
              </span>
              <p className="mt-0.5 font-medium text-slate-900">
                {job.country_eligibility_status}
              </p>
              {job.eligibility_evidence && (
                <p className="mt-0.5 text-xs text-slate-600">
                  {job.eligibility_evidence}
                </p>
              )}
            </div>
            <div>
              <span className="text-xs font-semibold uppercase text-slate-500">
                Application Availability & Freshness
              </span>
              <p className="mt-0.5 font-medium text-slate-900">
                {job.application_availability} • Feed: {job.freshness_status}
              </p>
              <p className="mt-0.5 text-xs text-slate-600">
                {job.posted_at
                  ? `Published ${new Date(job.posted_at).toLocaleDateString()}`
                  : "Publication date not provided"}
                {" • "}Discovered {new Date(job.discovered_at).toLocaleDateString()}
              </p>
            </div>
            {job.compensation_text && (
              <div>
                <span className="text-xs font-semibold uppercase text-slate-500">
                  Compensation
                </span>
                <p className="mt-0.5 font-medium text-emerald-800">
                  {job.compensation_text}
                </p>
              </div>
            )}
            <div>
              <span className="text-xs font-semibold uppercase text-slate-500">
                Source Attribution & Provenance
              </span>
              <p className="mt-0.5 text-xs text-slate-700">
                {job.attribution_text || `Sourced via ${job.source_platform || job.source}.`}
              </p>
              <p className="mt-0.5 text-xs text-slate-500">
                Reliability: {job.source_reliability || "standard"}
                {job.is_direct_employer === true
                  ? " • Direct employer"
                  : job.is_direct_employer === false
                  ? " • Third-party / recruiter post"
                  : ""}
                {job.source_author ? ` • Author: ${job.source_author}` : ""}
              </p>
            </div>
          </div>

          {/* Quality / Risk Warnings */}
          {(job.is_incomplete ||
            (job.scam_risk_flags && job.scam_risk_flags.length > 0) ||
            job.possible_duplicate_of_id) && (
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
              <p className="font-semibold">Review & Quality Flags</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-4">
                {job.is_incomplete && (
                  <li>Listing is flagged as incomplete (missing company, detail, or apply link).</li>
                )}
                {job.scam_risk_flags?.map((flag) => (
                  <li key={flag}>Flag: {flag.replace(/_/g, " ")}</li>
                ))}
                {job.possible_duplicate_of_id && (
                  <li>
                    Possible cross-platform duplicate ({job.duplicate_reason},{" "}
                    {Math.round((job.duplicate_similarity || 0) * 100)}% match).
                  </li>
                )}
              </ul>
            </div>
          )}

          {/* Skills & Education */}
          {(job.normalized_skills.length > 0 || job.education_requirements) && (
            <div className="space-y-2">
              {job.normalized_skills.length > 0 && (
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Extracted Skills
                  </h3>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {job.normalized_skills.map((skill) => (
                      <span
                        key={skill}
                        className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700"
                      >
                        {skill}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {job.education_requirements && (
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Education Requirements
                  </h3>
                  <p className="mt-0.5 text-sm text-slate-700">
                    {job.education_requirements}
                  </p>
                </div>
              )}
            </div>
          )}

          {/* Responsibilities */}
          {job.responsibilities && job.responsibilities.length > 0 && (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Key Responsibilities
              </h3>
              <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm text-slate-700">
                {job.responsibilities.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Full Description */}
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Full Opportunity Description
            </h3>
            <p className="mt-1.5 whitespace-pre-wrap rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs leading-relaxed text-slate-700">
              {job.description_normalized || "No detailed description provided by source."}
            </p>
          </div>
        </div>

        {/* Footer Actions */}
        <div className="sticky bottom-0 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-white px-6 py-4">
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => onToggleBookmark(job)}
              className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
                job.is_saved
                  ? "border-amber-300 bg-amber-50 text-amber-900"
                  : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              {job.is_saved ? "Saved ★" : "Save Opportunity"}
            </button>
            <button
              type="button"
              disabled={checkingLiveness}
              onClick={() => onCheckLiveness(job.id)}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              {checkingLiveness ? "Checking..." : "Verify Liveness"}
            </button>
          </div>

          <div className="flex flex-wrap gap-2">
            <a
              href={job.listing_url}
              target="_blank"
              rel="noreferrer"
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Original Post URL
            </a>
            {job.application_url && (
              <a
                href={job.application_url}
                target="_blank"
                rel="noreferrer"
                className={
                  isInaccessible
                    ? "rounded-lg border border-slate-300 bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-600"
                    : "rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                }
              >
                {isInaccessible ? "View Application Link" : "Open Direct Application"}
              </a>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
