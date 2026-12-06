"use client";

import { useCallback, useEffect, useState } from "react";
import { fetchApplicationTimeline } from "@/lib/api";
import type { ApplicationEvent } from "@/types/interview";

function localDateTime(value: string | null | undefined): string {
  if (!value) return "No date";
  const iso = /(Z|[+-]\d{2}:\d{2})$/.test(value) ? value : `${value}Z`;
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(iso));
}

function detailDate(details: Record<string, unknown>, key: string): string | null {
  const value = details[key];
  return typeof value === "string" ? value : null;
}

export function ApplicationTimeline({
  applicationId,
  refreshKey = 0,
}: {
  applicationId: string | null;
  refreshKey?: number;
}) {
  const [events, setEvents] = useState<ApplicationEvent[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reloadToken, setReloadToken] = useState(0);

  const load = useCallback(async () => {
    if (!applicationId) {
      setEvents([]);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      setEvents(await fetchApplicationTimeline(applicationId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load timeline");
    } finally {
      setLoading(false);
    }
  }, [applicationId]);

  useEffect(() => {
    void load();
  }, [load, refreshKey, reloadToken]);

  if (!applicationId) {
    return (
      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-slate-900">Timeline</h2>
        <p className="mt-2 text-sm text-slate-600">
          Create or select an application record to see its history.
        </p>
      </section>
    );
  }

  return (
    <section
      className="rounded-xl border border-slate-200 bg-white p-5"
      aria-labelledby="application-timeline-heading"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2
            id="application-timeline-heading"
            className="text-sm font-semibold text-slate-900"
          >
            Timeline
          </h2>
          <p className="mt-1 text-xs text-slate-500">
            Every status change, interview, follow-up, and note. Times are stored
            in UTC and shown in your local timezone.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setReloadToken((value) => value + 1)}
          className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          Refresh
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
        >
          {error}
        </div>
      )}

      {loading ? (
        <p className="mt-4 text-sm text-slate-600">Loading history...</p>
      ) : events.length === 0 ? (
        <p className="mt-4 rounded-lg border border-dashed border-slate-300 px-3 py-6 text-center text-sm text-slate-600">
          No history recorded yet. Status changes, interviews, follow-ups, and
          notes will appear here.
        </p>
      ) : (
        <ol className="mt-4 space-y-0">
          {events.map((event, index) => {
            const scheduledFor = detailDate(event.details, "scheduled_for");
            const previousScheduledFor = detailDate(
              event.details,
              "previous_scheduled_for"
            );
            return (
              <li key={event.id} className="relative flex gap-3 pb-4 last:pb-0">
                <div className="flex flex-col items-center">
                  <span
                    className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${
                      event.is_legacy ? "bg-slate-300" : "bg-indigo-500"
                    }`}
                    aria-hidden="true"
                  />
                  {index < events.length - 1 && (
                    <span
                      className="mt-1 w-px flex-1 bg-slate-200"
                      aria-hidden="true"
                    />
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-medium text-slate-500">
                      {localDateTime(event.occurred_at)}
                    </span>
                    {event.is_legacy && (
                      <span className="rounded border border-slate-300 bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-slate-600">
                        Baseline
                      </span>
                    )}
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-slate-600">
                      {event.source}
                    </span>
                  </div>
                  <p className="mt-1 text-sm text-slate-900">{event.summary}</p>
                  {event.from_status || event.to_status ? (
                    <p className="mt-0.5 text-xs text-slate-500">
                      {event.from_status || "start"} to {event.to_status || "end"}
                    </p>
                  ) : null}
                  {scheduledFor ? (
                    <p className="mt-0.5 text-xs text-slate-500">
                      Scheduled for {localDateTime(scheduledFor)}
                      {previousScheduledFor
                        ? ` (was ${localDateTime(previousScheduledFor)})`
                        : ""}
                    </p>
                  ) : null}
                  {event.notes ? (
                    <p className="mt-1 whitespace-pre-wrap text-xs text-slate-600">
                      {event.notes}
                    </p>
                  ) : null}
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
