"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  addLearningPlanItem,
  addProfileSkill,
  fetchJobRequirementsAnalysis,
} from "@/lib/api";
import type { JobOpportunity, JobRequirementsAnalysis } from "@/types/job";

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
  const [analysis, setAnalysis] = useState<JobRequirementsAnalysis | null>(null);
  const [loadingAnalysis, setLoadingAnalysis] = useState(false);
  const [actionBusy, setActionBusy] = useState<string | null>(null);
  const [actionFeedback, setActionFeedback] = useState<string | null>(null);
  const [copiedLink, setCopiedLink] = useState(false);

  const loadAnalysis = useCallback(async (jobId: string) => {
    setLoadingAnalysis(true);
    try {
      const data = await fetchJobRequirementsAnalysis(jobId);
      setAnalysis(data);
    } catch {
      setAnalysis(null);
    } finally {
      setLoadingAnalysis(false);
    }
  }, []);

  useEffect(() => {
    if (!job) {
      setAnalysis(null);
      setActionFeedback(null);
      setCopiedLink(false);
      return;
    }
    void loadAnalysis(job.id);
  }, [job, loadAnalysis]);

  if (!job) return null;

  const isInaccessible =
    job.country_eligibility_status === "excluded" ||
    job.application_availability === "closed_verified" ||
    !job.is_active;

  const destination = analysis?.application_destination;
  const applyUrl = destination?.primary_url || job.application_url || job.listing_url || null;
  const applyLabel =
    destination?.destination_label ||
    (job.application_url
      ? "Apply on Company Website"
      : job.listing_url
      ? "View Original Job Listing"
      : "Application Link Unavailable");

  async function handleConfirmSkill(skillName: string) {
    if (!job) return;
    setActionBusy(`confirm:${skillName}`);
    setActionFeedback(null);
    try {
      await addProfileSkill({
        name: skillName,
        category: "technical_skill",
        proficiency: "Intermediate",
        verification_status: "user_confirmed",
      });
      await loadAnalysis(job.id);
      setActionFeedback(`Confirmed "${skillName}" in your verified Career Profile.`);
    } catch (err) {
      setActionFeedback(err instanceof Error ? err.message : "Failed to confirm skill");
    } finally {
      setActionBusy(null);
    }
  }

  async function handleAddToLearningPlan(skillName: string, reqType: string) {
    if (!job) return;
    setActionBusy(`learn:${skillName}`);
    setActionFeedback(null);
    try {
      await addLearningPlanItem({
        skill_name: skillName,
        target_job_id: job.id,
        context: `${reqType} requirement for ${job.title} at ${job.company_name}`,
      });
      await loadAnalysis(job.id);
      setActionFeedback(`Added "${skillName}" to your Learning Plan (kept off your CV until acquired).`);
    } catch (err) {
      setActionFeedback(err instanceof Error ? err.message : "Failed to add to Learning Plan");
    } finally {
      setActionBusy(null);
    }
  }

  async function handleCopyLink() {
    if (!applyUrl) return;
    try {
      await navigator.clipboard.writeText(applyUrl);
      setCopiedLink(true);
      setTimeout(() => setCopiedLink(false), 2000);
    } catch {
      setActionFeedback(`Application link: ${applyUrl}`);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4"
      role="dialog"
      aria-modal="true"
      aria-label={`Opportunity details for ${job.title}`}
    >
      <div className="max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-2xl border border-slate-200 bg-white shadow-xl">
        {/* Sticky Header */}
        <div className="sticky top-0 z-10 flex items-start justify-between gap-4 border-b border-slate-200 bg-white px-6 py-4">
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

        <div className="space-y-6 px-6 py-5 text-sm text-slate-700">
          {/* Verified Application Destination Banner */}
          <section className="rounded-xl border border-indigo-200 bg-indigo-50/60 p-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-indigo-900">
                  Verified Application Destination
                </h3>
                <p className="mt-0.5 text-xs text-slate-700">
                  {destination?.disclaimer ||
                    "Clicking Apply opens the external destination in a new tab; it does not submit your application."}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {applyUrl ? (
                  <>
                    <a
                      href={applyUrl}
                      target="_blank"
                      rel="noreferrer"
                      className={
                        isInaccessible
                          ? "rounded-lg border border-slate-300 bg-slate-100 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-200"
                          : "rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                      }
                    >
                      {applyLabel} ↗
                    </a>
                    <button
                      type="button"
                      onClick={() => void handleCopyLink()}
                      className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      {copiedLink ? "Copied ✓" : "Copy Application Link"}
                    </button>
                  </>
                ) : (
                  <span className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-900">
                    Application Link Unavailable
                  </span>
                )}
              </div>
            </div>
          </section>

          {actionFeedback && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900">
              {actionFeedback}
            </div>
          )}

          {/* Job Requirements Analysis (Feature 1) */}
          <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">
                Job Requirements Analysis
              </h3>
              {analysis?.match_explanation.overall_score !== null &&
                analysis?.match_explanation.overall_score !== undefined && (
                  <span className="rounded-full bg-indigo-100 px-2.5 py-0.5 text-xs font-semibold text-indigo-800">
                    Match {analysis.match_explanation.overall_score.toFixed(1)}%
                  </span>
                )}
            </div>

            {loadingAnalysis ? (
              <p className="text-xs text-slate-500">Analyzing requirements against your profile...</p>
            ) : analysis ? (
              <div className="space-y-4">
                {/* A. Skills I Have */}
                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-emerald-800">
                    A. Skills I Have ({analysis.skills_i_have.length})
                  </h4>
                  {analysis.skills_i_have.length === 0 ? (
                    <p className="mt-1 text-xs text-slate-500">
                      No direct skill matches confirmed yet.
                    </p>
                  ) : (
                    <div className="mt-2 flex flex-wrap gap-2">
                      {analysis.skills_i_have.map((item) => (
                        <span
                          key={item.skill}
                          title={item.profile_evidence || item.why_it_matters}
                          className="rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-900"
                        >
                          ✓ {item.skill} ({item.requirement_type})
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                {/* B. Missing or Unverified Skills */}
                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-amber-800">
                    B. Missing or Unverified Skills ({analysis.missing_or_unverified_skills.length})
                  </h4>
                  <p className="mt-0.5 text-xs text-slate-500">
                    Skills absent from your profile are not assumed missing—confirm skills you have, or add genuine gaps to your Learning Plan.
                  </p>
                  {analysis.missing_or_unverified_skills.length === 0 ? (
                    <p className="mt-1.5 text-xs text-emerald-700">
                      All extracted skill requirements are satisfied in your profile.
                    </p>
                  ) : (
                    <div className="mt-2 space-y-2">
                      {analysis.missing_or_unverified_skills.map((item) => (
                        <div
                          key={item.skill}
                          className="flex flex-col gap-2 rounded-lg border border-amber-200 bg-amber-50/50 p-3 sm:flex-row sm:items-center sm:justify-between"
                        >
                          <div>
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="text-xs font-semibold text-slate-900">
                                {item.skill}
                              </span>
                              <span className="rounded bg-white px-1.5 py-0.5 text-[11px] font-medium text-slate-700 border border-slate-200">
                                {item.requirement_type}
                              </span>
                              <span className="text-[11px] text-amber-800">
                                {item.classification.replace(/_/g, " ")}
                              </span>
                              {item.in_learning_plan && (
                                <span className="rounded bg-sky-100 px-2 py-0.5 text-[11px] font-medium text-sky-800">
                                  In Learning Plan ({item.learning_plan_status})
                                </span>
                              )}
                            </div>
                            <p className="mt-0.5 text-xs text-slate-600">{item.why_it_matters}</p>
                          </div>
                          <div className="flex shrink-0 flex-wrap gap-1.5">
                            <button
                              type="button"
                              disabled={actionBusy !== null}
                              onClick={() => void handleConfirmSkill(item.skill)}
                              className="rounded-md bg-emerald-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                            >
                              {actionBusy === `confirm:${item.skill}`
                                ? "Saving..."
                                : "Add to My Skills"}
                            </button>
                            {!item.in_learning_plan && (
                              <button
                                type="button"
                                disabled={actionBusy !== null}
                                onClick={() =>
                                  void handleAddToLearningPlan(item.skill, item.requirement_type)
                                }
                                className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                              >
                                {actionBusy === `learn:${item.skill}`
                                  ? "Adding..."
                                  : "Add to Learning Plan"}
                              </button>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* C. Other Requirements */}
                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                    C. Other Requirements (Education, Experience, Location, Work Auth & Documents)
                  </h4>
                  <div className="mt-2 grid gap-2 sm:grid-cols-2">
                    {analysis.other_requirements.map((req, idx) => (
                      <div
                        key={idx}
                        className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold capitalize text-slate-800">
                            {req.category.replace("_", " ")}
                          </span>
                          <span className="rounded bg-white px-1.5 py-0.5 text-[11px] text-slate-600 border border-slate-200">
                            {req.status.replace("_", " ")}
                          </span>
                        </div>
                        <p className="mt-1 font-medium text-slate-900">{req.requirement}</p>
                        {req.detail && <p className="mt-0.5 text-slate-600">{req.detail}</p>}
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-500">Requirements analysis unavailable.</p>
            )}
          </section>

          {/* Better Match & Compatibility Explanation (Feature 2) */}
          {analysis?.match_explanation && (
            <section className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs space-y-2">
              <h3 className="text-sm font-bold text-slate-900">
                Match & Compatibility Explanation
              </h3>
              <p className="text-slate-700">{analysis.match_explanation.suitability_summary}</p>
              <p className="text-slate-700">
                <strong>Location & Work Authorization:</strong>{" "}
                {analysis.match_explanation.location_and_work_auth_compatibility}
              </p>
              {analysis.match_explanation.improvement_recommendations.length > 0 && (
                <div>
                  <strong className="text-slate-800">Recommended Next Steps Before Applying:</strong>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 text-slate-700">
                    {analysis.match_explanation.improvement_recommendations.map((rec, i) => (
                      <li key={i}>{rec}</li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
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
            {job.listing_url && (
              <a
                href={job.listing_url}
                target="_blank"
                rel="noreferrer"
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Original Post URL
              </a>
            )}
            <Link
              href={`/applications?jobId=${encodeURIComponent(job.id)}`}
              className="rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
            >
              Open Application Preparation →
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
