import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { analyze } from "../demo/platform/analyze";

function fixture(name: string) {
  return readFileSync(
    "../" +
      (name === "silent-scale" ? "sdk_examples" : "fixtures") +
      "/" +
      name +
      ".json",
    "utf8",
  );
}

test("all six labelled fixtures preserve candidate decisions regardless of ordering", () => {
  const expected = JSON.parse(fixture("expected"));
  for (const name of Object.keys(expected)) {
    const doc = JSON.parse(fixture(name));
    const run = analyze(fixture(name), true)[0];
    doc.resourceSpans[0].scopeSpans[0].spans.reverse();
    expect(analyze(JSON.stringify(doc), true)[0]).toEqual(run);
    expect(run.candidate).toEqual(expected[name].candidate_id);
  }
  expect(
    analyze(fixture("recovered"))[0].steps.filter((s) => s.recovered),
  ).toHaveLength(1);
  expect(
    analyze(fixture("wrong-target"), true)[0].steps.filter((s) => s.recovered),
  ).toHaveLength(1);
  expect(analyze(fixture("parallel"), true)[0].reason).toMatch(/independent/);
  expect(analyze(fixture("missing-content"), true)[0].reason).toMatch(
    /Insufficient/,
  );
  expect(analyze(fixture("exhaustion"))[0].reason).toMatch(/Retry limit/);
});

test("group independent traces, suppress content unless requested", () => {
  const resourceSpans = ["wrong-target", "silent-scale"].flatMap(
    (f) => JSON.parse(fixture(f)).resourceSpans,
  );
  const raw = JSON.stringify({ resourceSpans });
  expect(analyze(raw).map((r) => r.candidate)).toEqual([null, null]);
  expect(JSON.stringify(analyze(raw))).not.toMatch(/b\.py|numerator/);
  expect(analyze(raw, true).map((r) => r.candidate?.slice(-1))).toEqual([
    "3",
    "2",
  ]);
  const [edit, scale] = analyze(raw, true);
  expect(edit.reason).not.toMatch(/a\.py|b\.py/);
  const wrong = edit.steps.find((s) => s.id === edit.candidate);
  expect(JSON.parse(wrong!.input!)).toEqual({ allowed: "a.py", path: "b.py" });
  expect(scale.reason).toContain("rounding half up");
  expect(scale.reason).not.toMatch(/52|53/);
  expect(
    contract(
      "scale",
      '{"value":35,"numerator":3,"denominator":2}',
      '{"value":53}',
    ).candidate,
  ).toBeNull();
});

function attribute(key: string, stringValue: string) {
  return { key, value: { stringValue } };
}
test("nested SDK exception links action to root with safe source coordinates", () => {
  const doc = JSON.parse(fixture("silent-scale"));
  const [root, call, submit] = doc.resourceSpans[0].scopeSpans[0].spans;
  root.attributes = [
    attribute("vcs.repository.url.full", "https://github.com/example/code.git"),
    attribute("vcs.ref.head.revision", "a".repeat(40)),
    attribute("verdikt.depends_on", JSON.stringify([submit.spanId])),
  ];
  call.parentSpanId = submit.spanId;
  call.attributes = [
    attribute("gen_ai.tool.name", "lookup"),
    attribute("error.type", "LookupError"),
    attribute("code.file.path", "src/catalogue.py"),
    { key: "code.line.number", value: { intValue: "12" } },
  ];
  for (const s of [root, call, submit]) s.status = { code: 2 };
  const [run] = analyze(JSON.stringify(doc));
  expect(run.candidate).toBe(call.spanId);
  expect(run.reason).toContain("LookupError");
  expect(run.repo).toBe("https://github.com/example/code");
  expect(run.revision).toBe("a".repeat(40));
  expect(run.steps[1]).toMatchObject({
    file: "src/catalogue.py",
    line: 12,
    duration: 1,
  });
  submit.attributes = [attribute("gen_ai.tool.name", "submit")];
  root.attributes = [];
  root.status.code = 1;
  expect(analyze(JSON.stringify(doc))[0].candidate).toBeNull();
});

function contract(tool: string, args: string, out: string) {
  const doc = JSON.parse(fixture("silent-scale"));
  const [, call] = doc.resourceSpans[0].scopeSpans[0].spans;
  call.attributes = [
    attribute("gen_ai.tool.name", tool),
    attribute("gen_ai.tool.call.arguments", args),
    attribute("gen_ai.tool.call.result", out),
  ];
  return analyze(JSON.stringify(doc), true)[0];
}
test("contracts enforce shape, safe arithmetic, ties and repeated items", () => {
  const values = '{"values":[5,6]}';
  expect(contract("product", values, '{"value":29}').candidate).toBeTruthy();
  expect(contract("sum", values, '{"value":11}').candidate).toBeNull();
  const options = '{"options":[{"id":"a","value":2},{"id":"b","value":3}]}';
  expect(contract("select_min", options, '{"id":"b"}').candidate).toBeTruthy();
  expect(contract("select_max", options, '{"id":"b"}').candidate).toBeNull();
  expect(
    contract("select_max", options.replace("3", "2"), '{"id":"b"}').candidate,
  ).toBeNull();
  expect(
    contract("retain", '{"items":["a","a","b"]}', '{"items":["a","b"]}')
      .candidate,
  ).toBeTruthy();
  expect(
    contract("retain", '{"items":["a","a","b"]}', '{"items":["b","a","a"]}')
      .candidate,
  ).toBeNull();
  for (const bad of [
    '{"value":9007199254740992}',
    '{"value":true}',
    '{"value":1.5}',
    '{"value":12,"value":11}',
    '{"value":11,"val\\u0075e":12}',
  ]) {
    expect(contract("sum", values, bad).candidate).toBeNull();
  }
});

test("no free text, secrets or invalid source paths in diagnosis", () => {
  const doc = JSON.parse(fixture("silent-scale"));
  const [root, call] = doc.resourceSpans[0].scopeSpans[0].spans;
  root.attributes = root.attributes.filter(
    (a: { key: string }) => a.key !== "verdikt.task_id",
  );
  root.attributes.push(
    attribute(
      "vcs.repository.url.full",
      "https://github.com/example/code?canary",
    ),
    attribute("verdikt.task_id", "secret_canary"),
  );
  call.attributes.push(
    attribute("code.file.path", "../canary"),
    attribute("gen_ai.output.messages", "canary"),
  );
  call.name = "Bearer canary";
  expect(JSON.stringify(analyze(JSON.stringify(doc), true))).not.toContain(
    "canary",
  );
  expect(
    JSON.stringify(
      contract("retain", '{"items":["secret_canary"]}', '{"items":[]}'),
    ),
  ).not.toContain("canary");
});

test("reject ambiguous envelopes, invalid spans, cycles and over-limit files", () => {
  const doc = JSON.parse(fixture("silent-scale"));
  const [root, call, submit] = doc.resourceSpans[0].scopeSpans[0].spans;
  function pack(...spans: unknown[]) {
    return JSON.stringify({ resourceSpans: [{ scopeSpans: [{ spans }] }] });
  }
  for (const invalid of [
    '{"resourceSpans":[], "resourceSpans":[]}',
    "canary",
    "[".repeat(41) + "]".repeat(41),
    pack(...Array(513).fill(root)),
    pack(root, call, call),
    pack({ ...root, traceId: "0".repeat(32) }),
    pack({ ...root, endTimeUnixNano: "1" }),
    pack({ ...root, parentSpanId: call.spanId }, call),
    pack(
      root,
      {
        ...call,
        attributes: [
          attribute("verdikt.depends_on", JSON.stringify([submit.spanId])),
        ],
      },
      submit,
    ),
    pack(root, {
      ...call,
      attributes: [...call.attributes, call.attributes[0]],
    }),
  ])
    expect(() => analyze(invalid)).toThrow(/OTLP JSON/);
  expect(() => analyze("a".repeat(4194305))).toThrow(/4 MiB/);
  expect(analyze(pack(root, submit))[0].reason).toContain("Incomplete");
});

test("a successful read of another path is not a recovery", () => {
  const doc = JSON.parse(fixture("recovered"));
  const spans = doc.resourceSpans[0].scopeSpans[0].spans;
  const failed = spans.find(
    (s: { status: { code: number } }) => s.status.code === 2,
  );
  failed.attributes.find(
    (a: { key: string }) => a.key === "gen_ai.tool.call.arguments",
  ).value.stringValue = '{"path":"other.py"}';
  const root = spans.find((s: { parentSpanId?: string }) => !s.parentSpanId);
  root.name = "Patient canary private information";
  for (const content of [true, false]) {
    expect(
      analyze(fixture("recovered"), content)[0].steps.some((s) => s.recovered),
    ).toBe(true);
    const run = analyze(JSON.stringify(doc), content)[0];
    expect(run.steps.some((s) => s.recovered)).toBe(false);
    expect(JSON.stringify(run)).not.toContain("canary");
  }
});
