"use client";

import { useEffect, useMemo, useState } from "react";
import {
  fetchInterviewBrief,
  generateInterviewBrief,
  updateInterviewBrief,
} from "@/lib/api";
import type { ApplicationRecord } from "@/types/tailoring";
import type { InterviewBrief, InterviewBriefChecklistItem } from "@/types/interview";

const ELIGIBLE_STATUSES = new Set([
  "applied_manually",
  "assessment",
  "interview",
  "offer",
]);

function localDateTime(value: string | null): string {
  if (!value) return "Not generated";
  const iso = /(Z|[+-]\d{2}:\d{2})$/.test(value) ? value : `${value}Z`;
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(iso));
}

function statusLabel(value: string): string {
  return value.replace(/_/g, " ");
}

function staleLabel(reason: string | null): string {
  if (reason === "profile_changed") {
    return "Your profile changed after this brief was generated.";
  }
  if (reason === "job_changed") {
    return "This job listing changed after the brief was generated.";
  }
  return "This brief may be out of date.";
}

export function PrepareWorkspace({
  applications,
}: {
  applications: ApplicationRecord[];
}) {
  const eligible = useMemo(
    () => applications.filter((app) => ELIGIBLE_STATUSES.has(app.status)),
    [applications]
  );
  const [appId, setAppId] = useState("");
  const [brief, setBrief] = useState<InterviewBrief | null>(null);
  const [companyNotes, setCompanyNotes] = useState("");
  const [logisticsNotes, setLogisticsNotes] = useState("");
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [savingNotes, setSavingNotes] = useState(false);
  const [checklistBusy, setChecklistBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!appId && eligible.length > 0) setAppId(eligible[0].id);
  }, [eligible, appId]);

  useEffect(() => {
    let cancelled = false;
    if (!appId) {
      setBrief(null);
      return;
    }
    setLoading(true);
    setError(null);
    setNotice(null);
    fetchInterviewBrief(appId)
      .then((row) => {
        if (cancelled) return;
        setBrief(row);
        setCompanyNotes(row?.company_notes || "");
        setLogisticsNotes(row?.logistics_notes || "");
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Could not load the brief");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [appId]);

  async function generate() {
    if (!appId) return;
    const hasExisting = Boolean(brief);
    setGenerating(true);
    setError(null);
    setNotice(null);
    try {
      const row = await generateInterviewBrief(appId, {
        forceRefresh: hasExisting,
      });
      setBrief(row);
      setCompanyNotes(row.company_notes || "");
      setLogisticsNotes(row.logistics_notes || "");
      setNotice(
        hasExisting
          ? "Interview brief refreshed. Your notes and checklist are intact."
          : "Interview brief generated and saved."
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not generate the brief"
      );
    } finally {
      setGenerating(false);
    }
  }

  async function saveNotes() {
    if (!appId) return;
    setSavingNotes(true);
    setError(null);
    setNotice(null);
    try {
      const row = await updateInterviewBrief(appId, {
        company_notes: companyNotes.trim() || null,
        logistics_notes: logisticsNotes.trim() || null,
      });
      setBrief(row);
      setCompanyNotes(row.company_notes || "");
      setLogisticsNotes(row.logistics_notes || "");
      setNotice("Notes saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save notes");
    } finally {
      setSavingNotes(false);
    }
  }

  async function toggleChecklist(item: InterviewBriefChecklistItem) {
    if (!appId || !brief) return;
    const previous = brief;
    const nextItems = brief.prep_checklist.map((row) =>
      row.id === item.id ? { ...row, done: !row.done } : row
    );
    setBrief({ ...brief, prep_checklist: nextItems });
    setChecklistBusy(item.id);
    setError(null);
    try {
      const row = await updateInterviewBrief(appId, {
        checklist_done: Object.fromEntries(
          nextItems.map((row) => [row.id, row.done])
        ),
      });
      setBrief(row);
    } catch (err) {
      setBrief(previous);
      setError(
        err instanceof Error ? err.message : "Could not save checklist state"
      );
    } finally {
      setChecklistBusy(null);
    }
  }

  if (applications.length === 0) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-600">
        No applications yet. Prepare an application first, then build an
        interview brief here.
      </div>
    );
  }

  if (eligible.length === 0) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-600">
        Interview briefs are available once an application reaches{" "}
        <strong>Applied</strong>, <strong>Assessment</strong>,{" "}
        <strong>Interview</strong>, or <strong>Offer</strong>. No application is
        at that stage yet.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white p-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <label className="text-xs font-medium text-slate-600">
            Application
            <select
              value={appId}
              onChange={(event) => setAppId(event.target.value)}
              className="mt-1 block w-full min-w-64 max-w-full rounded border border-slate-300 px-2 py-1.5 text-sm"
            >
              {eligible.map((app) => (
                <option key={app.id} value={app.id}>
                  {app.job?.title || "Application"} -{" "}
                  {app.job?.company_name || "Unknown"} (
                  {statusLabel(app.status)})
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            onClick={() => void generate()}
            disabled={generating || loading}
            className="rounded-lg bg-slate-900 px-3 py-2 text-sm font-medium text-white disabled:cursor-not-allowed disabled:opacity-50"
          >
            {generating
              ? "Generating..."
              : brief
                ? "Refresh brief"
                : "Generate brief"}
          </button>
        </div>
        <p className="mt-2 text-xs text-slate-500">
          Grounded in your verified profile and this job listing. AI generation
          is optional and falls back to a deterministic brief if the provider is
          unavailable.
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          {error}
        </div>
      )}
      {notice && (
        <div
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
        >
          {notice}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-600">Loading interview brief...</p>
      ) : !brief ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-600">
          <p className="font-medium text-slate-900">No interview brief yet.</p>
          <p className="mt-1">
            Generate one to get likely questions, STAR story prompts, questions
            to ask, and a preparation checklist.
          </p>
        </div>
      ) : (
        <>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="flex flex-wrap gap-2 text-[11px]">
              <span className="rounded border border-slate-300 bg-slate-50 px-2 py-0.5 font-medium text-slate-700">
                {brief.analysis_mode.replace(/_/g, " ")}
              </span>
              <span className="rounded border border-slate-300 bg-slate-50 px-2 py-0.5 font-medium text-slate-700">
                AI status: {brief.ai_status}
              </span>
              <span className="rounded border border-slate-300 bg-slate-50 px-2 py-0.5 font-medium text-slate-700">
                Generated {localDateTime(brief.generated_at)}
              </span>
              {brief.model_used && (
                <span className="rounded border border-slate-300 bg-slate-50 px-2 py-0.5 font-medium text-slate-700">
                  {brief.model_used}
                </span>
              )}
            </div>
            {brief.is_stale && (
              <div className="mt-3 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
                <strong>This brief is stale.</strong>{" "}
                {staleLabel(brief.stale_reason)} Refresh it when you are ready.
              </div>
            )}
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <div className="space-y-4 lg:col-span-2">
              <section className="rounded-xl border border-slate-200 bg-white p-5">
                <h2 className="text-sm font-semibold text-slate-900">
                  Likely questions
                </h2>
                {brief.likely_questions.length === 0 ? (
                  <p className="mt-3 text-sm text-slate-600">
                    No likely questions were generated for this role.
                  </p>
                ) : (
                  <ul className="mt-2">
                    {brief.likely_questions.map((item, index) => (
                      <li
                        key={`${item.question}-${index}`}
                        className="border-t border-slate-200 py-4 first:border-t-0 first:pt-2"
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-indigo-800">
                            {item.category.replace(/_/g, " ")}
                          </span>
                          <p className="min-w-0 break-words text-sm font-semibold text-slate-900">
                            {item.question}
                          </p>
                        </div>
                        <p className="mt-1.5 text-xs text-slate-500">
                          Why asked: {item.why_asked}
                        </p>
                        <p className="mt-1 whitespace-pre-wrap break-words text-sm text-slate-700">
                          {item.answer_outline}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section className="rounded-xl border border-slate-200 bg-white p-5">
                <h2 className="text-sm font-semibold text-slate-900">
                  STAR story prompts
                </h2>
                <p className="mt-1 text-xs text-slate-500">
                  Built only from verified profile evidence. Confirm every detail
                  before using it.
                </p>
                {brief.star_stories.length === 0 ? (
                  <p className="mt-3 text-sm text-slate-600">
                    No STAR stories were generated. Add more verified experience
                    to your profile, then refresh.
                  </p>
                ) : (
                  <div className="mt-3 space-y-3">
                    {brief.star_stories.map((story, index) => (
                      <article
                        key={`${story.question}-${index}`}
                        className="rounded-lg border border-slate-200 p-4"
                      >
                        <h3 className="break-words text-sm font-semibold text-slate-900">
                          {story.question}
                        </h3>
                        <dl className="mt-2 space-y-1.5 text-sm">
                          {[
                            ["Situation", story.situation],
                            ["Task", story.task],
                            ["Action", story.action],
                            ["Result", story.result],
                          ].map(([label, value]) => (
                            <div key={label}>
                              <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                                {label}
                              </dt>
                              <dd className="break-words text-slate-700">
                                {value}
                              </dd>
                            </div>
                          ))}
                        </dl>
                        {story.evidence_refs.length > 0 && (
                          <p className="mt-2 break-words text-[11px] text-slate-500">
                            Evidence: {story.evidence_refs.join(", ")}
                          </p>
                        )}
                      </article>
                    ))}
                  </div>
                )}
              </section>
            </div>

            <div className="space-y-4">
              <section className="rounded-xl border border-slate-200 bg-white p-5">
                <h2 className="text-sm font-semibold text-slate-900">
                  Questions to ask
                </h2>
                {brief.questions_to_ask.length === 0 ? (
                  <p className="mt-3 text-sm text-slate-600">
                    No questions were suggested.
                  </p>
                ) : (
                  <ul className="mt-3 space-y-2 text-sm text-slate-700">
                    {brief.questions_to_ask.map((question) => (
                      <li key={question} className="flex gap-2">
                        <span aria-hidden="true" className="text-slate-400">
                          -
                        </span>
                        <span className="break-words">{question}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section className="rounded-xl border border-slate-200 bg-white p-5">
                <h2 className="text-sm font-semibold text-slate-900">
                  Preparation checklist
                </h2>
                <ul className="mt-3 space-y-2">
                  {brief.prep_checklist.map((item) => (
                    <li key={item.id}>
                      <label className="flex cursor-pointer items-start gap-2 text-sm text-slate-700">
                        <input
                          type="checkbox"
                          checked={item.done}
                          disabled={checklistBusy === item.id}
                          onChange={() => void toggleChecklist(item)}
                          className="mt-0.5 h-4 w-4 rounded border-slate-300"
                        />
                        <span className="break-words">{item.item}</span>
                      </label>
                    </li>
                  ))}
                </ul>
                {checklistBusy && (
                  <p className="mt-2 text-[11px] text-slate-500">Saving...</p>
                )}
              </section>

              <section className="rounded-xl border border-slate-200 bg-white p-5">
                <h2 className="text-sm font-semibold text-slate-900">
                  Your notes
                </h2>
                <p className="mt-1 text-xs text-slate-500">
                  Private to you. Notes are never sent to the model or treated as
                  evidence.
                </p>
                <label className="mt-3 block text-xs font-medium text-slate-600">
                  Company notes
                  <textarea
                    value={companyNotes}
                    onChange={(event) => setCompanyNotes(event.target.value)}
                    rows={4}
                    maxLength={20000}
                    className="mt-1 block w-full rounded border border-slate-300 px-2 py-1.5 text-sm"
                  />
                </label>
                <label className="mt-3 block text-xs font-medium text-slate-600">
                  Logistics notes
                  <textarea
                    value={logisticsNotes}
                    onChange={(event) => setLogisticsNotes(event.target.value)}
                    rows={3}
                    maxLength={20000}
                    className="mt-1 block w-full rounded border border-slate-300 px-2 py-1.5 text-sm"
                  />
                </label>
                <button
                  type="button"
                  onClick={() => void saveNotes()}
                  disabled={savingNotes}
                  className="mt-3 rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
                >
                  {savingNotes ? "Saving..." : "Save notes"}
                </button>
              </section>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
