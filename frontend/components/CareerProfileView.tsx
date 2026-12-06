"use client";

import { useCallback, useEffect, useState } from "react";
import {
  addProfileCertification,
  addProfileSkill,
  confirmProfileClaim,
  deleteProfileSkill,
  fetchProfile,
  rejectProfileClaim,
  updateProfile,
  updateProfileExperience,
  updateProfileLanguage,
} from "@/lib/api";
import type { CareerProfile, ProfileExperience, ProfileLanguage } from "@/types/profile";

const STATUS_BADGE: Record<string, string> = {
  user_confirmed: "bg-emerald-100 text-emerald-800 border-emerald-200",
  cv_stated: "bg-sky-100 text-sky-800 border-sky-200",
  needs_confirmation: "bg-amber-100 text-amber-800 border-amber-200",
  unverified: "bg-slate-100 text-slate-700 border-slate-300",
  rejected: "bg-rose-100 text-rose-800 border-rose-200",
};

function StatusBadge({ status }: { status: string }) {
  return (
    <span
      className={`rounded-md border px-2 py-0.5 text-xs font-medium ${
        STATUS_BADGE[status] || "bg-slate-100 text-slate-700 border-slate-200"
      }`}
    >
      {status}
    </span>
  );
}

export function CareerProfileView() {
  const [profile, setProfile] = useState<CareerProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Core editable profile fields
  const [headline, setHeadline] = useState("");
  const [summary, setSummary] = useState("");
  const [primaryLocation, setPrimaryLocation] = useState("");
  const [workAuthInput, setWorkAuthInput] = useState("");
  const [preferredCategoriesInput, setPreferredCategoriesInput] = useState("");
  const [employmentTypesInput, setEmploymentTypesInput] = useState("");
  const [careerInterestsInput, setCareerInterestsInput] = useState("");
  const [workingHours, setWorkingHours] = useState("");
  const [salaryExpectation, setSalaryExpectation] = useState("");
  const [willingRelocate, setWillingRelocate] = useState<string>("unset");
  const [willingOnsite, setWillingOnsite] = useState<string>("unset");

  // New skill form
  const [skillName, setSkillName] = useState("");
  const [skillCategory, setSkillCategory] = useState("technical");
  const [skillProficiency, setSkillProficiency] = useState("");

  // New certification form
  const [certName, setCertName] = useState("");
  const [certIssuer, setCertIssuer] = useState("");
  const [certId, setCertId] = useState("");

  // Inline experience & language edits
  const [expDrafts, setExpDrafts] = useState<
    Record<string, { start_date: string; end_date: string; is_current: boolean }>
  >({});
  const [langDrafts, setLangDrafts] = useState<Record<string, string>>({});

  const syncFormState = useCallback((data: CareerProfile) => {
    setHeadline(data.headline || "");
    setSummary(data.summary || "");
    setPrimaryLocation(data.primary_location || "");
    setWorkAuthInput((data.work_authorization_countries || []).join(", "));
    setPreferredCategoriesInput((data.preferred_categories || []).join(", "));
    setEmploymentTypesInput((data.employment_types || []).join(", "));
    setCareerInterestsInput((data.career_interests || []).join(", "));
    setWorkingHours(data.preferred_working_hours || "");
    setSalaryExpectation(data.salary_expectation || "");
    setWillingRelocate(
      data.willing_to_relocate === null ? "unset" : data.willing_to_relocate ? "yes" : "no"
    );
    setWillingOnsite(
      data.willing_onsite === null ? "unset" : data.willing_onsite ? "yes" : "no"
    );

    const nextExp: Record<string, { start_date: string; end_date: string; is_current: boolean }> = {};
    data.experiences.forEach((exp) => {
      nextExp[exp.id] = {
        start_date: exp.start_date || "",
        end_date: exp.end_date || "",
        is_current: exp.is_current,
      };
    });
    setExpDrafts(nextExp);

    const nextLang: Record<string, string> = {};
    data.languages.forEach((lang) => {
      nextLang[lang.id] = lang.proficiency || "";
    });
    setLangDrafts(nextLang);
  }, []);

  const loadProfile = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchProfile();
      setProfile(data);
      syncFormState(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Master Career Profile");
    } finally {
      setLoading(false);
    }
  }, [syncFormState]);

  useEffect(() => {
    void loadProfile();
  }, [loadProfile]);

  async function handleSaveCore(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setNotice(null);
    const splitCsv = (raw: string) =>
      raw
        .split(",")
        .map((item) => item.trim())
        .filter(Boolean);
    try {
      const updated = await updateProfile({
        headline: headline.trim(),
        summary: summary.trim(),
        primary_location: primaryLocation.trim() || null,
        work_authorization_countries: splitCsv(workAuthInput),
        preferred_categories: splitCsv(preferredCategoriesInput),
        employment_types: splitCsv(employmentTypesInput),
        career_interests: splitCsv(careerInterestsInput),
        preferred_working_hours: workingHours.trim() || null,
        salary_expectation: salaryExpectation.trim() || null,
        willing_to_relocate:
          willingRelocate === "unset" ? null : willingRelocate === "yes",
        willing_onsite: willingOnsite === "unset" ? null : willingOnsite === "yes",
      });
      setProfile(updated);
      syncFormState(updated);
      setNotice(`Saved core profile & preferences (profile v${updated.version}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save core profile");
    } finally {
      setSaving(false);
    }
  }

  async function handleAddSkill(e: React.FormEvent) {
    e.preventDefault();
    if (!skillName.trim()) return;
    setError(null);
    setNotice(null);
    try {
      await addProfileSkill({
        name: skillName.trim(),
        category: skillCategory,
        proficiency: skillProficiency.trim() || null,
      });
      setSkillName("");
      setSkillProficiency("");
      await loadProfile();
      setNotice("Skill added and marked user_confirmed.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add skill");
    }
  }

  async function handleDeleteSkill(skillId: string) {
    setError(null);
    setNotice(null);
    try {
      await deleteProfileSkill(skillId);
      await loadProfile();
      setNotice("Skill removed from profile.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete skill");
    }
  }

  async function handleSaveExperience(exp: ProfileExperience) {
    const draft = expDrafts[exp.id];
    if (!draft) return;
    setError(null);
    setNotice(null);
    try {
      await updateProfileExperience(exp.id, {
        start_date: draft.start_date.trim() || null,
        end_date: draft.end_date.trim() || null,
        is_current: draft.is_current,
        verification_status: "user_confirmed",
      });
      await loadProfile();
      setNotice(`Updated and confirmed experience: ${exp.role_title}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update experience");
    }
  }

  async function handleSaveLanguage(lang: ProfileLanguage) {
    const proficiency = (langDrafts[lang.id] ?? "").trim();
    setError(null);
    setNotice(null);
    try {
      await updateProfileLanguage(lang.id, {
        proficiency: proficiency || null,
        verification_status: proficiency ? "user_confirmed" : "needs_confirmation",
      });
      await loadProfile();
      setNotice(`Updated language entry: ${lang.language}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update language");
    }
  }

  async function handleAddCertification(e: React.FormEvent) {
    e.preventDefault();
    if (!certName.trim()) return;
    setError(null);
    setNotice(null);
    try {
      await addProfileCertification({
        name: certName.trim(),
        issuer: certIssuer.trim() || null,
        credential_id: certId.trim() || null,
      });
      setCertName("");
      setCertIssuer("");
      setCertId("");
      await loadProfile();
      setNotice("Certification added and verified.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add certification");
    }
  }

  async function handleClaimAction(claimId: string, action: "confirm" | "reject") {
    setError(null);
    setNotice(null);
    try {
      if (action === "confirm") {
        await confirmProfileClaim(claimId);
        setNotice("Profile claim confirmed.");
      } else {
        await rejectProfileClaim(claimId);
        setNotice("Profile claim marked rejected.");
      }
      await loadProfile();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update claim");
    }
  }

  if (loading) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-10 text-sm text-slate-600">
        Loading Master Career Profile...
      </div>
    );
  }

  if (!profile) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-10 text-sm text-rose-700">
        {error || "Profile could not be loaded."}
      </div>
    );
  }

  const completeness = profile.completeness;

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              {profile.full_name} — Master Career Profile
            </h1>
            <span className="rounded-md bg-slate-900 px-2 py-0.5 text-xs font-semibold text-white">
              v{profile.version}
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-600">
            Seeded from <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">{profile.source_document}</code>. Only confirmed facts and CV-stated evidence are used during job matching.
          </p>
        </div>
      </header>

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

      {/* Completeness & Verification Breakdown */}
      {completeness && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Profile Completeness & Verification Status
              </h2>
              <p className="text-xs text-slate-500">{completeness.completeness_note}</p>
            </div>
            <div className="text-2xl font-bold text-indigo-700">
              {completeness.completeness_percentage}%
            </div>
          </div>

          <div className="mt-3 h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full rounded-full bg-indigo-600 transition-all"
              style={{ width: `${Math.min(100, completeness.completeness_percentage)}%` }}
            />
          </div>

          <div className="mt-4 flex flex-wrap gap-2 text-xs">
            {Object.entries(completeness.verification_breakdown).map(([status, count]) => (
              <span
                key={status}
                className={`rounded-md border px-2.5 py-1 font-medium ${
                  STATUS_BADGE[status] || "bg-slate-100 text-slate-700 border-slate-200"
                }`}
              >
                {status}: {count}
              </span>
            ))}
          </div>

          {completeness.pending_questions.length > 0 && (
            <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-4">
              <h3 className="text-sm font-semibold text-amber-900">
                Pending Confirmation Prompts ({completeness.pending_questions.length})
              </h3>
              <ul className="mt-2 space-y-1.5 text-xs text-amber-900">
                {completeness.pending_questions.map((prompt) => (
                  <li key={prompt.field_key} className="flex flex-wrap items-center gap-2">
                    <span className="rounded bg-amber-100 px-1.5 py-0.5 font-medium uppercase">
                      {prompt.section}
                    </span>
                    <span>{prompt.question}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}

      {/* Core Identity, Summary & Work Authorization Preferences */}
      <form
        onSubmit={(e) => void handleSaveCore(e)}
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4"
      >
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-900">
            Headline, Summary & Preferences
          </h2>
          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-slate-900 px-4 py-1.5 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {saving ? "Saving..." : "Save Core Profile"}
          </button>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-slate-600">Headline</label>
            <input
              type="text"
              value={headline}
              onChange={(e) => setHeadline(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Primary Location</label>
            <input
              type="text"
              value={primaryLocation}
              onChange={(e) => setPrimaryLocation(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-600">Professional Summary</label>
          <textarea
            rows={3}
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-slate-600">
              Work Authorization Countries (comma-separated)
            </label>
            <input
              type="text"
              value={workAuthInput}
              onChange={(e) => setWorkAuthInput(e.target.value)}
              placeholder="e.g. Nigeria"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">
              Preferred Categories (comma-separated)
            </label>
            <input
              type="text"
              value={preferredCategoriesInput}
              onChange={(e) => setPreferredCategoriesInput(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">
              Employment Types (comma-separated)
            </label>
            <input
              type="text"
              value={employmentTypesInput}
              onChange={(e) => setEmploymentTypesInput(e.target.value)}
              placeholder="remote, contract, internship, entry_level"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">
              Career Interests (comma-separated)
            </label>
            <input
              type="text"
              value={careerInterestsInput}
              onChange={(e) => setCareerInterestsInput(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">
              Preferred Working Hours / Timezone
            </label>
            <input
              type="text"
              value={workingHours}
              onChange={(e) => setWorkingHours(e.target.value)}
              placeholder="Unconfirmed — e.g. Flexible / UTC+1"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">
              Salary / Rate Expectation
            </label>
            <input
              type="text"
              value={salaryExpectation}
              onChange={(e) => setSalaryExpectation(e.target.value)}
              placeholder="Optional"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Willing to Relocate</label>
            <select
              value={willingRelocate}
              onChange={(e) => setWillingRelocate(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="unset">Unconfirmed</option>
              <option value="yes">Yes</option>
              <option value="no">No</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Willing Onsite / Hybrid</label>
            <select
              value={willingOnsite}
              onChange={(e) => setWillingOnsite(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="unset">Unconfirmed</option>
              <option value="yes">Yes</option>
              <option value="no">No</option>
            </select>
          </div>
        </div>
      </form>

      {/* Experience */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-base font-semibold text-slate-900">Experience</h2>
        <div className="mt-4 space-y-4">
          {profile.experiences.map((exp) => {
            const draft = expDrafts[exp.id] || {
              start_date: exp.start_date || "",
              end_date: exp.end_date || "",
              is_current: exp.is_current,
            };
            return (
              <div key={exp.id} className="rounded-lg border border-slate-200 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="font-semibold text-slate-900">
                      {exp.role_title} — {exp.organization}
                    </div>
                    <p className="mt-1 text-sm text-slate-600">{exp.description}</p>
                  </div>
                  <StatusBadge status={exp.verification_status} />
                </div>

                {exp.responsibilities.length > 0 && (
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-700">
                    {exp.responsibilities.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                )}

                <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
                  <input
                    type="text"
                    placeholder="Start date (e.g. 2024-05)"
                    value={draft.start_date}
                    onChange={(e) =>
                      setExpDrafts((prev) => ({
                        ...prev,
                        [exp.id]: { ...draft, start_date: e.target.value },
                      }))
                    }
                    className="rounded border border-slate-300 px-2.5 py-1 text-xs"
                  />
                  <input
                    type="text"
                    placeholder="End date"
                    value={draft.end_date}
                    onChange={(e) =>
                      setExpDrafts((prev) => ({
                        ...prev,
                        [exp.id]: { ...draft, end_date: e.target.value },
                      }))
                    }
                    className="rounded border border-slate-300 px-2.5 py-1 text-xs"
                  />
                  <label className="flex items-center gap-1 text-xs text-slate-700">
                    <input
                      type="checkbox"
                      checked={draft.is_current}
                      onChange={(e) =>
                        setExpDrafts((prev) => ({
                          ...prev,
                          [exp.id]: { ...draft, is_current: e.target.checked },
                        }))
                      }
                    />
                    Current role
                  </label>
                  <button
                    type="button"
                    onClick={() => void handleSaveExperience(exp)}
                    className="rounded bg-indigo-600 px-3 py-1 text-xs font-medium text-white hover:bg-indigo-700"
                  >
                    Save & Confirm Dates
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Education & Projects */}
      <div className="grid gap-6 md:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-base font-semibold text-slate-900">Education</h2>
          <div className="mt-4 space-y-3">
            {profile.education.map((edu) => (
              <div key={edu.id} className="rounded-lg border border-slate-200 p-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-semibold text-slate-900">{edu.degree_or_program}</div>
                    <div className="text-xs text-slate-600">{edu.institution}</div>
                    <div className="mt-1 text-xs text-slate-500">
                      {edu.start_year || "?"} – {edu.end_year || "?"} • Grade:{" "}
                      {edu.grade_or_classification || "Not stated on CV"}
                    </div>
                  </div>
                  <StatusBadge status={edu.verification_status} />
                </div>
                {edu.notes && <p className="mt-2 text-xs text-slate-600">{edu.notes}</p>}
              </div>
            ))}
          </div>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-base font-semibold text-slate-900">Projects</h2>
          <div className="mt-4 space-y-3">
            {profile.projects.map((proj) => (
              <div key={proj.id} className="rounded-lg border border-slate-200 p-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="font-semibold text-slate-900">
                    {proj.name}
                    {proj.status === "in_progress" && (
                      <span className="ml-2 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-900">
                        In Progress
                      </span>
                    )}
                  </div>
                  <StatusBadge status={proj.verification_status} />
                </div>
                <p className="mt-1 text-xs text-slate-700">{proj.description}</p>
                {proj.url && (
                  <a
                    href={proj.url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-1 inline-block text-xs font-medium text-indigo-700 hover:underline"
                  >
                    {proj.url}
                  </a>
                )}
                {proj.technologies.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {proj.technologies.map((tech) => (
                      <span
                        key={tech}
                        className="rounded bg-slate-100 px-2 py-0.5 text-[11px] text-slate-700"
                      >
                        {tech}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Categorized Skills */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-base font-semibold text-slate-900">
          Verified & CV-Stated Skills ({profile.skills.length})
        </h2>
        <form onSubmit={(e) => void handleAddSkill(e)} className="mt-3 flex flex-wrap gap-2">
          <input
            type="text"
            placeholder="Skill name (e.g. FastAPI)"
            value={skillName}
            onChange={(e) => setSkillName(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
          <select
            value={skillCategory}
            onChange={(e) => setSkillCategory(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          >
            <option value="technical">Technical</option>
            <option value="medical_scientific">Medical & Scientific</option>
            <option value="analytical">Analytical</option>
            <option value="communication">Communication</option>
          </select>
          <input
            type="text"
            placeholder="Proficiency (optional)"
            value={skillProficiency}
            onChange={(e) => setSkillProficiency(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
          <button
            type="submit"
            className="rounded-lg bg-indigo-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-indigo-700"
          >
            Add Skill
          </button>
        </form>

        <div className="mt-4 flex flex-wrap gap-2">
          {profile.skills.map((sk) => (
            <div
              key={sk.id}
              className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs"
            >
              <span className="font-medium text-slate-900">{sk.name}</span>
              <span className="text-slate-500">({sk.category})</span>
              <StatusBadge status={sk.verification_status} />
              <button
                type="button"
                aria-label={`Remove ${sk.name}`}
                onClick={() => void handleDeleteSkill(sk.id)}
                className="ml-1 text-slate-400 hover:text-rose-600"
              >
                ×
              </button>
            </div>
          ))}
        </div>
      </section>

      {/* Languages & Certifications */}
      <div className="grid gap-6 md:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-base font-semibold text-slate-900">Languages</h2>
          <div className="mt-3 space-y-3">
            {profile.languages.map((lang) => (
              <div
                key={lang.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 p-3"
              >
                <div>
                  <div className="font-medium text-slate-900">{lang.language}</div>
                  <StatusBadge status={lang.verification_status} />
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    placeholder="Proficiency (e.g. A2 / Conversational)"
                    value={langDrafts[lang.id] ?? ""}
                    onChange={(e) =>
                      setLangDrafts((prev) => ({ ...prev, [lang.id]: e.target.value }))
                    }
                    className="rounded border border-slate-300 px-2.5 py-1 text-xs"
                  />
                  <button
                    type="button"
                    onClick={() => void handleSaveLanguage(lang)}
                    className="rounded bg-slate-900 px-2.5 py-1 text-xs font-medium text-white hover:bg-slate-800"
                  >
                    Save
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-base font-semibold text-slate-900">Certifications</h2>
          <form onSubmit={(e) => void handleAddCertification(e)} className="mt-3 grid gap-2 sm:grid-cols-3">
            <input
              type="text"
              placeholder="Certification name"
              value={certName}
              onChange={(e) => setCertName(e.target.value)}
              className="rounded border border-slate-300 px-2.5 py-1.5 text-xs"
            />
            <input
              type="text"
              placeholder="Issuer"
              value={certIssuer}
              onChange={(e) => setCertIssuer(e.target.value)}
              className="rounded border border-slate-300 px-2.5 py-1.5 text-xs"
            />
            <div className="flex gap-1.5">
              <input
                type="text"
                placeholder="ID"
                value={certId}
                onChange={(e) => setCertId(e.target.value)}
                className="w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <button
                type="submit"
                className="shrink-0 rounded bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
              >
                Add
              </button>
            </div>
          </form>

          {profile.certifications.length === 0 ? (
            <p className="mt-3 text-xs text-slate-500">
              No certifications listed on CV or confirmed yet.
            </p>
          ) : (
            <div className="mt-3 space-y-2">
              {profile.certifications.map((cert) => (
                <div
                  key={cert.id}
                  className="flex items-center justify-between rounded-lg border border-slate-200 p-2.5 text-xs"
                >
                  <div>
                    <div className="font-medium text-slate-900">{cert.name}</div>
                    <div className="text-slate-500">
                      {cert.issuer || "Issuer unconfirmed"}
                      {cert.credential_id ? ` • ID: ${cert.credential_id}` : ""}
                    </div>
                  </div>
                  <StatusBadge status={cert.verification_status} />
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Evidence-Backed Claims */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-base font-semibold text-slate-900">
          Evidence-Backed Profile Claims ({profile.claims.length})
        </h2>
        <p className="mt-1 text-xs text-slate-500">
          Claims flagged <code className="rounded bg-slate-100 px-1">needs_confirmation</code> must be explicitly confirmed before matching treats them as fully verified.
        </p>

        <div className="mt-4 space-y-2.5">
          {profile.claims.map((claim) => (
            <div
              key={claim.id}
              className="flex flex-col gap-2 rounded-lg border border-slate-200 p-3 sm:flex-row sm:items-center sm:justify-between"
            >
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={claim.verification_status} />
                  <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                    {claim.category}
                  </span>
                  <span className="text-[11px] text-slate-500">
                    source: {claim.source_section} • confidence {Math.round(claim.confidence * 100)}%
                  </span>
                </div>
                <p className="mt-1 text-sm text-slate-900">{claim.claim}</p>
                {claim.reviewer_notes && (
                  <p className="mt-0.5 text-xs text-slate-500">Note: {claim.reviewer_notes}</p>
                )}
              </div>

              <div className="flex shrink-0 gap-2">
                <button
                  type="button"
                  onClick={() => void handleClaimAction(claim.id, "confirm")}
                  className="rounded-md bg-emerald-600 px-3 py-1 text-xs font-medium text-white hover:bg-emerald-700"
                >
                  Confirm
                </button>
                <button
                  type="button"
                  onClick={() => void handleClaimAction(claim.id, "reject")}
                  className="rounded-md border border-rose-300 bg-white px-3 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                >
                  Reject
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
