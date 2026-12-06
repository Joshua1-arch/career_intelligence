"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  approveTailoredPackage,
  exportPackageDocuments,
  fetchApplications,
  fetchJob,
  fetchTailoredPackages,
  generateTailoredPackage,
  getDownloadDocumentUrl,
  prepareApplication,
  rejectTailoredPackage,
  updateApplication,
  updateTailoredPackage,
} from "@/lib/api";
import { ApplicationInsights } from "@/components/ApplicationInsights";
import { ApplicationPrepPanel } from "@/components/ApplicationPrepPanel";
import { ApplicationTimeline } from "@/components/ApplicationTimeline";
import { InterviewWorkspace } from "@/components/InterviewWorkspace";
import { PrepareWorkspace } from "@/components/PrepareWorkspace";
import type { JobOpportunity } from "@/types/job";
import type {
  ApplicationRecord,
  ApplicationTrackingStatus,
  TailoredPackage,
} from "@/types/tailoring";

const APPROVAL_BADGE: Record<string, string> = {
  approved: "bg-emerald-100 text-emerald-900 border-emerald-300",
  pending_review: "bg-amber-100 text-amber-900 border-amber-300",
  draft: "bg-slate-100 text-slate-700 border-slate-300",
  rejected: "bg-rose-100 text-rose-900 border-rose-300",
};

const APP_STATUS_OPTIONS: Array<{ value: ApplicationTrackingStatus; label: string }> = [
  { value: "discovered", label: "Discovered" },
  { value: "preparing", label: "Preparing" },
  { value: "ready_for_review", label: "Ready for Review" },
  { value: "approved", label: "Approved" },
  { value: "applied_manually", label: "Applied Manually" },
  { value: "assessment", label: "Assessment" },
  { value: "interview", label: "Interview" },
  { value: "offer", label: "Offer" },
  { value: "rejected", label: "Rejected" },
  { value: "withdrawn", label: "Withdrawn" },
];

const SEVERITY_BADGE: Record<string, string> = {
  blocker: "border-rose-300 bg-rose-50 text-rose-900",
  high: "border-amber-300 bg-amber-50 text-amber-900",
  advisory: "border-sky-200 bg-sky-50 text-sky-900",
};

type WorkspaceTab = "pipeline" | "prepare" | "interviews" | "insights";

const WORKSPACE_TABS: Array<{ key: WorkspaceTab; label: string }> = [
  { key: "pipeline", label: "Pipeline" },
  { key: "prepare", label: "Prepare" },
  { key: "interviews", label: "Interviews" },
  { key: "insights", label: "Insights" },
];

export function ApplicationsWorkspace() {
  const searchParams = useSearchParams();
  const initialJobId = searchParams.get("jobId");

  const [packages, setPackages] = useState<TailoredPackage[]>([]);
  const [applications, setApplications] = useState<ApplicationRecord[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(initialJobId);
  const [pendingJob, setPendingJob] = useState<JobOpportunity | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("pipeline");
  const [timelineRefreshKey, setTimelineRefreshKey] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Editable package fields
  const [headlineDraft, setHeadlineDraft] = useState("");
  const [summaryDraft, setSummaryDraft] = useState("");
  const [skillsDraft, setSkillsDraft] = useState("");
  const [bulletsDraft, setBulletsDraft] = useState("");
  const [coverLetterDraft, setCoverLetterDraft] = useState("");
  const [reviewerNotesDraft, setReviewerNotesDraft] = useState("");

  // Editable application tracking fields
  const [appStatusDraft, setAppStatusDraft] = useState<ApplicationTrackingStatus>("preparing");
  const [eligibilityConfirmedDraft, setEligibilityConfirmedDraft] = useState(false);
  const [livenessConfirmedDraft, setLivenessConfirmedDraft] = useState(false);
  const [appUrlDraft, setAppUrlDraft] = useState("");
  const [channelDraft, setChannelDraft] = useState("");
  const [appliedDateDraft, setAppliedDateDraft] = useState("");
  const [followUpDateDraft, setFollowUpDateDraft] = useState("");
  const [appNotesDraft, setAppNotesDraft] = useState("");

  const appByJobId = useMemo(() => {
    const map: Record<string, ApplicationRecord> = {};
    applications.forEach((a) => {
      map[a.job_id] = a;
    });
    return map;
  }, [applications]);

  const filteredPackages = useMemo(() => {
    return packages.filter((pkg) => {
      if (!statusFilter) return true;
      const app = appByJobId[pkg.job_id];
      return app?.status === statusFilter;
    });
  }, [packages, appByJobId, statusFilter]);

  const selectedPkg = useMemo(() => {
    if (selectedJobId) {
      const found = packages.find((p) => p.job_id === selectedJobId);
      if (found) return found;
      // A job was explicitly requested but has no package yet: show the prepare view.
      if (pendingJob) return null;
    }
    if (!filteredPackages.length && !packages.length) return null;
    return filteredPackages[0] || packages[0] || null;
  }, [filteredPackages, packages, pendingJob, selectedJobId]);

  const selectedApp = selectedPkg ? appByJobId[selectedPkg.job_id] || null : null;

  const syncDrafts = useCallback(
    (pkg: TailoredPackage | null, app: ApplicationRecord | null) => {
      if (pkg) {
        setHeadlineDraft(pkg.tailored_headline || "");
        setSummaryDraft(pkg.tailored_summary || "");
        setSkillsDraft((pkg.selected_skills || []).map((s) => s.name).join(", "));
        setBulletsDraft(
          (pkg.comparison_summary?.tailored_experience_bullets || []).join("\n")
        );
        setCoverLetterDraft(pkg.cover_letter || "");
        setReviewerNotesDraft(pkg.reviewer_notes || "");
      }
      if (app) {
        setAppStatusDraft((app.status as ApplicationTrackingStatus) || "preparing");
        setEligibilityConfirmedDraft(app.eligibility_confirmed);
        setLivenessConfirmedDraft(app.liveness_confirmed);
        setAppUrlDraft(app.external_application_url || "");
        setChannelDraft(app.submission_channel || "");
        setAppliedDateDraft(app.applied_at ? app.applied_at.slice(0, 10) : "");
        setFollowUpDateDraft(app.follow_up_date ? app.follow_up_date.slice(0, 10) : "");
        setAppNotesDraft(app.notes || "");
      } else {
        setAppStatusDraft("preparing");
        setEligibilityConfirmedDraft(false);
        setLivenessConfirmedDraft(false);
        setAppUrlDraft(pkg?.job?.application_url || pkg?.job?.listing_url || "");
        setChannelDraft("");
        setAppliedDateDraft("");
        setFollowUpDateDraft("");
        setAppNotesDraft("");
      }
    },
    []
  );

  const loadWorkspace = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [pkgList, appList] = await Promise.all([
        fetchTailoredPackages(),
        fetchApplications(),
      ]);
      setPackages(pkgList);
      setApplications(appList);
      const targetJobId = selectedJobId || pkgList[0]?.job_id || null;
      if (targetJobId && !selectedJobId) {
        setSelectedJobId(targetJobId);
      }

      let jobWithoutPackage: JobOpportunity | null = null;
      if (selectedJobId && !pkgList.some((p) => p.job_id === selectedJobId)) {
        jobWithoutPackage = await fetchJob(selectedJobId);
      }
      setPendingJob(jobWithoutPackage);

      const targetPkg =
        (targetJobId && pkgList.find((p) => p.job_id === targetJobId)) || pkgList[0] || null;
      const targetApp =
        (targetPkg && appList.find((a) => a.job_id === targetPkg.job_id)) || null;
      syncDrafts(targetPkg, targetApp);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load applications workspace");
    } finally {
      setLoading(false);
    }
  }, [selectedJobId, syncDrafts]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  useEffect(() => {
    setSelectedJobId(initialJobId);
  }, [initialJobId]);

  function handleSelectPackage(pkg: TailoredPackage) {
    setSelectedJobId(pkg.job_id);
    syncDrafts(pkg, appByJobId[pkg.job_id] || null);
    setNotice(null);
    setError(null);
  }

  async function handleSaveEdits(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedPkg) return;
    setBusyAction("save");
    setError(null);
    setNotice(null);
    try {
      const skills = skillsDraft
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const bullets = bulletsDraft
        .split("\n")
        .map((b) => b.trim())
        .filter(Boolean);
      const updated = await updateTailoredPackage(selectedPkg.id, {
        tailored_headline: headlineDraft,
        tailored_summary: summaryDraft,
        selected_skills: skills,
        tailored_experience_bullets: bullets,
        cover_letter: coverLetterDraft,
        reviewer_notes: reviewerNotesDraft,
      });
      await loadWorkspace();
      setNotice(
        `Saved edits (${updated.approval_status}). Previous approvals and exports were cleared for re-review.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save package edits");
    } finally {
      setBusyAction(null);
    }
  }

  async function handleRegenerate() {
    if (!selectedPkg) return;
    if (
      selectedPkg.job &&
      (selectedPkg.job.country_eligibility_status === "excluded" ||
        selectedPkg.job.application_availability === "closed_verified")
    ) {
      setError("This listing is closed or excludes Nigeria, so it cannot be prepared.");
      return;
    }
    setBusyAction("regen");
    setError(null);
    setNotice(null);
    try {
      await generateTailoredPackage(selectedPkg.job_id, {
        force_refresh: true,
        allow_ineligible_draft: false,
      });
      await loadWorkspace();
      setNotice("Regenerated tailored CV & cover letter draft (reset to pending_review).");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Regeneration failed");
    } finally {
      setBusyAction(null);
    }
  }

  async function handleGenerateForPendingJob() {
    if (!pendingJob) return;
    if (pendingJobIsInaccessible) {
      setError("This listing is closed or excludes Nigeria, so it cannot be prepared.");
      return;
    }
    setBusyAction("generate");
    setError(null);
    setNotice(null);
    try {
      await generateTailoredPackage(pendingJob.id, {
        force_refresh: true,
        allow_ineligible_draft: false,
      });
      await loadWorkspace();
      setNotice("Tailored CV & cover letter generated. Review the diff, warnings, and truthfulness audit before approving.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tailored package generation failed");
    } finally {
      setBusyAction(null);
    }
  }

  async function handleApprovalDecision(approve: boolean) {
    if (!selectedPkg) return;
    setBusyAction(approve ? "approve" : "reject");
    setError(null);
    setNotice(null);
    try {
      if (approve) {
        await approveTailoredPackage(selectedPkg.id, reviewerNotesDraft);
        setNotice("Package explicitly approved. You may now export DOCX and PDF documents.");
      } else {
        await rejectTailoredPackage(selectedPkg.id, reviewerNotesDraft);
        setNotice("Package marked rejected; exports disabled.");
      }
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval action failed");
    } finally {
      setBusyAction(null);
    }
  }

  async function handleExportDocuments() {
    if (!selectedPkg) return;
    setBusyAction("export");
    setError(null);
    setNotice(null);
    try {
      await exportPackageDocuments(selectedPkg.id);
      await loadWorkspace();
      setNotice("Exported DOCX and PDF documents for both Tailored CV and Cover Letter.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Document export failed");
    } finally {
      setBusyAction(null);
    }
  }

  async function handleSaveTracking(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedPkg) return;
    setBusyAction("track");
    setError(null);
    setNotice(null);
    try {
      let app = selectedApp;
      if (!app) {
        app = await prepareApplication({
          job_id: selectedPkg.job_id,
          tailored_package_id: selectedPkg.id,
          notes: appNotesDraft || null,
        });
      }
      await updateApplication(app.id, {
        status: appStatusDraft,
        eligibility_confirmed: eligibilityConfirmedDraft,
        liveness_confirmed: livenessConfirmedDraft,
        external_application_url: appUrlDraft.trim() || null,
        submission_channel: channelDraft.trim() || null,
        applied_at: appliedDateDraft ? `${appliedDateDraft}T00:00:00Z` : null,
        follow_up_date: followUpDateDraft ? `${followUpDateDraft}T00:00:00Z` : null,
        notes: appNotesDraft.trim() || null,
      });
      await loadWorkspace();
      setTimelineRefreshKey((value) => value + 1);
      setNotice("Application preparation & tracking status saved (automatic submission remains disabled).");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update application status");
    } finally {
      setBusyAction(null);
    }
  }

  if (loading) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-10 text-sm text-slate-600">
        Loading Applications & Tailoring workspace...
      </div>
    );
  }

  const isJobInaccessible = Boolean(
    selectedPkg?.job &&
      (selectedPkg.job.country_eligibility_status === "excluded" ||
        selectedPkg.job.application_availability === "closed_verified")
  );
  const pendingJobIsInaccessible = Boolean(
    pendingJob &&
      (pendingJob.country_eligibility_status === "excluded" ||
        !pendingJob.is_active ||
        pendingJob.application_availability === "closed_verified")
  );
  const canExportOrDownload =
    selectedPkg?.approval_status === "approved" && !isJobInaccessible;

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Applications &amp; AI Tailoring Workspace
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Review tailored CVs, cover letters, CV-vs-JD diffs, and missing qualification warnings. Final DOCX/PDF exports and application tracking require explicit human approval; automatic submission is blocked.
          </p>
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All application statuses ({packages.length})</option>
          {APP_STATUS_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </header>

      <nav
        className="flex flex-wrap gap-1 border-b border-slate-200 pb-2"
        aria-label="Applications workspace tabs"
        role="tablist"
        onKeyDown={(event) => {
          const currentIndex = WORKSPACE_TABS.findIndex(
            (tab) => tab.key === activeTab
          );
          let nextIndex: number | null = null;
          if (event.key === "ArrowRight") {
            nextIndex = (currentIndex + 1) % WORKSPACE_TABS.length;
          } else if (event.key === "ArrowLeft") {
            nextIndex =
              (currentIndex - 1 + WORKSPACE_TABS.length) %
              WORKSPACE_TABS.length;
          } else if (event.key === "Home") {
            nextIndex = 0;
          } else if (event.key === "End") {
            nextIndex = WORKSPACE_TABS.length - 1;
          }
          if (nextIndex === null) return;
          event.preventDefault();
          const nextTab = WORKSPACE_TABS[nextIndex];
          setActiveTab(nextTab.key);
          document.getElementById(`workspace-tab-${nextTab.key}`)?.focus();
        }}
      >
        {WORKSPACE_TABS.map((tab) => (
          <button
            key={tab.key}
            id={`workspace-tab-${tab.key}`}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.key}
            aria-controls={
              activeTab === tab.key ? `workspace-panel-${tab.key}` : undefined
            }
            tabIndex={activeTab === tab.key ? 0 : -1}
            onClick={() => setActiveTab(tab.key)}
            className={`rounded-lg px-3 py-1.5 text-sm font-medium ${
              activeTab === tab.key
                ? "bg-slate-900 text-white"
                : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {notice}
        </div>
      )}

      <div
        role="tabpanel"
        id={`workspace-panel-${activeTab}`}
        aria-labelledby={`workspace-tab-${activeTab}`}
      >
      {activeTab === "interviews" ? (
        <InterviewWorkspace applications={applications} />
      ) : activeTab === "prepare" ? (
        <PrepareWorkspace applications={applications} />
      ) : activeTab === "insights" ? (
        <ApplicationInsights />
      ) : packages.length === 0 && !pendingJob ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-600">
          No tailored application packages yet. Go to <strong>Opportunities &amp; Matching</strong> and click{" "}
          <strong>Prepare Application</strong> on an eligible opportunity to generate your first tailored CV &amp; cover letter.
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Left sidebar: Package List */}
          <aside className="space-y-2 lg:col-span-4">
            {filteredPackages.length === 0 ? (
              <div className="rounded-xl border border-slate-200 bg-white p-6 text-center text-xs text-slate-500">
                {packages.length === 0
                  ? "No tailored packages yet for this opportunity."
                  : "No packages match the selected application status filter."}
              </div>
            ) : (
              filteredPackages.map((pkg) => {
                const app = appByJobId[pkg.job_id];
                const active = selectedPkg?.id === pkg.id;
                return (
                  <button
                    key={pkg.id}
                    type="button"
                    onClick={() => handleSelectPackage(pkg)}
                    className={`w-full rounded-xl border p-4 text-left transition ${
                      active
                        ? "border-indigo-500 bg-indigo-50/40 shadow-xs"
                        : "border-slate-200 bg-white hover:border-slate-300"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="font-semibold text-slate-900">
                        {pkg.job?.title || pkg.job_id}
                      </div>
                      <span
                        className={`shrink-0 rounded border px-2 py-0.5 text-[11px] font-medium ${
                          APPROVAL_BADGE[pkg.approval_status] || "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {pkg.approval_status}
                      </span>
                    </div>
                    <div className="mt-1 text-xs text-slate-600">
                      {pkg.job?.company_name} • Score:{" "}
                      <strong>{pkg.comparison_summary?.match_score ?? "?"}</strong> (
                      {pkg.comparison_summary?.match_category || "unmatched"})
                    </div>
                    <div className="mt-2 flex flex-wrap gap-1.5 text-[11px]">
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-700">
                        Elig: {pkg.job?.country_eligibility_status || "unknown"}
                      </span>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-700">
                        App: {pkg.job?.application_availability || "unverified"}
                      </span>
                      {app && (
                        <span className="rounded bg-indigo-100 px-1.5 py-0.5 font-medium text-indigo-800">
                          Track: {app.status}
                        </span>
                      )}
                    </div>
                  </button>
                );
              })
            )}
          </aside>

          {/* Right Workspace */}
          {selectedPkg ? (
            <section className="space-y-5 lg:col-span-8">
              {/* Header & Safety Status */}
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-bold text-slate-900">
                      {selectedPkg.job?.title} — {selectedPkg.job?.company_name}
                    </h2>
                    <p className="text-xs text-slate-600">
                      Profile v{selectedPkg.profile_version} • Mode: {selectedPkg.analysis_mode} (
                      {selectedPkg.model_used || "deterministic"}) • Match Score:{" "}
                      <strong>{selectedPkg.comparison_summary?.match_score ?? "?"}/100</strong>
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <span
                      className={`rounded-md border px-2.5 py-1 text-xs font-semibold ${
                        APPROVAL_BADGE[selectedPkg.approval_status] || "bg-slate-100 text-slate-700"
                      }`}
                    >
                      Approval: {selectedPkg.approval_status}
                    </span>
                    <button
                      type="button"
                      disabled={busyAction !== null}
                      onClick={() => void handleRegenerate()}
                      className="rounded-md border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                    >
                      {busyAction === "regen" ? "Regenerating..." : "Regenerate Draft"}
                    </button>
                  </div>
                </div>

                {isJobInaccessible && (
                  <div className="mt-3 rounded-lg border border-rose-300 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-900">
                    Non-actionable opportunity ({selectedPkg.job?.country_eligibility_status} /{" "}
                    {selectedPkg.job?.application_availability}). Reference review is allowed, but final
                    application export and manual-submission tracking are blocked.
                  </div>
                )}
              </div>

              {/* Missing Qualification Warnings & Truthfulness Check */}
              <div className="grid gap-4 md:grid-cols-2">
                <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
                  <h3 className="text-sm font-semibold text-slate-900">
                    Missing Qualification &amp; Eligibility Warnings (
                    {selectedPkg.missing_qualification_warnings.length})
                  </h3>
                  {selectedPkg.missing_qualification_warnings.length === 0 ? (
                    <p className="mt-2 text-xs text-slate-500">No warnings flagged.</p>
                  ) : (
                    <ul className="mt-2 space-y-2 text-xs">
                      {selectedPkg.missing_qualification_warnings.map((w, i) => (
                        <li
                          key={i}
                          className={`rounded border p-2 ${
                            SEVERITY_BADGE[w.severity] || "border-slate-200 bg-slate-50"
                          }`}
                        >
                          <div className="font-semibold">
                            [{w.severity.toUpperCase()} · {w.category}] {w.requirement}
                          </div>
                          <div>{w.message}</div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
                  <h3 className="text-sm font-semibold text-slate-900">
                    Truthfulness &amp; Grounding Audit
                  </h3>
                  <p className="mt-1 text-xs">
                    Status:{" "}
                    <strong
                      className={
                        selectedPkg.truthfulness_checks?.passed
                          ? "text-emerald-700"
                          : "text-rose-700"
                      }
                    >
                      {selectedPkg.truthfulness_checks?.passed
                        ? "Passed (grounded in verified profile)"
                        : "Blocked — review warnings before approval"}
                    </strong>
                  </p>
                  {(selectedPkg.truthfulness_checks?.synonym_mappings || []).length > 0 && (
                    <div className="mt-2 text-xs text-sky-800">
                      <strong>Terminology aliases preserved:</strong>{" "}
                      {selectedPkg.truthfulness_checks?.synonym_mappings
                        ?.map((m) => `${m.requested} → ${m.canonical_evidence}`)
                        .join(", ")}
                    </div>
                  )}
                  {(selectedPkg.truthfulness_checks?.warnings || []).length > 0 && (
                    <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-rose-800">
                      {selectedPkg.truthfulness_checks?.warnings?.map((w, i) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              {/* CV vs Job Description Comparison */}
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
                <h3 className="text-sm font-semibold text-slate-900">
                  CV vs. Job-Description Comparison &amp; Diff
                </h3>
                {selectedPkg.comparison_summary?.tailoring_rationale && (
                  <p className="text-xs text-slate-600">
                    {selectedPkg.comparison_summary.tailoring_rationale}
                  </p>
                )}
                <div className="grid gap-3 md:grid-cols-2 text-xs">
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                    <div className="font-semibold text-slate-700">Original Profile Summary</div>
                    <p className="mt-1 text-slate-600">
                      {selectedPkg.comparison_summary?.diff?.summary?.original || "—"}
                    </p>
                  </div>
                  <div className="rounded-lg border border-indigo-200 bg-indigo-50/40 p-3">
                    <div className="font-semibold text-indigo-900">Tailored Summary</div>
                    <p className="mt-1 text-slate-800">{selectedPkg.tailored_summary}</p>
                  </div>
                </div>
                <div className="grid gap-3 md:grid-cols-2 text-xs">
                  <div>
                    <strong className="text-emerald-800">Matched Strengths:</strong>
                    <ul className="mt-1 list-disc pl-4 text-slate-700">
                      {(selectedPkg.comparison_summary?.matched_strengths || []).map((s, i) => (
                        <li key={i}>{s}</li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <strong className="text-rose-800">Missing Requirements:</strong>
                    <ul className="mt-1 list-disc pl-4 text-slate-700">
                      {(selectedPkg.comparison_summary?.missing_required_skills || []).length === 0 ? (
                        <li>None</li>
                      ) : (
                        (selectedPkg.comparison_summary?.missing_required_skills || []).map(
                          (m, i) => <li key={i}>{m}</li>
                        )
                      )}
                    </ul>
                  </div>
                </div>
              </div>

              {/* Editable Tailored CV & Cover Letter + Approval Gate */}
              <form
                onSubmit={(e) => void handleSaveEdits(e)}
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-slate-900">
                    Edit Tailored CV &amp; Cover Letter (Saving resets approval)
                  </h3>
                  <button
                    type="submit"
                    disabled={busyAction !== null}
                    className="rounded-lg bg-slate-900 px-4 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                  >
                    {busyAction === "save" ? "Saving..." : "Save Draft Edits"}
                  </button>
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-600">
                    Tailored Headline
                  </label>
                  <input
                    type="text"
                    value={headlineDraft}
                    onChange={(e) => setHeadlineDraft(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-600">
                    Tailored Professional Summary
                  </label>
                  <textarea
                    rows={3}
                    value={summaryDraft}
                    onChange={(e) => setSummaryDraft(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-600">
                    Selected Verified Skills (comma-separated; unverified entries are stripped)
                  </label>
                  <input
                    type="text"
                    value={skillsDraft}
                    onChange={(e) => setSkillsDraft(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-600">
                    Tailored Experience Highlights (one per line)
                  </label>
                  <textarea
                    rows={4}
                    value={bulletsDraft}
                    onChange={(e) => setBulletsDraft(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-600">
                    Tailored Cover Letter
                  </label>
                  <textarea
                    rows={6}
                    value={coverLetterDraft}
                    onChange={(e) => setCoverLetterDraft(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <div className="border-t border-slate-200 pt-4 space-y-3">
                  <div>
                    <label className="block text-xs font-medium text-slate-600">
                      Reviewer Notes
                    </label>
                    <input
                      type="text"
                      value={reviewerNotesDraft}
                      onChange={(e) => setReviewerNotesDraft(e.target.value)}
                      placeholder="Notes from your review before approving..."
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                    />
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      disabled={busyAction !== null}
                      onClick={() => void handleApprovalDecision(true)}
                      className="rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                    >
                      Approve Package
                    </button>
                    <button
                      type="button"
                      disabled={busyAction !== null}
                      onClick={() => void handleApprovalDecision(false)}
                      className="rounded-lg border border-rose-300 bg-white px-4 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-50"
                    >
                      Reject Package
                    </button>
                  </div>
                </div>
              </form>

              {/* DOCX & PDF Export and Downloads (Strictly Gated) */}
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-slate-900">
                      DOCX &amp; PDF Document Export
                    </h3>
                    <p className="text-xs text-slate-500">
                      Available only after explicit approval for eligible, open postings. Files stay outside Git under{" "}
                      <code>data/generated/</code>.
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={!canExportOrDownload || busyAction !== null}
                    onClick={() => void handleExportDocuments()}
                    className="rounded-lg bg-indigo-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    {busyAction === "export" ? "Generating..." : "Generate DOCX & PDF"}
                  </button>
                </div>

                {canExportOrDownload && selectedPkg.docx_cv_path ? (
                  <div className="flex flex-wrap gap-2 text-xs">
                    <a
                      href={getDownloadDocumentUrl(selectedPkg.id, "cv", "docx")}
                      className="rounded-md border border-slate-300 bg-slate-50 px-3 py-1.5 font-medium text-slate-800 hover:bg-slate-100"
                    >
                      Download CV (.docx)
                    </a>
                    <a
                      href={getDownloadDocumentUrl(selectedPkg.id, "cv", "pdf")}
                      className="rounded-md border border-slate-300 bg-slate-50 px-3 py-1.5 font-medium text-slate-800 hover:bg-slate-100"
                    >
                      Download CV (.pdf)
                    </a>
                    <a
                      href={getDownloadDocumentUrl(selectedPkg.id, "cover_letter", "docx")}
                      className="rounded-md border border-slate-300 bg-slate-50 px-3 py-1.5 font-medium text-slate-800 hover:bg-slate-100"
                    >
                      Download Cover Letter (.docx)
                    </a>
                    <a
                      href={getDownloadDocumentUrl(selectedPkg.id, "cover_letter", "pdf")}
                      className="rounded-md border border-slate-300 bg-slate-50 px-3 py-1.5 font-medium text-slate-800 hover:bg-slate-100"
                    >
                      Download Cover Letter (.pdf)
                    </a>
                  </div>
                ) : (
                  <p className="text-xs text-amber-800">
                    {isJobInaccessible
                      ? "Final exports disabled: job excludes Nigeria or is closed."
                      : selectedPkg.approval_status !== "approved"
                      ? "Approve this package first to unlock DOCX/PDF generation and downloads."
                      : "Click Generate DOCX & PDF to create your final files."}
                  </p>
                )}
              </div>

              {/* Phase 6: Requirements, Learning Plan, Destination, Checklist & Submission */}
              <ApplicationPrepPanel
                jobId={selectedPkg.job_id}
                application={selectedApp || null}
                onUpdated={async () => {
                  await loadWorkspace();
                  setTimelineRefreshKey((value) => value + 1);
                }}
              />

              {/* Application Progress Tracker */}
              <form
                onSubmit={(e) => void handleSaveTracking(e)}
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-slate-900">
                      Manual Application Progress Tracker
                    </h3>
                    <p className="text-xs text-slate-500">
                      Automatic submission, account creation, and email sending are permanently disabled.
                    </p>
                  </div>
                  <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                    Auto-Submit: BLOCKED
                  </span>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-medium text-slate-600">
                      Application Status
                    </label>
                    <select
                      value={appStatusDraft}
                      onChange={(e) =>
                        setAppStatusDraft(e.target.value as ApplicationTrackingStatus)
                      }
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    >
                      {APP_STATUS_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600">
                      Submission Channel
                    </label>
                    <input
                      type="text"
                      value={channelDraft}
                      onChange={(e) => setChannelDraft(e.target.value)}
                      placeholder="e.g. Company Greenhouse portal"
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600">
                      Applied Date
                    </label>
                    <input
                      type="date"
                      value={appliedDateDraft}
                      onChange={(e) => setAppliedDateDraft(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600">
                      Follow-Up Date
                    </label>
                    <input
                      type="date"
                      value={followUpDateDraft}
                      onChange={(e) => setFollowUpDateDraft(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-600">
                    External Application URL
                  </label>
                  <input
                    type="url"
                    value={appUrlDraft}
                    onChange={(e) => setAppUrlDraft(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <div className="flex flex-wrap gap-4 text-xs text-slate-700">
                  <label className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={eligibilityConfirmedDraft}
                      onChange={(e) => setEligibilityConfirmedDraft(e.target.checked)}
                    />
                    Nigeria eligibility confirmed
                  </label>
                  <label className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={livenessConfirmedDraft}
                      onChange={(e) => setLivenessConfirmedDraft(e.target.checked)}
                    />
                    Open application page confirmed
                  </label>
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-600">Notes</label>
                  <textarea
                    rows={2}
                    value={appNotesDraft}
                    onChange={(e) => setAppNotesDraft(e.target.value)}
                    placeholder="Interview prep, contact person, or verification notes..."
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>

                <button
                  type="submit"
                  disabled={busyAction !== null}
                  className="rounded-lg bg-slate-900 px-4 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  {busyAction === "track" ? "Saving..." : "Save Application Tracker"}
                </button>
              </form>
              <div className="mt-6">
                <ApplicationTimeline
                  applicationId={selectedApp?.id || null}
                  refreshKey={timelineRefreshKey}
                />
              </div>
            </section>
          ) : pendingJob ? (
            <section className="space-y-5 lg:col-span-8">
              <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-bold text-slate-900">
                      {pendingJob.title} — {pendingJob.company_name}
                    </h2>
                    <p className="mt-1 text-xs text-slate-600">
                      This opportunity has no tailored package yet. Generate a grounded CV and
                      cover letter from your verified profile, then review and approve it manually.
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1.5 text-[11px]">
                    <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-medium text-slate-700">
                      Eligibility: {pendingJob.country_eligibility_status}
                    </span>
                    <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-medium text-slate-700">
                      Application: {pendingJob.application_availability}
                    </span>
                    {!pendingJob.is_active && (
                      <span className="rounded border border-rose-200 bg-rose-50 px-2 py-0.5 font-medium text-rose-800">
                        Inactive listing
                      </span>
                    )}
                  </div>
                </div>

                {pendingJobIsInaccessible ? (
                  <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
                    {pendingJob.country_eligibility_status === "excluded"
                      ? "This listing explicitly excludes Nigeria, so a tailored application cannot be prepared."
                      : "This listing is closed or inactive, so a tailored application cannot be prepared."}
                  </div>
                ) : (
                  <div className="mt-4 rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900">
                    Generation uses only facts already verified in your master profile. Missing
                    requirements are shown as warnings rather than invented.
                  </div>
                )}

                <div className="mt-5 flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    disabled={pendingJobIsInaccessible || busyAction !== null}
                    onClick={() => void handleGenerateForPendingJob()}
                    className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {busyAction === "generate"
                      ? "Generating tailored draft..."
                      : "Generate Tailored CV & Cover Letter"}
                  </button>
                  <a
                    href="/"
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Back to Opportunities
                  </a>
                </div>
                <p className="mt-4 text-xs text-slate-500">
                  Automatic submission, account creation, and email sending remain blocked.
                </p>
              </div>
            </section>
          ) : null}
        </div>
      )}
      </div>
    </div>
  );
}
