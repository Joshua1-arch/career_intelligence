"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  checkJobLiveness,
  fetchJobs,
  fetchJobSkillsGap,
  fetchJobStats,
  fetchMatchResults,
  fetchMatchSummary,
  fetchSourceBoards,
  matchSingleJob,
  reviewMatch,
  runDiscovery,
  runMatchingBatch,
  toggleSourceBoard,
  upsertSourceBoard,
} from "@/lib/api";
import { MatchDetailModal } from "@/components/MatchDetailModal";
import type {
  DiscoveryRunSummary,
  JobOpportunity,
  JobStats,
  SourceBoard,
} from "@/types/job";
import type {
  MatchResult,
  MatchRunSummary,
  MatchSummary,
  SkillsGapItem,
} from "@/types/matching";

const ELIGIBILITY_BADGE: Record<string, string> = {
  explicitly_eligible: "bg-emerald-100 text-emerald-800 border-emerald-200",
  source_claimed_global: "bg-sky-100 text-sky-800 border-sky-200",
  needs_verification: "bg-amber-100 text-amber-800 border-amber-200",
  excluded: "bg-rose-100 text-rose-800 border-rose-200",
};

const ELIGIBILITY_LABELS: Record<string, string> = {
  explicitly_eligible: "Explicitly accepts applicants from Nigeria",
  source_claimed_global: "Source claims worldwide eligibility",
  needs_verification: "Country eligibility requires verification",
  excluded: "Explicitly excludes Nigeria",
};

const AVAILABILITY_LABELS: Record<string, string> = {
  unverified: "App availability: unverified",
  open_verified: "App availability: verified open",
  closed_verified: "App availability: verified closed",
  check_inconclusive: "App availability: check inconclusive",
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
  other: "Other",
};

export function OpportunityDashboard() {
  const [jobs, setJobs] = useState<JobOpportunity[]>([]);
  const [stats, setStats] = useState<JobStats | null>(null);
  const [boards, setBoards] = useState<SourceBoard[]>([]);
  const [matchSummary, setMatchSummary] = useState<MatchSummary | null>(null);
  const [matchesByJobId, setMatchesByJobId] = useState<Record<string, MatchResult>>({});

  const [loading, setLoading] = useState<boolean>(true);
  const [discovering, setDiscovering] = useState<boolean>(false);
  const [matching, setMatching] = useState<boolean>(false);
  const [checkingId, setCheckingId] = useState<string | null>(null);
  const [refreshingMatchId, setRefreshingMatchId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lastRun, setLastRun] = useState<DiscoveryRunSummary | null>(null);
  const [lastMatchRun, setLastMatchRun] = useState<MatchRunSummary | null>(null);
  const [showBoards, setShowBoards] = useState<boolean>(false);

  // Selected match detail modal
  const [selectedMatch, setSelectedMatch] = useState<MatchResult | null>(null);
  const [selectedSkillsGaps, setSelectedSkillsGaps] = useState<SkillsGapItem[]>([]);

  // Discovery + Matching Filters
  const [query, setQuery] = useState("");
  const [source, setSource] = useState("");
  const [category, setCategory] = useState("");
  const [countryStatus, setCountryStatus] = useState("");
  const [freshness, setFreshness] = useState("");
  const [skill, setSkill] = useState("");
  const [matchCategory, setMatchCategory] = useState("");
  const [reviewStatusFilter, setReviewStatusFilter] = useState("");
  const [sortBy, setSortBy] = useState<"highest_score" | "most_recent">("highest_score");

  // New board form
  const [newProvider, setNewProvider] = useState<"greenhouse" | "ashby" | "lever">("greenhouse");
  const [newToken, setNewToken] = useState("");
  const [newCompany, setNewCompany] = useState("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [jobsData, statsData, boardsData, matchList, summaryData] = await Promise.all([
        fetchJobs({
          q: query,
          source,
          category,
          country_eligibility_status: countryStatus,
          freshness_status: freshness,
          skill,
          limit: 100,
        }),
        fetchJobStats(),
        fetchSourceBoards(),
        fetchMatchResults({ sort_by: "highest_score", limit: 200 }),
        fetchMatchSummary(),
      ]);
      const matchMap: Record<string, MatchResult> = {};
      matchList.forEach((m) => {
        matchMap[m.job_id] = m;
      });
      setJobs(jobsData);
      setStats(statsData);
      setBoards(boardsData);
      setMatchesByJobId(matchMap);
      setMatchSummary(summaryData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard data");
    } finally {
      setLoading(false);
    }
  }, [query, source, category, countryStatus, freshness, skill]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const displayedJobs = useMemo(() => {
    const filtered = jobs.filter((job) => {
      const match = matchesByJobId[job.id];
      if (matchCategory) {
        if (!match || match.match_category !== matchCategory) return false;
      }
      if (reviewStatusFilter) {
        const status = match?.review_status || "unreviewed";
        if (status !== reviewStatusFilter) return false;
      }
      return true;
    });

    if (sortBy === "highest_score") {
      return [...filtered].sort((a, b) => {
        const scoreA = matchesByJobId[a.id]?.overall_score ?? -1;
        const scoreB = matchesByJobId[b.id]?.overall_score ?? -1;
        if (scoreB !== scoreA) return scoreB - scoreA;
        return new Date(b.discovered_at).getTime() - new Date(a.discovered_at).getTime();
      });
    }
    return filtered;
  }, [jobs, matchesByJobId, matchCategory, reviewStatusFilter, sortBy]);

  async function handleRunDiscovery() {
    setDiscovering(true);
    setError(null);
    try {
      const summary = await runDiscovery(
        ["remotive", "remoteok", "greenhouse", "ashby", "lever"],
        20
      );
      setLastRun(summary);
      await loadAll();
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
      const summary = await runMatchingBatch({
        limit: 50,
        only_unmatched: false,
        force_refresh: false,
      });
      setLastMatchRun(summary);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Matching run failed");
    } finally {
      setMatching(false);
    }
  }

  async function handleRefreshSingleMatch(jobId: string) {
    setRefreshingMatchId(jobId);
    setError(null);
    try {
      const updated = await matchSingleJob(jobId, true);
      setMatchesByJobId((prev) => ({ ...prev, [jobId]: updated }));
      const summaryData = await fetchMatchSummary();
      setMatchSummary(summaryData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Single-job match refresh failed");
    } finally {
      setRefreshingMatchId(null);
    }
  }

  async function handleReviewMatch(
    jobId: string,
    nextStatus: "unreviewed" | "interesting" | "dismissed"
  ) {
    setError(null);
    try {
      const updated = await reviewMatch(jobId, nextStatus);
      setMatchesByJobId((prev) => ({ ...prev, [jobId]: updated }));
      const summaryData = await fetchMatchSummary();
      setMatchSummary(summaryData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update match review status");
    }
  }

  async function handleOpenMatchDetail(match: MatchResult) {
    setSelectedMatch(match);
    setSelectedSkillsGaps(match.skills_gaps || []);
    try {
      const gaps = await fetchJobSkillsGap(match.job_id);
      setSelectedSkillsGaps(gaps);
    } catch {
      // Keep inline match.skills_gaps if standalone fetch fails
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
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add board");
    }
  }

  async function handleToggleBoard(board: SourceBoard) {
    try {
      await toggleSourceBoard(board.id, !board.enabled);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update board");
    }
  }

  async function handleCheckLiveness(jobId: string) {
    setCheckingId(jobId);
    try {
      const updated = await checkJobLiveness(jobId);
      setJobs((prev) => prev.map((j) => (j.id === jobId ? updated : j)));
      const statsData = await fetchJobStats();
      setStats(statsData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Liveness check failed");
    } finally {
      setCheckingId(null);
    }
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <header className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Career Intelligence — Opportunity Discovery & Matching
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Multi-source discovery with separated country eligibility, freshness tracking, and transparent profile-based suitability scoring.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setShowBoards((v) => !v)}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            {showBoards ? "Hide ATS Boards" : `ATS Boards (${boards.length})`}
          </button>
          <button
            type="button"
            disabled={matching}
            onClick={() => void handleRunMatching()}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {matching ? "Matching..." : "Run Matching"}
          </button>
          <button
            type="button"
            disabled={discovering}
            onClick={() => void handleRunDiscovery()}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {discovering ? "Discovering..." : "Run Discovery"}
          </button>
        </div>
      </header>

      {error && (
        <div className="mb-6 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {lastRun && (
        <div className="mb-4 rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm text-slate-700 shadow-xs">
          <span className="font-semibold">Last discovery run:</span> fetched {lastRun.total_fetched}, stored{" "}
          <span className="font-semibold text-emerald-700">{lastRun.new_stored}</span> new, skipped{" "}
          {lastRun.exact_duplicates} exact duplicates, flagged {lastRun.near_duplicates_flagged} near-duplicates.
          {lastRun.errors.length > 0 && (
            <span className="ml-2 text-amber-700">({lastRun.errors.length} warnings)</span>
          )}
        </div>
      )}

      {lastMatchRun && (
        <div className="mb-6 rounded-lg border border-indigo-200 bg-indigo-50 px-4 py-3 text-sm text-indigo-900 shadow-xs">
          <span className="font-semibold">Last matching run (profile v{lastMatchRun.profile_version}):</span>{" "}
          evaluated {lastMatchRun.total_evaluated} opportunities ({lastMatchRun.ai_analyzed} AI analyzed,{" "}
          {lastMatchRun.deterministic_only} deterministic, {lastMatchRun.cache_hits} cache hits, est. cost $
          {lastMatchRun.estimated_cost_usd.toFixed(6)}).
        </div>
      )}

      {/* Summary Stats — Explicitly separating discovery, non-expiration, app liveness, eligibility, and match fit */}
      <section className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-6">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="text-xs font-medium uppercase text-slate-500">Retrieved from Sources</div>
          <div className="mt-1 text-2xl font-bold text-slate-900">{stats?.total_jobs ?? 0}</div>
          <div className="mt-0.5 text-[11px] text-slate-500">Stored from live ATS/job feeds</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="text-xs font-medium uppercase text-slate-500">Feed Non-Expired</div>
          <div className="mt-1 text-2xl font-bold text-slate-800">{stats?.active_jobs ?? 0}</div>
          <div className="mt-0.5 text-[11px] text-slate-500">
            Not expired per feed info; does not prove open app
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="text-xs font-medium uppercase text-slate-500">Verified Open Apps</div>
          <div className="mt-1 text-2xl font-bold text-emerald-700">
            {stats?.by_application_availability?.open_verified ?? 0}
          </div>
          <div className="mt-0.5 text-[11px] text-amber-700">
            Unverified: {stats?.by_application_availability?.unverified ?? 0} • Closed:{" "}
            {stats?.by_application_availability?.closed_verified ?? 0}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="text-xs font-medium uppercase text-slate-500">AI Eval & Training</div>
          <div className="mt-1 text-2xl font-bold text-indigo-700">
            {stats?.by_category?.ai_evaluation_training ?? 0}
          </div>
          <div className="mt-0.5 text-[11px] text-slate-500">Categorized AI evaluation listings</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="text-xs font-medium uppercase text-slate-500">Nigerian Eligibility</div>
          <div className="mt-1 text-2xl font-bold text-emerald-700">
            {stats?.by_country_eligibility?.explicitly_eligible ?? 0}
          </div>
          <div className="mt-0.5 text-[11px] text-sky-700">
            Source-claimed global (unverified):{" "}
            {stats?.by_country_eligibility?.source_claimed_global ?? 0}
          </div>
        </div>
        <div className="rounded-xl border border-indigo-200 bg-white p-4 shadow-xs">
          <div className="text-xs font-medium uppercase text-indigo-600">Matched & Scored</div>
          <div className="mt-1 text-2xl font-bold text-indigo-700">
            {matchSummary?.total_matched ?? 0}
          </div>
          <div className="mt-0.5 text-[11px] text-slate-600">
            Avg: {matchSummary?.average_score?.toFixed(1) ?? "0.0"} • Interesting:{" "}
            {matchSummary?.by_review_status?.interesting ?? 0}
          </div>
        </div>
      </section>

      {/* Configurable ATS Boards Drawer */}
      {showBoards && (
        <section className="mb-6 rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-base font-semibold text-slate-900">
            Configurable ATS Company Boards (Greenhouse / Ashby / Lever)
          </h2>
          <form onSubmit={(e) => void handleAddBoard(e)} className="mt-4 flex flex-wrap gap-2">
            <select
              value={newProvider}
              onChange={(e) => setNewProvider(e.target.value as "greenhouse" | "ashby" | "lever")}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            >
              <option value="greenhouse">Greenhouse</option>
              <option value="ashby">Ashby</option>
              <option value="lever">Lever</option>
            </select>
            <input
              type="text"
              placeholder="Board token (e.g. mercor)"
              value={newToken}
              onChange={(e) => setNewToken(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
            <input
              type="text"
              placeholder="Company name"
              value={newCompany}
              onChange={(e) => setNewCompany(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
            <button
              type="submit"
              className="rounded-lg bg-indigo-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-indigo-700"
            >
              Add / Update Board
            </button>
          </form>

          <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {boards.map((board) => (
              <div
                key={board.id}
                className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-sm"
              >
                <div>
                  <div className="font-medium text-slate-900">{board.company_name}</div>
                  <div className="text-xs text-slate-500">
                    {board.provider}:{board.board_token}
                  </div>
                  {board.source_url && (
                    <a
                      href={board.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-xs text-indigo-600 hover:underline"
                    >
                      {board.source_url}
                    </a>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => void handleToggleBoard(board)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium ${
                    board.enabled
                      ? "bg-emerald-100 text-emerald-800"
                      : "bg-slate-100 text-slate-600"
                  }`}
                >
                  {board.enabled ? "Enabled" : "Disabled"}
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Search & Filters */}
      <section className="mb-6 grid gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs sm:grid-cols-2 lg:grid-cols-4">
        <input
          type="search"
          placeholder="Search title, company, or JD..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          value={source}
          onChange={(e) => setSource(e.target.value)}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">All sources</option>
          <option value="remotive">Remotive</option>
          <option value="remoteok">RemoteOK</option>
          <option value="greenhouse">Greenhouse</option>
          <option value="ashby">Ashby</option>
          <option value="lever">Lever</option>
        </select>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">All categories</option>
          <option value="ai_evaluation_training">AI Evaluation & Training</option>
          <option value="medical_life_sciences">Medical & Life Sciences</option>
          <option value="research_and_data">Research & Data</option>
          <option value="software_and_web">Software & Web</option>
          <option value="other">Other</option>
        </select>
        <select
          value={countryStatus}
          onChange={(e) => setCountryStatus(e.target.value)}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">All eligibility statuses</option>
          <option value="explicitly_eligible">Explicitly Eligible</option>
          <option value="source_claimed_global">Source-Claimed Global</option>
          <option value="needs_verification">Needs Verification</option>
          <option value="excluded">Excluded</option>
        </select>
        <select
          value={freshness}
          onChange={(e) => setFreshness(e.target.value)}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">All freshness</option>
          <option value="fresh">Fresh</option>
          <option value="aging">Aging</option>
          <option value="stale">Stale</option>
          <option value="expired">Expired</option>
        </select>
        <input
          type="text"
          placeholder="Skill (e.g. Python)"
          value={skill}
          onChange={(e) => setSkill(e.target.value)}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <select
          value={matchCategory}
          onChange={(e) => setMatchCategory(e.target.value)}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">All match bands</option>
          <option value="excellent_match">Excellent Match (85+)</option>
          <option value="strong_match">Strong Match (70–84)</option>
          <option value="moderate_match">Moderate Match (55–69)</option>
          <option value="weak_match">Weak Match (40–54)</option>
          <option value="poor_match">Poor Match (&lt;40)</option>
        </select>
        <div className="flex gap-2">
          <select
            value={reviewStatusFilter}
            onChange={(e) => setReviewStatusFilter(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          >
            <option value="">All review states</option>
            <option value="unreviewed">Unreviewed</option>
            <option value="interesting">Interesting</option>
            <option value="dismissed">Dismissed</option>
          </select>
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as "highest_score" | "most_recent")}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          >
            <option value="highest_score">Sort: Highest Score</option>
            <option value="most_recent">Sort: Most Recent</option>
          </select>
        </div>
      </section>

      {/* Opportunity List */}
      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          Loading opportunities...
        </div>
      ) : displayedJobs.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          No opportunities matched your filters. Try adjusting filters, running discovery, or running matching.
        </div>
      ) : (
        <div className="space-y-3">
          {displayedJobs.map((job) => {
            const match = matchesByJobId[job.id];
            const isClosedOrExpired =
              !job.is_active || job.application_availability === "closed_verified";
            const isInaccessible =
              job.country_eligibility_status === "excluded" || isClosedOrExpired;
            const isVerifiedActionable =
              job.country_eligibility_status === "explicitly_eligible" &&
              job.is_active &&
              job.application_availability === "open_verified";
            return (
              <article
                key={job.id}
                className={`rounded-xl border p-5 shadow-xs transition ${
                  isInaccessible
                    ? "border-slate-200 bg-slate-50/70"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-semibold text-slate-900">{job.title}</h3>
                      {match ? (
                        <span
                          className={`rounded-md border px-2.5 py-0.5 text-xs font-bold ${
                            MATCH_BADGE[match.match_category] || "bg-slate-100 text-slate-700"
                          }`}
                        >
                          Match {match.overall_score.toFixed(1)} •{" "}
                          {MATCH_LABELS[match.match_category] || match.match_category}
                        </span>
                      ) : (
                        <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs text-slate-500">
                          Not matched yet
                        </span>
                      )}
                      {match && (
                        <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                          {match.analysis_mode} • conf: {match.confidence}
                        </span>
                      )}
                      <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
                        {job.source}
                      </span>
                      <span className="rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700">
                        {CATEGORY_LABELS[job.category] || job.category}
                      </span>
                      <span
                        className={`rounded-md border px-2 py-0.5 text-xs font-medium ${
                          FRESHNESS_BADGE[job.freshness_status] || "bg-slate-100 text-slate-700"
                        }`}
                      >
                        Feed: {job.freshness_status}
                      </span>
                      <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-700">
                        {AVAILABILITY_LABELS[job.application_availability] ||
                          job.application_availability}
                      </span>
                      {job.possible_duplicate_of_id && (
                        <span className="rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800">
                          Near-dup ({job.duplicate_reason},{" "}
                          {Math.round((job.duplicate_similarity || 0) * 100)}%)
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-sm text-slate-600">
                      <span className="font-medium text-slate-800">{job.company_name}</span>
                      {job.location_raw ? ` • ${job.location_raw}` : ""}
                    </p>
                  </div>

                  <div className="flex shrink-0 flex-wrap items-center gap-2">
                    {match ? (
                      <>
                        <button
                          type="button"
                          onClick={() => void handleOpenMatchDetail(match)}
                          className="rounded-md bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-700"
                        >
                          Analysis & Gap
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            void handleReviewMatch(
                              job.id,
                              match.review_status === "interesting"
                                ? "unreviewed"
                                : "interesting"
                            )
                          }
                          className={`rounded-md border px-2.5 py-1 text-xs font-medium ${
                            match.review_status === "interesting"
                              ? "border-emerald-300 bg-emerald-100 text-emerald-900"
                              : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                          }`}
                        >
                          {match.review_status === "interesting" ? "Interesting ✓" : "Interesting"}
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            void handleReviewMatch(
                              job.id,
                              match.review_status === "dismissed" ? "unreviewed" : "dismissed"
                            )
                          }
                          className={`rounded-md border px-2.5 py-1 text-xs font-medium ${
                            match.review_status === "dismissed"
                              ? "border-rose-300 bg-rose-100 text-rose-900"
                              : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                          }`}
                        >
                          {match.review_status === "dismissed" ? "Dismissed" : "Dismiss"}
                        </button>
                      </>
                    ) : null}
                    <button
                      type="button"
                      disabled={refreshingMatchId === job.id}
                      onClick={() => void handleRefreshSingleMatch(job.id)}
                      className="rounded-md border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                    >
                      {refreshingMatchId === job.id
                        ? "Scoring..."
                        : match
                        ? "Refresh Match"
                        : "Score Match"}
                    </button>
                    <button
                      type="button"
                      disabled={checkingId === job.id}
                      onClick={() => void handleCheckLiveness(job.id)}
                      className="rounded-md border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                    >
                      {checkingId === job.id ? "Checking..." : "Check Liveness"}
                    </button>
                    {isInaccessible ? (
                      <span
                        aria-disabled="true"
                        title={
                          isClosedOrExpired
                            ? "Closed or expired listings cannot be prepared."
                            : "Listings that exclude Nigeria cannot be prepared."
                        }
                        className="cursor-not-allowed rounded-md border border-slate-200 bg-slate-100 px-3 py-1 text-xs font-medium text-slate-400"
                      >
                        Prepare Application
                      </span>
                    ) : (
                      <Link
                        href={`/applications?jobId=${job.id}`}
                        className="rounded-md border border-indigo-300 bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-800 hover:bg-indigo-100"
                      >
                        Prepare Application
                      </Link>
                    )}
                    <a
                      href={job.listing_url}
                      target="_blank"
                      rel="noreferrer"
                      className={
                        isInaccessible
                          ? "rounded-md border border-slate-300 bg-slate-100 px-3 py-1 text-xs font-medium text-slate-600 hover:bg-slate-200"
                          : "rounded-md bg-slate-900 px-3 py-1 text-xs font-medium text-white hover:bg-slate-800"
                      }
                    >
                      {isInaccessible ? "View Reference Listing" : "Open Listing"}
                    </a>
                  </div>
                </div>

                {/* Explicit Actionability Banner */}
                <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
                  {isInaccessible ? (
                    <span className="rounded bg-rose-100 px-2 py-0.5 font-semibold text-rose-800">
                      {isClosedOrExpired
                        ? "Not Actionable: Application Closed / Expired"
                        : "Not Actionable: Excludes Nigeria"}
                    </span>
                  ) : isVerifiedActionable ? (
                    <span className="rounded bg-emerald-100 px-2 py-0.5 font-semibold text-emerald-800">
                      Actionable: Nigeria Eligible &amp; App Verified Open
                    </span>
                  ) : (
                    <span className="rounded bg-amber-50 px-2 py-0.5 font-medium text-amber-800 border border-amber-200">
                      Pending Verification: Confirm eligibility and open application page before applying
                    </span>
                  )}
                </div>

                {/* Match Summary Preview */}
                {match && (
                  <div className="mt-3 rounded-lg border border-indigo-100 bg-indigo-50/40 px-3 py-2 text-xs text-slate-700">
                    <p>{match.explanation}</p>
                    {(match.strengths.length > 0 || match.missing_required_skills.length > 0) && (
                      <div className="mt-1.5 flex flex-wrap gap-3">
                        {match.strengths.length > 0 && (
                          <span className="text-emerald-800">
                            <strong>Strengths:</strong> {match.strengths.slice(0, 3).join("; ")}
                          </span>
                        )}
                        {match.missing_required_skills.length > 0 && (
                          <span className="text-rose-800">
                            <strong>Missing required:</strong>{" "}
                            {match.missing_required_skills.slice(0, 4).join(", ")}
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                )}

                {/* Separated Eligibility & Work Auth Detail */}
                <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
                  <span
                    className={`rounded-md border px-2 py-0.5 font-medium ${
                      ELIGIBILITY_BADGE[job.country_eligibility_status] ||
                      "bg-slate-100 text-slate-700"
                    }`}
                  >
                    {ELIGIBILITY_LABELS[job.country_eligibility_status] ||
                      job.country_eligibility_status}
                  </span>
                  <span className="rounded-md bg-slate-100 px-2 py-0.5 text-slate-700">
                    Source Claim: {job.source_claimed_eligibility}
                  </span>
                  <span className="rounded-md bg-slate-100 px-2 py-0.5 text-slate-700">
                    Work Auth: {job.work_authorization_status}
                  </span>
                </div>
                {job.eligibility_evidence && (
                  <p className="mt-1.5 text-xs text-slate-500">{job.eligibility_evidence}</p>
                )}

                {/* Normalized Skills */}
                {job.normalized_skills.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {job.normalized_skills.map((sk) => (
                      <button
                        key={sk}
                        type="button"
                        onClick={() => setSkill(sk)}
                        className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs text-slate-700 hover:bg-slate-100"
                      >
                        {sk}
                      </button>
                    ))}
                  </div>
                )}

                {/* Source Attribution */}
                {job.attribution_required && job.attribution_text && (
                  <p className="mt-3 border-t border-slate-100 pt-2 text-xs text-slate-500">
                    Attribution: {job.attribution_text}
                  </p>
                )}
              </article>
            );
          })}
        </div>
      )}

      <MatchDetailModal
        match={selectedMatch}
        skillsGaps={selectedSkillsGaps}
        onClose={() => {
          setSelectedMatch(null);
          setSelectedSkillsGaps([]);
        }}
      />
    </div>
  );
}
