"use client";

// The SQL evidence: the generated query and what it returned.
//
// Rows render as a table rather than being narrated by a model. The data
// is already correct, so presenting it is a display problem, not a
// generation one -- narration would add a model call, latency, and a
// chance of the model misreading its own numbers.

import type { SqlDetail } from "@/lib/types";

export default function SqlPanel({ sql }: { sql: SqlDetail | null }) {
  if (!sql) return null;

  return (
    <section className="rounded-lg border border-blue-200 bg-white p-5">
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-blue-700">
        Text-to-SQL
      </h2>

      {sql.error && (
        <p className="mb-3 rounded-md bg-red-50 p-3 font-mono text-xs text-red-800">
          {sql.error}
        </p>
      )}

      {sql.query && (
        <details className="mb-4" open>
          <summary className="cursor-pointer text-xs font-medium text-slate-600 hover:text-slate-900">
            Generated query
          </summary>
          <pre className="mt-2 overflow-x-auto rounded-md bg-slate-900 p-3 font-mono text-xs leading-relaxed text-slate-100">
            {sql.query}
          </pre>
        </details>
      )}

      {sql.rows.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-slate-300">
                {sql.columns.map((column) => (
                  <th
                    key={column}
                    className="px-3 py-2 text-left font-medium text-slate-600"
                  >
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {sql.rows.map((row, rowIndex) => (
                <tr
                  key={rowIndex}
                  className="border-b border-slate-100 last:border-0"
                >
                  {row.map((cell, cellIndex) => (
                    <td
                      key={cellIndex}
                      className={`px-3 py-2 text-slate-800 ${
                        typeof cell === "number" ? "text-right font-mono" : ""
                      }`}
                    >
                      {cell === null ? "—" : String(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-xs text-slate-500">
            {sql.row_count} row{sql.row_count === 1 ? "" : "s"}
          </p>
        </div>
      )}
    </section>
  );
}
