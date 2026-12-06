"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  fetchApplicationInsights,
  fetchFollowUpQueue,
  recordFollowUp,
  recordRecruiterResponse,
} from "@/lib/api";
import type {
  ApplicationInsights as Insights,
  FollowUpQueue,
  RecruiterResponseInput,
} from "@/types/interview";
import type { ApplicationRecord } from "@/types/tailoring";

const CHANNELS: RecruiterResponseInput["channel"][] = [
  "email",
  "linkedin",
  "phone",
  "other",
];

const RESPONSE_TYPES: RecruiterResponseInput["response_type"][] = [
  "screening_invite",
  "interview_invite",
  "assessment_invite",
  "rejection",
  "offer",
  "information_request",
  "other",
];

function localDate(value: string | null): string {
  if (!value) return "—";
  const iso = /(Z|[+-]\d{2}:\d{2})$/.test(value) ? value : `${value}Z`;
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(iso));
}

function percent(value: number | null): string {
  return value === null ? "—" : `${Math.round(value * 100)}%`;
}

function days(value: number | null): string {
  return value === null ? "—" : value.toFixed(1);
}

function toLocalInput(value: string | null): string {
  if (!value) return "";
  const iso = /(Z|[+-]\d{2}:\d{2})$/.test(value) ? value : `${value}Z`;
  const date = new Date(iso);
  const offset = date.getTimezoneOffset();
  return new Date(date.getTime() - offset * 60000).toISOString().slice(0, 16);
}

function fromLocalInput(value: string): string | null {
  if (!value) return null;
  return new Date(value).toISOString();
}

function QueueRow({
  app,
  onDone,
}: {
  app: ApplicationRecord;
  onDone: () => void;
}) {
  const [mode, setMode] = useState<"none" | "follow-up" | "response">("none");
  const [nextDate, setNextDate] = useState(toLocalInput(app.follow_up_date));
  const [notes, setNotes] = useState("");
  const [channel, setChannel] = useState<RecruiterResponseInput["channel"]>("email");
  const [responseType, setResponseType] =
    useState<RecruiterResponseInput["response_type"]>("information_request");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function submitFollowUp(clear: boolean) {
    setBusy(true);
    setMessage(null);
    try {
      await recordFollowUp(app.id, {
        occurred_at: new Date().toISOString(),
        notes: notes || null,
        ...(clear
          ? { next_follow_up_date: null }
          : nextDate
            ? { next_follow_up_date: fromLocalInput(nextDate) }
            : {}),
      });
      setMessage(clear ? "Follow-up cleared." : "Follow-up recorded.");
      onDone();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not record follow-up");
    } finally {
      setBusy(false);
    }
  }

  async function submitResponse() {
    setBusy(true);
    setMessage(null);
    try {
      await recordRecruiterResponse(app.id, {
        occurred_at: new Date().toISOString(),
        channel,
        response_type: responseType,
        notes: notes || null,
      });
      setMessage("Recruiter response recorded. Status was not changed.");
      onDone();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not record response");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="rounded-lg border border-slate-200 bg-white p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="text-sm font-semibold text-slate-900">
            {app.job?.title || "Application"}
          </div>
          <div className="text-xs text-slate-600">
            {app.job?.company_name || "Unknown company"} · {app.status.replaceAll("_", " ")}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Next follow-up:{" "}
            <span title="Grouped in UTC">{localDate(app.follow_up_date)}</span>
          </div>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <button
            type="button"
            onClick={() => setMode(mode === "follow-up" ? "none" : "follow-up")}
            className="rounded border border-slate-300 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
          >
            Follow up
          </button>
          <button
            type="button"
            onClick={() => setMode(mode === "response" ? "none" : "response")}
            className="rounded border border-indigo-300 px-2 py-1 text-[11px] font-medium text-indigo-800 hover:bg-indigo-50"
          >
            Record response
          </button>
        </div>
      </div>

      {mode !== "none" && (
        <div className="mt-3 space-y-2 border-t border-slate-200 pt-3">
          {mode === "follow-up" ? (
            <>
              <label className="block text-[11px] font-medium text-slate-600">
                Next follow-up (local time; stored in UTC)
                <input
                  type="datetime-local"
                  value={nextDate}
                  onChange={(e) => setNextDate(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1 text-xs"
                />
              </label>
              <textarea
                rows={2}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="What happened?"
                className="w-full rounded border border-slate-300 px-2 py-1 text-xs"
              />
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void submitFollowUp(false)}
                  className="rounded bg-slate-900 px-2.5 py-1 text-[11px] font-medium text-white disabled:opacity-50"
                >
                  Save
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void submitFollowUp(true)}
                  className="rounded border border-slate-300 px-2.5 py-1 text-[11px] font-medium text-slate-700 disabled:opacity-50"
                >
                  Clear follow-up
                </button>
              </div>
            </>
          ) : (
            <>
              <div className="grid gap-2 sm:grid-cols-2">
                <label className="block text-[11px] font-medium text-slate-600">
                  Channel
                  <select
                    value={channel}
                    onChange={(e) =>
                      setChannel(e.target.value as RecruiterResponseInput["channel"])
                    }
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1 text-xs"
                  >
                    {CHANNELS.map((item) => (
                      <option key={item} value={item}>
                        {item}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-[11px] font-medium text-slate-600">
                  Type
                  <select
                    value={responseType}
                    onChange={(e) =>
                      setResponseType(
                        e.target.value as RecruiterResponseInput["response_type"]
                      )
                    }
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1 text-xs"
                  >
                    {RESPONSE_TYPES.map((item) => (
                      <option key={item} value={item}>
                        {item.replaceAll("_", " ")}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <textarea
                rows={2}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Optional notes"
                className="w-full rounded border border-slate-300 px-2 py-1 text-xs"
              />
              <button
                type="button"
                disabled={busy}
                onClick={() => void submitResponse()}
                className="rounded bg-indigo-600 px-2.5 py-1 text-[11px] font-medium text-white disabled:opacity-50"
              >
                Record response
              </button>
            </>
          )}
          {message && <p className="text-[11px] text-slate-600">{message}</p>}
        </div>
      )}
    </li>
  );
}

function Bucket({
  title,
  hint,
  rows,
  onDone,
}: {
  title: string;
  hint: string;
  rows: ApplicationRecord[];
  onDone: () => void;
}) {
  return (
    <section className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900" title={hint}>
          {title}
        </h3>
        <span className="text-xs text-slate-500">{rows.length}</span>
      </div>
      {rows.length === 0 ? (
        <p className="mt-3 text-xs text-slate-500">Nothing in this bucket.</p>
      ) : (
        <ul className="mt-3 space-y-2">
          {rows.map((app) => (
            <QueueRow key={app.id} app={app} onDone={onDone} />
          ))}
        </ul>
      )}
    </section>
  );
}

export function ApplicationInsights() {
  const [insights, setInsights] = useState<Insights | null>(null);
  const [queue, setQueue] = useState<FollowUpQueue | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [summary, buckets] = await Promise.all([
        fetchApplicationInsights(),
        fetchFollowUpQueue(),
      ]);
      setInsights(summary);
      setQueue(buckets);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load insights");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const stageCards = useMemo(
    () =>
      insights
        ? [
            ["Assessment", insights.assessment_count],
            ["Interview", insights.interview_count],
            ["Offer", insights.offer_count],
          ]
        : [],
    [insights]
  );

  if (loading && !insights) {
    return <p className="text-sm text-slate-600">Loading pipeline insights...</p>;
  }

  return (
    <div className="space-y-5">
      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {insights && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {[
              ["Applications applied", String(insights.applied_count)],
              ["Progression rate", percent(insights.progression_rate)],
              ["Confirmed recruiter responses", String(insights.confirmed_response_count)],
              ["Confirmed response rate", percent(insights.confirmed_response_rate)],
            ].map(([label, value]) => (
              <div key={label} className="rounded-xl border border-slate-200 bg-white p-4">
                <div className="text-xs font-medium text-slate-500">{label}</div>
                <div className="mt-1 text-2xl font-bold text-slate-900">{value}</div>
              </div>
            ))}
          </div>

          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className="text-sm font-semibold text-slate-900">Stage reach</h2>
            <p className="mt-1 text-xs text-slate-600">
              Applications that reached this stage; a single application can appear in
              more than one. These are independent counts, not a funnel.
            </p>
            <div className="mt-3 grid gap-3 sm:grid-cols-3">
              {stageCards.map(([label, value]) => (
                <div key={String(label)} className="rounded-lg bg-slate-50 p-3">
                  <div className="text-xs text-slate-500">{label}</div>
                  <div className="text-xl font-bold text-slate-900">{value}</div>
                </div>
              ))}
            </div>
          </section>

          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {[
              ["Median days to confirmed response", days(insights.median_days_to_confirmed_response)],
              [
                "Median days to first scheduled interview",
                days(insights.median_days_to_first_scheduled_interview),
              ],
              [
                "Median days to first completed interview",
                days(insights.median_days_to_first_completed_interview),
              ],
              ["Cancelled interviews", String(insights.cancelled_interview_count)],
            ].map(([label, value]) => (
              <div key={label} className="rounded-xl border border-slate-200 bg-white p-4">
                <div className="text-xs font-medium text-slate-500">{label}</div>
                <div className="mt-1 text-xl font-bold text-slate-900">{value}</div>
              </div>
            ))}
          </div>

          <p className="text-xs text-slate-500">
            {insights.source_notes} Pre-application contacts:{" "}
            {insights.pre_application_contact_count}. Unknown medians show an em dash.
          </p>
        </>
      )}

      <section className="space-y-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Follow-up queue</h2>
          <p className="text-xs text-slate-600">
            Buckets are grouped in UTC and displayed in your local timezone. Terminal
            applications are not shown.
          </p>
        </div>
        {queue ? (
          <div className="grid gap-3 lg:grid-cols-3">
            <Bucket
              title="Overdue"
              hint="Grouped in UTC: due at or before now"
              rows={queue.overdue}
              onDone={() => void load()}
            />
            <Bucket
              title="This week"
              hint="Grouped in UTC: after now through 7 days ahead"
              rows={queue.this_week}
              onDone={() => void load()}
            />
            <Bucket
              title="Later"
              hint="Grouped in UTC: more than 7 days ahead"
              rows={queue.later}
              onDone={() => void load()}
            />
          </div>
        ) : (
          <p className="text-sm text-slate-600">No follow-up dates recorded.</p>
        )}
      </section>
    </div>
  );
}
