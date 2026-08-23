"use client";

// The retrieval evidence: which documents were cited, and what kind.
//
// Provenance is shown as a badge on every citation. The corpus mixes
// published scheme references with runbooks authored for the project, and
// a reader needs to know which a claim rests on without opening anything.

import type { Citation } from "@/lib/types";

export default function RagPanel({ citations }: { citations: Citation[] }) {
  if (citations.length === 0) return null;

  return (
    <section className="rounded-lg border border-emerald-200 bg-white p-5">
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-emerald-700">
        Retrieved documentation
      </h2>

      <ul className="space-y-2">
        {citations.map((citation) => (
          <li
            key={citation.index}
            className="rounded-md border border-slate-200 bg-slate-50 p-3"
          >
            <div className="flex flex-wrap items-center gap-2">
              <span className="flex h-5 w-5 items-center justify-center rounded bg-emerald-600 text-xs font-semibold text-white">
                {citation.index}
              </span>
              <span className="text-sm font-medium text-slate-900">
                {citation.title}
              </span>
              <span
                className={
                  citation.provenance === "PUBLIC"
                    ? "rounded px-2 py-0.5 text-xs font-medium bg-emerald-100 text-emerald-800"
                    : "rounded px-2 py-0.5 text-xs font-medium bg-amber-100 text-amber-800"
                }
              >
                {citation.provenance === "PUBLIC" ? "published" : "authored"}
              </span>
            </div>

            <div className="mt-1 flex flex-wrap gap-3 text-xs text-slate-500">
              <span>{citation.source_name}</span>
              {citation.rail && (
                <span className="font-mono">
                  {citation.response_code
                    ? citation.rail + " / " + citation.response_code
                    : citation.rail}
                </span>
              )}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
