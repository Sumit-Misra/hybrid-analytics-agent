// Mirrors the Pydantic models in src/hybrid_agent/api/schemas.py.
//
// Hand-maintained rather than generated from the OpenAPI schema. For four
// models that is the cheaper trade, but it means these can drift if the
// API changes and this file does not. TypeScript then fails the build,
// which is the point: the alternative is panels silently rendering
// undefined.

export type Route = "SQL" | "RAG" | "HYBRID" | "UNSUPPORTED" | "";

export type Provenance = "PUBLIC" | "SYNTHETIC";

export interface Citation {
  index: number;
  title: string;
  source_name: string;
  source_url: string | null;
  provenance: Provenance;
  rail: string | null;
  response_code: string | null;
}

export interface SqlDetail {
  query: string;
  columns: string[];
  rows: (string | number | null)[][];
  row_count: number;
  error: string;
}

export interface TrailStep {
  node: string;
  detail: string;
  data: Record<string, unknown>;
}

export interface AskResponse {
  request_id: string;
  question: string;
  answer: string;
  route: Route;
  caveats: string[];
  citations: Citation[];
  sql: SqlDetail | null;
  recovery_count: number;
  sql_regenerations: number;
  trail: TrailStep[];
  elapsed_ms: number;
}

// --- Streaming events, from src/hybrid_agent/api/streaming.py ---

export interface StartEvent {
  request_id: string;
  question: string;
}

export interface StageEvent {
  index: number;
  node: string;
  detail: string;
  data: Record<string, unknown>;
  elapsed_ms: number;
  route: Route;
}

export interface ErrorEvent {
  request_id: string;
  error: string;
  elapsed_ms: number;
}

// The node names the graph can emit. Used to label and group stages in
// the trail; an unknown node still renders, just without a friendly name.
export const NODE_LABELS: Record<string, string> = {
  classify: "Classify",
  sql: "Text-to-SQL",
  rag: "Retrieve docs",
  hybrid_sql: "Text-to-SQL",
  hybrid_rag: "Retrieve docs",
  regenerate_sql: "Repair query",
  regenerate_hybrid_sql: "Repair query",
  recover: "Reroute",
  recover_to_rag: "Reroute to docs",
  recover_to_sql: "Reroute to SQL",
  compose: "Compose",
  unsupported: "Reject",
};
