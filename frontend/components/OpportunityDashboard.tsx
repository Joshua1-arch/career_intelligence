"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  checkJobLiveness,
  fetchJobSkillsGap,
  fetchJobStats,
  fetchMatchResults,
  fetchMatchSummary,
  fetchSourceBoards,
  fetchSourceConfigs,
  generateTailoredPackage,
  ingestOpportunity,
  matchSingleJob,
  prepareApplication,
  runDiscovery,
  runMatchingBatch,
  searchJobsPaginated,
  toggleJobBookmark,
  toggleSourceBoard,
  toggleSourceConfig,
  upsertSourceBoard,
} from "@/lib/api";
import { MatchDetailModal } from "@/components/MatchDetailModal";
import { OpportunityDetailModal } from "@/components/OpportunityDetailModal";
import type {
  DiscoveryRunSummary,
  JobOpportunity,
  JobStats,
  SourceBoard,
  SourceConfig,
} from "@/types/job";
import type {
  MatchResult,
  MatchRunSummary,
  MatchSummary,
  SkillsGapItem,
} from "@/types/matching";

const PAGE_SIZE = 5;

const ELIGIBILITY_BADGE: Record<string, string> = {
  explicitly_eligible: "bg-emerald-100 text-emerald-800 border-emerald-200",
  source_claimed_global: "bg-sky-100 text-sky-800 border-sky-200",
  needs_verification: "bg-amber-100 text-amber-800 border-amber-200",
  excluded: "bg-rose-100 text-rose-800 border-rose-200",
};

const ELIGIBILITY_LABELS: Record<string, string> = {
  explicitly_eligible: "Nigeria Eligible",
  source_claimed_global: "Claims Worldwide",
  needs_verification: "Needs Verification",
  excluded: "Excludes Nigeria",
};

const AVAILABILITY_LABELS: Record<string, string> = {
  unverified: "Availability: Unverified",
  open_verified: "Availability: Verified Open",
  closed_verified: "Availability: Closed",
  check_inconclusive: "Availability: Inconclusive",
};

const FRESHNESS_BADGE: Record<string, string> = {
  fresh: "bg-emerald-50 text-emerald-700 border-emerald-200",
  aging: "bg-amber-50 text-amber-700 border-amber-200",
  stale: "bg-slate-100 text-slate-700 border-slate-300",
};

const MATCH_BADGE: Record<string, string> = {
  excellent_match: "bg-emerald-100 text-emerald-900 border-emerald-300",
  strong_match: "bg-indigo-100 text-indigo-900 border-indigo-300",
  moderate_match: "bg-sky-100 text-sky-900 border-sky-300",
  weak_match: "bg-amber-100 text-amber-900 border-amber-300",
  poor_match: "bg-slate-100 text-slate-700 border-slate-300",
};

const MATCH_LABELS: Record<string, string> = {
  excellent_match: "Excellent Match",
  strong_match: "Strong Match",
  moderate_match: "Moderate Match",
  weak_match: "Weak Match",
  poor_match: "Poor Match",
};

const CATEGORY_LABELS: Record<string, string> = {
  ai_evaluation_training: "AI Evaluation & Training",
  medical_life_sciences: "Medical & Life Sciences",
  research_and_data: "Research & Data",
  software_and_web: "Software & Web",
  content_writing_ops: "Content, Writing & Ops",
  other: "Other",
};

const API_STATUS_BADGE: Record<string, string> = {
  ready: "bg-emerald-100 text-emerald-800",
  credentials_required: "bg-amber-100 text-amber-900",
  partner_approval_required: "bg-amber-100 text-amber-900",
  error: "bg-rose-100 text-rose-800",
  disabled: "bg-slate-100 text-slate-600",
};

type SortOption =
  | "recently_discovered"
  | "best_match"
  | "recently_published"
  | "company_name"
  | "compensation";

export function OpportunityDashboard() {
  const router = useRouter();

  // Paginated server-side state (strict 5 jobs per page)
  const [jobs, setJobs] = useState<JobOpportunity[]>([]);
  const [page, setPage] = useState<number>(1);
  const [totalJobs, setTotalJobs] = useState<number>(0);
  const [totalPages, setTotalPages] = useState<number>(1);

  const [stats, setStats] = useState<JobStats | null>(null);
  const [boards, setBoards] = useState<SourceBoard[]>([]);
  const [sourceConfigs, setSourceConfigs] = useState<SourceConfig[]>([]);
  const [matchesByJobId, setMatchesByJobId] = useState<Record<string, MatchResult>>({});
  const [matchSummary, setMatchSummary] = useState<MatchSummary | null>(null);

  // Search, Filters & Sorting (changing any resets page to 1)
  const [searchInput, setSearchInput] = useState("");
  const [queryText, setQueryText] = useState("");
  const [sortBy, setSortBy] = useState<SortOption>("recently_discovered");
  const [showAdvancedFilters, setShowAdvancedFilters] = useState(false);

  const [categoryFilter, setCategoryFilter] = useState("");
  const [employmentTypeFilter, setEmploymentTypeFilter] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [workModeFilter, setWorkModeFilter] = useState("");
  const [eligibilityFilter, setEligibilityFilter] = useState("");
  const [availabilityFilter, setAvailabilityFilter] = useState("");
  const [freshnessFilter, setFreshnessFilter] = useState("");
  const [experienceFilter, setExperienceFilter] = useState("");
  const [companyFilter, setCompanyFilter] = useState("");
  const [locationFilter, setLocationFilter] = useState("");
  const [postedWithinDays, setPostedWithinDays] = useState("");
  const [minMatchScore, setMinMatchScore] = useState("");
  const [hasCompensationOnly, setHasCompensationOnly] = useState(false);
  const [savedOnly, setSavedOnly] = useState(false);

  // Operational UI State
  const [loading, setLoading] = useState(true);
  const [discovering, setDiscovering] = useState(false);
  const [matching, setMatching] = useState(false);
  const [checkingId, setCheckingId] = useState<string | null>(null);
  const [refreshingMatchId, setRefreshingMatchId] = useState<string | null>(null);
  const [preparingJobId, setPreparingJobId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lastRun, setLastRun] = useState<DiscoveryRunSummary | null>(null);
  const [lastMatchRun, setLastMatchRun] = useState<MatchRunSummary | null>(null);

  // Panels & Modals
  const [showSourcesPanel, setShowSourcesPanel] = useState(false);
  const [showIngestModal, setShowIngestModal] = useState(false);
  const [detailJob, setDetailJob] = useState<JobOpportunity | null>(null);
  const [selectedMatch, setSelectedMatch] = useState<MatchResult | null>(null);
  const [selectedSkillsGaps, setSelectedSkillsGaps] = useState<SkillsGapItem[]>([]);

  // ATS Board Form
  const [newProvider, setNewProvider] = useState<"greenhouse" | "ashby" | "lever">("greenhouse");
  const [newToken, setNewToken] = useState("");
  const [newCompany, setNewCompany] = useState("");

  // Social / Manual Ingest Form
  const [ingestPlatform, setIngestPlatform] = useState("linkedin_manual");
  const [ingestPostUrl, setIngestPostUrl] = useState("");
  const [ingestApplyUrl, setIngestApplyUrl] = useState("");
  const [ingestCompany, setIngestCompany] = useState("");
  const [ingestTitle, setIngestTitle] = useState("");
  const [ingestAuthor, setIngestAuthor] = useState("");
  const [ingestText, setIngestText] = useState("");
  const [ingesting, setIngesting] = useState(false);

  const loadPagedJobs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await searchJobsPaginated({
        q: queryText || undefined,
        category: categoryFilter || undefined,
        employment_type: employmentTypeFilter || undefined,
        source: sourceFilter || undefined,
        work_mode: workModeFilter || undefined,
        country_eligibility_status: eligibilityFilter || undefined,
        application_availability: availabilityFilter || undefined,
        freshness_status: freshnessFilter || undefined,
        experience_level: experienceFilter || undefined,
        company: companyFilter || undefined,
        location: locationFilter || undefined,
        posted_within_days: postedWithinDays ? Number(postedWithinDays) : undefined,
        min_match_score: minMatchScore ? Number(minMatchScore) : undefined,
        has_compensation: hasCompensationOnly ? true : undefined,
        saved_only: savedOnly ? true : undefined,
        sort_by: sortBy,
        page,
        page_size: PAGE_SIZE,
      });
      setJobs(res.items);
      setTotalJobs(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load opportunities");
    } finally {
      setLoading(false);
    }
  }, [
    queryText,
    categoryFilter,
    employmentTypeFilter,
    sourceFilter,
    workModeFilter,
    eligibilityFilter,
    availabilityFilter,
    freshnessFilter,
    experienceFilter,
    companyFilter,
    locationFilter,
    postedWithinDays,
    minMatchScore,
    hasCompensationOnly,
    savedOnly,
    sortBy,
    page,
  ]);

  const loadMetadata = useCallback(async () => {
    try {
      const [statsData, boardData, cfgData, matchData, summaryData] = await Promise.all([
        fetchJobStats(),
        fetchSourceBoards(),
        fetchSourceConfigs(),
        fetchMatchResults({ limit: 200 }),
        fetchMatchSummary(),
      ]);
      setStats(statsData);
      setBoards(boardData);
      setSourceConfigs(cfgData);
      setMatchSummary(summaryData);
      const map: Record<string, MatchResult> = {};
      for (const m of matchData) {
        map[m.job_id] = m;
      }
      setMatchesByJobId(map);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard metadata");
    }
  }, []);

  useEffect(() => {
    void loadPagedJobs();
  }, [loadPagedJobs]);

  useEffect(() => {
    void loadMetadata();
  }, [loadMetadata]);

  function resetToFirstPage(updater: () => void) {
    updater();
    setPage(1);
  }

  function handleSearchSubmit(e: React.FormEvent) {
    e.preventDefault();
    resetToFirstPage(() => setQueryText(searchInput.trim()));
  }

  function handleClearFilters() {
    setSearchInput("");
    setQueryText("");
    setCategoryFilter("");
    setEmploymentTypeFilter("");
    setSourceFilter("");
    setWorkModeFilter("");
    setEligibilityFilter("");
    setAvailabilityFilter("");
    setFreshnessFilter("");
    setExperienceFilter("");
    setCompanyFilter("");
    setLocationFilter("");
    setPostedWithinDays("");
    setMinMatchScore("");
    setHasCompensationOnly(false);
    setSavedOnly(false);
    setSortBy("recently_discovered");
    setPage(1);
  }

  async function handleRunDiscovery() {
    setDiscovering(true);
    setError(null);
    try {
      const enabledSources = sourceConfigs
        .filter((sc) => sc.enabled && sc.api_status === "ready")
        .map((sc) => sc.source_name);
      const targets =
        enabledSources.length > 0
          ? enabledSources
          : ["remotive", "remoteok", "myjobmag", "arbeitnow", "jobicy", "himalayas", "weworkremotely", "greenhouse", "ashby", "lever"];
      const summary = await runDiscovery(targets, 15);
      setLastRun(summary);
      setPage(1);
      await Promise.all([loadPagedJobs(), loadMetadata()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Discovery run failed");
    } finally {
      setDiscovering(false);
    }
  }

  async function handleRunMatching() {
    setMatching(true);
    setError(null);
    try {
      const summary = await runMatchingBatch({ force_refresh: false, limit: 150 });
      setLastMatchRun(summary);
      await Promise.all([loadPagedJobs(), loadMetadata()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Matching run failed");
    } finally {
      setMatching(false);
    }
  }

  async function handleToggleBookmark(job: JobOpportunity) {
    try {
      const updated = await toggleJobBookmark(job.id, !job.is_saved);
      setJobs((prev) => prev.map((j) => (j.id === job.id ? { ...j, is_saved: updated.is_saved } : j)));
      if (detailJob?.id === job.id) {
        setDetailJob({ ...detailJob, is_saved: updated.is_saved });
      }
      if (savedOnly && !updated.is_saved) {
        await loadPagedJobs();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bookmark update failed");
    }
  }

  async function handleCheckLiveness(jobId: string) {
    setCheckingId(jobId);
    try {
      const updated = await checkJobLiveness(jobId);
      setJobs((prev) => prev.map((j) => (j.id === jobId ? { ...j, ...updated } : j)));
      if (detailJob?.id === jobId) {
        setDetailJob({ ...detailJob, ...updated });
      }
      const statsData = await fetchJobStats();
      setStats(statsData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Liveness check failed");
    } finally {
      setCheckingId(null);
    }
  }

  async function handleRefreshSingleMatch(jobId: string) {
    setRefreshingMatchId(jobId);
    try {
      const updated = await matchSingleJob(jobId, true);
      setMatchesByJobId((prev) => ({ ...prev, [jobId]: updated }));
      await loadPagedJobs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Match refresh failed");
    } finally {
      setRefreshingMatchId(null);
    }
  }

  async function handlePrepareApplication(jobId: string) {
    setPreparingJobId(jobId);
    setError(null);
    try {
      const pkg = await generateTailoredPackage(jobId);
      await prepareApplication({ job_id: jobId, tailored_package_id: pkg.id });
      router.push(`/applications?jobId=${encodeURIComponent(jobId)}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to prepare application");
      setPreparingJobId(null);
    }
  }

  async function handleOpenMatchDetail(match: MatchResult) {
    setSelectedMatch(match);
    setSelectedSkillsGaps(match.skills_gaps || []);
    try {
      const gaps = await fetchJobSkillsGap(match.job_id);
      setSelectedSkillsGaps(gaps);
    } catch {
      // Keep inline gaps
    }
  }

  async function handleToggleSource(sc: SourceConfig) {
    try {
      const updated = await toggleSourceConfig(sc.source_name, !sc.enabled);
      setSourceConfigs((prev) =>
        prev.map((row) => (row.source_name === sc.source_name ? updated : row))
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to toggle source");
    }
  }

  async function handleAddBoard(e: React.FormEvent) {
    e.preventDefault();
    if (!newToken.trim() || !newCompany.trim()) return;
    try {
      await upsertSourceBoard({
        provider: newProvider,
        board_token: newToken.trim(),
        company_name: newCompany.trim(),
      });
      setNewToken("");
      setNewCompany("");
      await loadMetadata();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add ATS board");
    }
  }

  async function handleToggleBoard(board: SourceBoard) {
    try {
      await toggleSourceBoard(board.id, !board.enabled);
      await loadMetadata();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update ATS board");
    }
  }

  async function handleIngestSubmit(e: React.FormEvent) {
    e.preventDefault();
    setIngesting(true);
    setError(null);
    try {
      await ingestOpportunity({
        source_platform: ingestPlatform,
        raw_text: ingestText,
        post_url: ingestPostUrl,
        application_url: ingestApplyUrl.trim() || null,
        company_name: ingestCompany.trim() || null,
        title_hint: ingestTitle.trim() || null,
        source_author: ingestAuthor.trim() || null,
      });
      setShowIngestModal(false);
      setIngestPostUrl("");
      setIngestApplyUrl("");
      setIngestCompany("");
      setIngestTitle("");
      setIngestAuthor("");
      setIngestText("");
      setPage(1);
      await Promise.all([loadPagedJobs(), loadMetadata()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to ingest opportunity");
    } finally {
      setIngesting(false);
    }
  }

  const startIndex = totalJobs === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const endIndex = totalJobs === 0 ? 0 : Math.min(page * PAGE_SIZE, totalJobs);

  const sourceOptions = useMemo(() => {
    const names = new Set<string>(sourceConfigs.map((s) => s.source_name));
    Object.keys(stats?.by_source || {}).forEach((s) => names.add(s));
    return Array.from(names).sort();
  }, [sourceConfigs, stats]);

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
      {/* Header & Top Actions */}
      <header className="mb-6 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Opportunity Discovery & Matching
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Unified discovery across global remote boards, MyJobMag Africa, company ATS feeds, and authorized social announcements.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setShowSourcesPanel((v) => !v)}
            className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            {showSourcesPanel ? "Hide Sources" : `Sources & Boards (${sourceConfigs.length})`}
          </button>
          <button
            type="button"
            onClick={() => setShowIngestModal(true)}
            className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Ingest Social Post
          </button>
          <button
            type="button"
            disabled={matching}
            onClick={() => void handleRunMatching()}
            className="rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {matching ? "Matching..." : "Run AI Matching"}
          </button>
          <button
            type="button"
            disabled={discovering}
            onClick={() => void handleRunDiscovery()}
            className="rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {discovering ? "Discovering..." : "Run Discovery"}
          </button>
        </div>
      </header>

      {/* Summary Stats */}
      <section className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
          <p className="text-xs font-medium text-slate-500">Stored Opportunities</p>
          <p className="mt-1 text-xl font-bold text-slate-900">{stats?.total_jobs ?? 0}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
          <p className="text-xs font-medium text-slate-500">Nigeria Eligible</p>
          <p className="mt-1 text-xl font-bold text-emerald-700">
            {stats?.by_country_eligibility?.explicitly_eligible ?? 0}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
          <p className="text-xs font-medium text-slate-500">Average AI Match</p>
          <p className="mt-1 text-xl font-bold text-indigo-700">
            {matchSummary ? `${matchSummary.average_score.toFixed(1)}/100` : "—"}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
          <p className="text-xs font-medium text-slate-500">Strong+ Matches</p>
          <p className="mt-1 text-xl font-bold text-slate-900">
            {(matchSummary?.by_category?.excellent_match ?? 0) +
              (matchSummary?.by_category?.strong_match ?? 0)}
          </p>
        </div>
      </section>

      {error && (
        <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {lastRun && (
        <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900">
          Discovery run complete: fetched <strong>{lastRun.total_fetched}</strong>, added{" "}
          <strong>{lastRun.new_stored}</strong> new, skipped{" "}
          <strong>{lastRun.exact_duplicates}</strong> exact duplicates, flagged{" "}
          <strong>{lastRun.near_duplicates_flagged}</strong> near-duplicates.
          {lastRun.errors.length > 0 && (
            <span className="ml-2 text-amber-800">
              Notes/Errors ({lastRun.errors.length}): {lastRun.errors.slice(0, 2).join(" | ")}
            </span>
          )}
        </div>
      )}

      {lastMatchRun && (
        <div className="mb-4 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-2.5 text-xs text-indigo-900">
          Evaluated <strong>{lastMatchRun.total_evaluated}</strong> jobs (AI:{" "}
          <strong>{lastMatchRun.ai_analyzed}</strong>, deterministic:{" "}
          <strong>{lastMatchRun.deterministic_only}</strong>, cached:{" "}
          <strong>{lastMatchRun.cache_hits}</strong>).
        </div>
      )}

      {/* Source Management & ATS Boards Panel */}
      {showSourcesPanel && (
        <section className="mb-6 space-y-5 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              Source Management & Health
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Enable or disable discovery sources without code edits. Sources requiring external API credentials display their environment-variable requirements clearly.
            </p>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-slate-500">
                  <tr>
                    <th className="py-2 pr-3 font-medium">Source</th>
                    <th className="py-2 pr-3 font-medium">Category / Type</th>
                    <th className="py-2 pr-3 font-medium">API Status</th>
                    <th className="py-2 pr-3 font-medium">Discovered / Valid / Dups</th>
                    <th className="py-2 pr-3 font-medium">Last Sync / Error</th>
                    <th className="py-2 text-right font-medium">Enabled</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {sourceConfigs.map((sc) => (
                    <tr key={sc.id}>
                      <td className="py-2.5 pr-3 font-semibold text-slate-900">
                        {sc.source_name}
                      </td>
                      <td className="py-2.5 pr-3 text-slate-600">
                        {sc.category} • {sc.source_type}
                      </td>
                      <td className="py-2.5 pr-3">
                        <span
                          className={`inline-block rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            API_STATUS_BADGE[sc.api_status] || "bg-slate-100 text-slate-700"
                          }`}
                        >
                          {sc.api_status}
                        </span>
                        {sc.requires_credentials && (
                          <span className="ml-1.5 text-[11px] text-slate-500">
                            ({sc.credentials_env_vars.join(", ")})
                          </span>
                        )}
                      </td>
                      <td className="py-2.5 pr-3 text-slate-700">
                        {sc.opportunities_discovered} / {sc.valid_opportunities_extracted} /{" "}
                        {sc.duplicates_detected}
                      </td>
                      <td className="py-2.5 pr-3 text-slate-500">
                        {sc.last_error ? (
                          <span className="text-rose-700">{sc.last_error.slice(0, 80)}</span>
                        ) : sc.last_synced_at ? (
                          new Date(sc.last_synced_at).toLocaleString()
                        ) : (
                          "Not synced yet"
                        )}
                      </td>
                      <td className="py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => void handleToggleSource(sc)}
                          className={`rounded-md px-2.5 py-1 text-[11px] font-medium ${
                            sc.enabled
                              ? "bg-emerald-100 text-emerald-800 hover:bg-emerald-200"
                              : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                          }`}
                        >
                          {sc.enabled ? "Enabled" : "Disabled"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="border-t border-slate-200 pt-4">
            <h3 className="text-sm font-semibold text-slate-900">
              Company ATS Boards ({boards.length})
            </h3>
            <form onSubmit={handleAddBoard} className="mt-2.5 flex flex-wrap gap-2">
              <select
                value={newProvider}
                onChange={(e) =>
                  setNewProvider(e.target.value as "greenhouse" | "ashby" | "lever")
                }
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              >
                <option value="greenhouse">Greenhouse</option>
                <option value="ashby">Ashby</option>
                <option value="lever">Lever</option>
              </select>
              <input
                type="text"
                placeholder="Board token (e.g. anthropic)"
                value={newToken}
                onChange={(e) => setNewToken(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              />
              <input
                type="text"
                placeholder="Company name"
                value={newCompany}
                onChange={(e) => setNewCompany(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              />
              <button
                type="submit"
                className="rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
              >
                Add ATS Board
              </button>
            </form>
            <div className="mt-3 flex flex-wrap gap-2">
              {boards.map((b) => (
                <button
                  key={b.id}
                  type="button"
                  onClick={() => void handleToggleBoard(b)}
                  className={`rounded-full border px-3 py-1 text-xs font-medium ${
                    b.enabled
                      ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                      : "border-slate-200 bg-slate-100 text-slate-500"
                  }`}
                >
                  {b.company_name} ({b.provider})
                </button>
              ))}
            </div>
          </div>
        </section>
      )}

      {/* Prominent Search Bar + Primary Filters + Sort */}
      <section className="mb-5 space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <form onSubmit={handleSearchSubmit} className="flex flex-col gap-2 sm:flex-row">
          <input
            type="search"
            aria-label="Search opportunities"
            placeholder="Search job title, company, location, or skills..."
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            className="flex-1 rounded-lg border border-slate-300 px-4 py-2.5 text-sm text-slate-900 placeholder-slate-400 focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="submit"
            className="rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-700"
          >
            Search
          </button>
          <select
            aria-label="Sort opportunities"
            value={sortBy}
            onChange={(e) =>
              resetToFirstPage(() => setSortBy(e.target.value as SortOption))
            }
            className="rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-800"
          >
            <option value="recently_discovered">Sort: Recently Discovered</option>
            <option value="best_match">Sort: Best AI Match</option>
            <option value="recently_published">Sort: Recently Published</option>
            <option value="company_name">Sort: Company Name</option>
            <option value="compensation">Sort: Compensation</option>
          </select>
        </form>

        {/* Core Filter Row */}
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          <select
            aria-label="Filter by category"
            value={categoryFilter}
            onChange={(e) => resetToFirstPage(() => setCategoryFilter(e.target.value))}
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
          >
            <option value="">All Categories</option>
            {Object.entries(CATEGORY_LABELS).map(([val, label]) => (
              <option key={val} value={val}>
                {label}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by source platform"
            value={sourceFilter}
            onChange={(e) => resetToFirstPage(() => setSourceFilter(e.target.value))}
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
          >
            <option value="">All Sources</option>
            {sourceOptions.map((src) => (
              <option key={src} value={src}>
                {src}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by work mode"
            value={workModeFilter}
            onChange={(e) => resetToFirstPage(() => setWorkModeFilter(e.target.value))}
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
          >
            <option value="">All Work Modes</option>
            <option value="remote">Remote</option>
            <option value="hybrid">Hybrid</option>
            <option value="onsite">Onsite</option>
          </select>

          <select
            aria-label="Filter by employment type"
            value={employmentTypeFilter}
            onChange={(e) =>
              resetToFirstPage(() => setEmploymentTypeFilter(e.target.value))
            }
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
          >
            <option value="">All Employment Types</option>
            <option value="full_time">Full-time</option>
            <option value="part_time">Part-time</option>
            <option value="contract">Contract</option>
            <option value="freelance">Freelance</option>
            <option value="internship">Internship</option>
          </select>

          <select
            aria-label="Filter by eligibility"
            value={eligibilityFilter}
            onChange={(e) =>
              resetToFirstPage(() => setEligibilityFilter(e.target.value))
            }
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
          >
            <option value="">All Eligibility</option>
            <option value="explicitly_eligible">Nigeria Eligible</option>
            <option value="source_claimed_global">Claims Worldwide</option>
            <option value="needs_verification">Needs Verification</option>
            <option value="excluded">Excludes Nigeria</option>
          </select>

          <button
            type="button"
            onClick={() => setShowAdvancedFilters((v) => !v)}
            className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            {showAdvancedFilters ? "Fewer Filters ▲" : "More Filters ▼"}
          </button>
        </div>

        {/* Advanced Filters Drawer */}
        {showAdvancedFilters && (
          <div className="grid grid-cols-2 gap-2 border-t border-slate-100 pt-3 sm:grid-cols-3 lg:grid-cols-6">
            <input
              type="text"
              placeholder="Company filter..."
              value={companyFilter}
              onChange={(e) => resetToFirstPage(() => setCompanyFilter(e.target.value))}
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
            <input
              type="text"
              placeholder="Country / location..."
              value={locationFilter}
              onChange={(e) => resetToFirstPage(() => setLocationFilter(e.target.value))}
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
            <select
              value={availabilityFilter}
              onChange={(e) =>
                resetToFirstPage(() => setAvailabilityFilter(e.target.value))
              }
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            >
              <option value="">All Availability</option>
              <option value="open_verified">Verified Open</option>
              <option value="unverified">Unverified</option>
              <option value="closed_verified">Verified Closed</option>
            </select>
            <select
              value={experienceFilter}
              onChange={(e) =>
                resetToFirstPage(() => setExperienceFilter(e.target.value))
              }
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            >
              <option value="">All Experience Levels</option>
              <option value="entry">Entry / Junior</option>
              <option value="mid">Mid-level</option>
              <option value="senior">Senior</option>
              <option value="lead">Lead / Principal</option>
            </select>
            <select
              value={freshnessFilter}
              onChange={(e) => resetToFirstPage(() => setFreshnessFilter(e.target.value))}
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            >
              <option value="">All Freshness</option>
              <option value="fresh">Fresh</option>
              <option value="aging">Aging</option>
              <option value="stale">Stale</option>
            </select>
            <select
              value={postedWithinDays}
              onChange={(e) =>
                resetToFirstPage(() => setPostedWithinDays(e.target.value))
              }
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            >
              <option value="">Any Publication Date</option>
              <option value="1">Last 24 hours</option>
              <option value="7">Last 7 days</option>
              <option value="30">Last 30 days</option>
            </select>
            <select
              value={minMatchScore}
              onChange={(e) => resetToFirstPage(() => setMinMatchScore(e.target.value))}
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            >
              <option value="">Any AI Match Score</option>
              <option value="70">Match 70%+</option>
              <option value="50">Match 50%+</option>
              <option value="30">Match 30%+</option>
            </select>
            <label className="flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={hasCompensationOnly}
                onChange={(e) =>
                  resetToFirstPage(() => setHasCompensationOnly(e.target.checked))
                }
              />
              Has Compensation
            </label>
            <label className="flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={savedOnly}
                onChange={(e) =>
                  resetToFirstPage(() => setSavedOnly(e.target.checked))
                }
              />
              Saved Only ★
            </label>
            <button
              type="button"
              onClick={handleClearFilters}
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              Reset All
            </button>
          </div>
        )}
      </section>

      {/* Pagination Status Header */}
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
        <p data-testid="pagination-range">
          {totalJobs === 0
            ? "Showing 0 of 0 opportunities"
            : `Showing ${startIndex}–${endIndex} of ${totalJobs} opportunities`}
        </p>
        <p data-testid="pagination-page-indicator" className="font-medium text-slate-700">
          Page {page} of {totalPages}
        </p>
      </div>

      {/* Job Cards (Strict 5-Per-Page) */}
      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
          Loading opportunities...
        </div>
      ) : jobs.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
          <p className="text-sm font-medium text-slate-700">
            No opportunities match your current search or filters.
          </p>
          <button
            type="button"
            onClick={handleClearFilters}
            className="mt-3 rounded-lg border border-slate-300 px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Clear Filters
          </button>
        </div>
      ) : (
        <div className="space-y-3" data-testid="job-cards-list">
          {jobs.map((job) => {
            const match = matchesByJobId[job.id];
            const displayScore = match?.overall_score ?? job.match_score;
            const displayCategory = match?.match_category ?? job.match_category;
            const isInaccessible =
              job.country_eligibility_status === "excluded" ||
              job.application_availability === "closed_verified" ||
              !job.is_active;

            return (
              <article
                key={job.id}
                data-testid="job-card"
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-slate-300"
              >
                <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
                  <div className="min-w-0 flex-1 space-y-2">
                    {/* Top Row: Company + Source + Title */}
                    <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
                      <span className="font-semibold text-slate-900">{job.company_name}</span>
                      <span>•</span>
                      <span className="rounded bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                        {job.source_platform || job.source}
                      </span>
                      {job.work_mode && job.work_mode !== "unknown" && (
                        <span className="rounded bg-indigo-50 px-2 py-0.5 font-medium text-indigo-700">
                          {job.work_mode}
                        </span>
                      )}
                      {job.employment_type && job.employment_type !== "unknown" && (
                        <span className="rounded bg-slate-100 px-2 py-0.5 text-slate-700">
                          {job.employment_type.replace("_", " ")}
                        </span>
                      )}
                      {job.compensation_text && (
                        <span className="rounded bg-emerald-50 px-2 py-0.5 font-medium text-emerald-800">
                          {job.compensation_text}
                        </span>
                      )}
                    </div>

                    <h2 className="text-base font-bold text-slate-900">{job.title}</h2>

                    {/* Essential Metadata Badges */}
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span className="text-slate-600">
                        {job.location_raw || "Location unspecified"}
                      </span>
                      <span>•</span>
                      <span
                        className={`rounded-md border px-2 py-0.5 font-medium ${
                          ELIGIBILITY_BADGE[job.country_eligibility_status] ||
                          "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {ELIGIBILITY_LABELS[job.country_eligibility_status] ||
                          job.country_eligibility_status}
                      </span>
                      <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-slate-700">
                        {AVAILABILITY_LABELS[job.application_availability] ||
                          job.application_availability}
                      </span>
                      <span
                        className={`rounded-md border px-2 py-0.5 font-medium ${
                          FRESHNESS_BADGE[job.freshness_status] ||
                          "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {job.posted_at
                          ? `Published ${new Date(job.posted_at).toLocaleDateString()}`
                          : "Date unverified"}{" "}
                        ({job.freshness_status})
                      </span>
                      {displayScore !== undefined && displayScore !== null && (
                        <span
                          className={`rounded-md border px-2 py-0.5 font-semibold ${
                            MATCH_BADGE[displayCategory || ""] ||
                            "bg-slate-100 text-slate-800"
                          }`}
                        >
                          AI Match {displayScore.toFixed(1)}% •{" "}
                          {MATCH_LABELS[displayCategory || ""] || displayCategory}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Card Actions */}
                  <div className="flex shrink-0 flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => void handleToggleBookmark(job)}
                      aria-label={job.is_saved ? "Remove bookmark" : "Bookmark opportunity"}
                      className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium ${
                        job.is_saved
                          ? "border-amber-300 bg-amber-50 text-amber-900"
                          : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                      }`}
                    >
                      {job.is_saved ? "Saved ★" : "Save"}
                    </button>
                    {match ? (
                      <button
                        type="button"
                        onClick={() => void handleOpenMatchDetail(match)}
                        className="rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1.5 text-xs font-medium text-indigo-800 hover:bg-indigo-100"
                      >
                        Match Gap
                      </button>
                    ) : (
                      <button
                        type="button"
                        disabled={refreshingMatchId === job.id}
                        onClick={() => void handleRefreshSingleMatch(job.id)}
                        className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                      >
                        {refreshingMatchId === job.id ? "Scoring..." : "Score Match"}
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => setDetailJob(job)}
                      className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                    >
                      View Details
                    </button>
                    <button
                      type="button"
                      disabled={isInaccessible || preparingJobId === job.id}
                      title={
                        isInaccessible
                          ? "Unavailable: excludes Nigeria or verified closed"
                          : "Prepare tailored CV, cover letter & application tracker"
                      }
                      onClick={() => void handlePrepareApplication(job.id)}
                      className={
                        isInaccessible
                          ? "cursor-not-allowed rounded-lg border border-slate-200 bg-slate-100 px-2.5 py-1.5 text-xs font-medium text-slate-400"
                          : "rounded-lg bg-indigo-600 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                      }
                    >
                      {preparingJobId === job.id ? "Preparing..." : "Prepare Application"}
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Bottom Pagination Controls */}
      <nav
        aria-label="Job results pagination"
        className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm"
      >
        <p className="text-xs text-slate-600">
          {totalJobs === 0
            ? "Showing 0 of 0 opportunities"
            : `Showing ${startIndex}–${endIndex} of ${totalJobs} opportunities`}{" "}
          • <span className="font-semibold text-slate-800">Page {page} of {totalPages}</span>
        </p>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={loading || page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
          >
            Previous
          </button>
          <button
            type="button"
            disabled={loading || totalJobs === 0 || page >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            className="rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </nav>

      {/* Opportunity Detail Modal */}
      <OpportunityDetailModal
        job={detailJob}
        onClose={() => setDetailJob(null)}
        onToggleBookmark={(j) => void handleToggleBookmark(j)}
        onCheckLiveness={(id) => void handleCheckLiveness(id)}
        checkingLiveness={detailJob ? checkingId === detailJob.id : false}
      />

      {/* Match Detail Modal */}
      {selectedMatch && (
        <MatchDetailModal
          match={selectedMatch}
          skillsGaps={selectedSkillsGaps}
          onClose={() => setSelectedMatch(null)}
        />
      )}

      {/* User-Authorized Social / External Post Ingestion Modal */}
      {showIngestModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Ingest social or external opportunity"
        >
          <div className="w-full max-w-xl rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <h2 className="text-base font-bold text-slate-900">
                Ingest Authorized Social / Recruitment Post
              </h2>
              <button
                type="button"
                onClick={() => setShowIngestModal(false)}
                className="text-xs font-medium text-slate-500 hover:text-slate-800"
              >
                Close
              </button>
            </div>
            <form onSubmit={handleIngestSubmit} className="mt-4 space-y-3 text-xs">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="font-medium text-slate-700">Platform</label>
                  <select
                    value={ingestPlatform}
                    onChange={(e) => setIngestPlatform(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  >
                    <option value="linkedin_manual">LinkedIn (User-Authorized)</option>
                    <option value="x">X (Twitter)</option>
                    <option value="reddit">Reddit</option>
                    <option value="facebook">Facebook Public Page</option>
                  </select>
                </div>
                <div>
                  <label className="font-medium text-slate-700">Title Hint</label>
                  <input
                    type="text"
                    placeholder="e.g. AI Output Evaluator"
                    value={ingestTitle}
                    onChange={(e) => setIngestTitle(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  />
                </div>
                <div>
                  <label className="font-medium text-slate-700">Company / Org</label>
                  <input
                    type="text"
                    placeholder="e.g. Acme AI"
                    value={ingestCompany}
                    onChange={(e) => setIngestCompany(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  />
                </div>
                <div>
                  <label className="font-medium text-slate-700">Post Author</label>
                  <input
                    type="text"
                    placeholder="e.g. @recruiter"
                    value={ingestAuthor}
                    onChange={(e) => setIngestAuthor(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  />
                </div>
              </div>
              <div>
                <label className="font-medium text-slate-700">Original Post URL *</label>
                <input
                  type="url"
                  required
                  placeholder="https://www.linkedin.com/posts/..."
                  value={ingestPostUrl}
                  onChange={(e) => setIngestPostUrl(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                />
              </div>
              <div>
                <label className="font-medium text-slate-700">Direct Application URL (if distinct)</label>
                <input
                  type="url"
                  placeholder="https://jobs.example.com/apply"
                  value={ingestApplyUrl}
                  onChange={(e) => setIngestApplyUrl(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                />
              </div>
              <div>
                <label className="font-medium text-slate-700">Post Text *</label>
                <textarea
                  required
                  rows={5}
                  placeholder="Paste the recruitment announcement text here..."
                  value={ingestText}
                  onChange={(e) => setIngestText(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowIngestModal(false)}
                  className="rounded-lg border border-slate-300 px-4 py-2 font-medium text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={ingesting}
                  className="rounded-lg bg-slate-900 px-4 py-2 font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  {ingesting ? "Extracting..." : "Extract & Save"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
