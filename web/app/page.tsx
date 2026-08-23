"use client";

import { useRef, useState } from "react";

import AnswerPanel from "@/components/AnswerPanel";
import DecisionTrail from "@/components/DecisionTrail";
import QuestionInput from "@/components/QuestionInput";
import RagPanel from "@/components/RagPanel";
import RouteBadge from "@/components/RouteBadge";
import SqlPanel from "@/components/SqlPanel";
import { askStream } from "@/lib/api";
import type { AskResponse, StageEvent } from "@/lib/types";

export default function Home() {
  const [question, setQuestion] = useState("");
  const [stages, setStages] = useState<StageEvent[]>([]);
  const [result, setResult] = useState<AskResponse | null>(null);
  const [error, setError] = useState("");
  const [isRunning, setIsRunning] = useState(false);

  // A ref rather than state: the controller must survive re-renders, but
  // nothing visual depends on it, so changing it should not trigger one.
  const abortRef = useRef<AbortController | null>(null);

  async function run() {
    // Cancel any run still in flight. Without this, two streams write to
    // the same state and the trail interleaves.
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setStages([]);
    setResult(null);
    setError("");
    setIsRunning(true);

    try {
      await askStream(
        question,
        {
          // Functional update: several events can land between renders,
          // and the direct form would use a stale snapshot and drop them.
          onStage: (stage) => setStages((current) => [...current, stage]),
          onDone: (response) => setResult(response),
          onError: (event) => setError(event.error),
        },
        controller.signal,
      );
    } catch (caught) {
      if ((caught as Error).name !== "AbortError") {
        setError((caught as Error).message);
      }
    } finally {
      setIsRunning(false);
    }
  }

  // The classifier's reasoning arrives on the first stage event, before
  // the final response exists.
  const classifyStage = stages.find((s) => s.node === "classify");
  const reasoning = classifyStage?.data?.reasoning as string | undefined;
  const route = result?.route ?? classifyStage?.route ?? "";

  return (
    <main className="mx-auto max-w-4xl space-y-4 p-8">
      <header>
        <h1 className="text-2xl font-semibold text-slate-900">
          Hybrid Analytics Agent
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          A LangGraph router answering payments questions from transaction
          data, scheme documentation, or both.
        </p>
      </header>

      <QuestionInput
        value={question}
        onChange={setQuestion}
        onSubmit={run}
        isRunning={isRunning}
      />

      {error && (
        <div className="rounded-lg border border-red-300 bg-red-50 p-4 text-sm text-red-800">
          {error}
        </div>
      )}

      <RouteBadge route={route} reasoning={reasoning} />

      <DecisionTrail stages={stages} isRunning={isRunning} />

      {result && (
        <>
          {/* Evidence before the answer: a viewer should see what the
              answer rests on before reading it. */}
          <SqlPanel sql={result.sql} />
          <RagPanel citations={result.citations} />
          <AnswerPanel result={result} />
        </>
      )}

    </main>
  );
}
