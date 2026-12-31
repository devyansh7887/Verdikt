// Parse once for structure. Before using the result, check every object for
// duplicate (including escaped) keys that JSON.parse otherwise silently loses.
export function readJson(raw: string, integerOnly = false): unknown {
  const data: unknown = JSON.parse(raw);
  const stack: Set<string>[] = [];
  for (let i = 0; i < raw.length; ++i) {
    const c = raw[i];
    if (c === "{" || c === "[") {
      if (stack.length >= 40) throw Error();
      stack.push(new Set());
    } else if (c === "}" || c === "]") {
      stack.pop();
    } else if (c === '"') {
      const start = i;
      while (++i < raw.length && raw[i] !== '"') {
        if (raw[i] === "\\") i++;
      }
      let end = i + 1;
      while (end < raw.length && /\s/.test(raw[end])) end++;
      if (raw[end] === ":") {
        const names = stack.at(-1)!;
        const name = JSON.parse(raw.slice(start, i + 1));
        if (names.has(name)) throw Error();
        names.add(name);
      }
    } else if (integerOnly && /[.eE]/.test(c)) {
      throw Error();
    }
  }
  return data;
}

export type Fields = Record<string, unknown>;
export function object(v: unknown): Fields {
  if (!v || typeof v !== "object" || Array.isArray(v)) throw Error();
  return v as Fields;
}

export function list(v: unknown, max = 512): unknown[] {
  if (v === undefined) return [];
  if (!Array.isArray(v) || v.length > max) throw Error();
  return v;
}

export function hex(v: unknown, length = 16) {
  if (
    typeof v !== "string" ||
    v.length !== length ||
    !/^[a-f0-9]+$/i.test(v) ||
    /^0+$/.test(v)
  )
    throw Error();
  return v.toLowerCase();
}

export function nanos(v: unknown) {
  if (
    typeof v !== "string" ||
    !/^[1-9]\d{0,19}$/.test(v) ||
    BigInt(v) > 18446744073709551615n
  )
    throw Error();
  return BigInt(v);
}

export function positive(v: unknown) {
  if (typeof v === "string" && /^[1-9]\d{0,8}$/.test(v)) return Number(v);
  if (typeof v === "number" && Number.isSafeInteger(v) && v > 0 && v < 1e9)
    return v;
}

export function attributes(v: unknown): Fields {
  const attrs: Fields = Object.create(null);
  for (const entry of list(v)) {
    const { key, value } = object(entry);
    if (typeof key !== "string" || Object.hasOwn(attrs, key)) throw Error();
    const data = object(value);
    if (Object.keys(data).length !== 1) throw Error();
    attrs[key] = data.stringValue ?? data.intValue ?? data.arrayValue;
  }
  return attrs;
}

// Only short identifiers and repository-relative file names leave the parser.
// Never preserve raw prompts, messages, exception details, URLs or arguments.
const unsafe =
  /secret|token|password|passwd|authoriz|api[_-]?key|credential|cookie|private[_-]?key|bearer|reasoning|analysis|thinking|[\w-]{32}|(?:gh[pousr]_|sk-|github_pat_|AKIA|AIza)/i;
export function label(v: unknown) {
  if (
    typeof v === "string" &&
    /^[\w.-][\w.-]{0,95}$/.test(v) &&
    !unsafe.test(v)
  )
    return v;
}

export function source(v: unknown) {
  if (
    typeof v === "string" &&
    v.length <= 256 &&
    v
      .split("/")
      .every(
        (part) => label(part) && !part.startsWith(".") && part.trim() === part,
      )
  )
    return v;
}

export function repoUrl(v: unknown) {
  if (typeof v !== "string" || unsafe.test(v)) return;
  const pair =
    /^https:\/\/github\.com\/([a-z\d][a-z\d-]{0,38})\/([\w-][\w.-]{0,99}?)(?:\.git)?\/?$/i.exec(
      v,
    );
  if (pair) return "https://github.com/" + pair[1] + "/" + pair[2];
}
