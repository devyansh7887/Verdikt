// Acceptance: local OTLP JSON only, no requests, storage or source execution.
// Reject malformed and ambiguous encoding, group traces independently, bound
// memory, hide payloads by default and never infer causality from timestamps.
// Test six frozen cases, SDK errors, contracts, privacy and adversarial inputs.
import { inspect } from "./engine/contracts";
import {
  attributes,
  hex,
  label,
  list,
  nanos,
  object,
  positive,
  readJson,
  repoUrl,
  source,
  type Fields,
} from "./engine/format";

export type Step = {
  id: string;
  name: string;
  status: "ok" | "error" | "unset";
  duration: number;
  dependencies: string[];
  reason?: string;
  file?: string;
  line?: number;
  input?: string;
  output?: string;
  recovered?: boolean;
};
export type Investigation = {
  id: string;
  name: string;
  outcome: "pass" | "fail" | "unknown";
  reason: string;
  candidate: string | null;
  steps: Step[];
  revision?: string;
  repo?: string;
};
type Row = {
  step: Step;
  start: bigint;
  attrs: Fields;
  parent?: string;
  tool?: string;
  resource: Fields;
};

function decode(span: Fields, trace: string, resource: Fields): Row {
  const attrs = attributes(span.attributes);
  const start = nanos(span.startTimeUnixNano),
    end = nanos(span.endTimeUnixNano);
  const code = span.status === undefined ? 0 : (object(span.status).code ?? 0);
  if (end < start || (code !== 0 && code !== 1 && code !== 2)) throw Error();
  const deps = new Set<string>();
  const edges = attrs["verdikt.depends_on"];
  if (typeof edges === "string") {
    for (const dep of list(readJson(edges))) deps.add(hex(dep));
  } else if (edges !== undefined) {
    for (const dep of list(object(edges).values))
      deps.add(hex(object(dep).stringValue));
  }
  for (const edge of list(span.links)) {
    const link = object(edge);
    if (hex(link.traceId, 32) === trace) deps.add(hex(link.spanId));
  }
  const tool = label(attrs["gen_ai.tool.name"]);
  const step: Step = {
    id: hex(span.spanId),
    name: tool ?? label(span.name) ?? "Unnamed span",
    duration: Number(end - start) / 1e6,
    status: code === 2 ? "error" : code === 1 ? "ok" : "unset",
    dependencies: [...deps],
  };
  const file = source(attrs["code.file.path"] ?? attrs["code.filepath"]);
  if (file) {
    step.file = file;
    step.line = positive(attrs["code.line.number"] ?? attrs["code.lineno"]);
  }
  if (code === 2) {
    const error = label(attrs["error.type"]);
    step.reason = error
      ? "Execution failed (" + error + ")."
      : "Execution failed.";
  }
  return {
    step,
    start,
    attrs,
    parent:
      span.parentSpanId === undefined || span.parentSpanId === ""
        ? undefined
        : hex(span.parentSpanId),
    tool,
    resource,
  };
}

function retries(rows: Row[]) {
  const groups = new Map<string, Row[]>();
  for (const row of rows) {
    const key = label(row.attrs["verdikt.retry_group"]);
    if (!key || !row.tool || !positive(row.attrs["verdikt.attempt"])) continue;
    const group = groups.get(key) ?? [];
    group.push(row);
    groups.set(key, group);
  }
  const attempt = (r: Row) => positive(r.attrs["verdikt.attempt"])!;
  for (const group of groups.values()) {
    group.sort((a, b) => attempt(a) - attempt(b));
    const last = group.at(-1)!;
    // Compare observations internally, even when display capture is off.
    // A matching retry label alone does not establish an equivalent call.
    const args = last.attrs["gen_ai.tool.call.arguments"];
    if (
      typeof args !== "string" ||
      !args.trim() ||
      args.length > 16384 ||
      /redacted|truncated/i.test(args) ||
      group.some(
        (r, i) =>
          r.tool !== last.tool ||
          r.parent !== last.parent ||
          attempt(r) !== i + 1 ||
          r.attrs["gen_ai.tool.call.arguments"] !==
            last.attrs["gen_ai.tool.call.arguments"],
      )
    )
      continue;
    let recovered = false;
    for (const { step } of group.slice().reverse()) {
      if (step.status === "ok" && !step.reason) recovered = true;
      else if (step.status === "error" && recovered) {
        step.recovered = true;
        step.reason = "A later attempt in this retry group succeeded.";
      }
    }
    if (
      group.every(
        (r) =>
          r.step.status === "error" &&
          positive(r.attrs["verdikt.max_attempts"]) === group.length,
      )
    ) {
      last.step.reason =
        "Retry limit reached. All " +
        group.length +
        " declared attempts failed.";
    }
  }
}

function investigate(id: string, rows: Row[], content: boolean): Investigation {
  const byId = new Map(rows.map((r) => [r.step.id, r]));
  if (byId.size !== rows.length) throw Error();
  rows.sort((a, b) =>
    a.start === b.start
      ? a.step.id.localeCompare(b.step.id)
      : a.start < b.start
        ? -1
        : 1,
  );
  const roots = rows.filter((r) => !r.parent);
  const root = roots.length === 1 ? roots[0] : undefined;
  const meta = root?.attrs ?? {};
  const rev =
    meta["vcs.ref.head.revision"] ?? root?.resource["vcs.ref.head.revision"];
  const outcome = meta["verdikt.outcome"];
  const run: Investigation = {
    id,
    name: label(meta["verdikt.task_id"]) ?? root?.step.name ?? "Partial run",
    outcome:
      outcome === "pass" || outcome === "fail"
        ? outcome
        : root?.step.status === "error"
          ? "fail"
          : "unknown",
    reason: "",
    candidate: null,
    steps: rows.map((r) => r.step),
    revision:
      typeof rev === "string" && /^(?:[a-f\d]{40}|[a-f\d]{64})$/i.test(rev)
        ? rev.toLowerCase()
        : undefined,
    repo: repoUrl(
      meta["vcs.repository.url.full"] ??
        root?.resource["vcs.repository.url.full"],
    ),
  };
  let gap = false;
  // Containment and dependency are separate DAGs. Nested callers may depend
  // on their children. Validate both, but only follow causal edges for leads.
  function sort(edges: (r: Row) => string[]) {
    const visiting = new Set<string>(),
      ordered = new Set<string>();
    function visit(key: string) {
      if (visiting.has(key)) throw Error();
      if (ordered.has(key)) return;
      const row = byId.get(key);
      if (!row) {
        gap = true;
        return;
      }
      visiting.add(key);
      for (const child of edges(row)) visit(child);
      visiting.delete(key);
      ordered.add(key);
    }
    for (const key of byId.keys()) visit(key);
    return [...ordered];
  }
  sort((row) => (row.parent ? [row.parent] : []));
  const order = sort((row) => row.step.dependencies);
  if (content)
    for (const { tool, step, attrs } of rows) {
      if (!tool) continue;
      const evidence = inspect(tool, attrs, meta);
      if (step.status === "ok") Object.assign(step, evidence);
      else if (evidence.input) step.input = evidence.input;
    }
  retries(rows);
  const abstain = (reason: string) => ({ ...run, reason });
  if (!root || gap)
    return abstain(
      "Incomplete trace. Check missing parents, dependencies or multiple roots before attributing a failure.",
    );
  if (run.outcome === "pass")
    return abstain(
      "The reported check passed. Local errors may have recovered.",
    );
  if (run.outcome === "unknown")
    return abstain(
      "No confirmed run outcome. Record verdikt.outcome on the root span. Inspect individual findings below.",
    );
  const terminals = rows.filter(
    (r) => r.tool === "submit" || r.tool === "finish",
  );
  const sink = root.step.dependencies.length
    ? root
    : terminals.length === 1
      ? terminals[0]
      : undefined;
  if (!sink)
    return abstain(
      "No unique output path. Link the failed root or a single submit or finish tool to its dependencies.",
    );
  const path = new Set([sink.step.id]);
  for (const key of [...order].reverse()) {
    if (path.has(key))
      for (const dep of byId.get(key)!.step.dependencies) path.add(dep);
  }
  const blocked = new Set<string>(),
    leads: Step[] = [];
  for (const key of order) {
    if (!path.has(key)) continue;
    const { step } = byId.get(key)!;
    if (step.dependencies.some((dep) => blocked.has(dep))) blocked.add(key);
    else if (step !== root.step && step.reason && !step.recovered) {
      blocked.add(key);
      leads.push(step);
    }
  }
  if (leads.length > 1)
    return abstain(
      "Multiple independent problems reach the output. Their order cannot be determined.",
    );
  const first = leads[0];
  if (!first)
    return abstain(
      "Insufficient evidence to isolate the failed action. Check dependency links and declared tool contracts.",
    );
  return {
    ...run,
    candidate: first.id,
    reason:
      first.reason +
      " Earliest observed issue on the output path. Causality is unconfirmed.",
  };
}

export function analyze(raw: string, content = false): Investigation[] {
  if (raw.length > 4194304 || new TextEncoder().encode(raw).length > 4194304)
    throw Error("Select an OTLP JSON file up to 4 MiB.");
  const groups = new Map<string, Row[]>();
  let count = 0;
  try {
    const doc = object(readJson(raw));
    for (const resource of list(doc.resourceSpans)) {
      const group = object(resource);
      const attrs = attributes(object(group.resource ?? {}).attributes);
      for (const scope of list(group.scopeSpans)) {
        for (const item of list(object(scope).spans)) {
          if (++count > 512) throw Error();
          const span = object(item),
            trace = hex(span.traceId, 32);
          const rows = groups.get(trace) ?? [];
          rows.push(decode(span, trace, attrs));
          groups.set(trace, rows);
        }
      }
    }
    if (!count) throw Error();
    return [...groups].map(([id, rows]) => investigate(id, rows, content));
  } catch {
    throw Error(
      "Cannot read this trace. Choose OTLP JSON with 1–512 spans, hex IDs, nanosecond timestamps, unique keys and no dependency cycles.",
    );
  }
}
