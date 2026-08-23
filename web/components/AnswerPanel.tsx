"use client";

// The answer, with its caveats and cost.
//
// A SQL-route answer is a table dump from the backend, which reads badly
// as prose. The structured rows are rendered by SqlPanel instead, so this
// panel shows a short summary line for that route and the composed text
// for every other one.

import type { AskResponse } from "@/lib/types";

function isTableDump(answer: string): boolean {
  return answer.includes(" | ") && answer.split("\n").length > 1;
}

export default function AnswerPanel({ result }: { result: AskResponse }) {
  const dump = result.route === "SQL" && isTableDump(result.answer);

  return (
    <section className="rounded-lg border-2 border-slate-300 bg-white p-5">
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500">
        Answer
      </h2>

      {dump ? (
        <p className="text-slate-800">
          {result.sql?.row_count ?? 0} row
          {result.sql?.row_count === 1 ? "" : "s"} returned from the
          transactions table. See the query and results above.
        </p>
      ) : (
        <p className="whitespace-pre-wrap text-slate-800">{result.answer}</p>
      )}

      {result.caveats.length > 0 && (
        <ul className="mt-4 space-y-1 border-t border-slate-200 pt-3">
          {result.caveats.map((caveat, index) => (
            <li key={index} className="text-xs text-amber-800">
              {caveat}
            </li>
          ))}
        </ul>
      )}

      <p className="mt-4 font-mono text-xs text-slate-400">
        {(result.elapsed_ms / 1000).toFixed(1)}s
        {result.recovery_count > 0 && ` · ${result.recovery_count} reroute`}
        {result.sql_regenerations > 0 &&
          ` · ${result.sql_regenerations} query repair`}
      </p>
    </section>
  );
}
