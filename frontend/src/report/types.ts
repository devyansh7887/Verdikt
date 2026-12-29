export interface Manifest {
  name: string;
  count: number;
  versions: string[];
  hash: string;
}
export interface Ratio {
  numerator: number;
  denominator: number;
  value: number | null;
  reason?: string | null;
}
export interface Interval {
  low: number | null;
  high: number | null;
  invalid: number;
  reason?: string | null;
}
export interface Example {
  trace_id: string;
  revision: number;
  span_id: string;
}
export type Cell = "tp" | "fp" | "tn" | "fn";
interface Scores {
  precision: Ratio;
  recall: Ratio;
  f1: Ratio;
}
export interface Agreement extends Record<Cell, number> {
  kappa: number | null;
  observed: Ratio;
}
export interface Steps extends Agreement, Scores {
  examples: Record<Cell, Example[]>;
  abstention: Ratio;
  adjusted_recall: Ratio;
  macro_f1: number | null;
  unmatched: number;
  category: Record<string, Scores & { support: number }>;
}
export interface Baseline {
  status?: string;
  available_runs?: number;
  valid_pointers: Ratio;
  confirmed_support: Ratio;
  vs_rules: Interval;
  localisation: Ratio;
  coverage: Ratio;
  conditional_accuracy: Ratio;
  spurious: Ratio;
  interval: Interval;
  steps: Steps;
}
export interface Score {
  single_reviewed?: number;
  double_reviewed?: number;
  disagreements?: number;
  adjudicated?: number;
  disputed_failures?: number;
  single_review_failures?: number;
  provider_latency_ms?: number | null;
  provider_timed_attempts?: number;
  provider_tokens?: number | null;
  judge_runs: number;
  unreviewed_failures: number;
  runs: number;
  eligible: number;
  steps: number;
  reviewed: number;
  unknown: number;
  efficacy: Ratio;
  excluded: number;
  ambiguous: number;
  unlocalisable: number;
  human_agreement: Agreement;
  latency_ms: number | null;
  attempts: number | null;
  cost_usd: number | null;
  baselines: Record<string, Baseline>;
}
export interface Pair {
  family: string;
  task_id: string;
  change: string;
  must_pass: boolean;
  base_trace: string | null;
  candidate_trace: string | null;
  base_revision: number | null;
  candidate_revision: number | null;
  base_outcome: string | null;
  candidate_outcome: string | null;
}
export interface Comparison {
  base: string;
  candidate: string;
  base_rate: Ratio;
  candidate_rate: Ratio;
  delta: Ratio;
  interval: Interval;
  fixes: number;
  regressions: number;
  unchanged_pass: number;
  unchanged_fail: number;
  known: number;
  unknown: number;
  unmatched: number;
  errors: string[];
  exit_code: number;
  pairs: Pair[];
}
export interface Drift {
  status: string;
  groups: {
    service: string;
    stratum: string;
    capture_profile: string;
    evaluator_id: string;
    runs: number;
    status: string;
    psi: number | null;
    bins: string[];
    baseline: number[];
    current: number[];
    contributions: number[];
    windows?: { end: number; psi: number; warning: boolean }[];
  }[];
}
export interface Report {
  config: {
    cohort: string;
    evaluator: string;
    manifest_hash: string;
    rubric: string;
  };
  id: string;
  manifest: string;
  created_at: string;
  score: Score;
  comparison: Comparison;
  drift: Drift;
  markdown: string;
}
