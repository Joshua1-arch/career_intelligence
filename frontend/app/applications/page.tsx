import { Suspense } from "react";
import { ApplicationsWorkspace } from "@/components/ApplicationsWorkspace";

export default function ApplicationsPage() {
  return (
    <main className="min-h-screen bg-slate-50">
      <Suspense
        fallback={
          <div className="mx-auto max-w-7xl px-4 py-10 text-sm text-slate-600">
            Loading Applications &amp; Tailoring workspace...
          </div>
        }
      >
        <ApplicationsWorkspace />
      </Suspense>
    </main>
  );
}
