"use client";

import { useEffect, useState } from "react";
import {
  deleteInterviewSession,
  updateInterviewSession,
} from "@/lib/api";
import type { InterviewQuestion, InterviewSession } from "@/types/interview";

function toLocalInput(value: string | null): string {
  if (!value) return "";
  const iso = /(Z|[+-]\d{2}:\d{2})$/.test(value) ? value : `${value}Z`;
  const date = new Date(iso);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
}

function fromLocalInput(value: string): string | null {
  return value ? new Date(value).toISOString() : null;
}

function localDate(value: string | null): string {
  if (!value) return "—";
  const iso = /(Z|[+-]\d{2}:\d{2})$/.test(value) ? value : `${value}Z`;
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(iso));
}

const EMPTY_QUESTION: InterviewQuestion = {
  question: "",
  my_answer: "",
  reflection: "",
  struggled: false,
  improvement_note: "",
};

export function InterviewSessionEditor({
  appId,
  session,
  onSaved,
  onDeleted,
}: {
  appId: string;
  session: InterviewSession;
  onSaved: () => void;
  onDeleted: () => void;
}) {
  const [label, setLabel] = useState(session.label);
  const [round, setRound] = useState(session.round_number);
  const [scheduledAt, setScheduledAt] = useState(toLocalInput(session.scheduled_at));
  const [interviewerName, setInterviewerName] = useState(session.interviewer_name || "");
  const [interviewerRole, setInterviewerRole] = useState(session.interviewer_role || "");
  const [mode, setMode] = useState(session.mode || "");
  const [questions, setQuestions] = useState<InterviewQuestion[]>(session.questions);
  const [reflection, setReflection] = useState(session.overall_reflection || "");
  const [struggledAreas, setStruggledAreas] = useState(
    session.struggled_areas.join(", ")
  );
  const [improvementNotes, setImprovementNotes] = useState(
    session.improvement_notes || ""
  );
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLabel(session.label);
    setRound(session.round_number);
    setScheduledAt(toLocalInput(session.scheduled_at));
    setInterviewerName(session.interviewer_name || "");
    setInterviewerRole(session.interviewer_role || "");
    setMode(session.mode || "");
    setQuestions(session.questions);
    setReflection(session.overall_reflection || "");
    setStruggledAreas(session.struggled_areas.join(", "));
    setImprovementNotes(session.improvement_notes || "");
    setReason("");
  }, [session]);

  const closed = session.status !== "scheduled";
  const deleted = Boolean(session.deleted_at);

  function updateQuestion(index: number, patch: Partial<InterviewQuestion>) {
    setQuestions((rows) =>
      rows.map((row, i) => (i === index ? { ...row, ...patch } : row))
    );
  }

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update interview");
    } finally {
      setBusy(false);
    }
  }

  function save() {
    void run(() =>
      updateInterviewSession(appId, session.id, {
        label,
        round_number: round,
        ...(closed ? {} : { scheduled_at: fromLocalInput(scheduledAt) }),
        interviewer_name: interviewerName || null,
        interviewer_role: interviewerRole || null,
        mode: mode || null,
        questions,
        overall_reflection: reflection || null,
        struggled_areas: struggledAreas
          .split(",")
          .map((item) => item.trim())
          .filter(Boolean),
        improvement_notes: improvementNotes || null,
      })
    );
  }

  if (deleted) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600">
        This session was deleted. Its notes and history are retained and cannot be
        edited here.
      </div>
    );
  }

  return (
    <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">
            {session.label} · {session.status}
          </h3>
          <p className="text-xs text-slate-500">
            Scheduled: {localDate(session.scheduled_at)} · Completed:{" "}
            {localDate(session.completed_at)} · Cancelled: {localDate(session.cancelled_at)}
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <button
            type="button"
            disabled={busy}
            onClick={save}
            className="rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
          >
            Save
          </button>
          {!closed && (
            <>
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(() =>
                  updateInterviewSession(appId, session.id, { status: "completed" })
                )}
                className="rounded border border-emerald-300 px-3 py-1.5 text-xs font-medium text-emerald-800 disabled:opacity-50"
              >
                Mark completed
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(() =>
                  updateInterviewSession(appId, session.id, { scheduled_at: null })
                )}
                className="rounded border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 disabled:opacity-50"
              >
                Clear date
              </button>
            </>
          )}
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              if (window.confirm("Delete this interview session? Notes and history stay in the database.")) {
                void run(async () => {
                  await deleteInterviewSession(appId, session.id);
                  onDeleted();
                });
              }
            }}
            className="rounded border border-rose-300 px-3 py-1.5 text-xs font-medium text-rose-700 disabled:opacity-50"
          >
            Delete
          </button>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-xs font-medium text-slate-600">
          Label
          <input
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 text-sm"
          />
        </label>
        <label className="text-xs font-medium text-slate-600">
          Round
          <input
            type="number"
            min={1}
            value={round}
            onChange={(e) => setRound(Number(e.target.value))}
            className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 text-sm"
          />
        </label>
        <label className="text-xs font-medium text-slate-600">
          Scheduled (local time)
          <input
            type="datetime-local"
            value={scheduledAt}
            disabled={closed}
            onChange={(e) => setScheduledAt(e.target.value)}
            className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 text-sm disabled:bg-slate-100"
          />
        </label>
        <label className="text-xs font-medium text-slate-600">
          Mode
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value)}
            className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 text-sm"
          >
            <option value="">Not set</option>
            <option value="video">Video</option>
            <option value="phone">Phone</option>
            <option value="onsite">Onsite</option>
            <option value="other">Other</option>
          </select>
        </label>
        <label className="text-xs font-medium text-slate-600">
          Interviewer name
          <input
            value={interviewerName}
            onChange={(e) => setInterviewerName(e.target.value)}
            className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 text-sm"
          />
        </label>
        <label className="text-xs font-medium text-slate-600">
          Interviewer role
          <input
            value={interviewerRole}
            onChange={(e) => setInterviewerRole(e.target.value)}
            className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 text-sm"
          />
        </label>
      </div>

      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <h4 className="text-xs font-semibold text-slate-800">Questions and answers</h4>
          <button
            type="button"
            onClick={() => setQuestions((rows) => [...rows, { ...EMPTY_QUESTION }])}
            className="rounded border border-slate-300 px-2 py-1 text-[11px] text-slate-700"
          >
            Add question
          </button>
        </div>
        {questions.length === 0 && (
          <p className="text-xs text-slate-500">
            No questions recorded yet. Add one after the interview.
          </p>
        )}
        {questions.map((item, index) => (
          <div key={item.id || index} className="rounded-lg border border-slate-200 p-3">
            <input
              value={item.question}
              onChange={(e) => updateQuestion(index, { question: e.target.value })}
              placeholder="Question"
              className="w-full rounded border border-slate-300 px-2 py-1 text-xs"
            />
            <textarea
              rows={2}
              value={item.my_answer}
              onChange={(e) => updateQuestion(index, { my_answer: e.target.value })}
              placeholder="My answer"
              className="mt-2 w-full rounded border border-slate-300 px-2 py-1 text-xs"
            />
            <textarea
              rows={2}
              value={item.reflection}
              onChange={(e) => updateQuestion(index, { reflection: e.target.value })}
              placeholder="Reflection"
              className="mt-2 w-full rounded border border-slate-300 px-2 py-1 text-xs"
            />
            <input
              value={item.improvement_note}
              onChange={(e) =>
                updateQuestion(index, { improvement_note: e.target.value })
              }
              placeholder="Improvement note"
              className="mt-2 w-full rounded border border-slate-300 px-2 py-1 text-xs"
            />
            <div className="mt-2 flex items-center justify-between">
              <label className="flex items-center gap-1.5 text-[11px] text-slate-600">
                <input
                  type="checkbox"
                  checked={item.struggled}
                  onChange={(e) => updateQuestion(index, { struggled: e.target.checked })}
                />
                Struggled with this
              </label>
              <button
                type="button"
                onClick={() =>
                  setQuestions((rows) => rows.filter((_, i) => i !== index))
                }
                className="text-[11px] font-medium text-rose-700"
              >
                Remove
              </button>
            </div>
          </div>
        ))}
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-xs font-medium text-slate-600">
          Overall reflection
          <textarea
            rows={3}
            value={reflection}
            onChange={(e) => setReflection(e.target.value)}
            className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 text-xs"
          />
        </label>
        <label className="text-xs font-medium text-slate-600">
          Struggled areas (comma-separated)
          <input
            value={struggledAreas}
            onChange={(e) => setStruggledAreas(e.target.value)}
            className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 text-xs"
          />
          <span className="mt-2 block">Improvement notes</span>
          <textarea
            rows={2}
            value={improvementNotes}
            onChange={(e) => setImprovementNotes(e.target.value)}
            className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 text-xs"
          />
        </label>
      </div>

      {!closed && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-3">
          <label className="text-[11px] font-medium text-amber-900">
            Cancellation reason (optional)
            <input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className="mt-1 w-full rounded border border-amber-300 px-2 py-1 text-xs"
            />
          </label>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void run(() =>
                updateInterviewSession(appId, session.id, {
                  status: "cancelled",
                  cancellation_reason: reason || null,
                })
              )
            }
            className="mt-2 rounded border border-amber-400 bg-white px-3 py-1.5 text-xs font-medium text-amber-900 disabled:opacity-50"
          >
            Cancel interview
          </button>
        </div>
      )}

      {error && <p className="text-xs text-rose-700">{error}</p>}
      {busy && <p className="text-xs text-slate-500">Saving...</p>}
    </div>
  );
}
