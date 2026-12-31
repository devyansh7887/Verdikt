import type { components } from "./schema";
interface Vector {
  state: string;
  vector?: string;
  flags?: string[];
}
interface Check {
  path?: string;
  source?: string;
  status?: string;
  runtime_span_id?: string;
  before?: Vector;
  accepted?: Vector;
  after?: Vector;
  patch_sha256?: string;
}
export type Run = components["schemas"]["Run"] & {
  task?: string;
  check_id?: string;
  check?: Check;
};
export interface Span {
  span_id: string;
  parent_id?: string;
  name: string;
  stage?: string;
  status: string;
  duration_ms?: number;
  dependencies?: string[];
  depends_on?: string[];
  start_ns?: string;
  end_ns?: string;
  input?: string;
  output?: string;
  error_type?: string;
  ordinal?: number;
  issue_url?: string;
  local_outcome?: string;
  recovered_by?: string;
  task?: string;
}
export interface Verdict {
  span_id: string;
  status: string;
  category?: string;
  reason: string;
  evidence: {
    span_id: string;
    field: string;
    quote: string;
    start: number;
    end: number;
  }[];
  recovered: boolean;
  recovered_by?: string;
  kind: string;
  path: string[];
}
export interface Detail extends Run {
  contract_check?: components["schemas"]["ContractCheck"];
  spans: Span[];
  result?: {
    attribution_state: string;
    candidate_id?: string;
    alternatives: string[];
    category?: string;
    reason: string;
    verdicts: Verdict[];
    judge?: {
      model: string;
      evaluator_id: string;
      findings: {
        span_id: string;
        status: string;
        category?: string | null;
        reason: string;
        error_code?: string | null;
        needs_review: boolean;
        evidence: Verdict["evidence"];
        relevance?: { relevance: string; reason: string } | null;
      }[];
    };
    stages: Record<
      string,
      {
        status: string;
        pass: number;
        fail: number;
        unjudged: number;
        insufficient_data: number;
        recovered: number;
      }
    >;
  };
}
export async function request<T>(
  url: string,
  body?: BodyInit,
  type = "application/json",
): Promise<T> {
  const response = await fetch(
    "/api/" + url,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "X-Verdikt": "1", "Content-Type": type },
          body,
        },
  );
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    throw Error(
      (problem.code || problem.detail?.code || "Request failed") +
        " (" +
        response.status +
        ")",
    );
  }
  return response.json();
}
export async function getRuns() {
  await request("session", "{}");
  const runs: Run[] = [];
  let cursor: string | null = null;
  do {
    const page: { items: Run[]; next_cursor: string | null } = await request(
      "runs?limit=100" +
        (cursor ? "&cursor=" + encodeURIComponent(cursor) : ""),
    );
    runs.push(...page.items);
    cursor = page.next_cursor;
  } while (cursor);
  return runs;
}
export const synthetic = (r: Run) => r.dataset_version?.startsWith("synthetic");
export const archive = (r: Run) =>
  r.dataset_version === "historical" &&
  r.check?.source === "Groundwork archive";
export const label = (value?: string | null) =>
  value?.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase()) ||
  "Unknown";
export const runLink = (r: Run, span = "") =>
  "#run/" + r.trace_id + (span ? "/" + span + "?revision=" + r.revision : "");
export const duration = (ms?: number) =>
  ms == null
    ? "—"
    : ms >= 1000
      ? (ms / 1000).toFixed(2) + " s"
      : ms.toLocaleString("en-US", { maximumFractionDigits: 3 }) + " ms";
export const fixtureNames: Record<string, string> = {
  "synthetic-1": "Wrong target",
  "synthetic-2": "Recovered error",
  "synthetic-3": "Missing content",
  "synthetic-4": "Parallel failures",
  "synthetic-5": "Unknown outcome",
  "synthetic-6": "Retry exhaustion",
};
export function title(r: Run) {
  return (
    (synthetic(r) && fixtureNames[r.task_id || ""]) ||
    r.task_id ||
    r.task ||
    r.service ||
    r.trace_id
  );
}
