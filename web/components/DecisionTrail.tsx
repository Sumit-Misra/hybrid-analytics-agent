"use client";

// The decision trail: the centrepiece of the UI.
//
// Renders stages as they arrive rather than against a predicted plan. A
// hardcoded sequence would be wrong for the hybrid path, where a query
// repair or a reroute is not knowable until it happens -- and that
// unpredictability is exactly what the demo is meant to show.
//
// Timings are shown as per-stage deltas. The backend sends elapsed time
// from the start of the run, so displaying it raw would make a late stage
// look slow when it was merely late.

import type { StageEvent } from "@/lib/types";
import { NODE_LABELS } from "@/lib/types";

interface Props {
  stages: StageEvent[];
  isRunning: boolean;
}

function isRecoveryNode(node: string): boolean {
  // startsWith, not equality: the graph emits recover_to_rag and
  // recover_to_sql, so an exact match on "recover" never fired and the
  // most important stage in the trail rendered as an ordinary one.
  return node.startsWith("recover") || node.startsWith("regenerate");
}

function stageDuration(stages: StageEvent[], index: number): number {
  const current = stages[index].elapsed_ms;
  const previous = index > 0 ? stages[index - 1].elapsed_ms : 0;
  return current - previous;
}

export default function DecisionTrail({ stages, isRunning }: Props) {
  if (stages.length === 0 && !isRunning) return null;

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-5">
      <h2 className="mb-4 text-sm font-semibold uppercase tracking-wide text-slate-500">
        Decision trail
      </h2>

      <ol className="space-y-2">
        {stages.map((stage, index) => {
          const recovery = isRecoveryNode(stage.node);
          return (
            <li
              key={`${stage.index}-${stage.node}`}
              className={`flex gap-3 rounded-md border p-3 ${
                recovery
                  ? "border-amber-300 bg-amber-50"
                  : "border-slate-200 bg-slate-50"
              }`}
            >
              <span
                className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${
                  recovery
                    ? "bg-amber-500 text-white"
                    : "bg-slate-700 text-white"
                }`}
              >
                {recovery ? "!" : stage.index}
              </span>

              <div className="min-w-0 flex-1">
                <div className="flex items-baseline justify-between gap-3">
                  <span className="font-medium text-slate-900">
                    {NODE_LABELS[stage.node] ?? stage.node}
                    {recovery && (
                      <span className="ml-2 text-xs font-normal text-amber-700">
                        recovery
                      </span>
                    )}
                  </span>
                  <span className="shrink-0 font-mono text-xs text-slate-500">
                    {(stageDuration(stages, index) / 1000).toFixed(1)}s
                  </span>
                </div>
                <p className="mt-1 break-words text-sm text-slate-600">
                  {stage.detail}
                </p>
              </div>
            </li>
          );
        })}

        {isRunning && (
          <li className="flex gap-3 rounded-md border border-dashed border-slate-300 p-3">
            <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-slate-200">
              <span className="h-2 w-2 animate-pulse rounded-full bg-slate-500" />
            </span>
            <span className="self-center text-sm text-slate-400">
              working...
            </span>
          </li>
        )}
      </ol>
    </section>
  );
}
