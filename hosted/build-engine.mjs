import ts from "../frontend/node_modules/typescript/lib/typescript.js";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
for (const name of ["analyze", "engine/format", "engine/contracts"]) {
  const src = readFileSync(
    new URL("../frontend/demo/platform/" + name + ".ts", import.meta.url),
    "utf8",
  );
  const { outputText } = ts.transpileModule(src, {
    compilerOptions: {
      target: ts.ScriptTarget.ES2023,
      module: ts.ModuleKind.ESNext,
      removeComments: true,
    },
  });
  const dest = new URL("./engine/" + name + ".js", import.meta.url);
  mkdirSync(new URL(".", dest), { recursive: true });
  writeFileSync(
    dest,
    outputText.replace(/from "(\.\/[^"]+)"/g, 'from "$1.js"'),
  );
}
