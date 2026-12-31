import { label, object, readJson, source, type Fields } from "./format";

function shape(data: Fields, ...keys: string[]) {
  return (
    Object.keys(data).length === keys.length &&
    keys.every((k) => Object.hasOwn(data, k))
  );
}

function names(x: unknown): x is string[] {
  return Array.isArray(x) && x.length <= 256 && x.every(label);
}
function integer(v: unknown): v is number {
  return typeof v === "number" && Number.isSafeInteger(v);
}

// Deliberately narrower than Python: only safe integers and short identifiers.
// Compare exact arithmetic as bigint. Never echo unrecognised input shapes.
function compare(
  tool: string,
  args: Fields,
  result: Fields,
): string | false | undefined {
  if (
    tool === "retain" &&
    shape(args, "items") &&
    shape(result, "items") &&
    names(args.items) &&
    names(result.items)
  ) {
    return (
      JSON.stringify([...args.items].sort()) !==
        JSON.stringify([...result.items].sort()) &&
      "The returned list changed item counts. Reordering alone is allowed."
    );
  }
  if (
    (tool === "select_min" || tool === "select_max") &&
    shape(args, "options") &&
    shape(result, "id") &&
    label(result.id)
  ) {
    const { options } = args;
    if (!Array.isArray(options) || !options.length || options.length > 256)
      return;
    const scores = new Map<string, number>();
    for (const entry of options) {
      const option = object(entry);
      const id = label(option.id);
      if (
        !shape(option, "id", "value") ||
        !id ||
        scores.has(id) ||
        !integer(option.value)
      )
        return;
      scores.set(id, option.value);
    }
    const best = (tool === "select_min" ? Math.min : Math.max)(
      ...scores.values(),
    );
    const matches = [...scores].filter(([, value]) => value === best);
    if (matches.length !== 1) return;
    return (
      result.id !== matches[0][0] &&
      "The selected ID does not match the unique best score."
    );
  }
  if (!shape(result, "value") || !integer(result.value)) return;
  if (tool === "scale" && shape(args, "value", "numerator", "denominator")) {
    const { value, numerator, denominator } = args;
    if (
      !integer(value) ||
      !integer(numerator) ||
      !integer(denominator) ||
      value < 0 ||
      numerator < 0 ||
      denominator <= 0
    )
      return;
    const d = BigInt(denominator);
    const expected = (2n * BigInt(value) * BigInt(numerator) + d) / (2n * d);
    return (
      expected !== BigInt(result.value) &&
      "The scaled value differs after rounding half up."
    );
  }
  const numbers = args.values;
  if (
    (tool === "sum" || tool === "product") &&
    shape(args, "values") &&
    Array.isArray(numbers) &&
    numbers.length > 0 &&
    numbers.length <= 128 &&
    numbers.every(integer)
  ) {
    const expected = numbers
      .map(BigInt)
      .reduce((a, b) => (tool === "sum" ? a + b : a * b));
    return (
      expected !== BigInt(result.value) &&
      "The returned value differs from the " + tool + " of the inputs."
    );
  }
}

export function inspect(
  tool: string,
  attrs: Fields,
  root: Fields,
): { input?: string; output?: string; reason?: string } {
  const raw = attrs["gen_ai.tool.call.arguments"],
    out = attrs["gen_ai.tool.call.result"];
  if (typeof raw !== "string" || raw.length > 16384) return {};
  try {
    const args = object(readJson(raw, true));
    if (
      root["verdikt.dataset_version"] === "synthetic-v1" &&
      (tool === "edit" || tool === "read") &&
      shape(args, "path")
    ) {
      const path = source(args.path);
      if (!path) return {};
      const check = root["verdikt.task"];
      const allowed =
        typeof check === "string"
          ? source(/^Edit only (\S+)$/.exec(check)?.[1])
          : undefined;
      const reason =
        tool === "edit" && allowed && allowed !== path
          ? "The edit targets a different file than the task permits."
          : undefined;
      return {
        input: JSON.stringify(
          tool === "edit" && allowed ? { allowed, path } : args,
        ),
        reason,
      };
    }
    if (typeof out !== "string" || out.length > 16384) return {};
    const result = object(readJson(out, true));
    const mismatch = compare(tool, args, result);
    if (mismatch !== undefined)
      return {
        input: JSON.stringify(args),
        output: JSON.stringify(result),
        reason: mismatch || undefined,
      };
  } catch {
    // Ambiguous or unsupported payload. Retain the execution metadata.
  }
  return {};
}
