"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export function AppNav() {
  const pathname = usePathname();
  const isProfile = pathname?.startsWith("/profile");
  const isApplications = pathname?.startsWith("/applications");

  return (
    <nav className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6 lg:px-8">
        <div className="flex items-center gap-3">
          <span className="text-sm font-bold tracking-tight text-slate-900">
            Career Intelligence
          </span>
          <span className="rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700">
            Phase 4
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/"
            className={`rounded-lg px-3 py-1.5 text-sm font-medium ${
              !isProfile && !isApplications
                ? "bg-slate-900 text-white"
                : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            Opportunities & Matching
          </Link>
          <Link
            href="/profile"
            className={`rounded-lg px-3 py-1.5 text-sm font-medium ${
              isProfile
                ? "bg-slate-900 text-white"
                : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            Career Profile & Verification
          </Link>
          <Link
            href="/applications"
            className={`rounded-lg px-3 py-1.5 text-sm font-medium ${
              isApplications
                ? "bg-slate-900 text-white"
                : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            Applications & Tailoring
          </Link>
        </div>
      </div>
    </nav>
  );
}
