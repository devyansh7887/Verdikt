import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { analyze } from "../demo/platform/analyze";

test.skip(
  process.env.WITH_PARITY !== "1",
  "Run python -m tools.browser_parity first",
);

test("browser engine matches Python contract candidates on the frozen population", () => {
  const lines = readFileSync("../.local/platform/browser-parity.jsonl", "utf8")
    .trim()
    .split("\n");
  expect(lines).toHaveLength(864);
  const ids = new Set<string>();
  let controls = 0,
    exact = 0,
    falseAlarms = 0,
    wrong = 0;
  for (const line of lines) {
    // The browser engine runs here under Node. No page or network is required.
    const { trace, python, target } = JSON.parse(line);
    const [run] = analyze(trace, true);
    ids.add(run.id);
    expect(run.outcome).toBe("fail"); // constant on every control, too
    expect(run.candidate).toBe(python);
    if (target === null) {
      controls++;
      if (run.candidate !== null) falseAlarms++;
    } else if (run.candidate === target) exact++;
    else if (run.candidate !== null) wrong++;
  }
  expect(ids.size).toBe(lines.length);
  expect({ controls, exact, falseAlarms, wrong }).toEqual({
    controls: 288,
    exact: 432,
    falseAlarms: 0,
    wrong: 0,
  });
});
