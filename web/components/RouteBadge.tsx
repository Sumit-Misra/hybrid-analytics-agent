"use client";

// The route, shown prominently. It is the single most informative thing
// the system produces and was previously invisible.

import type { Route } from "@/lib/types";

const STYLES: Record<string, string> = {
  SQL: "bg-blue-100 text-blue-800 border-blue-300",
  RAG: "bg-emerald-100 text-emerald-800 border-emerald-300",
  HYBRID: "bg-violet-100 text-violet-800 border-violet-300",
  UNSUPPORTED: "bg-slate-100 text-slate-600 border-slate-300",
};

const DESCRIPTIONS: Record<string, string> = {
  SQL: "Answered from transaction data",
  RAG: "Answered from documentation",
  HYBRID: "Both paths, reconciled",
  UNSUPPORTED: "Outside the system's subject matter",
};

export default function RouteBadge({
  route,
  reasoning,
}: {
  route: Route;
  reasoning?: string;
}) {
  if (!route) return null;

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-5">
      <div className="flex flex-wrap items-center gap-3">
        <span
          className={`rounded-md border px-3 py-1 text-sm font-semibold ${
            STYLES[route] ?? STYLES.UNSUPPORTED
          }`}
        >
          {route}
        </span>
        <span className="text-sm text-slate-600">
          {DESCRIPTIONS[route] ?? ""}
        </span>
      </div>
      {reasoning && (
        <p className="mt-3 text-sm italic text-slate-500">{reasoning}</p>
      )}
    </div>
  );
}
