import type { Investigation } from "../demo/platform/analyze";

export type RecordOfRun = Investigation & { opened: number };
export const storeName = "verdikt.history.v1";

export function github(value: string) {
  const match = value
    .trim()
    .replace(/\.git\/?$/i, "")
    .match(
      /^(?:https:\/\/github\.com\/)?([a-z\d][a-z\d-]{0,38})\/([a-z\d_.-]{1,100})\/?$/i,
    );
  if (
    !match ||
    /token|password|passwd|authoriz|credential|cookie|bearer|reasoning|analysis|thinking|private[._-]?key|api[._-]?key|secret|gh[pousr]_|github_pat_|sk-|AKIA|AIza|[\w-]{32,}/i.test(
      value,
    ) ||
    /^\.+$/.test(match[2])
  )
    return;
  return "https://github.com/" + match[1] + "/" + match[2];
}
export function sourceLink(run: RecordOfRun, index: number) {
  const s = run.steps[index];
  const root = github(run.repo || "");
  if (
    !root ||
    !run.revision ||
    !/^[0-9a-f]{40}$/i.test(run.revision) ||
    !s.file ||
    !s.line ||
    !Number.isSafeInteger(s.line) ||
    s.line <= 0
  )
    return;
  const parts = s.file.split("/");
  if (
    !parts.every((x) => x && x !== ".." && x !== "." && /^[\w .+-]+$/.test(x))
  )
    return;
  return (
    root +
    "/blob/" +
    run.revision +
    "/" +
    parts.map(encodeURIComponent).join("/") +
    "#L" +
    s.line
  );
}
export function report(r: RecordOfRun): RecordOfRun {
  // Construct a fresh allowlist. Never serialise arguments or results into history.
  return {
    id: r.id,
    name: r.name,
    outcome: r.outcome,
    reason: r.reason,
    candidate: r.candidate,
    opened: r.opened,
    repo: github(r.repo || ""),
    revision: r.revision,
    steps: r.steps.map((s) => ({
      id: s.id,
      name: s.name,
      status: s.status,
      duration: s.duration,
      dependencies: s.dependencies,
      reason: s.reason,
      file: s.file,
      line: s.line,
      recovered: s.recovered,
    })),
  };
}
export function readReports(raw: string): RecordOfRun[] {
  if (raw.length > 2_000_000) throw Error();
  const rows: RecordOfRun[] = JSON.parse(raw);
  if (!Array.isArray(rows) || rows.length > 30) throw Error();
  const str = (x: unknown) => typeof x === "string" && x.length <= 4096;
  for (const r of rows) {
    if (
      !str(r.id) ||
      !/^[a-f0-9]{32}$/.test(r.id) ||
      !Number.isSafeInteger(r.opened) ||
      r.opened <= 0 ||
      r.opened > 8640000000000000 ||
      !str(r.name) ||
      !str(r.reason) ||
      ![r.repo, r.revision, r.candidate ?? undefined].every(
        (x) => x === undefined || str(x),
      ) ||
      !["pass", "fail", "unknown"].includes(r.outcome) ||
      !Array.isArray(r.steps) ||
      !r.steps.length ||
      r.steps.length > 512
    )
      throw Error();
    for (const s of r.steps)
      if (
        !str(s.name) ||
        !str(s.id) ||
        !Number.isFinite(s.duration) ||
        !["ok", "error", "unset"].includes(s.status) ||
        !Array.isArray(s.dependencies) ||
        !s.dependencies.every(str) ||
        ![s.reason, s.file].every((x) => x === undefined || str(x)) ||
        (s.line !== undefined && !Number.isSafeInteger(s.line)) ||
        (s.recovered !== undefined && typeof s.recovered !== "boolean")
      )
        throw Error();
  }
  return rows.map(report);
}
export function download(name: string, body: string) {
  const a = document.createElement("a");
  a.download = name;
  a.href = URL.createObjectURL(
    new Blob([body], { type: "application/octet-stream" }),
  );
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}
export function merge(fresh: RecordOfRun[], prior: RecordOfRun[]) {
  const incoming = new Set(fresh.map((r) => r.id));
  return [...fresh, ...prior.filter((r) => !incoming.has(r.id))].slice(0, 30);
}
export function loadHistory() {
  try {
    return readReports(localStorage.getItem(storeName) || "[]");
  } catch {
    return [];
  }
}
