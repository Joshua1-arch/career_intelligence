"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  createInterviewSession,
  fetchInterviewSessions,
  fetchUpcomingInterviews,
} from "@/lib/api";
import { InterviewSessionEditor } from "@/components/InterviewSessionEditor";
import type { InterviewSession } from "@/types/interview";
import type { ApplicationRecord } from "@/types/tailoring";

type Filter = "upcoming" | "scheduled" | "completed" | "cancelled" | "deleted";

const FILTERS: Array<{ key: Filter; label: string }> = [
  { key: "upcoming", label: "Upcoming" },
  { key: "scheduled", label: "Active" },
  { key: "completed", label: "Completed" },
  { key: "cancelled", label: "Cancelled" },
  { key: "deleted", label: "Deleted" },
];

function localDate(value: string | null): string {
  if (!value) return "No date";
  const iso = /(Z|[+-]\d{2}:\d{2})$/.test(value) ? value : `${value}Z`;
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(iso));
}

export function InterviewWorkspace({
  applications,
}: {
  applications: ApplicationRecord[];
}) {
  const [appId, setAppId] = useState<string>("");
  const [filter, setFilter] = useState<Filter>("scheduled");
  const [sessions, setSessions] = useState<InterviewSession[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!appId && applications.length > 0) {
      setAppId(applications[0].id);
    }
  }, [applications, appId]);

  const load = useCallback(async () => {
    if (!appId) {
      setSessions([]);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const rows =
        filter === "upcoming"
          ? await fetchUpcomingInterviews(appId)
          : await fetchInterviewSessions(
              appId,
              filter === "deleted"
                ? { deleted: true }
                : { status: filter }
            );
      setSessions(rows);
      setSelectedId((current) =>
        rows.some((row) => row.id === current) ? current : rows[0]?.id || null
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load interviews");
    } finally {
      setLoading(false);
    }
  }, [appId, filter]);

  useEffect(() => {
    void load();
  }, [load]);

  const selected = useMemo(
    () => sessions.find((row) => row.id === selectedId) || null,
    [sessions, selectedId]
  );

  async function addSession() {
    if (!appId) return;
    setError(null);
    try {
      const nextRound =
        sessions.reduce((max, row) => Math.max(max, row.round_number), 0) + 1;
      const created = await createInterviewSession(appId, {
        label: `Interview round ${nextRound}`,
        round_number: nextRound,
      });
      setSelectedId(created.id);
      if (filter === "scheduled") {
        await load();
      } else {
        setFilter("scheduled");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create interview");
    }
  }

  if (applications.length === 0) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-600">
        No applications yet. Prepare an application first, then record interview
        rounds here.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4">
        <label className="text-xs font-medium text-slate-600">
          Application
          <select
            value={appId}
            onChange={(e) => {
              setAppId(e.target.value);
              setSelectedId(null);
            }}
            className="mt-1 block w-full min-w-64 rounded border border-slate-300 px-2 py-1.5 text-sm"
          >
            {applications.map((app) => (
              <option key={app.id} value={app.id}>
                {app.job?.title || "Application"} — {app.job?.company_name || "Unknown"}
              </option>
            ))}
          </select>
        </label>
        <div className="flex flex-wrap gap-1.5">
          {FILTERS.map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => {
                setFilter(item.key);
                setSelectedId(null);
              }}
              className={`rounded-full border px-3 py-1 text-xs font-medium ${
                filter === item.key
                  ? "border-indigo-500 bg-indigo-50 text-indigo-900"
                  : "border-slate-300 bg-white text-slate-700"
              }`}
            >
              {item.label}
            </button>
          ))}
          <button
            type="button"
            onClick={() => void addSession()}
            className="rounded-full bg-slate-900 px-3 py-1 text-xs font-medium text-white"
          >
            New session
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-600">Loading interview sessions...</p>
      ) : sessions.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-600">
          {filter === "deleted"
            ? "No deleted interview sessions. Deleted sessions keep their notes and history."
            : filter === "cancelled"
              ? "No cancelled interviews. Cancelled sessions keep their notes and reason here."
              : filter === "completed"
                ? "No completed interviews yet. Mark a scheduled session completed after it happens."
                : filter === "upcoming"
                  ? "No upcoming interviews. Only future dated scheduled sessions appear here."
                : "No active interviews. Add a session when you get an interview invitation."}
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-12">
          <aside className="space-y-2 lg:col-span-4">
            {sessions.map((session) => (
              <button
                key={session.id}
                type="button"
                onClick={() => setSelectedId(session.id)}
                className={`w-full rounded-xl border p-3 text-left ${
                  selectedId === session.id
                    ? "border-indigo-500 bg-indigo-50/50"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="text-sm font-semibold text-slate-900">
                    {session.label}
                  </span>
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium uppercase text-slate-700">
                    {session.status}
                  </span>
                </div>
                <div className="mt-1 text-xs text-slate-500">
                  Round {session.round_number} · {localDate(session.scheduled_at)}
                </div>
                {session.questions.length > 0 && (
                  <div className="mt-1 text-[11px] text-slate-500">
                    {session.questions.length} question
                    {session.questions.length === 1 ? "" : "s"} recorded
                  </div>
                )}
              </button>
            ))}
          </aside>
          <section className="lg:col-span-8">
            {selected ? (
              <InterviewSessionEditor
                appId={appId}
                session={selected}
                onSaved={() => void load()}
                onDeleted={() => void load()}
              />
            ) : (
              <div className="rounded-xl border border-slate-200 bg-white p-8 text-sm text-slate-600">
                Select a session to view its notes.
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
