export interface Step {
  span_id: string;
  name: string;
  input?: string;
  output?: string;
  status: string;
  error_type?: string;
  depends_on: string[];
}
export type Field =
  | "task"
  | "input"
  | "output"
  | "status"
  | "error_type"
  | "name";
export interface Citation {
  span_id: string;
  field: Field;
  quote: string;
}
export interface Label {
  span_id: string;
  status: "pass" | "fail" | "insufficient_data";
  category:
    | "tool_misuse"
    | "hallucination"
    | "retry_exhaustion"
    | "goal_drift"
    | null;
  reason: string;
  evidence: Citation[];
  environment: boolean;
  recovery: boolean;
  relevance: "linked" | "unrelated" | "unclear";
}
export interface Assignment {
  trace_id: string;
  revision: number;
  task: string;
  root_id: string;
  steps: Step[];
  step_labels: Label[];
  state: "open" | "draft" | "revealed";
  note: string;
  outcome?: "pass" | "fail" | "unknown";
  check_source?: string;
  attribution_state?: string | null;
  candidate_id?: string | null;
}
export interface Queue {
  excluded_stale: number;
  round: number;
  rubric_version: string;
  rubric: string[];
  training: boolean;
  remaining: number;
  total: number;
  closed: boolean;
  assignment: Assignment | null;
}
export interface Comparison {
  trace_id: string;
  candidate_id: string | null;
  attribution_state: string | null;
  own_attribution_state: string | null;
  own_candidate_id: string | null;
  disagreement: boolean;
}
export const caption = (key: string) =>
  key.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
export class ReviewError extends Error {
  constructor(
    public readonly status: number,
    code: string,
  ) {
    super(
      status === 409
        ? "This assignment or revision changed. Reload the queue to view its current state."
        : status === 401
          ? "Check your reviewer code or sign in again."
          : caption(code),
    );
  }
}
export async function review<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch("/api/reviews" + path, {
    cache: "no-store",
    ...(body !== undefined
      ? {
          method: "POST",
          headers: { "X-Verdikt": "1", "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {}),
  });
  if (!response.ok) {
    const { code, field } = await response.json().catch(() => ({}));
    throw new ReviewError(
      response.status,
      (code || "Review request failed") + (field ? " · " + field : ""),
    );
  }
  return response.json();
}
