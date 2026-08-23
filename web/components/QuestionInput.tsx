"use client";

// Question input with presets.
//
// The presets are not a convenience: they are the demo script. One per
// route plus the reroute case means a recording covers every path in five
// clicks, with no typing on camera and no risk of improvising a question
// that misses a path.

const PRESETS = [
  {
    label: "SQL",
    question: "What was the failure rate for each rail last month?",
  },
  {
    label: "RAG",
    question: "What does UPI response code U30 mean?",
  },
  {
    label: "Hybrid",
    question: "Which failure code spiked most last month and what causes it?",
  },
  {
    label: "Reroute",
    question: "How many different banks appear in the transaction data?",
  },
  {
    label: "Rejected",
    question: "What is the capital of France?",
  },
];

interface Props {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  isRunning: boolean;
}

export default function QuestionInput({
  value,
  onChange,
  onSubmit,
  isRunning,
}: Props) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-5">
      <div className="mb-3 flex flex-wrap gap-2">
        {PRESETS.map((preset) => (
          <button
            key={preset.label}
            onClick={() => onChange(preset.question)}
            disabled={isRunning}
            className="rounded-md border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 transition hover:border-slate-400 hover:bg-slate-50 disabled:opacity-50"
          >
            {preset.label}
          </button>
        ))}
      </div>

      <textarea
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          // Enter submits, shift+enter adds a newline. Standard for a
          // single-question box.
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            if (!isRunning && value.trim()) onSubmit();
          }
        }}
        placeholder="Ask about payments data or scheme documentation..."
        rows={2}
        disabled={isRunning}
        className="w-full resize-none rounded-md border border-slate-300 p-3 text-sm text-slate-900 outline-none transition focus:border-slate-500 disabled:bg-slate-50"
      />

      <button
        onClick={onSubmit}
        disabled={isRunning || !value.trim()}
        className="mt-3 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-slate-800 disabled:opacity-40"
      >
        {isRunning ? "Thinking..." : "Ask"}
      </button>
    </div>
  );
}
