"use client";

import { useCallback, useEffect, useState } from "react";
import {
  addLearningPlanItem,
  addProfileSkill,
  confirmExternalSubmission,
  fetchJobRequirementsAnalysis,
  fetchLearningPlan,
  promoteLearningPlanItem,
  updateApplication,
  updateLearningPlanItem,
} from "@/lib/api";
import type { JobRequirementsAnalysis } from "@/types/job";
import type { LearningPlanItem } from "@/types/profile";
import type { ApplicationRecord } from "@/types/tailoring";

const CHECKLIST_ITEMS: Array<{ key: string; label: string }> = [
  { key: "review_requirements", label: "Review job requirements" },
  { key: "review_missing_skills", label: "Review missing or unverified skills" },
  { key: "confirm_profile", label: "Confirm profile information" },
  { key: "generate_cv", label: "Generate tailored CV" },
  { key: "generate_cover_letter", label: "Generate cover letter" },
  { key: "approve_documents", label: "Review and approve documents" },
  { key: "open_destination", label: "Open external application destination" },
  { key: "submit_externally", label: "Submit application externally" },
  { key: "record_status", label: "Return and record application status" },
];

interface ApplicationPrepPanelProps {
  jobId: string;
  application: ApplicationRecord | null;
  onUpdated: () => Promise<void>;
}

export function ApplicationPrepPanel({
  jobId,
  application,
  onUpdated,
}: ApplicationPrepPanelProps) {
  const [analysis, setAnalysis] = useState<JobRequirementsAnalysis | null>(null);
  const [learningPlan, setLearningPlan] = useState<LearningPlanItem[]>([]);
  const [checklist, setChecklist] = useState<Record<string, boolean>>({});
  const [submissionRef, setSubmissionRef] = useState("");
  const [submissionNotes, setSubmissionNotes] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const loadPanel = useCallback(async () => {
    try {
      const [reqData, lpData] = await Promise.all([
        fetchJobRequirementsAnalysis(jobId),
        fetchLearningPlan(),
      ]);
      setAnalysis(reqData);
      setLearningPlan(lpData);
      setChecklist(
        application?.preparation_checklist || reqData.preparation_checklist || {}
      );
      setSubmissionRef(
        application?.submission_reference || reqData.submission_reference || ""
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load requirements analysis"
      );
    }
  }, [jobId, application?.preparation_checklist, application?.submission_reference]);

  useEffect(() => {
    void loadPanel();
  }, [loadPanel]);

  async function handleConfirmSkill(skillName: string) {
    setBusy(`skill:${skillName}`);
    setError(null);
    setFeedback(null);
    try {
      await addProfileSkill({
        name: skillName,
        category: "technical_skill",
        proficiency: "Intermediate",
        verification_status: "user_confirmed",
      });
      await loadPanel();
      setFeedback(`Confirmed "${skillName}" in your verified Master Profile.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to confirm skill");
    } finally {
      setBusy(null);
    }
  }

  async function handleAddLearning(skillName: string, reqType: string) {
    setBusy(`learn:${skillName}`);
    setError(null);
    setFeedback(null);
    try {
      await addLearningPlanItem({
        skill_name: skillName,
        target_job_id: jobId,
        context: `${reqType} requirement for ${analysis?.title || "role"} at ${
          analysis?.company_name || "company"
        }`,
      });
      await loadPanel();
      setFeedback(
        `Added "${skillName}" to your Learning Plan (not added to your CV).`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add learning item");
    } finally {
      setBusy(null);
    }
  }

  async function handleLearningStatus(itemId: string, status: string) {
    setBusy(`lp:${itemId}`);
    setError(null);
    try {
      await updateLearningPlanItem(itemId, { status });
      await loadPanel();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update learning status");
    } finally {
      setBusy(null);
    }
  }

  async function handlePromoteSkill(itemId: string) {
    setBusy(`promote:${itemId}`);
    setError(null);
    setFeedback(null);
    try {
      const res = await promoteLearningPlanItem(itemId, "Intermediate");
      await loadPanel();
      setFeedback(
        `Promoted "${res.verified_skill.name}" to your verified Career Profile.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to promote skill");
    } finally {
      setBusy(null);
    }
  }

  async function handleToggleChecklist(key: string) {
    const next = { ...checklist, [key]: !checklist[key] };
    setChecklist(next);
    if (!application) return;
    try {
      await updateApplication(application.id, { preparation_checklist: next });
      await onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save checklist");
    }
  }

  async function handleExternalSubmission(submitted: boolean) {
    setBusy(submitted ? "submit-yes" : "submit-no");
    setError(null);
    setFeedback(null);
    try {
      await confirmExternalSubmission({
        job_id: jobId,
        submitted,
        submission_reference: submissionRef.trim() || null,
        notes: submissionNotes.trim() || null,
        external_application_url:
          analysis?.application_destination.primary_url || null,
      });
      await onUpdated();
      await loadPanel();
      setFeedback(
        submitted
          ? "External submission confirmed and recorded in your timeline."
          : "Marked as not submitted yet."
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to update submission state"
      );
    } finally {
      setBusy(null);
    }
  }

  async function handleCopyUrl(url: string) {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setFeedback(`Application URL: ${url}`);
    }
  }

  if (!analysis) {
    return null;
  }

  const dest = analysis.application_destination;

  return (
    <div className="space-y-4">
      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800">
          {error}
        </div>
      )}
      {feedback && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900">
          {feedback}
        </div>
      )}

      {/* Verified Application Destination */}
      <section className="rounded-xl border border-indigo-200 bg-indigo-50/50 p-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h3 className="text-sm font-semibold text-indigo-950">
              Verified External Application Destination
            </h3>
            <p className="mt-0.5 text-xs text-slate-600">{dest.disclaimer}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {dest.primary_url ? (
              <>
                <a
                  href={dest.primary_url}
                  target="_blank"
                  rel="noreferrer"
                  className="rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                >
                  {dest.destination_label} ↗
                </a>
                <button
                  type="button"
                  onClick={() => void handleCopyUrl(dest.primary_url!)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  {copied ? "Copied ✓" : "Copy Link"}
                </button>
              </>
            ) : (
              <span className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-medium text-amber-900">
                Application Link Unavailable
              </span>
            )}
          </div>
        </div>
      </section>

      {/* Job Requirements Analysis & Skills Management */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-900">
            Job Requirements Analysis & Skills Management
          </h3>
          {analysis.match_explanation.overall_score !== null && (
            <span className="rounded-full bg-indigo-100 px-2.5 py-0.5 text-xs font-semibold text-indigo-800">
              Match {analysis.match_explanation.overall_score.toFixed(1)}%
            </span>
          )}
        </div>

        <p className="text-xs text-slate-600">
          {analysis.match_explanation.suitability_summary}
        </p>

        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-lg border border-emerald-200 bg-emerald-50/40 p-3">
            <h4 className="text-xs font-semibold uppercase text-emerald-900">
              Skills I Have ({analysis.skills_i_have.length})
            </h4>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {analysis.skills_i_have.length === 0 ? (
                <span className="text-xs text-slate-500">None matched yet.</span>
              ) : (
                analysis.skills_i_have.map((s) => (
                  <span
                    key={s.skill}
                    className="rounded bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-900"
                  >
                    ✓ {s.skill} ({s.requirement_type})
                  </span>
                ))
              )}
            </div>
          </div>

          <div className="rounded-lg border border-amber-200 bg-amber-50/40 p-3">
            <h4 className="text-xs font-semibold uppercase text-amber-900">
              Missing or Unverified ({analysis.missing_or_unverified_skills.length})
            </h4>
            <div className="mt-2 space-y-2">
              {analysis.missing_or_unverified_skills.length === 0 ? (
                <span className="text-xs text-emerald-700">No missing skills.</span>
              ) : (
                analysis.missing_or_unverified_skills.map((s) => (
                  <div
                    key={s.skill}
                    className="flex flex-wrap items-center justify-between gap-2 rounded border border-amber-200 bg-white px-2.5 py-1.5 text-xs"
                  >
                    <div>
                      <span className="font-semibold text-slate-900">{s.skill}</span>{" "}
                      <span className="text-slate-500">({s.requirement_type})</span>
                      {s.in_learning_plan && (
                        <span className="ml-1.5 rounded bg-sky-100 px-1.5 py-0.5 text-[10px] font-medium text-sky-800">
                          {s.learning_plan_status}
                        </span>
                      )}
                    </div>
                    <div className="flex gap-1">
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() => void handleConfirmSkill(s.skill)}
                        className="rounded bg-emerald-600 px-2 py-0.5 text-[11px] font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                      >
                        Add to My Skills
                      </button>
                      {!s.in_learning_plan && (
                        <button
                          type="button"
                          disabled={busy !== null}
                          onClick={() =>
                            void handleAddLearning(s.skill, s.requirement_type)
                          }
                          className="rounded border border-slate-300 px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                        >
                          Learning Plan
                        </button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>

        {/* Learning Plan Items */}
        {learningPlan.length > 0 && (
          <div className="border-t border-slate-100 pt-3">
            <h4 className="text-xs font-semibold uppercase text-slate-600">
              Skills Learning Plan ({learningPlan.length}) — Kept separate from CV until acquired
            </h4>
            <div className="mt-2 space-y-1.5">
              {learningPlan.map((lp) => (
                <div
                  key={lp.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs"
                >
                  <div>
                    <span className="font-semibold text-slate-900">{lp.skill_name}</span>
                    {lp.context && (
                      <span className="ml-2 text-slate-500">— {lp.context}</span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <select
                      aria-label={`Learning status for ${lp.skill_name}`}
                      value={lp.status}
                      disabled={busy !== null}
                      onChange={(e) => void handleLearningStatus(lp.id, e.target.value)}
                      className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                    >
                      <option value="learning">Learning</option>
                      <option value="completed">Completed</option>
                      <option value="acquired">Acquired</option>
                    </select>
                    {lp.status !== "acquired" && (
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() => void handlePromoteSkill(lp.id)}
                        className="rounded bg-indigo-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                      >
                        Confirm & Add to Profile
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* Application Preparation Checklist & Submission Confirmation */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">
            Application Preparation Checklist
          </h3>
          <p className="text-xs text-slate-500">
            Opening the external link never marks an application submitted. Confirm submission explicitly below after you apply.
          </p>
        </div>

        <div className="grid gap-2 sm:grid-cols-2">
          {CHECKLIST_ITEMS.map((item) => (
            <label
              key={item.key}
              className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-800"
            >
              <input
                type="checkbox"
                checked={Boolean(checklist[item.key])}
                onChange={() => void handleToggleChecklist(item.key)}
              />
              <span>{item.label}</span>
            </label>
          ))}
        </div>

        <div className="border-t border-slate-200 pt-4 space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-600">
                Confirmation / Reference Number (Optional)
              </label>
              <input
                type="text"
                value={submissionRef}
                onChange={(e) => setSubmissionRef(e.target.value)}
                placeholder="e.g. APP-2026-1042"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600">
                Submission Notes (Optional)
              </label>
              <input
                type="text"
                value={submissionNotes}
                onChange={(e) => setSubmissionNotes(e.target.value)}
                placeholder="e.g. Submitted via company portal"
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              />
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy !== null}
              onClick={() => void handleExternalSubmission(true)}
              className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              {busy === "submit-yes"
                ? "Recording..."
                : "I have submitted this application."}
            </button>
            <button
              type="button"
              disabled={busy !== null}
              onClick={() => void handleExternalSubmission(false)}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              Not submitted yet
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}
